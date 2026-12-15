"""One path from the visa to settling in: what the Visa Center and the Arrival planner already know, side by side.

Nothing is stored. Each step reads the module that owns it and says what it counted. A step is "done" only when the
student's own records show it, and no visa decision is ever predicted.
"""
from dataclasses import dataclass

from flask import url_for

from app.models import ArrivalChecklist, ArrivalFlight, ArrivalStay, VisaStatus
from app.services import arrival as arrival_service, visa as visa_service
from app.services.deadlines import local_today

DONE, DOING, TODO, ATTENTION = "done", "doing", "todo", "attention"
STATE_LABELS = {DONE: "Done", DOING: "In progress", TODO: "Not started", ATTENTION: "Needs attention"}


@dataclass
class PathStep:
    key: str
    title: str
    icon: str
    state: str
    detail: str
    url: str

    @property
    def state_label(self):
        return STATE_LABELS[self.state]


def _count(progress):
    if not progress.total:
        return TODO
    return DONE if progress.done == progress.total else (DOING if progress.done else TODO)


def _visa_steps(case, entries, today):
    if case is None:
        start = url_for("student.visa")
        return [PathStep("visa", "Visa application", "stamp", TODO, "Not tracked yet", start),
                PathStep("papers", "Visa documents", "folder", TODO, "Starts with your visa application", start),
                PathStep("appointment", "Appointment", "calendar", TODO, "None recorded", start)]
    if entries is None:
        entries = visa_service.checklist(case, visa_service.case_guide(case))
    tracker = url_for("student.visa_case", case_id=case.id)
    if case.status == VisaStatus.APPROVED:
        state = DONE
    elif case.status in (VisaStatus.MORE_DOCUMENTS, VisaStatus.REJECTED, VisaStatus.WITHDRAWN):
        state = ATTENTION
    else:
        state = TODO if case.status == VisaStatus.NOT_STARTED else DOING
    papers = visa_service.progress(entries)
    if any(e.is_expired for e in entries):
        papers_state, papers_text = ATTENTION, "A document on your checklist has expired"
    else:
        papers_state = _count(papers)
        papers_text = f"{papers.done} of {papers.total} prepared" if papers.total else "No documents listed yet"
    day = case.appointment_date
    if day is None:
        meeting, text = TODO, "None recorded"
    elif case.status not in VisaStatus.BEFORE_APPOINTMENT and day <= today:
        meeting, text = DONE, f"Was on {day:%d %b %Y}"
    elif day < today:
        meeting, text = ATTENTION, f"Was on {day:%d %b %Y}. Update your tracker"
    else:
        meeting = DOING
        text = f"{day:%d %b %Y}" + (f", {case.appointment_time:%H:%M}" if case.appointment_time else "")
    return [PathStep("visa", "Visa application", "stamp", state, case.status_label, tracker),
            PathStep("papers", "Visa documents", "folder", papers_state, papers_text,
                     url_for("student.visa_documents", case_id=case.id)),
            PathStep("appointment", "Appointment", "calendar", meeting, text, tracker)]


def _arrival_steps(plan, entries):
    if plan is None:
        start = url_for("student.arrival")
        return [PathStep("travel", "Flights", "plane", TODO, "No arrival plan yet", start),
                PathStep("stay", "Accommodation", "home", TODO, "No arrival plan yet", start),
                PathStep("tasks", "Before you travel", "luggage", TODO, "No arrival plan yet", start),
                PathStep("settle", "Arrive and settle in", "map-pin", TODO, "No arrival plan yet", start)]
    entries = [e for e in (entries if entries is not None else arrival_service.entries_of(plan)) if not e.is_hidden]
    booked = sum(f.status == ArrivalFlight.BOOKED for f in plan.flights)
    key, label, _ = arrival_service.accommodation_status(plan)
    before = [e for e in entries if e.checklist == ArrivalChecklist.BEFORE]
    after = [e for e in entries if e.checklist != ArrivalChecklist.BEFORE]

    def tasks(step, title, icon, rows, show):
        progress = arrival_service.progress(rows)
        late = any(e.is_late for e in rows)
        text = f"{progress.done} of {progress.total} tasks done" if progress.total else "No tasks yet"
        return PathStep(step, title, icon, ATTENTION if late else _count(progress),
                        text + (", some past their date" if late else ""),
                        url_for("student.arrival_checklist", plan_id=plan.id, show=show))

    n = len(plan.flights)
    return [PathStep("travel", "Flights", "plane",
                     TODO if not n else (DONE if booked == n else DOING),
                     f"{booked} of {n} booked" if n else "None saved",
                     url_for("student.arrival_travel", plan_id=plan.id)),
            PathStep("stay", "Accommodation", "home",
                     DONE if key == ArrivalStay.CONFIRMED else (DOING if key else TODO), label,
                     url_for("student.arrival_accommodation", plan_id=plan.id)),
            tasks("tasks", "Before you travel", "luggage", before, "before"),
            tasks("settle", "Arrive and settle in", "map-pin", after, "arrival")]


def path(case=None, plan=None, visa_entries=None, arrival_entries=None, today=None):
    """The seven steps for one destination."""
    return _visa_steps(case, visa_entries, today or local_today()) + _arrival_steps(plan, arrival_entries)


def matching_plan(plans, case):
    """The arrival plan for the country of a visa application, if there is one."""
    return next((p for p in plans if case is not None and p.country_id == case.country_id), None)
