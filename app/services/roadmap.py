"""Student roadmap progress. Students tick steps themselves; we only suggest when data shows a step looks done."""
from app.extensions import db
from app.models import Application, ApplicationStatus, RoadmapProgress, ShortlistItem
from app.roadmap import ROADMAP_KEYS, ROADMAP_STEPS
from app.services.audit import log_action


def completed_keys(student_id):
    return {k for (k,) in db.session.query(RoadmapProgress.step_key).filter_by(student_id=student_id)}


def suggestions(student):
    """Steps whose completion is evidenced by the student's data (shown as hints, never auto-ticked)."""
    profile = student.student_profile
    hints = {}
    if profile and profile.completion_percentage() == 100:
        hints["profile"] = "Your profile is 100% complete."
    if profile and profile.preferred_country_list:
        hints["destinations"] = "You have chosen preferred countries."
    if ShortlistItem.query.filter_by(student_id=student.id, item_type="program").first():
        hints["shortlist"] = "You have programs on your shortlist."
    if ShortlistItem.query.filter_by(student_id=student.id, item_type="scholarship").first():
        hints["scholarships"] = "You have saved scholarships."
    if profile and profile.english_test and profile.english_test != "Planned":
        hints["tests"] = "Your profile lists a language test."
    statuses = {s for (s,) in db.session.query(Application.status).filter_by(student_id=student.id)}
    if statuses & {ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW, ApplicationStatus.INTERVIEW,
                   ApplicationStatus.DECISION_PENDING, ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED}:
        hints["apply"] = "At least one application is submitted."
    if ApplicationStatus.ACCEPTED in statuses:
        hints["decisions"] = "You have received a decision."
    return hints


def progress(student_id):
    done = completed_keys(student_id)
    return round(100 * len(done & set(ROADMAP_KEYS)) / len(ROADMAP_KEYS))


def next_step(student_id):
    done = completed_keys(student_id)
    return next((s for s in ROADMAP_STEPS if s.key not in done), None)


def set_step(student, key, complete):
    if key not in ROADMAP_KEYS:
        raise ValueError("Unknown roadmap step")
    row = RoadmapProgress.query.filter_by(student_id=student.id, step_key=key).first()
    if complete and row is None:
        db.session.add(RoadmapProgress(student_id=student.id, step_key=key))
        log_action("roadmap.complete", "roadmap_step", None, note=key, user=student)
    elif not complete and row is not None:
        db.session.delete(row)
        log_action("roadmap.reopen", "roadmap_step", None, note=key, user=student)
