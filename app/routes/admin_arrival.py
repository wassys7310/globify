"""Arrival & Student Life overview, publication and student preview (same blueprint, so the admin role is required).

Adding, editing, verifying and deleting use the catalogue screens defined in arrival_resources.py. Nothing here reads a
student's arrival plan."""
from flask import abort, flash, render_template, request
from flask_login import current_user
from sqlalchemy import and_, case, literal, or_, select, union_all

from app.admin_resources import RESOURCES
from app.arrival_resources import MODELS, preview_url
from app.extensions import db
from app.models import ArrivalAirport, ArrivalChecklistItem, ArrivalGuide, Country, University, VisaCategory, VisaNationality
from app.models.arrival import GUIDE_TOPICS, PUBLICATION
from app.models.deadline import DeadlineStatus
from app.routes.admin import PER_PAGE, _back, bp
from app.routes.admin_visa import _by_arg, _condition as _source_condition
from app.services import admin_crud, arrival as arrival_service, catalog
from app.services.arrival import Context

VIEWS = {"unverified": "Awaiting verification", "review": "Check due", "outdated": "Outdated", "verified": "Verified",
         "inactive": "Unpublished", "coverage": "Coverage"}


def _condition(model, view):
    condition = _source_condition(model, view)
    if model is ArrivalChecklistItem and view != "inactive":      # general suggestions have no source to check
        condition = and_(condition, model.country_id.isnot(None))
    return condition


def _rows(view):
    """(resource key, id) of every record in the view. Emergency information comes first, then country by country."""
    parts = []
    for position, (key, model) in enumerate(MODELS.items()):
        urgent = case((model.section.startswith("emergency."), 0), else_=1) if model is ArrivalGuide else literal(1)
        parts.append(select(literal(key).label("key"), model.id.label("id"), urgent.label("urgent"),
                            model.country_id.label("country"), literal(position).label("position"))
                     .where(_condition(model, view)))
    union = union_all(*parts).subquery()
    return db.session.query(union.c.key, union.c.id).order_by(union.c.urgent, union.c.country, union.c.position, union.c.id)


@bp.route("/arrival")
def arrival_center():
    view = catalog.pick(request.args.get("view"), VIEWS, "unverified")
    counts = {key: sum(model.query.filter(_condition(model, key)).count() for model in MODELS.values())
              for key in VIEWS if key != "coverage"}
    covered, countries = arrival_service.coverage()
    counts["coverage"] = len(countries)
    page, rows = None, []
    if view != "coverage":
        page = catalog.paginate(_rows(view), request.args, per_page=PER_PAGE)
        found = {}
        for key, model in MODELS.items():
            ids = [i for k, i in page.items if k == key]
            if ids:
                found.update({(key, r.id): r for r in model.query.filter(model.id.in_(ids))})
        rows = [(RESOURCES[key], found[(key, i)], preview_url(found[(key, i)])) for key, i in page.items]
    numbers = ArrivalGuide.query.filter(
        ArrivalGuide.section.startswith("emergency."), ArrivalGuide.phone.isnot(None),
        ArrivalGuide.record_status == DeadlineStatus.ACTIVE,
        or_(ArrivalGuide.last_verified.is_(None), ArrivalGuide.is_demo.is_(True))).count()
    return render_template("admin/arrival_center.html", view=view, views=VIEWS, page=page, rows=rows, counts=counts,
                           resources=[RESOURCES[key] for key in MODELS], countries=countries, covered=covered,
                           topics=GUIDE_TOPICS, hidden_numbers=numbers)


@bp.route("/arrival/<key>/<int:item_id>/status", methods=["POST"])
def arrival_status(key, item_id):
    """Publish, unpublish or mark as outdated. Verifying is a separate, deliberate action."""
    if key not in MODELS:
        abort(404)
    record = db.get_or_404(MODELS[key], item_id)
    status = request.form.get("status")
    general = isinstance(record, ArrivalChecklistItem) and record.country_id is None
    if status not in PUBLICATION:
        flash("Unknown status.", "danger")
    elif status == DeadlineStatus.ACTIVE and record.is_outdated:
        flash("Check the official page first, then mark the record as verified. That publishes it again.", "warning")
    elif status == DeadlineStatus.OUTDATED and general:
        flash("A general task has no source that can be outdated. Edit or unpublish it.", "warning")
    elif status != DeadlineStatus.INACTIVE and not general and not record.official_url:
        flash("Add the official source URL before publishing this record.", "warning")
    else:
        changes = admin_crud.save(record, {"record_status": status}, entity_type=RESOURCES[key].entity_type,
                                  actor=current_user)
        db.session.commit()
        flash(f"'{record.name}' is now {PUBLICATION[status].lower()}." if changes else "No changes to save.",
              "success" if changes else "info")
    return _back("admin.arrival_center")


def _in_country(model, name, country):
    row = _by_arg(model, name)
    return row if row is not None and country is not None and row.country_id == country.id else None


@bp.route("/arrival/preview")
def arrival_preview():
    """What a student with this selection sees, without any student's data."""
    country = _by_arg(Country, "country")
    key = catalog.pick(request.args.get("topic"), GUIDE_TOPICS, "emergency")
    university = _in_country(University, "university", country)
    airport = _in_country(ArrivalAirport, "airport", country)
    category = _in_country(VisaCategory, "category", country)
    nationality = _by_arg(VisaNationality, "nationality")
    city = (request.args.get("city") or "").strip()[:80] or (university.city if university else None)
    topic = context = None
    if country is not None:
        context = Context(country, university, airport, city, nationality, category)
        topic = arrival_service.topic_page(key, context)
    return render_template(
        "admin/arrival_preview.html", country=country, context=context, topic=topic, key=key, topics=GUIDE_TOPICS,
        numbers=arrival_service.emergency_numbers(topic) if topic and key == "emergency" else [],
        countries=Country.query.order_by(Country.name).all(), plan=None, money=None,
        universities=University.query.filter_by(country_id=country.id).order_by(University.name).all() if country else [],
        airports=arrival_service.airports_of(country) if country else [],
        categories=VisaCategory.query.filter_by(country_id=country.id).order_by(VisaCategory.name).all() if country else [],
        nationalities=arrival_service.visa_service.nationalities(), university=university, airport=airport,
        category=category, nationality=nationality, city=city)
