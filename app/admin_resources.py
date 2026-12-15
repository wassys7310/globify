"""Declarative definitions for the admin's catalogue and content screens.

Each Resource says which model and form it uses, how its list is searched, filtered
and displayed, and how form values map to model fields. ``routes/admin.py`` turns
every Resource into list / new / edit / delete (and verify or publish) pages.
"""
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from flask import url_for
from markupsafe import Markup, escape
from sqlalchemy import and_, case, or_
from sqlalchemy.orm import joinedload, selectinload

from app.forms.admin import (AdmissionRequirementForm, ArticleForm, CostFigureForm, CountryForm, CountryInfoForm, FAQForm,
                             ProgramDeadlineForm, ProgramInfoForm, ScholarshipBenefitForm, ScholarshipDeadlineForm,
                             ScholarshipRequirementForm, UniversityDeadlineForm, UniversityInfoForm, ProgramForm, ScholarshipForm,
                             UniversityForm)
from app.models import (FAQ, AdmissionRequirement, Article, CostFigure, Country, CountryInfo, DegreeLevel, Program, ProgramDeadline,
                        ProgramInfo, ScholarshipBenefit, ScholarshipDeadline, ScholarshipRequirement,
                        Scholarship, ScholarshipStatus, University, UniversityDeadline, UniversityInfo)
from app.models.deadline import DeadlineStatus
from app.services.analytics import completeness_expression, completeness_percent, missing_fields
from app.services.catalog import ilike

NONE_ID = 0  # select value meaning "none" for optional foreign keys


def badge(text, tone="neutral"):
    return Markup(f'<span class="badge badge-{escape(tone)}">{escape(text)}</span>')


def verification_badge(obj):
    if obj.is_verified:
        return badge(f"Verified {obj.last_verified:%d %b %Y}", "success")
    if getattr(obj, "verification_state", "demo") == "unverified":
        return badge("Unverified", "info")
    return badge("Demo data", "warning")


def deadline_status_badge(obj):
    if obj.record_status == DeadlineStatus.ACTIVE and obj.deadline < date.today():
        return badge("Passed", "neutral")
    return badge(obj.status_label, DeadlineStatus.TONES.get(obj.record_status, "neutral"))


def link(text, href):
    return Markup(f'<a href="{escape(href)}">{escape(text)}</a>')


@dataclass
class Filter:
    name: str
    label: str
    choices: Callable  # () -> [(value, label)]
    apply: Callable    # (query, value) -> query


@dataclass
class Resource:
    key: str
    singular: str
    plural: str
    model: type
    form: type
    entity_type: str
    columns: list                     # [(label, fn(obj) -> str | Markup)]
    search: Callable                  # (query, term) -> query
    order_by: Callable                # (query) -> query
    filters: list = field(default_factory=list)
    slug_source: str = None
    public_url: Callable = None       # (obj) -> url
    setup_form: Callable = None       # (form) -> None: set dynamic choices
    to_form: Callable = None          # (obj, form) -> None: adjust values when editing
    to_data: Callable = None          # (form) -> dict of model values
    check: Callable = None            # (form, obj or None) -> bool: rules that need the database or the old values
    verifiable: bool = False
    publishable: bool = False
    status_url: Callable = None       # (obj) -> url that changes record_status: publish, unpublish, mark outdated
    icon: str = "file"
    hint: str = ""
    unverified_note: str = "records without a verification date are shown to visitors as demo data"
    # Sorting: key -> (ascending label, descending label, fn() -> SQL expression). "?sort=key" sorts ascending,
    # "?sort=-key" descending. sort_columns maps a column label to the sort key its header toggles.
    sorts: dict = field(default_factory=dict)
    sort_columns: dict = field(default_factory=dict)
    completeness: bool = False        # show and filter by how complete each record is (see services/analytics)

    def endpoint(self, action=""):
        return f"admin.{self.key}{'_' + action if action else ''}"


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
def _form_data(form, exclude=("csrf_token",)):
    return {k: v for k, v in form.data.items() if k not in exclude}


def _country_choices(include_none=None):
    choices = [(c.id, c.name) for c in Country.query.order_by(Country.name)]
    return ([(NONE_ID, include_none)] if include_none else []) + choices


