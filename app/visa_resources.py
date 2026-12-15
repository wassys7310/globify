"""Administration screens of the Visa Center, as entries of admin_resources.RESOURCES (which imports this module)."""
from datetime import date

from flask import request, url_for
from sqlalchemy import func, or_

from app.admin_resources import (NONE_ID, Filter, Resource, _country_choices, _country_filter, _form_data, badge, link,
                                 register)
from app.forms.visa_admin import (VisaCategoryForm, VisaDocumentRuleForm, VisaFinancialRuleForm, VisaNationalityForm,
                                  VisaQuestionForm, VisaRouteForm, VisaRuleForm)
from app.models import (Country, VisaCategory, VisaDocumentRule, VisaFinancialRule, VisaNationality, VisaQuestion,
                        VisaRoute, VisaRule)
from app.models.deadline import DeadlineStatus
from app.models.visa import DOCUMENT_TYPE_LABELS, default_review
from app.services.catalog import ilike

# The records that have an official source, by resource key (also used by routes.admin_visa).
MODELS = {"visa_categories": VisaCategory, "visa_routes": VisaRoute, "visa_rules": VisaRule,
          "visa_documents": VisaDocumentRule, "visa_finances": VisaFinancialRule}
TRUST = {"verified": ("Verified", "success"), "review": ("Check due", "warning"),
         "unverified": ("Awaiting verification", "info"), "outdated": ("Outdated", "danger")}
# Fields that may change on a verified record without another look at the source.
HOUSEKEEPING = {"last_verified", "next_review", "record_status", "admin_notes", "sort_order"}


def trust_badge(obj):
    if obj.record_status == DeadlineStatus.INACTIVE:
        return badge("Inactive", "neutral")
    return badge(*TRUST[obj.trust])


# ---------------------------------------------------------------------------
# Form choices and values
# ---------------------------------------------------------------------------
def _category_choices():
    rows = VisaCategory.query.join(Country).order_by(Country.name, VisaCategory.name)
    return [(c.id, c.full_name) for c in rows]


def _nationality_choices(none_label=None):
    rows = [(n.id, n.name) for n in VisaNationality.query.order_by(VisaNationality.demonym)]
    return ([(NONE_ID, none_label)] if none_label else []) + rows


def _prefill(form, *names):
    """Links such as "add a document for this route" carry the ids in the address."""
    if request.method == "GET" and (request.endpoint or "").endswith("_new"):
        for name in names:
            value = request.args.get(name, "")
            if value in {str(v) for v, _ in form[name].choices}:
                form[name].data = int(value)


def _category_setup(form):
    form.country_id.choices = _country_choices()
    _prefill(form, "country_id")


def _route_setup(form):
    form.category_id.choices = _category_choices()
    form.nationality_id.choices = _nationality_choices()
    _prefill(form, "category_id", "nationality_id")


def _rule_setup(form):
    form.category_id.choices = _category_choices()
    form.nationality_id.choices = _nationality_choices("All applicants in this category (the source says so)")
    _prefill(form, "category_id", "nationality_id")


def _question_setup(form):
    form.country_id.choices = _country_choices("Every destination")


def _to_form(obj, form):
    for name in ("nationality_id", "country_id"):
        if name in form:
            form[name].data = getattr(obj, name) or NONE_ID
    if "study_level" in form:
        form.study_level.data = obj.study_level or ""


def _to_data(form):
    """Empty choices and texts become NULL, and a verification always gets a review date."""
    data = {k: (None if v == "" or (k in ("nationality_id", "country_id") and v == NONE_ID) else v)
            for k, v in _form_data(form).items()}
    if data.get("last_verified") and not data.get("next_review"):
        data["next_review"] = default_review(data["last_verified"])
    if "amount" in data and data["amount"] is None:
        data["currency"] = None
    if "minimum_amount" in data and data["minimum_amount"] is None:
        data["currency"] = data["period"] = data["amount_note"] = None
    return data


# ---------------------------------------------------------------------------
# Rules that need the database or the old values
# ---------------------------------------------------------------------------
def _fail(field, message):
    field.errors = list(field.errors) + [message]
    return False


def _same(old, new):
    if isinstance(old, str) or isinstance(new, str):
        return (old or "") == (new or "")
    if old is None or new is None:
        return old is new
    return float(old) == float(new)


