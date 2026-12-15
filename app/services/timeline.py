"""Preparation timelines: recommended dates counted back from a recorded official application deadline.

Nothing here is an official date. A timeline exists only for a verified, active application deadline that has not
passed; without one there is nothing to calculate from, and the page says so instead of guessing.

Each step has an ideal number of days before the deadline. When less time is left than the longest step needs, all
steps are moved closer together in proportion, so every date still falls between today and the deadline.

Adding steps to a plan creates ordinary tasks (services/tasks.py). Their `source_key` allows each step once per
student, and `anchor_date` keeps the official date they were calculated from, so a later change is noticed.
"""
from dataclasses import dataclass
from datetime import date, timedelta

from app.models import Task, TaskPriority
from app.services import deadlines as deadline_service
from app.services import tasks as task_service
from app.services.audit import apply_changes


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    advice: str
    days: int                    # before the deadline; negative = after it
    category: str = "personal"
    sources: tuple = ("program", "university", "scholarship")


STEPS = (
    Step("documents", "Prepare academic documents",
         "Transcripts, degree certificates, translations and CV.", 90, "document"),
    Step("language", "Prepare language test results",
         "Book the test early enough to receive the result before the deadline.", 75, "document",
         ("program", "university")),
    Step("scholarships", "Apply for scholarships",
         "Scholarship deadlines can come before the program's. Check each official call.", 70, "scholarship",
         ("program", "university")),
    Step("references", "Request recommendation letters",
         "Give the people writing them several weeks.", 60, "document"),
    Step("form", "Complete the application form",
         "Fill in the official form and check every answer.", 21),
    Step("submit", "Submit the application",
         "Submitting early leaves time to solve technical problems.", 7),
    Step("visa", "Prepare for the visa application",
         "Start once you have an offer. Check the official immigration page for the real requirements and "
         "processing times.", -30, "visa", ("program", "university")),
)
LONGEST = max(step.days for step in STEPS)


@dataclass
class Suggestion:
    step: Step
    date: date
    key: str
    anchor: date                 # the official date it was counted from
    task: object = None          # the task already created from this step, if any

    @property
    def is_outdated(self):
        """The official date changed since the step was added. A step the student moved themself is left alone."""
        return (self.task is not None and not self.task.is_done and self.task.anchor_date is not None
                and self.task.anchor_date != self.anchor)


@dataclass
class Timeline:
    item: object                 # the official deadline (services.deadlines.Item)
    suggestions: list
    compressed: bool

    @property
    def to_add(self):
        return [s for s in self.suggestions if s.task is None]

    @property
    def outdated(self):
        return [s for s in self.suggestions if s.is_outdated]


def is_plannable(item):
    return item.is_official and item.record.kind == "application" and item.record.is_published \
        and item.days_left >= 0 and item.status != "completed"


def step_date(step, deadline, days_left):
    """The recommended date of one step, always calculated from the official deadline."""
    if step.days < 0:
        return deadline + timedelta(days=-step.days)
    if days_left >= LONGEST:
        return deadline - timedelta(days=step.days)
    return deadline - timedelta(days=min(days_left, round(step.days * days_left / LONGEST)))


def build(student, item):
    """The timeline for one official deadline, or None when there is nothing to calculate from."""
    if item is None or not is_plannable(item):
        return None
    steps = [s for s in STEPS if item.source in s.sources]
    keys = {s.key: f"plan:{item.key}:{s.key}" for s in steps}
    existing = task_service.by_source_keys(student.id, list(keys.values()))
    suggestions = [Suggestion(s, step_date(s, item.date, item.days_left), keys[s.key], item.date,
                              existing.get(keys[s.key])) for s in steps]
    return Timeline(item, sorted(suggestions, key=lambda s: (s.date, -s.step.days)), item.days_left < LONGEST)


def add_steps(student, timeline, step_keys):
    """Create tasks for the chosen steps that are not in the plan yet. Returns how many were added."""
    item, added = timeline.item, 0
    for suggestion in timeline.to_add:
        step = suggestion.step
        if step.key not in step_keys:
            continue
        task_service.create(
            student.id, student, title=f"{step.title}: {item.target_name}", description=step.advice,
            due_date=suggestion.date, priority=TaskPriority.HIGH if step.key == "submit" else TaskPriority.MEDIUM,
            source_key=suggestion.key, category=step.category, anchor_date=item.date,
            related=(item.source, getattr(item, item.source).id))
        added += 1
    return added


def update_dates(student, timeline):
    """Move the unfinished steps of a plan after the official deadline changed. Returns how many moved."""
    moving = timeline.outdated
    for suggestion in moving:
        apply_changes(suggestion.task, {"due_date": suggestion.date, "anchor_date": timeline.item.date},
                      entity_type="task", user=student)
    return len(moving)


def available(items):
    """The official deadlines in a student's list that a timeline can be built for."""
    return [i for i in items if is_plannable(i)]


def planned_keys(student):
    """Keys of the deadlines that already have at least one step in the student's plan."""
    rows = Task.query.filter(Task.student_id == student.id, Task.source_key.like("plan:%")).with_entities(
        Task.source_key)
    return {key.split(":")[1] for (key,) in rows}


def next_deadline(kind, target):
    """The next published application deadline of a program, university or scholarship, or None."""
    model = deadline_service.MODELS[kind]
    return (model.query.filter(getattr(model, f"{kind}_id") == target.id, model.published(),
                               model.kind == "application", model.deadline >= deadline_service.local_today())
            .order_by(model.deadline).first())