def _university_choices(include_none=None):
    choices = [(u.id, f"{u.name} ({u.country.name})") for u in University.query.options(joinedload(University.country)).order_by(University.name)]
    return ([(NONE_ID, include_none)] if include_none else []) + choices


def _verification_filter(model):
    def apply(query, value):
        if value == "verified":
            return query.filter(model.is_demo.is_(False), model.last_verified.isnot(None))
        if value == "demo":
            return query.filter(or_(model.is_demo.is_(True), model.last_verified.is_(None)))
        return query
    return Filter("verification", "Verification", lambda: [("verified", "Verified"), ("demo", "Demo / unverified")], apply)


def _country_filter(column):
    return Filter("country", "Country", lambda: _country_choices(),
                  lambda q, v: q.filter(column == int(v)) if str(v).isdigit() else q)


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------
def _university_to_form(obj, form):
    form.country_id.data = obj.country_id


def _scholarship_setup(form):
    form.country_id.choices = _country_choices("Multiple countries")
    form.university_id.choices = _university_choices("Not tied to one university")
    form.program_id.choices = _program_choices("Not tied to one program")


def _scholarship_to_data(form):
    data = _form_data(form)
    data["country_id"] = data["country_id"] or None
    data["university_id"] = data["university_id"] or None
    data["program_id"] = data["program_id"] or None
    data["scholarship_type"] = data["scholarship_type"] or None
    data["fully_funded"] = {"yes": True, "no": False}.get(data["fully_funded"])   # "" = not stated (None)
    for key in ("application_url", "application_process", "intake_info", "duration_info"):
        data[key] = data[key] or None
    return data


def _scholarship_to_form(obj, form):
    form.country_id.data = obj.country_id or NONE_ID
    form.university_id.data = obj.university_id or NONE_ID
    form.program_id.data = obj.program_id or NONE_ID
    form.fully_funded.data = {True: "yes", False: "no"}.get(obj.fully_funded, "")
    form.scholarship_type.data = obj.scholarship_type or ""


RESOURCES = {}


def register(resource):
    RESOURCES[resource.key] = resource
    return resource


register(Resource(
    key="countries", singular="country", plural="countries", model=Country, form=CountryForm, entity_type="country",
    icon="globe", slug_source="name", verifiable=True,
    columns=[("Country", lambda o: link(o.name, url_for("admin.countries_edit", item_id=o.id))),
             ("Region", lambda o: o.region or "—"),
             ("Universities", lambda o: len(o.universities)),
             ("Featured", lambda o: badge("Featured", "info") if o.is_featured else "—"),
             ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(ilike(Country.name, t), ilike(Country.region, t))),
    order_by=lambda q: q.order_by(Country.name),
    filters=[_verification_filter(Country)],
    public_url=lambda o: url_for("main.country", slug=o.slug),
))

# Topic anchors on the public country page (see templates/public/country.html).
_TOPIC_ANCHORS = {"education_system": "overview", "tuition": "costs", "living_costs": "costs", "other_costs": "costs",
                  "application": "apply", "deadlines": "apply", "admission": "requirements",
                  "recognition": "requirements", "visa": "visa", "accommodation": "accommodation",
                  "healthcare": "healthcare", "student_life": "student-life", "work": "work", "post_study": "after"}


def _country_info_to_form(obj, form):
    form.country_id.data = obj.country_id


register(Resource(
    key="country_info", singular="country information entry", plural="country information", model=CountryInfo,
    form=CountryInfoForm, entity_type="country_info", icon="info", verifiable=True,
    hint="Structured facts shown on each country page (visa, accommodation, healthcare...). Each entry has its own "
         "source and verification. Add only what the official source states.",
    columns=[("Country", lambda o: link(o.country.name, url_for("admin.country_info_edit", item_id=o.id))),
             ("Topic", lambda o: o.topic_label),
             ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(CountryInfo.country.has(ilike(Country.name, t)), ilike(CountryInfo.summary, t))),
    order_by=lambda q: q.join(Country, CountryInfo.country_id == Country.id).order_by(Country.name, CountryInfo.topic),
    filters=[_country_filter(CountryInfo.country_id), _verification_filter(CountryInfo)],
    public_url=lambda o: url_for("main.country", slug=o.country.slug, _anchor=f"{_TOPIC_ANCHORS.get(o.topic, 'facts')}-title"),
    setup_form=lambda f: setattr(f.country_id, "choices", _country_choices()),
    to_form=_country_info_to_form,
))


