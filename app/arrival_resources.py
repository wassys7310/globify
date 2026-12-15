"""Administration screens of Arrival & Student Life, as entries of admin_resources.RESOURCES (which imports this module).

They follow the Visa Center's rules: every record has its own source, changing checked text needs a new check, and
nothing is verified automatically."""
from flask import url_for
from sqlalchemy import func, or_

from app.admin_resources import (NONE_ID, Filter, Resource, _country_choices, _country_filter, _form_data,
                                 _university_choices, badge, register)
from app.forms.arrival_admin import ArrivalAirportForm, ArrivalChecklistItemForm, ArrivalGuideForm
from app.models import ArrivalAirport, ArrivalChecklist, ArrivalChecklistItem, ArrivalGuide, Country, University, VisaCategory
from app.models.arrival import GUIDE_SECTIONS, GUIDE_TOPICS
from app.models.deadline import DeadlineStatus
from app.models.visa import default_review
from app.services.catalog import ilike
from app.visa_resources import (NOTE, TRUST, _category_choices, _edit_link, _fail, _is_free, _nationality_choices,
                                _prefill, _trust_filter, _verification_ok)

# The records with a source, by resource key (also used by routes.admin_arrival).
MODELS = {"arrival_guides": ArrivalGuide, "arrival_airports": ArrivalAirport, "arrival_items": ArrivalChecklistItem}
IDS = ("country_id", "university_id", "airport_id", "nationality_id", "visa_category_id")
HINT = ("Enter only what the official page states, with that page as the source. Never estimate prices or copy a rule from "
        "one country, city or nationality to another.")


def state_badge(obj):
    if obj.record_status == DeadlineStatus.INACTIVE:
        return badge("Unpublished", "neutral")
    if isinstance(obj, ArrivalChecklistItem) and obj.country_id is None:
        return badge("General suggestion", "neutral")
    return badge(*TRUST[obj.trust])


# ---------------------------------------------------------------------------
# Form choices and values
# ---------------------------------------------------------------------------
def _airport_setup(form):
    form.country_id.choices = _country_choices()
    _prefill(form, "country_id")


def _guide_setup(form):
    form.country_id.choices = _country_choices()
    form.university_id.choices = _university_choices("Every university")
    form.airport_id.choices = [(NONE_ID, "Not about one airport")] + [
        (a.id, a.label) for a in ArrivalAirport.query.order_by(ArrivalAirport.name)]
    form.nationality_id.choices = _nationality_choices("Every nationality (the source says so)")
    form.visa_category_id.choices = [(NONE_ID, "Every visa category")] + _category_choices()
    _prefill(form, "country_id", "university_id", "airport_id")


def _item_setup(form):
    form.country_id.choices = _country_choices("Every destination (general suggestion)")


def _to_form(obj, form):
    for name in IDS:
        if name in form:
            form[name].data = getattr(obj, name) or NONE_ID
    for name in ("group", "link_to"):
        if name in form:
            form[name].data = getattr(obj, name) or ""


def _to_data(form):
    """Empty choices and texts become NULL, and a verification always gets a review date."""
    data = {k: None if v == "" or (k in IDS and v == NONE_ID) else v for k, v in _form_data(form).items()}
    if data["last_verified"] and not data["next_review"]:
        data["next_review"] = default_review(data["last_verified"])
    if "checklist" in data and data["checklist"] != ArrivalChecklist.BEFORE:
        data["group"] = None
    return data


# ---------------------------------------------------------------------------
# Rules that need the database or the old values
# ---------------------------------------------------------------------------
def _same_or_empty(column, value):
    return column.is_(None) if value is None else column == value


def _check_airport(form, obj=None):
    data = _to_data(form)
    ok = _verification_ok(form, obj, data)
    if obj is not None and obj.country_id != data["country_id"] and ArrivalGuide.query.filter_by(airport_id=obj.id).first():
        ok = _fail(form.country_id, "Guide records of this airport belong to its country. Create a new airport instead.")
    if not _is_free(ArrivalAirport, obj, ArrivalAirport.iata_code == data["iata_code"]):
        ok = _fail(form.iata_code, "This airport is already recorded.")
    return ok


def _check_guide(form, obj=None):
    data = _to_data(form)
    ok = _verification_ok(form, obj, data)
    for name, model, what in (("university_id", University, "university"), ("airport_id", ArrivalAirport, "airport"),
                              ("visa_category_id", VisaCategory, "visa category")):
        if data[name] and model.query.filter_by(id=data[name], country_id=data["country_id"]).first() is None:
            ok = _fail(form[name], f"This {what} belongs to another country.")
    same = [_same_or_empty(getattr(ArrivalGuide, name), data[name]) for name in IDS]
    city = ArrivalGuide.city.is_(None) if data["city"] is None else func.lower(ArrivalGuide.city) == data["city"].lower()
    if not _is_free(ArrivalGuide, obj, *same, city, ArrivalGuide.section == data["section"],
                    func.lower(ArrivalGuide.title) == data["title"].lower()):
        ok = _fail(form.title, "The same record already exists for this place, audience and section.")
    return ok