def _verification_ok(form, obj, data):
    """A verification belongs to the text that was checked. Changing the text, or reviving an outdated record, needs a
    new check date, or no date at all (the record then shows as awaiting verification)."""
    if obj is None or not obj.is_verified or data["last_verified"] != obj.last_verified:
        return True
    if obj.is_outdated and data["record_status"] == DeadlineStatus.ACTIVE:
        return _fail(form.last_verified, "This record is outdated. Check the official page again and enter that date, or "
                                         "clear the date.")
    changed = any(not _same(getattr(obj, k), v) for k, v in data.items() if k not in HOUSEKEEPING)
    if changed and obj.last_verified != date.today():
        return _fail(form.last_verified, "You changed checked information. Enter the day you compared the new text with the "
                                         "official page, or clear the date so it shows as awaiting verification.")
    return True


def _is_free(model, obj, *conditions):
    query = model.query.filter(*conditions)
    return (query.filter(model.id != obj.id) if obj is not None else query).first() is None


def _scope(model, data):
    """The same nationality and level. Written out because a unique constraint treats two empty values as different."""
    same = [model.category_id == data["category_id"]]
    for name in ("nationality_id", "study_level"):
        column = getattr(model, name)
        same.append(column.is_(None) if data[name] is None else column == data[name])
    return same


def _level_ok(form, data):
    category = VisaCategory.query.filter_by(id=data["category_id"]).first()
    if data["study_level"] and category.level_list and data["study_level"] not in category.level_list:
        return _fail(form.study_level, f"{category.name} is only for {', '.join(category.level_list)}.")
    return True


def _check_category(form, obj=None):
    data = _to_data(form)
    ok = _verification_ok(form, obj, data)
    if obj is not None and obj.country_id != data["country_id"] and any(
            (obj.routes, obj.rules, obj.documents, obj.finances)):
        ok = _fail(form.country_id, "This category has records of its destination. Create a new category instead.")
    if not _is_free(VisaCategory, obj, VisaCategory.country_id == data["country_id"],
                    func.lower(VisaCategory.name) == data["name"].lower()):
        ok = _fail(form.name, "This destination already has a category with this name.")
    return ok


def _check_route(form, obj=None):
    data = _to_data(form)
    ok = _verification_ok(form, obj, data)
    category = VisaCategory.query.filter_by(id=data["category_id"]).first()
    nationality = VisaNationality.query.filter_by(id=data["nationality_id"]).first()
    if category.country.iso_code and category.country.iso_code == nationality.iso_code:
        ok = _fail(form.nationality_id, "The nationality and the destination are the same country.")
    if not _is_free(VisaRoute, obj, VisaRoute.category_id == data["category_id"],
                    VisaRoute.nationality_id == data["nationality_id"]):
        ok = _fail(form.nationality_id, "This nationality already has a record for this visa category.")
    return ok


def _check_scoped(model, *names):
    def check(form, obj=None):
        data = _to_data(form)
        ok = _verification_ok(form, obj, data)
        ok = _level_ok(form, data) and ok
        if not _is_free(model, obj, *_scope(model, data), *[getattr(model, n) == data[n] for n in names]):
            ok = _fail(form[names[-1]] if names else form.category_id,
                       "The same record already exists for this category, nationality and level.")
        return ok
    return check


def _check_question(form, obj=None):
    data = _to_data(form)
    country = (VisaQuestion.country_id.is_(None) if data["country_id"] is None
               else VisaQuestion.country_id == data["country_id"])
    if not _is_free(VisaQuestion, obj, country, VisaQuestion.question == data["question"]):
        return _fail(form.question, "This question already exists.")
    return True


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------
def preview_url(obj):
    """The student-facing preview for a record, with a nationality when one is known."""
    category = obj if isinstance(obj, VisaCategory) else obj.category
    nationality = getattr(obj, "nationality_id", None) or next((r.nationality_id for r in category.routes), None)
    return url_for("admin.visa_preview", country=category.country_id, category=category.id, nationality=nationality,
                   level=getattr(obj, "study_level", None))


def _edit_link(key, text):
    return lambda o: link(text(o), url_for(f"admin.{key}_edit", item_id=o.id))


def _trust_filter(model):
    def apply(query, value):
        verified = model.last_verified.isnot(None) & model.is_demo.is_(False)
        if value in (DeadlineStatus.OUTDATED, DeadlineStatus.INACTIVE):
            return query.filter(model.record_status == value)
        return query.filter(model.record_status == DeadlineStatus.ACTIVE, verified if value == "verified" else ~verified)
    return Filter("trust", "State", lambda: [("verified", "Verified"), ("unverified", "Awaiting verification"),
                                             ("outdated", "Outdated"), ("inactive", "Inactive")], apply)