# ---------------------------------------------------------------------------
# University intelligence: structured, separately verified records
# ---------------------------------------------------------------------------
_UNI_TOPIC_ANCHORS = {"tuition": "costs", "admissions": "apply", "application": "apply", "international": "international",
                      "student_life": "student-life", "student_services": "student-life",
                      "accommodation": "student-life", "campus": "overview"}


def _university_select(form_field, empty=None):
    choices = [(u.id, f"{u.name} ({u.country.name})") for u in
               University.query.options(joinedload(University.country)).order_by(University.name)]
    form_field.choices = ([(NONE_ID, empty)] if empty else []) + choices


def _program_choices(empty=None):
    rows = (Program.query.join(University).options(joinedload(Program.university))
            .order_by(University.name, Program.name).all())
    return ([(NONE_ID, empty)] if empty else []) + [(p.id, f"{p.university.short_name or p.university.name} · {p.name}")
                                                   for p in rows]


def _requirement_setup(form):
    _university_select(form.university_id)
    form.program_id.choices = _program_choices("All programs (university-wide)")


def _shared_requirement_data(data):
    """Form values -> model values for the fields shared by requirements and criteria (models.requirement)."""
    data["is_required"] = not data.pop("optional", False)
    for name in ("test", "required_level", "document_category"):
        data[name] = data.get(name) or None
    data["operator"] = data.get("operator") or ">="
    data["scale"] = float(data["scale"]) if data.get("scale") else None
    for name in ("min_value", "min_section"):
        data[name] = float(data[name]) if data.get(name) is not None else None
    return data


def _shared_requirement_form(obj, form):
    form.optional.data = obj.is_required is False
    form.scale.data = f"{obj.scale:g}" if obj.scale else ""


def _requirement_to_data(form):
    data = _shared_requirement_data(_form_data(form))
    data["program_id"] = data["program_id"] or None
    return data


def _requirement_to_form(obj, form):
    form.program_id.data = obj.program_id or NONE_ID
    _shared_requirement_form(obj, form)


def _requirement_summary(o):
    return f"{o.kind_label}: {o.listed}" + (" (optional)" if o.optional else "")


register(Resource(
    key="university_info", singular="university information entry", plural="university information",
    model=UniversityInfo, form=UniversityInfoForm, entity_type="university_info", icon="info", verifiable=True,
    hint="Structured facts shown on university pages. Each entry has its own source and verification. "
         "Never add rankings, acceptance rates or statistics.",
    columns=[("University", lambda o: link(o.university.name, url_for("admin.university_info_edit", item_id=o.id))),
             ("Topic", lambda o: o.topic_label), ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(UniversityInfo.university.has(ilike(University.name, t)),
                                     ilike(UniversityInfo.summary, t))),
    order_by=lambda q: q.order_by(UniversityInfo.university_id, UniversityInfo.topic),
    filters=[_verification_filter(UniversityInfo)],
    public_url=lambda o: url_for("universities.detail", university_id=o.university_id,
                                 _anchor=f"{_UNI_TOPIC_ANCHORS.get(o.topic, 'facts')}-title"),
    setup_form=lambda f: _university_select(f.university_id),
))

register(Resource(
    key="requirements", singular="admission requirement", plural="admission requirements",
    model=AdmissionRequirement, form=AdmissionRequirementForm, entity_type="admission_requirement", icon="check",
    verifiable=True,
    hint="Structured requirements that students can compare with their own profile and documents. Enter only what "
         "the official source lists (never a typical or assumed value); grades and test scores are never converted. "
         "Unverified and demo requirements are shown as such.",
    columns=[("University", lambda o: link(o.university.name, url_for("admin.requirements_edit", item_id=o.id))),
             ("Applies to", lambda o: o.program.name if o.program else "All programs"),
             ("Requirement", _requirement_summary), ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(AdmissionRequirement.university.has(ilike(University.name, t)),
                                     AdmissionRequirement.program.has(ilike(Program.name, t)),
                                     ilike(AdmissionRequirement.description, t))),
    order_by=lambda q: q.order_by(AdmissionRequirement.university_id, AdmissionRequirement.program_id,
                                  AdmissionRequirement.kind),
    filters=[_verification_filter(AdmissionRequirement)],
    public_url=lambda o: (url_for("programs.detail", program_id=o.program_id, _anchor="requirements-title")
                          if o.program_id else
                          url_for("universities.detail", university_id=o.university_id, _anchor="requirements-title")),
    setup_form=_requirement_setup, to_data=_requirement_to_data, to_form=_requirement_to_form,
))

