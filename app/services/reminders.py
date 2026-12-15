"""Deadline reminders, run daily with ``flask send-reminders`` (for example from cron).

This is the only sender of deadline reminders. It creates in-app notifications; the app has no email or push
delivery. The Deadline Center also calls `deliver_for` when a student opens it, so reminders still arrive if the
daily command was not run. Both use the same rules, so nothing is sent twice.

Dates (services/deadlines.py: verified official deadlines, target dates, dated tasks, visa and arrival dates) are reminded at intervals:
30, 14, 7, 3 and 1 days before and on the day, unless the student or a single reminder sets other ones. A run sends
at most one reminder per date: the closest interval reached since the student started following it. ReminderLog
keeps one row per person, date and interval (unique in the database), so a late, missed or repeated run never
repeats a reminder. An unfinished task gets one overdue notice. Changing a date starts its reminders again.

Appointment reminders are skipped if the same one was already sent to the same person today (Notification rows).

"Today" is the server's local date (as before), which decides wording such as "due tomorrow". Notification
timestamps are stored in UTC, so the start of that day is converted to UTC before the same-day check.
(Comparing the local midnight directly with UTC timestamps put the cutoff hours in the future on servers
ahead of UTC, so every reminder was sent again.)

Set REMINDER_TIMEZONE (an IANA name such as "Europe/Rome") to define "today" in that zone instead of the
server's own clock. This also works on Windows, where a process cannot switch zones with the TZ variable.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import current_app, has_app_context
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (Application, Appointment, AppointmentStatus, ArrivalPlan, Notification, NotificationCategory, ReminderLog,
                        ShortlistItem, Task, User, VisaCase, utcnow)
from app.services.notification_service import notify

APPOINTMENT_WINDOW = timedelta(hours=24)
# days before the date -> label. The order is the order on the forms.
INTERVALS = {60: "60 days before", 30: "30 days before", 14: "14 days before", 7: "7 days before",
             3: "3 days before", 1: "1 day before", 0: "On the day"}
DEFAULT_DAYS = (30, 14, 7, 3, 1, 0)


def reminder_zone():
    """The configured REMINDER_TIMEZONE as a ZoneInfo, or None for the server's own local time."""
    name = current_app.config.get("REMINDER_TIMEZONE") if has_app_context() else None
    return ZoneInfo(name) if name else None


def local_today(zone=None):
    """Today's date in `zone` (default: the configured zone, else the server's local date)."""
    zone = zone or reminder_zone()
    return datetime.now(zone).date() if zone else date.today()


def day_start_utc(day, zone=None):
    """The start of `day` in `zone` (default: the configured zone, else the server's local time), as a naive
    UTC datetime (like Notification.created_at)."""
    zone = zone or reminder_zone()
    start = datetime.combine(day, time.min, zone) if zone else datetime.combine(day, time.min).astimezone()
    return start.astimezone(timezone.utc).replace(tzinfo=None)


def _already_sent(user_id, title, today):
    start = day_start_utc(today)
    return Notification.query.filter(Notification.user_id == user_id, Notification.title == title,
                                     Notification.created_at >= start).first() is not None


def _send(user_id, title, body, link, today, sent):
    if not _already_sent(user_id, title, today):
        notify(user_id, title, body=body, link=link, category=NotificationCategory.DEADLINE)
        sent.append((user_id, title))


def _days(n):
    return "today" if n == 0 else ("tomorrow" if n == 1 else f"in {n} days")


def parse_days(text):
    """"30,14,7" -> (30, 14, 7). None -> None (not set). Unknown values are ignored; "" means no reminders."""
    if text is None:
        return None
    wanted = {part.strip() for part in text.split(",")}
    return tuple(n for n in INTERVALS if str(n) in wanted)


def format_days(days):
    return ",".join(str(n) for n in INTERVALS if n in set(days or ()))


def default_days(student):
    """The student's own intervals, or the standard ones when never changed."""
    profile = student.student_profile
    chosen = parse_days(profile.reminder_days) if profile else None
    return DEFAULT_DAYS if chosen is None else chosen


def days_for(item, default):
    own = parse_days(item.reminder_days)
    return default if own is None else own


def due_interval(item, days, today):
    """The interval to remind about today, or None. Overdue is ReminderLog.OVERDUE (tasks only)."""
    if not days or item.status in ("completed", "passed"):
        return None
    left = (item.date - today).days
    if left < 0:
        return ReminderLog.OVERDUE if item.source in ("task", "arrival_task") else None
    reached = [n for n in days if left <= n and (item.since is None or item.date - timedelta(days=n) >= item.since)]
    return min(reached) if reached else None


