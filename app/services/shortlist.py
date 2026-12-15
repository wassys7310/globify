"""Saving universities, programs and scholarships to a student's shortlist."""
from app.extensions import db
from app.models import Program, Scholarship, ShortlistItem, University
from app.services.audit import log_action

MODELS = {"university": University, "program": Program, "scholarship": Scholarship}
MAX_ITEMS = 200


def keys_for(student_id):
    """{("program", 3), ...} for quick 'is saved?' checks in templates."""
    rows = db.session.query(ShortlistItem.item_type, ShortlistItem.university_id, ShortlistItem.program_id,
                            ShortlistItem.scholarship_id).filter_by(student_id=student_id).all()
    return {(kind, uid or pid or sid) for kind, uid, pid, sid in rows}


def find(student_id, kind, item_id):
    return ShortlistItem.query.filter_by(student_id=student_id, item_type=kind,
                                         **{f"{kind}_id": item_id}).first()


def toggle(student, kind, item_id):
    """Save or unsave. Returns (saved: bool, target). Raises LookupError / ValueError on bad input."""
    if kind not in MODELS:
        raise ValueError("Unknown item type")
    target = db.session.get(MODELS[kind], item_id)
    if target is None:
        raise LookupError("Item not found")
    existing = find(student.id, kind, item_id)
    if existing:
        db.session.delete(existing)
        log_action("shortlist.remove", kind, item_id, user=student)
        return False, target
    if ShortlistItem.query.filter_by(student_id=student.id).count() >= MAX_ITEMS:
        raise ValueError(f"Your shortlist can hold up to {MAX_ITEMS} items.")
    db.session.add(ShortlistItem(student_id=student.id, item_type=kind, **{f"{kind}_id": item_id}))
    log_action("shortlist.add", kind, item_id, user=student)
    return True, target


def items(student_id, kind):
    return (ShortlistItem.query.filter_by(student_id=student_id, item_type=kind)
            .order_by(ShortlistItem.created_at.desc()).all())


def counts(student_id):
    rows = (db.session.query(ShortlistItem.item_type, db.func.count(ShortlistItem.id))
            .filter_by(student_id=student_id).group_by(ShortlistItem.item_type).all())
    result = {kind: 0 for kind in MODELS}
    result.update(dict(rows))
    return result