def _deadline_check(model, *identity):
    """Rules for official deadlines: no exact duplicates, and a changed date or source needs a new check."""
    def check(form, obj=None):
        ok = True
        same = [getattr(model, name) == form[name].data if form[name].data else
                or_(getattr(model, name).is_(None), getattr(model, name) == "")
                for name in (*identity, "kind", "deadline", "applicant_group")]
        query = model.query.filter(*same)
        if obj is not None:
            query = query.filter(model.id != obj.id)
        if query.first() is not None:
            form.deadline.errors = list(form.deadline.errors) + ["This deadline is already recorded."]
            ok = False
        if obj is not None and obj.is_verified and not form.is_demo.data \
                and (form.deadline.data != obj.deadline or (form.official_url.data or None) != obj.official_url) \
                and form.last_verified.data == obj.last_verified != date.today():
            form.last_verified.errors = list(form.last_verified.errors) + [
                "You changed the date or its source. Enter the day you checked the official page."]
            ok = False
        return ok
    return check


_DEADLINE_HINT = ("Shown to students only when verified (official source and verification date) and active. Enter only "
                  "what the official source states, never an expected or typical date.")


def _status_filter(model):
    return Filter("status", "Record status", lambda: list(DeadlineStatus.LABELS.items()),
                  lambda q, v: q.filter(model.record_status == v))


register(Resource(
    key="university_deadlines", singular="university deadline", plural="university deadlines",
    model=UniversityDeadline, form=UniversityDeadlineForm, entity_type="university_deadline", icon="calendar",
    verifiable=True, hint=_DEADLINE_HINT,
    columns=[("University", lambda o: link(o.university.name, url_for("admin.university_deadlines_edit", item_id=o.id))),
             ("Intake", lambda o: o.intake or "—"), ("Deadline", lambda o: f"{o.deadline:%d %b %Y}"),
             ("Type", lambda o: o.heading), ("Status", deadline_status_badge), ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(UniversityDeadline.university.has(ilike(University.name, t)),
                                     ilike(UniversityDeadline.intake, t))),
    order_by=lambda q: q.order_by(UniversityDeadline.deadline.desc()),
    filters=[_verification_filter(UniversityDeadline), _status_filter(UniversityDeadline)],
    public_url=lambda o: url_for("universities.detail", university_id=o.university_id, _anchor="intakes-title"),
    setup_form=lambda f: _university_select(f.university_id),
    check=_deadline_check(UniversityDeadline, "university_id", "intake"),
))

register(Resource(
    key="deadlines", singular="program deadline", plural="program deadlines",
    model=ProgramDeadline, form=ProgramDeadlineForm, entity_type="program_deadline", icon="calendar", verifiable=True,
    hint=_DEADLINE_HINT, check=_deadline_check(ProgramDeadline, "program_id", "intake"),
    columns=[("Program", lambda o: link(f"{o.program.name} · {o.program.university.name}",
                                        url_for("admin.deadlines_edit", item_id=o.id))),
             ("Intake", lambda o: o.intake), ("Deadline", lambda o: f"{o.deadline:%d %b %Y}"),
             ("Type", lambda o: o.heading), ("Status", deadline_status_badge), ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(ProgramDeadline.program.has(ilike(Program.name, t)),
                                     ilike(ProgramDeadline.intake, t))),
    order_by=lambda q: q.order_by(ProgramDeadline.deadline.desc()),
    filters=[_verification_filter(ProgramDeadline), _status_filter(ProgramDeadline)],
    public_url=lambda o: url_for("universities.detail", university_id=o.program.university_id, _anchor="intakes-title"),
    setup_form=lambda f: setattr(f.program_id, "choices", _program_choices()),
))

_PROGRAM_TOPIC_ANCHORS = {"curriculum": "curriculum", "other_costs": "other-costs", "application": "apply"}

