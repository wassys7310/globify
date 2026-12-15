"""Task rules. Students manage their own tasks; tasks set by an expert can only have their status changed."""
from app.extensions import db
from app.models import NotificationCategory, Task, TaskPriority, TaskStatus, utcnow
from app.services.audit import apply_changes, log_action
from app.services.notification_service import notify


class TaskError(ValueError):
    pass


def can_edit(task, user):
    """Title, description, dates and deletion: only the task's author (or an admin)."""
    return task.created_by_id == user.id or user.is_admin


def can_update_status(task, user):
    if task.student_id == user.id or user.is_admin:
        return True
    profile = task.student.student_profile
    return user.is_expert and profile is not None and profile.assigned_expert_id == user.id


def related_columns(related):
    """("program", 12) -> the three link columns, with only that one set."""
    kind, target_id = related or (None, None)
    return {f"{name}_id": target_id if name == kind else None for name in ("program", "university", "scholarship")}


def create(student_id, author, *, title, description=None, due_date=None, priority=TaskPriority.MEDIUM,
           application_id=None, source_key=None, category=None, related=None, reminder_days=None, anchor_date=None):
    """`source_key` identifies a task generated from a checklist item; a student has at most one task per key
    (enforced by a unique constraint), so callers check `by_source_keys` first. `related` is ("program"|"university"|"scholarship", id);
    the last four are used by the Deadline Center."""
    task = Task(student_id=student_id, created_by_id=author.id, title=title.strip()[:160],
                description=(description or "").strip() or None, due_date=due_date, priority=priority,
                application_id=application_id, status=TaskStatus.TODO, source_key=source_key,
                category=category, reminder_days=reminder_days, anchor_date=anchor_date, **related_columns(related))
    db.session.add(task)
    db.session.flush()
    log_action("task.create", "task", task.id, note=task.title, user=author)
    if author.id != student_id:
        notify(student_id, f"New task from {author.full_name}: {task.title}",
               body=f"Due {due_date:%d %b %Y}" if due_date else None, link="/student/tasks",
               category=NotificationCategory.SYSTEM)
    return task


def by_source_keys(student_id, keys):
    """{source key: Task} for the student's existing generated tasks (one query)."""
    keys = [k for k in keys if k]
    if not keys:
        return {}
    return {t.source_key: t for t in Task.query.filter(Task.student_id == student_id, Task.source_key.in_(keys))}


def update(task, user, data):
    if not can_edit(task, user):
        raise TaskError("Only the person who created this task can edit it.")
    if task.anchor_date and "anchor_date" not in data and data.get("due_date", task.due_date) != task.due_date:
        data = {**data, "anchor_date": None}      # the student chose another date, so it is no longer a recommended one
    return apply_changes(task, data, entity_type="task", user=user)


def set_status(task, user, status):
    if status not in TaskStatus.LABELS:
        raise TaskError("Unknown status")
    if not can_update_status(task, user):
        raise TaskError("You cannot change this task.")
    old = task.status
    if old == status:
        return False
    task.status = status
    task.completed_at = utcnow() if status == TaskStatus.DONE else None
    log_action("task.update", "task", task.id, field_name="status", old_value=old, new_value=status, user=user)
    if status == TaskStatus.DONE and task.created_by_id and task.created_by_id != user.id:
        notify(task.created_by_id, f"{user.full_name} completed a task", body=task.title,
               category=NotificationCategory.SYSTEM)
    return True


def delete(task, user):
    if not can_edit(task, user):
        raise TaskError("Only the person who created this task can delete it.")
    log_action("task.delete", "task", task.id, note=task.title, user=user)
    db.session.delete(task)