def _nationality_filter(model, general=True):
    def choices():
        used = {i for (i,) in model.query.with_entities(model.nationality_id).distinct()}
        rows = [(i, name) for i, name in _nationality_choices() if i in used]
        return ([("all", "All applicants")] if general else []) + rows
    return Filter("nationality", "Nationality", choices, lambda q, v: q.filter(
        model.nationality_id.is_(None) if v == "all" else model.nationality_id == int(v)))


def _destination_filter(model):
    def choices():
        rows = Country.query.filter(Country.id.in_(VisaCategory.query.with_entities(VisaCategory.country_id)))
        return [(c.id, c.name) for c in rows.order_by(Country.name)]
    return Filter("country", "Destination", choices,
                  lambda q, v: q.filter(model.category.has(VisaCategory.country_id == int(v))))


def _by_category(model, *columns):
    return lambda q: q.order_by(model.category_id, *columns, model.id)


NOTE = "records without a verification date are shown to students as awaiting verification"
SOURCE_HINT = ("Enter only what the official page states. Never estimate, and never copy rules from one nationality to "
               "another.")


def _visa_resource(key, form, singular, plural, entity_type, icon, columns, **kwargs):
    register(Resource(key=key, singular=singular, plural=plural, model=MODELS[key], form=form, entity_type=entity_type,
                      icon=icon, columns=[*columns, ("State", trust_badge)], verifiable=True, public_url=preview_url,
                      to_form=_to_form, to_data=_to_data, unverified_note=NOTE, **{"hint": SOURCE_HINT, **kwargs}))


register(Resource(
    key="visa_nationalities", singular="nationality", plural="nationalities", model=VisaNationality,
    form=VisaNationalityForm, entity_type="visa_nationality", icon="globe",
    hint="Nationalities students can choose. To show requirements for one, also add a nationality route.",
    columns=[("Nationality", _edit_link("visa_nationalities", lambda o: o.demonym)), ("Country", lambda o: o.country_name),
             ("Code", lambda o: o.iso_code), ("Also written as", lambda o: o.aliases or "None"),
             ("Available", lambda o: badge("Yes", "success") if o.is_active else badge("No"))],
    search=lambda q, t: q.filter(or_(ilike(VisaNationality.country_name, t), ilike(VisaNationality.demonym, t),
                                     ilike(VisaNationality.aliases, t))),
    order_by=lambda q: q.order_by(VisaNationality.demonym), to_data=_to_data,
))

_visa_resource(
    "visa_categories", VisaCategoryForm, "visa category", "visa categories", "visa_category", "folder",
    [("Category", _edit_link("visa_categories", lambda o: o.name)), ("Destination", lambda o: o.country.name),
     ("Levels", lambda o: ", ".join(o.level_list) or "Every level"), ("Nationalities", lambda o: str(len(o.routes)))],
    search=lambda q, t: q.filter(or_(ilike(VisaCategory.name, t), VisaCategory.country.has(ilike(Country.name, t)))),
    order_by=lambda q: q.order_by(VisaCategory.country_id, VisaCategory.name), setup_form=_category_setup,
    check=_check_category, filters=[_country_filter(VisaCategory.country_id), _trust_filter(VisaCategory)])

_visa_resource(
    "visa_routes", VisaRouteForm, "nationality route", "nationality routes", "visa_route", "users",
    [("Nationality", _edit_link("visa_routes", lambda o: o.nationality.demonym)),
     ("Visa category", lambda o: o.category.full_name), ("Result", lambda o: o.needed_label)],
    hint="Students see requirements only for nationalities that have a route here. " + SOURCE_HINT,
    search=lambda q, t: q.filter(or_(
        VisaRoute.nationality.has(or_(ilike(VisaNationality.country_name, t), ilike(VisaNationality.demonym, t))),
        VisaRoute.category.has(or_(ilike(VisaCategory.name, t), VisaCategory.country.has(ilike(Country.name, t)))))),
    order_by=_by_category(VisaRoute, VisaRoute.nationality_id), setup_form=_route_setup, check=_check_route,
    filters=[_destination_filter(VisaRoute), _nationality_filter(VisaRoute, general=False), _trust_filter(VisaRoute)])