register(Resource(
    key="program_info", singular="program information entry", plural="program information", model=ProgramInfo,
    form=ProgramInfoForm, entity_type="program_info", icon="info", verifiable=True,
    hint="Curriculum, other costs and application procedures shown on program pages. Each entry has its own "
         "source and verification. Add only what the official program page states.",
    columns=[("Program", lambda o: link(f"{o.program.name} · {o.program.university.name}",
                                        url_for("admin.program_info_edit", item_id=o.id))),
             ("Topic", lambda o: o.topic_label), ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(ProgramInfo.program.has(ilike(Program.name, t)), ilike(ProgramInfo.summary, t))),
    order_by=lambda q: q.order_by(ProgramInfo.program_id, ProgramInfo.topic),
    filters=[_verification_filter(ProgramInfo)],
    public_url=lambda o: url_for("programs.detail", program_id=o.program_id,
                                 _anchor=f"{_PROGRAM_TOPIC_ANCHORS.get(o.topic, 'facts')}-title"),
    setup_form=lambda f: setattr(f.program_id, "choices", _program_choices()),
))

# ---------------------------------------------------------------------------
# Cost & Budget Planner: sourced amounts
# ---------------------------------------------------------------------------
def _cost_figure_setup(form):
    form.country_id.choices = _country_choices("None")
    form.university_id.choices = _university_choices("None")
    form.program_id.choices = _program_choices("None")


def _cost_figure_to_form(obj, form):
    for name in ("country_id", "university_id", "program_id"):
        form[name].data = getattr(obj, name) or NONE_ID
    form.accommodation.data, form.degree_level.data = obj.accommodation or "", obj.degree_level or ""


def _cost_figure_to_data(form):
    data = _form_data(form)
    for name in ("country_id", "university_id", "program_id"):
        data[name] = data[name] or None
    data["amount"] = float(data["amount"])
    data["accommodation"] = data["accommodation"] if data["category"] == "rent" else None
    data["degree_level"] = data["degree_level"] if data["category"] == "tuition" else None
    return data


def _cost_figure_url(o):
    if o.program_id:
        return url_for("programs.detail", program_id=o.program_id, _anchor="tuition-title")
    if o.university_id:
        return url_for("universities.detail", university_id=o.university_id, _anchor="costs-title")
    return url_for("main.country", slug=o.country.slug, _anchor="costs-title")


register(Resource(
    key="cost_figures", singular="cost figure", plural="cost figures", model=CostFigure, form=CostFigureForm,
    entity_type="cost_figure", icon="calculator", verifiable=True,
    hint="Amounts the Cost & Budget Planner calculates with. Enter only what the official source states, never a "
         "typical or assumed value. Demo figures are not used in any calculation.",
    columns=[("Applies to", lambda o: link(o.scope_name, url_for("admin.cost_figures_edit", item_id=o.id))),
             ("Cost", lambda o: o.category_label),
             ("Amount", lambda o: f"{o.currency} {o.amount:,.2f} {o.period_label}"),
             ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(CostFigure.country.has(ilike(Country.name, t)),
                                     CostFigure.university.has(ilike(University.name, t)),
                                     CostFigure.program.has(ilike(Program.name, t)))),
    order_by=lambda q: q.order_by(CostFigure.country_id, CostFigure.university_id, CostFigure.program_id,
                                  CostFigure.category),
    filters=[Filter("category", "Cost", lambda: list(CostFigure.CATEGORIES.items()),
                    lambda q, v: q.filter(CostFigure.category == v)),
             _country_filter(CostFigure.country_id), _verification_filter(CostFigure)],
    public_url=_cost_figure_url, setup_form=_cost_figure_setup, to_form=_cost_figure_to_form,
    to_data=_cost_figure_to_data,
))


# ---------------------------------------------------------------------------
# Scholarship intelligence: funding coverage, deadlines and criteria (each separately verified)
# ---------------------------------------------------------------------------
def _scholarship_select(form):
    form.scholarship_id.choices = [(sch.id, sch.name) for sch in Scholarship.query.order_by(Scholarship.name)]


def _criterion_to_data(form):
    return _shared_requirement_data(_form_data(form))


def _criterion_to_form(obj, form):
    _shared_requirement_form(obj, form)


def _scholarship_link(o, endpoint):
    return link(o.scholarship.name, url_for(endpoint, item_id=o.id))


