"""Deadline Center pages of the student workspace (same blueprint, so the student role is already required).

Completing and deleting a reminder use the existing task routes (student.task_status and student.task_delete)."""
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms.deadlines import IntervalsForm, ReminderForm
from app.models import ReminderLog, Scholarship, Task, TaskStatus, University
from app.routes.student import _own_task, _profile, bp
from app.services import catalog
from app.services import deadlines as deadline_service
from app.services import reminders as reminder_service
from app.services import tasks as task_service
from app.services import timeline as timeline_service
from app.services.audit import apply_changes

SCOPES = {"mine": "My deadlines", "all": "All verified deadlines"}
VIEWS = {"month": "Month", "week": "Week"}
HISTORY_LIMIT = 50


def _filtered(scope):
    """(every item in the scope, the filtered items, the menus, the chosen filters)."""
    items = (deadline_service.all_official_items() if scope == "all"
             else deadline_service.student_items(current_user))
    choices = deadline_service.options(items)
    chosen = deadline_service.read_filters(request.args, choices)
    return items, deadline_service.apply_filters(items, chosen), choices, chosen


def _item_or_404(source, item_id):
    item = deadline_service.find_item(current_user, source, item_id)
    if item is None:
        abort(404)
    return item


@bp.route("/deadlines")
def deadlines():
    reminder_service.deliver_for(current_user)
    scope = catalog.pick(request.args.get("scope"), SCOPES, "mine")
    area = catalog.pick(request.args.get("area"), deadline_service.AREAS, "")
    items, shown, choices, chosen = _filtered(scope)
    shown = deadline_service.in_area(shown, area)
    mine = items if scope == "mine" else deadline_service.student_items(current_user)
    follow = deadline_service.following(current_user)
    missing, outdated = deadline_service.unrecorded(current_user, mine, follow)
    important = [i for i in mine if i.status in deadline_service.OPEN and (i.is_official or i.source in ("target", "arrival_date") or i.is_visa)]
    return render_template(
        "student/deadlines/index.html", scope=scope, scopes=SCOPES, items=items, groups=deadline_service.grouped(shown),
        shown=len(shown), counts=deadline_service.counts(mine), choices=choices, chosen=chosen,
        area=area, areas=deadline_service.areas(items), weeks=deadline_service.horizon(shown),
        important=important[:6], missing=missing, outdated=outdated, plannable=timeline_service.available(mine),
        follows_anything=bool(follow.program or follow.university or follow.scholarship))


@bp.route("/deadlines/calendar")
def deadline_calendar():
    scope = catalog.pick(request.args.get("scope"), SCOPES, "mine")
    view = catalog.pick(request.args.get("view"), VIEWS, "month")
    items, shown, choices, chosen = _filtered(scope)
    today = deadline_service.local_today()
    cal = deadline_service.calendar_data(shown, view, deadline_service.parse_day(request.args.get("date")), today)
    keep = {k: v for k, v in chosen.items() if v}
    if scope != "mine":
        keep["scope"] = scope
    return render_template("student/deadlines/calendar.html", cal=cal, views=VIEWS, scope=scope, scopes=SCOPES,
                           choices=choices, chosen=chosen, keep=keep, categories=deadline_service.CATEGORIES,
                           upcoming=[i for i in shown if i.status in deadline_service.OPEN and i.date >= today][:8])


@bp.route("/deadlines/item/<source>/<int:item_id>")
def deadline_item(source, item_id):
    item = _item_or_404(source, item_id)
    today = deadline_service.local_today()
    default = reminder_service.default_days(current_user)
    followed = item.since is not None
    return render_template(
        "student/deadlines/detail.html", item=item, today=today, followed=followed,
        schedule=reminder_service.schedule(item, default, today) if followed else [],
        sent=ReminderLog.query.filter_by(user_id=current_user.id, item_key=item.key, due_date=item.date)
        .order_by(ReminderLog.sent_at.desc()).all(),
        plannable=timeline_service.is_plannable(item) if item.is_official else False,
        can_edit=item.source == "task" and task_service.can_edit(item.record, current_user),
        related=f"{item.source}:{getattr(item, item.source).id}" if item.is_official else "")


# ---------------------------------------------------------------------------
# Preparation timeline
# ---------------------------------------------------------------------------
@bp.route("/deadlines/timeline")
def deadline_timelines():
    items = deadline_service.student_items(current_user)
    missing, _ = deadline_service.unrecorded(current_user, items)
    return render_template("student/deadlines/timelines.html", items=timeline_service.available(items),
                           planned=timeline_service.planned_keys(current_user), missing=missing)


def _timeline_or_404(source, item_id):
    if source not in deadline_service.MODELS:
        abort(404)
    item = _item_or_404(source, item_id)
    return item, timeline_service.build(current_user, item)


@bp.route("/deadlines/timeline/<source>/<int:item_id>", methods=["GET", "POST"])
def deadline_timeline(source, item_id):
    item, plan = _timeline_or_404(source, item_id)
    if request.method == "POST":
        if plan is None:
            flash("A timeline needs a verified deadline that has not passed.", "warning")
        else:
            added = timeline_service.add_steps(current_user, plan, set(request.form.getlist("steps")))
            db.session.commit()
            flash(f"Added {added} recommended step{'' if added == 1 else 's'} to your reminders." if added
                  else "Choose at least one step to add.", "success" if added else "warning")
        return redirect(url_for("student.deadline_timeline", source=source, item_id=item_id))
    return render_template("student/deadlines/timeline.html", item=item, plan=plan)


