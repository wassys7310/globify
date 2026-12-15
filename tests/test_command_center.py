"""Phase 13: the Student Command Center. Next steps, journey, readiness, recommendations and progress figures.

Every figure must come from the student's own records. These tests build the center the way the dashboard does
and check what it says for each kind of record, including what it says when there is nothing to go on."""
from datetime import timedelta

import pytest
from flask import current_app

from app.extensions import db
from app.models import (AdmissionRequirement, ApplicationStatus, BudgetPlan, Document, ProgramDeadline, Role,
                        ShortlistItem, TaskStatus)
from app.models.document import DocumentStatus
from app.services import arrival as arrival_service
from app.services import budget as budget_service
from app.services import command_center as cc
from app.services import deadlines as dl
from app.services import tasks as task_service
from tests.conftest import make_user
from tests.test_arrival import arrival, entry, make_plan  # noqa: F401  (fixture)
from tests.test_deadlines import save, track, verified, world  # noqa: F401  (fixture)
from tests.test_visa import start, visa  # noqa: F401  (fixture)


def build(student):
    with current_app.test_request_context():
        return cc.build(student, student.student_profile)


def keys(center):
    return [s.key for s in center.steps]


def stage(center, key):
    return next(s for s in center.stages if s.key == key)


def metric(center, key):
    return next(m for m in center.metrics if m.key == key)


def today(n=0):
    return dl.local_today() + timedelta(days=n)


def prefer(student, countries="Germany", degree="Master", fields="Data Science"):
    p = student.student_profile
    p.preferred_countries, p.preferred_degree, p.preferred_fields = countries, degree, fields
    db.session.commit()


def academic(student):
    p = student.student_profile
    p.current_education, p.field_of_study, p.gpa, p.gpa_scale = "Bachelor", "Computer Science", 3.5, 4
    p.english_test, p.english_score = "IELTS", "7.0"
    db.session.commit()


def upload(student, category, status=DocumentStatus.PENDING, note=None):
    doc = Document(student_id=student.id, category=category, title=f"My {category}", original_filename="a.pdf",
                   stored_filename=f"{student.id}-{category}-{status}.pdf", size_bytes=10, status=status,
                   review_note=note)
    db.session.add(doc)
    db.session.commit()
    return doc


def budget_plan(student, budget=None, **costs):
    plan = BudgetPlan(student_id=student.id)
    data = {**costs}
    if budget is not None:
        data.update(budget=str(budget), budget_currency="EUR", budget_period="total")
    budget_service.store(plan, budget_service.parse(data), "My plan")
    db.session.add(plan)
    db.session.commit()
    return plan


# ---------------------------------------------------------------------------
# A new student: honest empty states
# ---------------------------------------------------------------------------
def test_new_student_is_only_asked_to_complete_the_profile(world):
    c = build(world["student"])
    assert keys(c) == ["profile:preferences", "profile:academic"]
    assert all(s.url.startswith("/student/profile") for s in c.steps)
    assert c.finance["message"] == cc.INSUFFICIENT_FINANCE == "Not enough information to calculate financial readiness."
    assert c.tracker == [] and c.scholarships == [] and c.programs["needs_preferences"]
    for key in ("applications", "visa", "arrival"):
        assert metric(c, key).percent is None
    assert metric(c, "journey").total == 14 and metric(c, "journey").done == 0
    assert len(c.stages) == 14 and {s.state for s in c.stages} <= {cc.NOT_STARTED, cc.IN_PROGRESS}


def test_no_percentage_is_invented_without_a_total(app):
    assert cc.Metric("x", "X", 0, 0, "", "/").percent is None
    assert cc.Metric("x", "X", 1, 3, "", "/").percent == 33


# ---------------------------------------------------------------------------
# Next steps: dates, priorities, completion and deduplication
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("offset,priority", [(-2, cc.CRITICAL), (0, cc.CRITICAL), (5, cc.CRITICAL), (12, cc.HIGH),
                                             (25, cc.MEDIUM)])
def test_dated_steps_are_prioritised_by_how_soon_they_are_due(world, offset, priority):
    student = world["student"]
    prefer(student)
    task_service.create(student.id, student, title="Order transcripts", due_date=today(offset))
    db.session.commit()
    step = next(s for s in build(student).steps if s.title.startswith("Order transcripts")
                or "Order transcripts" in s.title)
    assert step.priority == priority and step.deadline == today(offset)


