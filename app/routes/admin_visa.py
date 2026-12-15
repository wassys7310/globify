"""Visa Center overview and student-facing preview for administrators (same blueprint, so the admin role is required).

Adding, editing, verifying and deleting use the catalogue screens defined in visa_resources.py. Nothing here reads a
student's visa application."""
from flask import abort, flash, render_template, request
from flask_login import current_user
from sqlalchemy import and_, literal, select, union_all

from app.admin_resources import RESOURCES
from app.extensions import db
from app.models import Country, DegreeLevel, VisaCategory, VisaNationality, VisaRoute, VisaRule
from app.models.base import utcnow
from app.models.deadline import DeadlineStatus
from app.routes.admin import PER_PAGE, _back, bp
from app.services import admin_crud, catalog, visa as visa_service
from app.visa_resources import MODELS, preview_url

VIEWS = {"unverified": "Awaiting verification", "review": "Check due", "outdated": "Outdated", "verified": "Verified",
         "inactive": "Inactive", "coverage": "Nationality coverage"}


def _condition(model, view):
    active = model.record_status == DeadlineStatus.ACTIVE
    verified = and_(model.is_demo.is_(False), model.last_verified.isnot(None))
    due = and_(model.next_review.isnot(None), model.next_review <= utcnow().date())
    return {"unverified": and_(active, ~verified), "review": and_(active, verified, due),
            "verified": and_(active, verified), "outdated": model.record_status == DeadlineStatus.OUTDATED,
            "inactive": model.record_status == DeadlineStatus.INACTIVE}[view]


def _count(view):
    if view == "coverage":
        return VisaRoute.query.count()
    return sum(model.query.filter(_condition(model, view)).count() for model in MODELS.values())


def _rows(view):
    """(resource key, id) of every record in the view, category by category."""
    parts = []
    for position, (key, model) in enumerate(MODELS.items()):
        category = model.id if model is VisaCategory else model.category_id
        parts.append(select(literal(key).label("key"), model.id.label("id"), category.label("category"),
                            literal(position).label("position")).where(_condition(model, view)))
    union = union_all(*parts).subquery()
    return db.session.query(union.c.key, union.c.id).order_by(union.c.category, union.c.position, union.c.id)


@bp.route("/visa")
def visa_center():
    view = catalog.pick(request.args.get("view"), VIEWS, "unverified")
    rows = []
    if view == "coverage":
        page = catalog.paginate(VisaRoute.query.join(VisaCategory).join(Country).join(
            VisaNationality, VisaNationality.id == VisaRoute.nationality_id).order_by(
            Country.name, VisaCategory.name, VisaNationality.demonym), request.args, per_page=PER_PAGE)
        rows = [(route, visa_service.guide(route.category.country, route.nationality, route.category), preview_url(route))
                for route in page.items]
    else:
        page = catalog.paginate(_rows(view), request.args, per_page=PER_PAGE)
        found = {}
        for key, model in MODELS.items():
            ids = [i for k, i in page.items if k == key]
            if ids:
                found.update({(key, r.id): r for r in model.query.filter(model.id.in_(ids))})
        rows = [(RESOURCES[key], found[(key, i)], preview_url(found[(key, i)])) for key, i in page.items]
    return render_template("admin/visa_center.html", view=view, views=VIEWS, page=page, rows=rows,
                           counts={key: _count(key) for key in VIEWS}, resources=[RESOURCES[key] for key in MODELS],
                           section_labels=VisaRule.SECTIONS)


@bp.route("/visa/<key>/<int:item_id>/status", methods=["POST"])
def visa_status(key, item_id):
    """Mark a record as outdated, switch it off or switch it on again. Verifying is a separate, deliberate action."""
    if key not in MODELS:
        abort(404)
    record = db.get_or_404(MODELS[key], item_id)
    status = request.form.get("status")
    if status not in DeadlineStatus.LABELS:
        flash("Unknown record status.", "danger")
    elif status == DeadlineStatus.ACTIVE and record.is_outdated:
        flash("Check the official page first, then mark the record as verified. That makes it active again.", "warning")
    elif status != DeadlineStatus.INACTIVE and not record.official_url:
        flash("Add the official source URL before showing this record to students.", "warning")
    else:
        changes = admin_crud.save(record, {"record_status": status}, entity_type=RESOURCES[key].entity_type,
                                  actor=current_user)
        db.session.commit()
        flash(f"'{record.name}' is now {DeadlineStatus.LABELS[status].lower()}." if changes else "No changes to save.",
              "success" if changes else "info")
    return _back("admin.visa_center")


def _by_arg(model, name):
    value = request.args.get(name, "")
    return db.session.get(model, int(value)) if value.isascii() and value.isdigit() and len(value) < 10 else None


@bp.route("/visa/preview")
def visa_preview():
    """Exactly what a student with this selection sees, without any student's data."""
    country, nationality = _by_arg(Country, "country"), _by_arg(VisaNationality, "nationality")
    category = _by_arg(VisaCategory, "category")
    if category is not None and (country is None or category.country_id != country.id):
        category = None
    level = catalog.pick(request.args.get("level"), DegreeLevel.ALL, "") or None
    recorded, others = visa_service.destinations()
    return render_template(
        "admin/visa_preview.html", country=country, nationality=nationality, category=category, level=level,
        guide=visa_service.guide(country, nationality, category, level) if country else None,
        guide_endpoint="admin.visa_preview", recorded=recorded, others=others, levels=DegreeLevel.ALL,
        nationalities=visa_service.nationalities())