@bp.route("/deadlines/timeline/<source>/<int:item_id>/update", methods=["POST"])
def deadline_timeline_update(source, item_id):
    _, plan = _timeline_or_404(source, item_id)
    moved = timeline_service.update_dates(current_user, plan) if plan else 0
    db.session.commit()
    flash(f"Updated {moved} recommended date{'' if moved == 1 else 's'}." if moved else "Nothing needed an update.",
          "success" if moved else "info")
    return redirect(url_for("student.deadline_timeline", source=source, item_id=item_id))


# ---------------------------------------------------------------------------
# Personal reminders
# ---------------------------------------------------------------------------
@bp.route("/deadlines/reminders")
def deadline_reminders():
    tasks = Task.query.filter(Task.student_id == current_user.id, Task.due_date.isnot(None))
    open_items = deadline_service.sort_items(
        [deadline_service.task_item(t) for t in tasks.filter(Task.status != TaskStatus.DONE)])
    done = [deadline_service.task_item(t) for t in tasks.filter(Task.status == TaskStatus.DONE)
            .order_by(Task.completed_at.desc()).limit(HISTORY_LIMIT)]
    log = (ReminderLog.query.filter_by(user_id=current_user.id).order_by(ReminderLog.sent_at.desc(), ReminderLog.id.desc())
           .limit(HISTORY_LIMIT).all())
    form = IntervalsForm(formdata=None, days=reminder_service.default_days(current_user))
    return render_template("student/deadlines/reminders.html", items=open_items, done=done, log=log, form=form,
                           limit=HISTORY_LIMIT)


@bp.route("/deadlines/reminders/settings", methods=["POST"])
def deadline_settings():
    form = IntervalsForm()
    if form.validate_on_submit():
        apply_changes(_profile(), {"reminder_days": reminder_service.format_days(form.days.data)},
                      entity_type="student_profile", user=current_user)
        db.session.commit()
        flash("Reminder times saved." if form.days.data else "Deadline reminders are switched off.", "success")
    else:
        flash("Choose reminder times from the list.", "danger")
    return redirect(url_for("student.deadline_reminders", _anchor="reminder-times"))


def _related_choices(current=None):
    """The student's saved and tracked items (plus the value already set), so ids of anything else are refused."""
    follow = deadline_service.following(current_user)
    choices = [("", "Nothing in particular")]
    choices += [(f"program:{p.id}", f"Program: {p.name}, {p.university.name}")
                for p in sorted(follow.programs.values(), key=lambda p: p.name.lower())]
    for kind, model, label in (("university", University, "University"), ("scholarship", Scholarship, "Scholarship")):
        ids = list(getattr(follow, kind))
        if ids:
            choices += [(f"{kind}:{x.id}", f"{label}: {x.name}")
                        for x in model.query.filter(model.id.in_(ids)).order_by(model.name)]
    if current and current[0] not in {value for value, _ in choices}:
        choices.append(current)
    return choices


def _related_of(task):
    for kind in ("program", "university", "scholarship"):
        target = getattr(task, kind)
        if target is not None:
            return f"{kind}:{target.id}", f"{kind.title()}: {target.name}"
    return None


def _reminder_data(form):
    kind, _, target_id = (form.related.data or "").partition(":")
    return {"title": form.title.data, "description": form.description.data or None, "due_date": form.due_date.data,
            "category": form.category.data,
            "reminder_days": reminder_service.format_days(form.days.data) if form.own_days.data else None,
            "related": (kind, int(target_id)) if target_id else None}


def _reminder_page(form, task=None):
    return (render_template("student/deadlines/reminder_form.html", form=form, task=task),
            400 if request.method == "POST" else 200)


@bp.route("/deadlines/reminders/new", methods=["GET", "POST"])
def deadline_reminder_new():
    form = ReminderForm()
    form.related.choices = _related_choices()
    if request.method == "GET":
        wanted = request.args.get("related", "")
        form.related.data = wanted if wanted in dict(form.related.choices) else ""
        form.days.data = list(reminder_service.default_days(current_user))
    if form.validate_on_submit():
        task_service.create(current_user.id, current_user, **_reminder_data(form))
        db.session.commit()
        flash("Reminder added.", "success")
        return redirect(url_for("student.deadline_reminders"))
    return _reminder_page(form)


@bp.route("/deadlines/reminders/<int:task_id>/edit", methods=["GET", "POST"])
def deadline_reminder_edit(task_id):
    task = _own_task(task_id)
    if not task_service.can_edit(task, current_user):
        flash("This task was set by your expert. You can update its status only.", "info")
        return redirect(url_for("student.deadline_reminders"))
    form = ReminderForm(obj=task, original_date=task.due_date)
    current = _related_of(task)
    form.related.choices = _related_choices(current)
    if request.method == "GET":
        own = reminder_service.parse_days(task.reminder_days)
        form.category.data = task.category or "personal"
        form.related.data = current[0] if current else ""
        form.own_days.data = own is not None
        form.days.data = list(reminder_service.default_days(current_user) if own is None else own)
    if form.validate_on_submit():
        data = _reminder_data(form)
        data.update(task_service.related_columns(data.pop("related")))
        task_service.update(task, current_user, data)
        db.session.commit()
        flash("Reminder updated.", "success")
        return redirect(url_for("student.deadline_reminders"))
    return _reminder_page(form, task)