def test_steps_are_sorted_most_urgent_first_and_dates_beyond_a_month_wait(world):
    student = world["student"]
    prefer(student)
    for title, offset in (("Later task", 60), ("Soon task", 3), ("Mid task", 20)):
        task_service.create(student.id, student, title=title, due_date=today(offset))
    db.session.commit()
    c = build(student)
    titles = [s.title for s in c.steps]
    assert not any("Later task" in t for t in titles)
    soon = next(i for i, t in enumerate(titles) if "Soon task" in t)
    mid = next(i for i, t in enumerate(titles) if "Mid task" in t)
    assert soon < mid
    ranks = [s.rank for s in c.steps]
    assert ranks == sorted(ranks)


def test_completed_work_is_never_a_next_step(world):
    student = world["student"]
    prefer(student)
    t = task_service.create(student.id, student, title="Book the test", due_date=today(2))
    db.session.commit()
    assert any("Book the test" in s.title for s in build(student).steps)
    task_service.set_status(t, student, TaskStatus.DONE)
    db.session.commit()
    assert not any("Book the test" in s.title for s in build(student).steps)


def test_a_step_marked_done_through_its_task_is_hidden(world):
    student = world["student"]
    prefer(student)
    assert "scholarship:research" not in keys(build(student))          # no scholarship listed for Germany yet
    sch = world["scholarship"]
    sch.country, sch.degree_levels = world["de"]["country"], "Master"
    db.session.commit()
    assert "scholarship:research" in keys(build(student))
    t = task_service.create(student.id, student, title="Research", source_key="scholarship:research")
    task_service.set_status(t, student, TaskStatus.DONE)
    db.session.commit()
    assert "scholarship:research" not in keys(build(student))


def test_a_dated_application_is_listed_once(world):
    student = world["student"]
    prefer(student)
    app = track(student, world["de"]["program"], ApplicationStatus.READY_TO_SUBMIT, target=today(4))
    ks = keys(build(student))
    assert f"date:target-{app.id}" in ks or any(k.endswith(f"target-{app.id}") for k in ks)
    assert f"app:submit:{app.id}" not in ks
    assert len(ks) == len(set(ks))
    app.personal_deadline = None
    db.session.commit()
    assert f"app:submit:{app.id}" in keys(build(student))


def test_dated_step_names_program_and_university(world):
    student = world["student"]
    prefer(student)
    track(student, world["de"]["program"], target=today(3))
    step = next(s for s in build(student).steps if s.deadline == today(3))
    assert "Data Science Germany" in step.title + step.explanation and "University of Germany" in (
        step.title + step.explanation + step.reason)


def test_saved_programs_without_applications_suggest_tracking_one(world):
    student = world["student"]
    prefer(student)
    save(student, program=world["de"]["program"])
    c = build(student)
    assert "app:start" in keys(c) and "explore:programs" not in keys(c)
    track(student, world["de"]["program"])
    assert "app:start" not in keys(build(student))


def test_saved_universities_are_not_treated_as_applications(world):
    student = world["student"]
    prefer(student)
    save(student, university=world["de"]["uni"])
    c = build(student)
    assert c.tracker == [] and metric(c, "applications").percent is None


def test_missing_and_rejected_documents_become_steps(world):
    student = world["student"]
    prefer(student)
    program = world["de"]["program"]
    db.session.add(AdmissionRequirement(university=program.university, program=program, kind="document",
                                        document_category="cv", is_demo=False, official_url="https://x.edu/a"))
    db.session.commit()
    save(student, program=program)
    c = build(student)
    assert "req:doc:cv" in keys(c)
    assert next(card for card in c.cards if card["label"] == "Pending documents")["value"] >= 1
    upload(student, "cv")
    assert "req:doc:cv" not in keys(build(student))
    upload(student, "sop", DocumentStatus.REJECTED, note="Please shorten it.")
    step = next(s for s in build(student).steps if s.key == "req:docfix:sop")
    assert step.priority == cc.HIGH and "shorten" in step.explanation


# ---------------------------------------------------------------------------
# Application tracker
# ---------------------------------------------------------------------------
def test_tracker_uses_the_recorded_status_only(world):
    student = world["student"]
    track(student, world["de"]["program"], ApplicationStatus.SUBMITTED)
    track(student, world["it"]["program"], ApplicationStatus.DRAFT)
    rows = build(student).tracker
    assert {r["status"] for r in rows} == {"Applied", "Planning"}
    assert {r["app"].program.university.country.name for r in rows} == {"Germany", "Italy"}
    assert set(cc.TRACKER_STATUS) == set(ApplicationStatus.ORDER)        # every recorded status, nothing invented


def test_other_students_records_never_appear(world):
    student, other = world["student"], world["other"]
    track(other, world["de"]["program"], ApplicationStatus.ACCEPTED, target=today(3))
    save(other, program=world["it"]["program"])
    task_service.create(other.id, other, title="Their secret task", due_date=today(1))
    db.session.commit()
    c = build(student)
    assert c.tracker == [] and c.facts.saved_count == 0
    assert not any("secret" in s.title for s in c.steps)