def schedule(item, default, today):
    """[(date, interval)] of the reminders still to come for one date (for display)."""
    if item.status in ("completed", "passed"):
        return []
    return sorted((item.date - timedelta(days=n), n) for n in days_for(item, default)
                  if item.date - timedelta(days=n) > today)


def _message(item, today):
    when = _days((item.date - today).days)
    if item.source == "task":
        title = f"Task overdue: {item.title}" if item.date < today else f"Task due {when}: {item.title}"
        body = (f"Recommended date, not an official one. The official deadline is {item.record.anchor_date:%d %b %Y}."
                if item.nature == "recommended" else None)
    elif item.source == "target":
        title = f"Target date {when}: {item.target_name}"
        body = "Check the official deadline on the program page as well."
    elif item.is_visa:
        title = f"{item.title} {when}: {item.country.name}"
        place = ""
        if item.source == "visa_appointment":
            case = item.record
            place = "".join((f" at {case.appointment_time:%H:%M} local time" if case.appointment_time else "",
                             f", {case.appointment_place}" if case.appointment_place else ""))
        body = f"{item.date:%d %b %Y}{place}. You recorded this date in your Visa Center. Check it with the official source."
    elif item.source == "arrival_task":
        title = f"Arrival task overdue: {item.title}" if item.date < today else f"Arrival task due {when}: {item.title}"
        body = f"{item.country.name}. You set this date in your arrival plan."
    elif item.source == "arrival_date":
        title = f"{item.title} {when}"
        body = f"{item.date:%d %b %Y}. Check what is still open in your arrival plan."
    else:
        title = f"{item.title} {when}: {item.target_name}"
        zone = f" ({item.timezone})" if item.timezone else ""
        body = (f"{item.date:%d %b %Y}{zone}. Last verified {item.record.last_verified:%d %b %Y}. "
                "Confirm the date on the official page before you rely on it.")
    return title[:160], body


def _deliver(student, today, sent):
    """Send one student's due reminders and commit. Another process sending the same ones at the same moment
    hits the unique constraint, and this run then leaves them to it."""
    from app.services.deadlines import student_items
    student_id, default = student.id, default_days(student)
    due = [(item, interval) for item in student_items(student, today)
           if (interval := due_interval(item, days_for(item, default), today)) is not None]
    if not due:
        return
    logged = {}
    for key, day, days_before in db.session.query(ReminderLog.item_key, ReminderLog.due_date, ReminderLog.days_before) \
            .filter(ReminderLog.user_id == student_id):
        logged[(key, day)] = min(days_before, logged.get((key, day), days_before))
    new = []
    for item, interval in due:
        previous = logged.get((item.key, item.date))
        if previous is not None and previous <= interval:       # this one, or a later one, was already sent
            continue
        title, body = _message(item, today)
        db.session.add(ReminderLog(user_id=student_id, item_key=item.key, due_date=item.date, days_before=interval,
                                   title=title))
        notify(student_id, title, body=body, link=f"/student/deadlines/item/{item.source}/{item.id}",
               category=NotificationCategory.DEADLINE)
        new.append((student_id, title))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return
    sent += new


def deliver_for(student, today=None):
    """Send the reminders that are due for one student now. Returns their titles."""
    sent = []
    _deliver(student, today or local_today(), sent)
    return [title for _, title in sent]


def _students_with_dates():
    ids = (db.session.query(Task.student_id).filter(Task.due_date.isnot(None))
           .union(db.session.query(Application.student_id), db.session.query(ShortlistItem.student_id),
                  db.session.query(VisaCase.student_id), db.session.query(ArrivalPlan.student_id)))
    return User.query.filter(User.is_active_account.is_(True), User.id.in_(ids.scalar_subquery())).order_by(User.id).all()


def send_reminders(today=None):
    """Send every reminder that is due. `today` is normally omitted."""
    today = today or local_today()
    sent = []
    for student in _students_with_dates():
        _deliver(student, today, sent)

    now = utcnow()
    appts = Appointment.query.filter(Appointment.status.in_({AppointmentStatus.ACCEPTED, AppointmentStatus.RESCHEDULED}),
                                     Appointment.scheduled_at > now,
                                     Appointment.scheduled_at <= now + APPOINTMENT_WINDOW)
    for appt in appts:
        when = f"{appt.scheduled_at:%a %d %b, %H:%M} UTC"
        _send(appt.student_id, f"Appointment reminder: {appt.consultation_type}", f"With {appt.expert.full_name} · {when}",
              "/student/appointments", today, sent)
        _send(appt.expert_id, f"Appointment reminder: {appt.student.full_name}", f"{appt.consultation_type} · {when}",
              "/expert/appointments", today, sent)

    db.session.commit()
    return sent