register(Resource(
    key="scholarship_benefits", singular="funding item", plural="scholarship funding", model=ScholarshipBenefit,
    form=ScholarshipBenefitForm, entity_type="scholarship_benefit", icon="wallet", verifiable=True,
    hint="What each scholarship covers, item by item, exactly as the official source states it. 'Up to' amounts "
         "are partial coverage.",
    columns=[("Scholarship", lambda o: _scholarship_link(o, "admin.scholarship_benefits_edit")),
             ("Item", lambda o: o.item_label), ("Coverage", lambda o: f"{o.status_label}" + (f": {o.detail}" if o.detail else "")),
             ("Verification", verification_badge)],
    search=lambda q, t: q.filter(ScholarshipBenefit.scholarship.has(ilike(Scholarship.name, t))),
    order_by=lambda q: q.order_by(ScholarshipBenefit.scholarship_id, ScholarshipBenefit.item),
    filters=[_verification_filter(ScholarshipBenefit)],
    public_url=lambda o: url_for("scholarships.detail", scholarship_id=o.scholarship_id, _anchor="funding-title"),
    setup_form=_scholarship_select,
))

register(Resource(
    key="scholarship_deadlines", singular="scholarship deadline", plural="scholarship deadlines",
    model=ScholarshipDeadline, form=ScholarshipDeadlineForm, entity_type="scholarship_deadline", icon="calendar",
    verifiable=True, hint=_DEADLINE_HINT,
    check=_deadline_check(ScholarshipDeadline, "scholarship_id", "round_label", "intake"),
    columns=[("Scholarship", lambda o: _scholarship_link(o, "admin.scholarship_deadlines_edit")),
             ("Round", lambda o: o.round_label), ("Deadline", lambda o: f"{o.deadline:%d %b %Y}"),
             ("Type", lambda o: o.heading), ("Status", deadline_status_badge), ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(ScholarshipDeadline.scholarship.has(ilike(Scholarship.name, t)),
                                     ilike(ScholarshipDeadline.round_label, t))),
    order_by=lambda q: q.order_by(ScholarshipDeadline.deadline.desc()),
    filters=[_verification_filter(ScholarshipDeadline), _status_filter(ScholarshipDeadline)],
    public_url=lambda o: url_for("scholarships.detail", scholarship_id=o.scholarship_id, _anchor="deadline-title"),
    setup_form=_scholarship_select,
))

register(Resource(
    key="scholarship_criteria", singular="eligibility criterion", plural="scholarship criteria",
    model=ScholarshipRequirement, form=ScholarshipRequirementForm, entity_type="scholarship_requirement", icon="check",
    verifiable=True, hint="Listed eligibility criteria that students can compare with their own profile and "
                          "documents. Enter only what the official call states; grades and test scores are never "
                          "converted.",
    columns=[("Scholarship", lambda o: _scholarship_link(o, "admin.scholarship_criteria_edit")),
             ("Criterion", _requirement_summary), ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(ScholarshipRequirement.scholarship.has(ilike(Scholarship.name, t)),
                                     ilike(ScholarshipRequirement.description, t))),
    order_by=lambda q: q.order_by(ScholarshipRequirement.scholarship_id, ScholarshipRequirement.kind),
    filters=[_verification_filter(ScholarshipRequirement)],
    public_url=lambda o: url_for("scholarships.detail", scholarship_id=o.scholarship_id, _anchor="eligibility-title"),
    setup_form=_scholarship_select, to_data=_criterion_to_data, to_form=_criterion_to_form,
))

register(Resource(
    key="universities", singular="university", plural="universities", model=University, form=UniversityForm,
    entity_type="university", icon="university", slug_source="name", verifiable=True,
    columns=[("University", lambda o: link(o.name, url_for("admin.universities_edit", item_id=o.id))),
             ("Location", lambda o: f"{o.city or '—'}, {o.country.name}"),
             ("Programs", lambda o: len(o.programs)),
             ("Featured", lambda o: badge("Featured", "info") if o.is_featured else "—"),
             ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(ilike(University.name, t), ilike(University.short_name, t), ilike(University.city, t))),
    # Eager-load what the columns read, so a page of 20 rows is a few queries rather than 40+.
    order_by=lambda q: q.options(joinedload(University.country), selectinload(University.programs)).order_by(University.name),
    filters=[_country_filter(University.country_id), _verification_filter(University)],
    public_url=lambda o: url_for("universities.detail", university_id=o.id),
    setup_form=lambda f: setattr(f.country_id, "choices", _country_choices()),
    to_form=_university_to_form,
))