# ---------------------------------------------------------------------------
# Journey
# ---------------------------------------------------------------------------
def test_journey_states_follow_the_records(world):
    student = world["student"]
    prefer(student)
    c = build(student)
    assert stage(c, "destination").state == cc.COMPLETED and "Germany" in stage(c, "destination").evidence
    assert stage(c, "programs").state == cc.NOT_STARTED
    app = track(student, world["de"]["program"], target=today(-3))
    c = build(student)
    assert stage(c, "programs").state == cc.COMPLETED
    assert stage(c, "preparation").state == cc.ATTENTION                 # target date passed, not sent
    app.status = ApplicationStatus.SUBMITTED
    db.session.commit()
    c = build(student)
    assert stage(c, "preparation").state == cc.COMPLETED and stage(c, "submission").state == cc.COMPLETED
    assert stage(c, "decision").state == cc.IN_PROGRESS
    app.status = ApplicationStatus.ACCEPTED
    db.session.commit()
    c = build(student)
    assert stage(c, "decision").state == cc.COMPLETED and stage(c, "visa").state == cc.NOT_STARTED
    assert any(k.startswith("visa:start:") for k in keys(c))
    assert "req:doc:financial" in keys(c)                                # proof of funds, none uploaded


def test_rejection_without_other_open_applications_needs_attention(world):
    student = world["student"]
    track(student, world["de"]["program"], ApplicationStatus.REJECTED)
    assert stage(build(student), "decision").state == cc.ATTENTION


# ---------------------------------------------------------------------------
# Financial readiness
# ---------------------------------------------------------------------------
def test_finance_without_budget_is_not_calculated(world):
    student = world["student"]
    student.student_profile.budget_annual = 20000
    db.session.commit()
    f = build(student).finance
    assert f["message"] == cc.INSUFFICIENT_FINANCE and "total" not in f


def test_finance_gap_and_covered_come_from_the_budget_planner(world):
    student = world["student"]
    plan = budget_plan(student, budget=1000, tuition="6000", rent="500", food="200", transport="50", insurance="1200")
    c = build(student)
    assert c.finance["state"] == budget_service.GAP and c.finance["label"] == "Funding gap"
    assert "budget:gap" in keys(c) and stage(c, "budget").state == cc.ATTENTION
    budget_service.store(plan, budget_service.parse({"tuition": "6000", "rent": "500", "food": "200",
                                                     "transport": "50", "insurance": "1200", "budget": "100000",
                                                     "budget_currency": "EUR", "budget_period": "total"}), "My plan")
    db.session.commit()
    c = build(student)
    assert c.finance["state"] == budget_service.COVERED and stage(c, "budget").state == cc.COMPLETED
    assert "budget:gap" not in keys(c)


def test_finance_without_available_budget_stays_unknown(world):
    student = world["student"]
    budget_plan(student, tuition="6000")
    c = build(student)
    assert c.finance["state"] == budget_service.UNKNOWN
    assert c.finance["message"] == cc.INSUFFICIENT_FINANCE and "budget:update" in keys(c)
    assert "%" not in c.finance["label"]


# ---------------------------------------------------------------------------
# Eligibility
# ---------------------------------------------------------------------------
def test_eligibility_reports_concerns_without_guarantees(world):
    student = world["student"]
    academic(student)
    program = world["de"]["program"]
    db.session.add(AdmissionRequirement(university=program.university, program=program, kind="gpa", min_value=3.8,
                                        scale=4, is_demo=False, official_url="https://x.edu/a"))
    db.session.commit()
    save(student, program=program)
    e = build(student).eligibility
    assert e["state"] == cc.ATTENTION and e["label"] == "Potential concerns"
    assert "Data Science Germany" not in e["label"]
    nothing = build(world["other"]).eligibility
    assert nothing["label"] == "Nothing to check yet"


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------
def test_scholarships_are_potential_matches_never_eligible(world):
    student = world["student"]
    prefer(student)
    sch = world["scholarship"]
    sch.country, sch.degree_levels = world["de"]["country"], "Master"
    db.session.commit()
    rows = build(student).scholarships
    assert [r["scholarship"].name for r in rows] == ["Merit Grant"]
    assert "eligible" not in rows[0]["label"].lower() and rows[0]["label"].lower().startswith("potential")
    assert "Germany" in rows[0]["reason"]
    db.session.add(ShortlistItem(student_id=student.id, item_type="scholarship", scholarship_id=sch.id))
    db.session.commit()
    assert build(student).scholarships == []                            # saved ones are not recommended again


