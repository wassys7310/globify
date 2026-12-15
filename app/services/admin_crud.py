"""Create, update and delete for catalogue and content records, with a full audit trail.

* Creating a record writes one ``<type>.create`` entry.
* Updating writes one ``<type>.update`` entry per changed field with the old and new value.
* Deleting is refused while other records depend on it, with a message explaining why.
* Verifiable records get ``updated_by_id`` set on every save.
"""
from datetime import date

from app.extensions import db
from app.models import (Application, ArrivalPlan, Article, AuditLog, Country, Program, Scholarship, ShortlistItem,
                        University, VisaCase, VisaCategory, VisaNationality, utcnow)
from app.models.deadline import DeadlineStatus
from app.models.visa import default_review
from app.services.audit import apply_changes, log_action
from app.utils.text import slugify


class DeleteBlocked(Exception):
    """Raised with a user-facing explanation when a record cannot be deleted."""


def unique_slug(model, text, exclude_id=None):
    base = slugify(text)[:180] or "item"
    slug, n = base, 2
    while True:
        query = model.query.filter_by(slug=slug)
        if exclude_id:
            query = query.filter(model.id != exclude_id)
        if query.first() is None:
            return slug
        slug, n = f"{base}-{n}", n + 1


def _clean(value):
    return value.strip() or None if isinstance(value, str) else value


def save(obj, data, *, entity_type, actor, slug_source=None):
    """Create (obj.id is None) or update obj from a dict of field values. Returns changed fields."""
    data = {k: _clean(v) for k, v in data.items()}
    is_new = obj.id is None
    model = type(obj)
    if slug_source and hasattr(obj, "slug"):
        text = data.get(slug_source) or getattr(obj, slug_source)
        if is_new or text != getattr(obj, slug_source):
            data["slug"] = unique_slug(model, text, exclude_id=obj.id)
    if hasattr(obj, "updated_by_id"):
        data["updated_by_id"] = actor.id

    if is_new:
        for key, value in data.items():
            setattr(obj, key, value)
        db.session.add(obj)
        db.session.flush()
        log_action(f"{entity_type}.create", entity_type, obj.id, note=_label(obj)[:255], user=actor)
        return data
    tracked = {k: v for k, v in data.items() if k != "updated_by_id"}
    changes = apply_changes(obj, tracked, entity_type=entity_type, user=actor)
    if changes and "updated_by_id" in data:
        obj.updated_by_id = actor.id
    return changes


def mark_verified(obj, *, entity_type, actor, on=None):
    """Record that an admin checked the record against its official source today."""
    if not getattr(obj, "official_url", None):
        raise ValueError("Add the official source URL before marking this record as verified.")
    data = {"last_verified": on or date.today(), "is_demo": False}
    if getattr(obj, "record_status", None) == DeadlineStatus.OUTDATED:      # checked again, so the date is current
        data["record_status"] = DeadlineStatus.ACTIVE
    if hasattr(obj, "next_review") and (obj.next_review is None or obj.next_review <= data["last_verified"]):
        data["next_review"] = default_review(data["last_verified"])
    return save(obj, data, entity_type=entity_type, actor=actor)


def _add_visa_blocker(reasons, condition):
    tracked = VisaCase.query.filter(condition).count()
    if tracked:
        reasons.append(f"students are tracking {tracked} visa application(s) that use it")


def blockers(obj):
    """Human-readable reasons this record cannot be deleted, if any."""
    reasons = []
    if isinstance(obj, Country):
        if obj.universities:
            reasons.append(f"{len(obj.universities)} universities are in this country")
        _add_visa_blocker(reasons, VisaCase.country_id == obj.id)
        planned = ArrivalPlan.query.filter_by(country_id=obj.id).count()
        if planned:
            reasons.append(f"students have {planned} arrival plan(s) for it")
    elif isinstance(obj, VisaCategory):
        _add_visa_blocker(reasons, VisaCase.category_id == obj.id)
    elif isinstance(obj, VisaNationality):
        _add_visa_blocker(reasons, VisaCase.nationality_id == obj.id)
    elif isinstance(obj, University):
        tracked = Application.query.join(Program).filter(Program.university_id == obj.id).count()
        if tracked:
            reasons.append(f"students are tracking {tracked} application(s) to its programs")
    elif isinstance(obj, Program):
        tracked = Application.query.filter_by(program_id=obj.id).count()
        if tracked:
            reasons.append(f"students are tracking {tracked} application(s) to it")
    return reasons


def delete(obj, *, entity_type, actor):
    reasons = blockers(obj)
    if reasons:
        raise DeleteBlocked("This can't be deleted because " + " and ".join(reasons) + ".")
    label = _label(obj)
    # Saved shortlist entries point at the record; remove them first so nothing dangles.
    column = {University: ShortlistItem.university_id, Program: ShortlistItem.program_id,
              Scholarship: ShortlistItem.scholarship_id}.get(type(obj))
    if column is not None:
        ShortlistItem.query.filter(column == obj.id).delete(synchronize_session=False)
    if isinstance(obj, University):
        for program in list(obj.programs):
            ShortlistItem.query.filter_by(program_id=program.id).delete(synchronize_session=False)
    log_action(f"{entity_type}.delete", entity_type, obj.id, note=label[:255], user=actor)
    db.session.delete(obj)


def set_published(obj, published, *, entity_type, actor):
    data = {"is_published": bool(published)}
    if isinstance(obj, Article) and published and obj.published_at is None:
        data["published_at"] = utcnow()
    return save(obj, data, entity_type=entity_type, actor=actor)


def history(entity_type, entity_id, limit=50):
    return (AuditLog.query.filter_by(entity_type=entity_type, entity_id=entity_id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all())


def _label(obj):
    for attr in ("name", "title", "question"):
        if getattr(obj, attr, None):
            return str(getattr(obj, attr))
    return f"#{obj.id}"