register(Resource(
    key="programs", singular="program", plural="programs", model=Program, form=ProgramForm, entity_type="program",
    icon="book", slug_source="name", verifiable=True,
    columns=[("Program", lambda o: link(o.name, url_for("admin.programs_edit", item_id=o.id))),
             ("University", lambda o: o.university.name),
             ("Level", lambda o: o.degree_level),
             ("Field", lambda o: o.field),
             ("Tracked by", lambda o: f"{len(o.applications)} student(s)" if o.applications else "—"),
             ("Verification", verification_badge)],
    search=lambda q, t: q.join(University).filter(or_(ilike(Program.name, t), ilike(Program.field, t),
                                                      ilike(University.name, t))),
    order_by=lambda q: q.options(joinedload(Program.university), selectinload(Program.applications)).order_by(Program.name),
    filters=[Filter("level", "Level", lambda: [(lv, lv) for lv in DegreeLevel.ALL],
                    lambda q, v: q.filter(Program.degree_level == v)),
             Filter("university", "University", lambda: _university_choices(),
                    lambda q, v: q.filter(Program.university_id == int(v)) if str(v).isdigit() else q),
             _verification_filter(Program)],
    public_url=lambda o: url_for("programs.detail", program_id=o.id),
    setup_form=lambda f: setattr(f.university_id, "choices", _university_choices()),
))

register(Resource(
    key="scholarships", singular="scholarship", plural="scholarships", model=Scholarship, form=ScholarshipForm,
    entity_type="scholarship", icon="award", slug_source="name", verifiable=True,
    columns=[("Scholarship", lambda o: link(o.name, url_for("admin.scholarships_edit", item_id=o.id))),
             ("Provider", lambda o: o.provider or "—"),
             ("Country", lambda o: o.country.name if o.country else "Multiple"),
             ("Status", lambda o: badge(o.status_label, o.status_tone)),
             ("Verification", verification_badge)],
    search=lambda q, t: q.filter(or_(ilike(Scholarship.name, t), ilike(Scholarship.provider, t))),
    order_by=lambda q: q.options(joinedload(Scholarship.country)).order_by(Scholarship.name),
    filters=[Filter("status", "Status", lambda: list(ScholarshipStatus.LABELS.items()),
                    lambda q, v: q.filter(Scholarship.status == v)),
             _country_filter(Scholarship.country_id), _verification_filter(Scholarship)],
    public_url=lambda o: url_for("scholarships.detail", scholarship_id=o.id),
    setup_form=_scholarship_setup, to_form=_scholarship_to_form, to_data=_scholarship_to_data,
    hint="Statuses other than 'Check official website' require a source URL and verification date.",
))

register(Resource(
    key="articles", singular="article", plural="articles", model=Article, form=ArticleForm, entity_type="article",
    icon="newspaper", slug_source="title", publishable=True,
    columns=[("Title", lambda o: link(o.title, url_for("admin.articles_edit", item_id=o.id))),
             ("Category", lambda o: o.category),
             ("Status", lambda o: badge("Published", "success") if o.is_published else badge("Draft", "neutral")),
             ("Published", lambda o: f"{o.published_at:%d %b %Y}" if o.published_at else "—"),
             ("Author", lambda o: o.author.full_name if o.author else "—")],
    search=lambda q, t: q.filter(or_(ilike(Article.title, t), ilike(Article.summary, t))),
    order_by=lambda q: q.order_by(Article.updated_at.desc()),
    filters=[Filter("category", "Category", lambda: [(c, c) for c in Article.CATEGORIES],
                    lambda q, v: q.filter(Article.category == v)),
             Filter("published", "Status", lambda: [("1", "Published"), ("0", "Draft")],
                    lambda q, v: q.filter(Article.is_published.is_(v == "1")))],
    public_url=lambda o: url_for("main.guide", slug=o.slug) if o.is_published else None,
))

