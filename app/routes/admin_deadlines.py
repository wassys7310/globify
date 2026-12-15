"""Admin overview of every official deadline (same blueprint, so the admin role is already required).

Adding, editing, verifying and deleting use the existing catalogue screens (admin_resources.py). This page brings the
three kinds together, finds the records that need attention and changes their status. Every change is audited."""
from datetime import date, timedelta

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import and_, literal, or_, select, union_all

from app.admin_resources import RESOURCES
from app.extensions import db
from app.models import Program, Scholarship, University
from app.models.deadline import STALE_AFTER_DAYS, DeadlineStatus
from app.routes.admin import PER_PAGE, _back, bp
from app.services import admin_crud, catalog
from app.services.deadlines import MODELS

RESOURCE_KEYS = {"university": "university_deadlines", "program": "deadlines", "scholarship": "scholarship_deadlines"}
TARGETS = {"university": University, "program": Program, "scholarship": Scholarship}
SOURCES = {"university": "University", "program": "Program", "scholarship": "Scholarship"}
VIEWS = {"current": "Current", "unverified": "Needs verification", "stale": "Check again", "outdated": "Outdated",
         "expired": "Expired, still active", "inactive": "Inactive", "all": "All"}


def _yesterday():
    """A date counts as expired one day later, so that it has passed in every time zone."""
    return date.today() - timedelta(days=1)


def _condition(model, view):
    active = model.record_status == DeadlineStatus.ACTIVE
    verified = and_(model.is_demo.is_(False), model.last_verified.isnot(None))
    upcoming = model.deadline >= _yesterday()
    return {"current": and_(active, upcoming),
            "unverified": and_(active, upcoming, ~verified),
            "stale": and_(model.published(), upcoming,
                          model.last_verified < date.today() - timedelta(days=STALE_AFTER_DAYS)),
            "outdated": model.record_status == DeadlineStatus.OUTDATED,
            "expired": and_(active, model.deadline < _yesterday()),
            "inactive": model.record_status == DeadlineStatus.INACTIVE,
            "all": model.id.isnot(None)}[view]


def _count(view):
    return sum(model.query.filter(_condition(model, view)).count() for model in MODELS.values())


def _rows(view, source, q):
    """One query over the chosen tables: (source, id), soonest first (most recent first for old records)."""
    parts = []
    for name, model in MODELS.items():
        if source and name != source:
            continue
        part = select(literal(name).label("source"), model.id.label("id"), model.deadline.label("deadline")).where(
            _condition(model, view))
        if q:
            target = TARGETS[name]
            part = part.where(or_(catalog.ilike(model.intake, q), catalog.ilike(model.title, q),
                                  getattr(model, f"{name}_id").in_(select(target.id).where(catalog.ilike(target.name, q)))))
        parts.append(part)
    union = union_all(*parts).subquery()
    newest_first = view in ("expired", "inactive", "all")
    order = union.c.deadline.desc() if newest_first else union.c.deadline
    return db.session.query(union.c.source, union.c.id).order_by(order, union.c.source, union.c.id)


@bp.route("/deadline-center")
def deadline_center():
    view = catalog.pick(request.args.get("view"), VIEWS, "current")
    source = catalog.pick(request.args.get("source"), SOURCES, "")
    q = catalog.clean_query(request.args.get("q"))
    page = catalog.paginate(_rows(view, source, q), request.args, per_page=PER_PAGE)
    found = {}
    for name, model in MODELS.items():
        ids = [i for s, i in page.items if s == name]
        if ids:
            found.update({(name, r.id): r for r in model.query.filter(model.id.in_(ids))})
    rows = [(name, RESOURCES[RESOURCE_KEYS[name]], found[(name, i)]) for name, i in page.items]
    return render_template("admin/deadline_center.html", page=page, rows=rows, view=view, views=VIEWS, source=source,
                           sources=SOURCES, q=q, counts={key: _count(key) for key in VIEWS}, yesterday=_yesterday(),
                           resources=[RESOURCES[key] for key in RESOURCE_KEYS.values()])


@bp.route("/deadline-center/<source>/<int:item_id>/status", methods=["POST"])
def deadline_status(source, item_id):
    if source not in MODELS:
        abort(404)
    record = db.get_or_404(MODELS[source], item_id)
    status = request.form.get("status")
    if status not in DeadlineStatus.LABELS:
        flash("Unknown record status.", "danger")
    elif status == DeadlineStatus.ACTIVE and record.record_status == DeadlineStatus.OUTDATED:
        flash("Check the official page first, then mark the record as verified. That makes it active again.", "warning")
    elif status == DeadlineStatus.ACTIVE and record.deadline < _yesterday():
        flash("This date has passed. Edit the record with the new official date instead.", "warning")
    else:
        resource = RESOURCES[RESOURCE_KEYS[source]]
        changes = admin_crud.save(record, {"record_status": status}, entity_type=resource.entity_type,
                                  actor=current_user)
        db.session.commit()
        flash(f"'{record.name}' is now {DeadlineStatus.LABELS[status].lower()}." if changes else "No changes to save.",
              "success" if changes else "info")
    return _back("admin.deadline_center")


@bp.route("/deadline-center/disable-expired", methods=["POST"])
def deadline_disable_expired():
    changed = 0
    for source, model in MODELS.items():
        entity_type = RESOURCES[RESOURCE_KEYS[source]].entity_type
        for record in model.query.filter(_condition(model, "expired")):
            admin_crud.save(record, {"record_status": DeadlineStatus.INACTIVE}, entity_type=entity_type,
                            actor=current_user)
            changed += 1
    db.session.commit()
    flash(f"Disabled {changed} expired record{'' if changed == 1 else 's'}." if changed else "No expired records to disable.",
          "success" if changed else "info")
    return redirect(url_for("admin.deadline_center"))