_visa_resource(
    "visa_rules", VisaRuleForm, "visa information record", "visa information records", "visa_rule", "info",
    [("Information", _edit_link("visa_rules", lambda o: o.title)), ("Section", lambda o: o.section_label),
     ("Visa category", lambda o: o.category.full_name), ("Applies to", lambda o: o.applies_to),
     ("Amount", lambda o: f"{o.currency} {o.amount:,.2f}" if o.amount is not None else "")],
    hint="Eligibility, procedure, fees, processing times, appointments, biometrics, interview and so on. " + SOURCE_HINT,
    search=lambda q, t: q.filter(or_(ilike(VisaRule.title, t), ilike(VisaRule.detail, t))),
    order_by=_by_category(VisaRule, VisaRule.section, VisaRule.sort_order), setup_form=_rule_setup,
    check=_check_scoped(VisaRule, "section", "title"),
    filters=[Filter("section", "Section", lambda: list(VisaRule.SECTIONS.items()),
                    lambda q, v: q.filter(VisaRule.section == v)),
             _destination_filter(VisaRule), _nationality_filter(VisaRule), _trust_filter(VisaRule)])

_visa_resource(
    "visa_documents", VisaDocumentRuleForm, "visa document", "visa documents", "visa_document", "file",
    [("Document", _edit_link("visa_documents", lambda o: o.title)), ("Type", lambda o: o.type_label),
     ("Visa category", lambda o: o.category.full_name), ("Applies to", lambda o: o.applies_to),
     ("Needed", lambda o: "If it applies" if o.condition else ("Required" if o.is_required else "Optional"))],
    hint="The document checklist of a visa category. " + SOURCE_HINT,
    search=lambda q, t: q.filter(or_(ilike(VisaDocumentRule.title, t), ilike(VisaDocumentRule.detail, t))),
    order_by=_by_category(VisaDocumentRule, VisaDocumentRule.sort_order), setup_form=_rule_setup,
    check=_check_scoped(VisaDocumentRule, "document_type", "title"),
    filters=[Filter("type", "Type", lambda: list(DOCUMENT_TYPE_LABELS.items()),
                    lambda q, v: q.filter(VisaDocumentRule.document_type == v)),
             _destination_filter(VisaDocumentRule), _nationality_filter(VisaDocumentRule), _trust_filter(VisaDocumentRule)])

_visa_resource(
    "visa_finances", VisaFinancialRuleForm, "visa financial rule", "visa financial rules", "visa_financial_rule", "wallet",
    [("Visa category", _edit_link("visa_finances", lambda o: o.category.full_name)), ("Applies to", lambda o: o.applies_to),
     ("Official minimum", lambda o: f"{o.currency} {o.minimum_amount:,.2f} {o.period_label}"
      if o.minimum_amount is not None else "From the planner's figure")],
    hint="The official proof of funds. Estimated living costs come from the Cost & Budget Planner and are never entered "
         "here. " + SOURCE_HINT,
    search=lambda q, t: q.filter(VisaFinancialRule.category.has(or_(
        ilike(VisaCategory.name, t), VisaCategory.country.has(ilike(Country.name, t))))),
    order_by=_by_category(VisaFinancialRule), setup_form=_rule_setup, check=_check_scoped(VisaFinancialRule),
    filters=[_destination_filter(VisaFinancialRule), _nationality_filter(VisaFinancialRule),
             _trust_filter(VisaFinancialRule)])

register(Resource(
    key="visa_questions", singular="interview question", plural="interview questions", model=VisaQuestion,
    form=VisaQuestionForm, entity_type="visa_question", icon="message", publishable=True,
    hint="Practice questions written for Globify, not official ones. Students see them on the Interview page.",
    columns=[("Question", _edit_link("visa_questions", lambda o: o.question)), ("Topic", lambda o: o.topic_label),
             ("Destination", lambda o: o.country.name if o.country else "Every destination"),
             ("Published", lambda o: badge("Yes", "success") if o.is_published else badge("No"))],
    search=lambda q, t: q.filter(or_(ilike(VisaQuestion.question, t), ilike(VisaQuestion.guidance, t))),
    order_by=lambda q: q.order_by(VisaQuestion.country_id, VisaQuestion.topic, VisaQuestion.sort_order, VisaQuestion.id),
    filters=[Filter("topic", "Topic", lambda: list(VisaQuestion.TOPICS.items()),
                    lambda q, v: q.filter(VisaQuestion.topic == v)), _country_filter(VisaQuestion.country_id)],
    setup_form=_question_setup, to_form=_to_form, to_data=_to_data, check=_check_question,
))