def test_programs_match_preferences_with_reasons_and_leave_out_saved_ones(world):
    student = world["student"]
    prefer(student)
    progs = build(student).programs
    assert [p.name for p, _ in progs["programs"]] == ["Data Science Germany"]
    assert all(reason for _, reason in progs["programs"])
    assert progs["universities"][0][0].name == "University of Germany"
    assert "1 program" in progs["universities"][0][1]
    save(student, program=world["de"]["program"])
    assert build(student).programs["programs"] == []


# ---------------------------------------------------------------------------
# Deadline alerts
# ---------------------------------------------------------------------------
def test_alert_groups_are_disjoint(world):
    student = world["student"]
    save(student, program=world["de"]["program"])
    verified(ProgramDeadline(program_id=world["de"]["program"].id, intake="Main round", deadline=today(5)))
    task_service.create(student.id, student, title="Late task", due_date=today(-2))
    task_service.create(student.id, student, title="Month task", due_date=today(20))
    task_service.create(student.id, student, title="Far task", due_date=today(90))
    db.session.commit()
    a = build(student).alerts
    groups = [g for g in ("overdue", "week", "month") if g in a]
    seen = [id(i) for g in groups for i in a[g]]
    assert len(seen) == len(set(seen))
    assert [i.title for i in a["overdue"]] == ["Late task"]
    assert {i.title for i in a["week"]} and {i.title for i in a["month"]} == {"Month task"}


# ---------------------------------------------------------------------------
# Visa and arrival
# ---------------------------------------------------------------------------
def test_visa_readiness_counts_the_checklist_and_never_assumes_approval(visa):  # noqa: F811
    student = visa["student"]
    case = start(visa)
    c = build(student)
    assert c.visa["case"].id == case.id and c.visa["progress"].total >= 1
    assert f"visa:documents:{case.id}" in keys(c)
    assert stage(c, "visa").state == cc.IN_PROGRESS
    assert "approved" not in stage(c, "visa").evidence.lower()
    assert metric(c, "visa").total == c.visa["progress"].total


def test_arrival_preparation_by_area_and_late_tasks(arrival):  # noqa: F811
    student = arrival["student"]
    plan = make_plan(arrival, day=20, university=arrival["uni"])
    c = build(student)
    assert c.arrival["plan"].id == plan.id
    areas = {a["key"] for a in c.arrival["areas"]}
    assert {"documents", "travel"} <= areas
    assert f"arrival:accommodation:{plan.id}" in keys(c)
    step = next(s for s in c.steps if s.key == f"arrival:accommodation:{plan.id}")
    assert step.priority == cc.HIGH and "20 days" in step.reason
    arrival_service.set_done(entry(plan, "Passport"), True)
    db.session.commit()
    c = build(student)
    m = metric(c, "arrival")
    assert m.done == 1 and m.total == len([e for e in c.facts.arrival_entries])


def test_arrival_area_mapping(app):
    class E:
        def __init__(self, link_to=None, checklist="setup"):
            self.link_to, self.checklist = link_to, checklist
    assert cc.arrival_area(E("stays")) == "accommodation"
    assert cc.arrival_area(E("flights")) == "travel"
    assert cc.arrival_area(E(None, "arrival")) == "airport"
    assert cc.arrival_area(E(None, "setup")) is None


# ---------------------------------------------------------------------------
# Progress figures
# ---------------------------------------------------------------------------
def test_progress_figures_are_transparent_counts(world):
    student = world["student"]
    track(student, world["de"]["program"], ApplicationStatus.SUBMITTED)
    track(student, world["it"]["program"], ApplicationStatus.PREPARING)
    upload(student, "passport")
    c = build(student)
    apps, docs = metric(c, "applications"), metric(c, "documents")
    assert (apps.done, apps.total, apps.percent) == (1, 2, 50)
    assert docs.done == 1 and docs.total == len(c.facts.coverage)
    assert all(m.explanation for m in c.metrics)
    journey = metric(c, "journey")
    assert journey.done == sum(s.state == cc.COMPLETED for s in c.stages)


def test_withdrawn_applications_are_left_out_of_the_application_figure(world):
    student = world["student"]
    track(student, world["de"]["program"], ApplicationStatus.WITHDRAWN)
    assert metric(build(student), "applications").percent is None


def test_build_runs_for_students_with_every_kind_of_record(world):
    student = make_user(Role.STUDENT, "full@test.io", "Full Record")
    prefer(student)
    academic(student)
    save(student, program=world["de"]["program"])
    save(student, university=world["it"]["uni"])
    track(student, world["de"]["program"], ApplicationStatus.INTERVIEW, target=today(10))
    budget_plan(student, budget=5000, tuition="6000")
    c = build(student)
    assert c.welcome and c.cards and c.stages and c.metrics
    assert len(keys(c)) == len(set(keys(c)))
