from datetime import date

from app.extensions import db
from .base import TimestampMixin


class TaskStatus:
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    LABELS = {TODO: "To do", IN_PROGRESS: "In progress", DONE: "Done"}


class TaskPriority:
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    LABELS = {LOW: "Low", MEDIUM: "Medium", HIGH: "High"}
    TONES = {LOW: "neutral", MEDIUM: "info", HIGH: "danger"}


# What a dated task is about: sets its colour and icon in the Deadline Center.
TASK_CATEGORIES = {"personal": "Personal reminder", "document": "Documents", "scholarship": "Scholarship",
                   "visa": "Visa preparation"}


class Task(TimestampMixin, db.Model):
    __tablename__ = "tasks"
    # A task created from a generated checklist item (e.g. "req:doc:transcript") is created once per student.
    __table_args__ = (db.UniqueConstraint("student_id", "source_key", name="uq_task_student_source"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    application_id = db.Column(db.Integer, db.ForeignKey("applications.id", ondelete="SET NULL"), index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text)
    due_date = db.Column(db.Date, index=True)
    status = db.Column(db.String(20), nullable=False, default=TaskStatus.TODO, index=True)
    priority = db.Column(db.String(10), nullable=False, default=TaskPriority.MEDIUM)
    completed_at = db.Column(db.DateTime)
    source_key = db.Column(db.String(80))
    # Deadline Center. A personal reminder is a task with a date; at most one related record is set.
    category = db.Column(db.String(20))          # one of TASK_CATEGORIES; empty = personal
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id", ondelete="SET NULL", name="fk_tasks_program_id"))
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="SET NULL",
                                                        name="fk_tasks_university_id"))
    scholarship_id = db.Column(db.Integer, db.ForeignKey("scholarships.id", ondelete="SET NULL",
                                                         name="fk_tasks_scholarship_id"))
    reminder_days = db.Column(db.String(40))     # own reminder intervals; NULL = the student's default
    anchor_date = db.Column(db.Date)             # recommended steps only: the official date it was counted from

    student = db.relationship("User", foreign_keys=[student_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    application = db.relationship("Application", back_populates="tasks")
    program = db.relationship("Program")
    university = db.relationship("University")
    scholarship = db.relationship("Scholarship")

    @property
    def is_done(self):
        return self.status == TaskStatus.DONE

    @property
    def is_overdue(self):
        return bool(self.due_date) and not self.is_done and self.due_date < date.today()

    @property
    def status_label(self):
        return TaskStatus.LABELS.get(self.status, self.status)

    @property
    def priority_label(self):
        return TaskPriority.LABELS.get(self.priority, self.priority)

    @property
    def priority_tone(self):
        return TaskPriority.TONES.get(self.priority, "neutral")