def _check_item(form, obj=None):
    data = _to_data(form)
    ok = _verification_ok(form, obj, data)
    if not _is_free(ArrivalChecklistItem, obj, _same_or_empty(ArrivalChecklistItem.country_id, data["country_id"]),
                    ArrivalChecklistItem.checklist == data["checklist"],
                    func.lower(ArrivalChecklistItem.title) == data["title"].lower()):
        ok = _fail(form.title, "This task is already on the list.")
    return ok


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------
def preview_url(obj):
    """What students see, for the place and audience of the record."""
    if isinstance(obj, ArrivalGuide):
        return url_for("admin.arrival_preview", country=obj.country_id, topic=obj.topic, city=obj.city,
                       university=obj.university_id, airport=obj.airport_id, nationality=obj.nationality_id,
                       category=obj.visa_category_id)
    if isinstance(obj, ArrivalAirport):
        return url_for("admin.arrival_preview", country=obj.country_id, topic="airport", airport=obj.id)
    return None


def status_url(key):
    return lambda obj: url_for("admin.arrival_status", key=key, item_id=obj.id)


def _resource(key, form, singular, plural, entity_type, icon, columns, **kwargs):
    register(Resource(key=key, singular=singular, plural=plural, model=MODELS[key], form=form, entity_type=entity_type,
                      icon=icon, columns=[*columns, ("State", state_badge)], verifiable=True, public_url=preview_url,
                      to_form=_to_form, to_data=_to_data, unverified_note=NOTE, status_url=status_url(key),
                      **{"hint": HINT, **kwargs}))


def _topic_filter():
    return Filter("topic", "Topic", lambda: [(key, title) for key, (title, _, _) in GUIDE_TOPICS.items()],
                  lambda q, v: q.filter(ArrivalGuide.section.startswith(v + ".", autoescape=True)))


_resource(
    "arrival_guides", ArrivalGuideForm, "arrival record", "arrival records", "arrival_guide", "info",
    [("Information", _edit_link("arrival_guides", lambda o: o.title)),
     ("Topic", lambda o: f"{GUIDE_TOPICS[o.topic][0] if o.topic in GUIDE_TOPICS else o.topic}: {o.section_label}"),
     ("Destination", lambda o: o.country.name), ("Applies to", lambda o: o.applies_to)],
    hint="Arrival, city, airport, transport, healthcare, emergency, banking, work and community information. " + HINT,
    search=lambda q, t: q.filter(or_(ilike(ArrivalGuide.title, t), ilike(ArrivalGuide.detail, t), ilike(ArrivalGuide.city, t),
                                     ArrivalGuide.country.has(ilike(Country.name, t)),
                                     ArrivalGuide.section.in_([k for k, label in GUIDE_SECTIONS.items()
                                                               if t.lower() in label.lower()]))),
    order_by=lambda q: q.order_by(ArrivalGuide.country_id, ArrivalGuide.section, ArrivalGuide.sort_order, ArrivalGuide.id),
    setup_form=_guide_setup, check=_check_guide,
    filters=[_country_filter(ArrivalGuide.country_id), _topic_filter(), _trust_filter(ArrivalGuide)])

_resource(
    "arrival_airports", ArrivalAirportForm, "airport", "airports", "arrival_airport", "map-pin",
    [("Airport", _edit_link("arrival_airports", lambda o: o.name)), ("Code", lambda o: o.iata_code),
     ("City", lambda o: o.city), ("Also serves", lambda o: o.serves or "None"), ("Country", lambda o: o.country.name)],
    hint="Airports students can choose as their arrival airport. Add information about one as arrival records.",
    search=lambda q, t: q.filter(or_(ilike(ArrivalAirport.name, t), ilike(ArrivalAirport.city, t),
                                     ilike(ArrivalAirport.iata_code, t), ilike(ArrivalAirport.serves, t))),
    order_by=lambda q: q.order_by(ArrivalAirport.country_id, ArrivalAirport.name), setup_form=_airport_setup,
    check=_check_airport, filters=[_country_filter(ArrivalAirport.country_id), _trust_filter(ArrivalAirport)])

_resource(
    "arrival_items", ArrivalChecklistItemForm, "checklist task", "checklist tasks", "arrival_item", "check-square",
    [("Task", _edit_link("arrival_items", lambda o: o.title)), ("Checklist", lambda o: o.list_label),
     ("Destination", lambda o: o.country.name if o.country else "Every destination"),
     ("Day", lambda o: "" if o.day_offset is None else str(o.day_offset))],
    hint="Suggested tasks of the checklists and the first 30 days. Students can add their own, change dates and remove what "
         "does not apply. Their ticks and notes stay when you edit a task.",
    search=lambda q, t: q.filter(or_(ilike(ArrivalChecklistItem.title, t), ilike(ArrivalChecklistItem.detail, t))),
    order_by=lambda q: q.order_by(ArrivalChecklistItem.checklist, ArrivalChecklistItem.sort_order, ArrivalChecklistItem.id),
    setup_form=_item_setup, check=_check_item,
    filters=[Filter("checklist", "Checklist", lambda: list(ArrivalChecklist.LISTS.items()),
                    lambda q, v: q.filter(ArrivalChecklistItem.checklist == v)),
             _country_filter(ArrivalChecklistItem.country_id), _trust_filter(ArrivalChecklistItem)])