register(Resource(
    key="faqs", singular="FAQ", plural="FAQs", model=FAQ, form=FAQForm, entity_type="faq", icon="help",
    publishable=True,
    columns=[("Question", lambda o: link(o.question, url_for("admin.faqs_edit", item_id=o.id))),
             ("Category", lambda o: o.category or "General"),
             ("Order", lambda o: o.sort_order),
             ("Status", lambda o: badge("Published", "success") if o.is_published else badge("Hidden", "neutral"))],
    search=lambda q, t: q.filter(or_(ilike(FAQ.question, t), ilike(FAQ.answer, t))),
    order_by=lambda q: q.order_by(FAQ.sort_order, FAQ.id),
    filters=[Filter("published", "Status", lambda: [("1", "Published"), ("0", "Hidden")],
                    lambda q, v: q.filter(FAQ.is_published.is_(v == "1")))],
    public_url=lambda o: url_for("main.faqs"),
))


from app import visa_resources  # noqa: E402,F401  (adds the Visa Center screens; needs everything above)
from app import arrival_resources  # noqa: E402,F401  (adds the arrival screens; reuses the rules of visa_resources)


# ---------------------------------------------------------------------------
# Sorting and completeness (added to the registered resources)
# ---------------------------------------------------------------------------
def completeness_cell(obj):
    """Meter with the percentage of key fields filled. The title lists what is missing."""
    pct = completeness_percent(obj)
    missing = missing_fields(obj)
    tone = "success" if pct >= 100 else "info" if pct >= 60 else "warning" if pct >= 30 else "danger"
    title = "Complete" if not missing else "Missing: " + ", ".join(missing)
    return Markup(f'<span class="meter meter-{tone}" title="{escape(title)}">'
                  f'<span class="meter-track" aria-hidden="true"><span class="meter-fill" style="width:{pct}%"></span></span>'
                  f'<span class="meter-value">{pct}%</span>'
                  f'<span class="visually-hidden">. {escape(title)}</span></span>')


def _completeness_filter(model):
    expr = completeness_expression(model)

    def apply(query, value):
        if value == "complete":
            return query.filter(expr >= 100)
        if value == "incomplete":
            return query.filter(expr < 100)
        if value == "low":
            return query.filter(expr < 50)
        return query
    return Filter("completeness", "Completeness", lambda: [("complete", "Complete"), ("incomplete", "Missing information"),
                                                           ("low", "Less than half complete")], apply)


def _verified_sort(model):
    return lambda: case((and_(model.is_demo.is_(False), model.last_verified.isnot(None)), 1), else_=0)


for _key, _model, _name_label in (("countries", Country, "Country"), ("universities", University, "University"),
                                  ("programs", Program, "Program"), ("scholarships", Scholarship, "Scholarship")):
    _r = RESOURCES[_key]
    _r.completeness = True
    _r.columns = _r.columns[:-1] + [("Completeness", completeness_cell)] + _r.columns[-1:]
    _r.filters = _r.filters + [_completeness_filter(_model)]
    _r.sorts = {
        "name": ("Name (A to Z)", "Name (Z to A)", lambda m=_model: m.name),
        "completeness": ("Least complete first", "Most complete first", lambda m=_model: completeness_expression(m)),
        "updated": ("Least recently updated", "Recently updated", lambda m=_model: m.updated_at),
        "verified": ("Unverified first", "Verified first", _verified_sort(_model)),
    }
    _r.sort_columns = {_name_label: "name", "Completeness": "completeness", "Verification": "verified"}



def sorts_for(resource):
    """The resource's sort options; any list whose model records changes can at least be sorted by that."""
    if resource.sorts:
        return resource.sorts
    if hasattr(resource.model, "updated_at"):
        return {"updated": ("Least recently updated", "Recently updated", lambda m=resource.model: m.updated_at)}
    return {}


# Detail lists that live under a hub page rather than the main navigation: key prefix -> (hub label, endpoint)
HUBS = (
    (("country_info", "university_info", "requirements", "university_deadlines", "deadlines", "program_info",
      "cost_figures", "scholarship_benefits", "scholarship_deadlines", "scholarship_criteria"),
     ("Catalogue data", "admin.catalogue_data")),
    (("articles", "faqs"), ("Content", "admin.content")),
    (("visa_",), ("Visa Center", "admin.visa_center")),
    (("arrival_",), ("Arrival and student life", "admin.arrival_center")),
)


def hub_for(resource):
    for keys, hub in HUBS:
        if any(resource.key == k or (k.endswith("_") and resource.key.startswith(k)) for k in keys):
            return hub
    return ("Catalogue", None) if resource.completeness else (None, None)
