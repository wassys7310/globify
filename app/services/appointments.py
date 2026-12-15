"""Consultation booking between students and experts.

Times are stored as naive UTC. Forms send the visitor's IANA timezone so a local
date and time can be converted exactly, including daylight-saving changes.

Status flow:
    requested --accept--> accepted --complete--> completed
    requested --reject--> rejected
    requested/accepted/rescheduled --reschedule (expert)--> rescheduled (new time, confirmed)
    requested/accepted/rescheduled --new time (student)--> requested (awaits the expert again)
    requested/accepted/rescheduled --cancel (either)--> cancelled
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import or_

from app.extensions import db
from app.models import Appointment, AppointmentStatus, NotificationCategory, Role, utcnow
from app.services.audit import log_action
from app.services.notification_service import notify

MIN_NOTICE = timedelta(hours=12)
MAX_AHEAD = timedelta(days=120)
DURATIONS = (30, 45, 60)
SLOT_MINUTES = 15
FIRST_SLOT, LAST_SLOT = 7, 21  # local hours offered in the time picker (07:00-21:45)


class AppointmentError(ValueError):
    pass


def time_slots():
    return [f"{h:02d}:{m:02d}" for h in range(FIRST_SLOT, LAST_SLOT + 1) for m in range(0, 60, SLOT_MINUTES)]


def resolve_zone(name):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def to_utc(day, hhmm, tz_name):
    """Local date + 'HH:MM' in tz_name -> naive UTC datetime."""
    hour, minute = (int(part) for part in hhmm.split(":"))
    local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=resolve_zone(tz_name))
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def end_of(appt):
    return appt.scheduled_at + timedelta(minutes=appt.duration_minutes)


def _check_time(start, duration, *, expert_id, student_id, ignore_id=None):
    now = utcnow()
    if duration not in DURATIONS:
        raise AppointmentError("Choose a length of 30, 45 or 60 minutes.")
    if start < now + MIN_NOTICE:
        raise AppointmentError("Choose a time at least 12 hours from now.")
    if start > now + MAX_AHEAD:
        raise AppointmentError("Appointments can be booked up to 120 days ahead.")
    end = start + timedelta(minutes=duration)
    overlapping = (Appointment.query
                   .filter(Appointment.status.in_(AppointmentStatus.UPCOMING))
                   .filter(or_(Appointment.expert_id == expert_id, Appointment.student_id == student_id))
                   .filter(Appointment.scheduled_at < end))
    if ignore_id:
        overlapping = overlapping.filter(Appointment.id != ignore_id)
    for other in overlapping:
        if end_of(other) > start:
            who = "The expert" if other.expert_id == expert_id else "You"
            raise AppointmentError(f"{who} already {'has' if who == 'The expert' else 'have'} an appointment at that time. "
                                   "Please choose another slot.")


def _link_for(user):
    return "/student/appointments" if user.role == Role.STUDENT else "/expert/appointments"


def _tell(user, title, body=None):
    notify(user.id, title, body=body, link=_link_for(user), category=NotificationCategory.APPOINTMENT)


def _when(appt):
    return f"{appt.scheduled_at:%a %d %b %Y, %H:%M} UTC"


def request(student, expert, *, consultation_type, start, duration, notes=None):
    if expert is None or expert.role != Role.EXPERT or not expert.is_active_account:
        raise AppointmentError("Choose an available expert.")
    if expert.expert_profile is not None and not expert.expert_profile.is_available:
        raise AppointmentError("This expert is not taking new appointments right now.")
    if consultation_type not in Appointment.TYPES:
        raise AppointmentError("Choose a consultation type.")
    _check_time(start, duration, expert_id=expert.id, student_id=student.id)
    appt = Appointment(student_id=student.id, expert_id=expert.id, consultation_type=consultation_type,
                       scheduled_at=start, duration_minutes=duration, student_notes=(notes or "").strip() or None,
                       status=AppointmentStatus.REQUESTED)
    db.session.add(appt)
    db.session.flush()
    log_action("appointment.request", "appointment", appt.id, note=consultation_type, user=student)
    _tell(expert, f"New appointment request from {student.full_name}", f"{consultation_type} · {_when(appt)}")
    return appt


def _require(appt, allowed, message):
    if appt.status not in allowed:
        raise AppointmentError(message)


def _set_status(appt, actor, status, **extra):
    old = appt.status
    appt.status = status
    for key, value in extra.items():
        setattr(appt, key, value)
    log_action(f"appointment.{status}", "appointment", appt.id, field_name="status", old_value=old,
               new_value=status, user=actor)


def cancel(appt, actor, reason=None):
    _require(appt, AppointmentStatus.UPCOMING, "Only upcoming appointments can be cancelled.")
    if appt.scheduled_at <= utcnow():
        raise AppointmentError("This appointment has already started.")
    _set_status(appt, actor, AppointmentStatus.CANCELLED)
    other = appt.expert if actor.id == appt.student_id else appt.student
    _tell(other, f"Appointment cancelled by {actor.full_name}", f"{appt.consultation_type} · {_when(appt)}"
          + (f"\nReason: {reason.strip()}" if reason and reason.strip() else ""))


def propose_new_time(appt, student, start, duration):
    """The student asks for a different time; the expert must confirm again."""
    _require(appt, AppointmentStatus.UPCOMING, "Only upcoming appointments can be moved.")
    _check_time(start, duration, expert_id=appt.expert_id, student_id=appt.student_id, ignore_id=appt.id)
    appt.scheduled_at, appt.duration_minutes = start, duration
    _set_status(appt, student, AppointmentStatus.REQUESTED)
    _tell(appt.expert, f"{student.full_name} asked for a new time", f"{appt.consultation_type} · {_when(appt)}")


def accept(appt, expert):
    _require(appt, {AppointmentStatus.REQUESTED}, "Only requested appointments can be accepted.")
    if appt.scheduled_at <= utcnow():
        raise AppointmentError("This request's time has already passed. Suggest a new time instead.")
    _set_status(appt, expert, AppointmentStatus.ACCEPTED)
    _tell(appt.student, f"Appointment confirmed with {expert.full_name}", f"{appt.consultation_type} · {_when(appt)}")


def reject(appt, expert, reason):
    _require(appt, {AppointmentStatus.REQUESTED}, "Only requested appointments can be declined.")
    reason = (reason or "").strip()
    if not reason:
        raise AppointmentError("Add a short reason so the student knows what to do next.")
    _set_status(appt, expert, AppointmentStatus.REJECTED, expert_notes=reason)
    _tell(appt.student, f"Appointment request declined by {expert.full_name}", reason)


def reschedule(appt, expert, start, duration, note=None):
    _require(appt, AppointmentStatus.UPCOMING, "Only upcoming appointments can be rescheduled.")
    _check_time(start, duration, expert_id=appt.expert_id, student_id=appt.student_id, ignore_id=appt.id)
    appt.scheduled_at, appt.duration_minutes = start, duration
    _set_status(appt, expert, AppointmentStatus.RESCHEDULED,
                expert_notes=(note or "").strip() or appt.expert_notes)
    _tell(appt.student, f"{expert.full_name} moved your appointment", f"New time: {_when(appt)}")


def complete(appt, expert, notes=None):
    _require(appt, {AppointmentStatus.ACCEPTED, AppointmentStatus.RESCHEDULED},
             "Only confirmed appointments can be completed.")
    if appt.scheduled_at > utcnow():
        raise AppointmentError("You can mark an appointment complete once it has started.")
    _set_status(appt, expert, AppointmentStatus.COMPLETED,
                expert_notes=(notes or "").strip() or appt.expert_notes)
    _tell(appt.student, "Appointment completed", f"{appt.consultation_type} with {expert.full_name}")


def student_can_modify(appt):
    return appt.status in AppointmentStatus.UPCOMING and appt.scheduled_at > utcnow()
