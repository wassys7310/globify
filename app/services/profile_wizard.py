"""Moving data between the wizard forms and StudentProfile, with a field-level audit trail."""
from decimal import Decimal

from app.forms.profile import TOTAL_STEPS, WIZARD_STEPS
from app.models import Country, Program
from app.services.audit import apply_changes
from app.services.catalog import distinct_values


def _scale_to_choice(value):
    if value is None:
        return ""
    return f"{value:g}"


def _choices_with_saved(options, saved):
    """Offer catalogue options plus anything the student saved earlier that is no longer listed."""
    extra = [s for s in saved if s not in options]
    return [(o, o) for o in list(options) + extra]


def build_form(step, profile, user, formdata=None):
    form_class = WIZARD_STEPS[step][0]
    data = {}
    for name in form_class().data:
        if name in ("csrf_token",):
            continue
        if name == "full_name":
            data[name] = user.full_name
        elif name == "gpa_scale":
            data[name] = _scale_to_choice(profile.gpa_scale)
        elif name == "preferred_countries":
            data[name] = profile.preferred_country_list
        elif name == "preferred_fields":
            data[name] = profile.preferred_field_list
        else:
            data[name] = getattr(profile, name)
    if formdata is None:
        form = form_class(data=data)
    else:
        form = form_class(formdata=formdata)
    if hasattr(form, "preferred_countries"):
        form.preferred_countries.choices = _choices_with_saved(
            [c.name for c in Country.query.order_by(Country.name)], profile.preferred_country_list)
    if hasattr(form, "preferred_fields"):
        form.preferred_fields.choices = _choices_with_saved(distinct_values(Program.field), profile.preferred_field_list)
    if hasattr(form, "budget_currency") and formdata is None and not profile.budget_currency:
        form.budget_currency.data = "EUR"
    return form


def _clean(name, value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return ", ".join(value) or None
    if name == "gpa_scale":
        return float(value) if value else None
    if isinstance(value, str):
        return value.strip() or None
    return value


def save_form(step, form, profile, user):
    """Persist one step. Returns the dict of changed fields (audited per field)."""
    changes = {}
    values = {}
    for name, value in form.data.items():
        if name == "csrf_token":
            continue
        if name == "full_name":
            changes.update(apply_changes(user, {"full_name": value}, entity_type="user", user=user))
            continue
        values[name] = _clean(name, value)
    changes.update(apply_changes(profile, values, entity_type="student_profile", user=user))
    profile.wizard_step = min(max(profile.wizard_step or 1, step + 1), TOTAL_STEPS)
    return changes
