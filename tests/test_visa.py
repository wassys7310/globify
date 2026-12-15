"""Phase 11: Visa Center rules: nationality-based requirements, financial proof, applications, checklist, dates, data."""
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (AuditLog, CostFigure, Country, Document, VisaCase, VisaCaseDocument, VisaCaseEvent,
                        VisaCategory, VisaDocumentRule, VisaFinancialRule, VisaNationality, VisaPracticeAnswer,
                        VisaQuestion, VisaRoute, VisaRule, VisaStatus)
from app.models.deadline import DeadlineStatus
from app.services import deadlines as dl
from app.services import visa as v
from app.services.visa import VisaError
from app.services.visa_data import load_visa_data
from tests.test_deadlines import world  # noqa: F401  (fixture: Italy, Germany, two students)

URL = "https://visa.example.gov/student"


def add(*rows):
    db.session.add_all(rows)
    db.session.commit()
    return rows[0]


def soon(n):
    return dl.local_today() + timedelta(days=n)


@pytest.fixture
def visa(world):  # noqa: F811
    """Germany with one visa category. Indians and Nepalese have a route; Brazilians are selectable without one."""
    people = {code: VisaNationality(iso_code=code, country_name=name, demonym=demonym, aliases=aliases)
              for code, name, demonym, aliases in (("IN", "India", "Indian", None), ("NP", "Nepal", "Nepalese", "Nepali"),
                                                   ("BR", "Brazil", "Brazilian", None), ("DE", "Germany", "German", None))}
    de = world["de"]["country"]
    cat = VisaCategory(country=de, name="Student visa", official_url=URL)
    db.session.add_all([*people.values(), cat])
    for code in ("IN", "NP"):
        cat.routes.append(VisaRoute(nationality=people[code], visa_needed="required", official_url=URL))
    cat.rules += [
        VisaRule(section="eligibility", title="For everybody", official_url=URL),
        VisaRule(section="eligibility", title="Only Indians", nationality=people["IN"], official_url=URL),
        VisaRule(section="fee", title="General fee", amount=75, currency="EUR", official_url=URL),
        VisaRule(section="fee", title="Nepal fee", amount=80, currency="EUR", nationality=people["NP"], official_url=URL)]
    cat.documents += [
        VisaDocumentRule(document_type="passport", title="Passport", official_url=URL),
        VisaDocumentRule(document_type="other", title="APS certificate", nationality=people["IN"], official_url=URL),
        VisaDocumentRule(document_type="language_test", title="Language certificate", condition="If asked",
                         official_url=URL)]
    cat.finances.append(VisaFinancialRule(minimum_amount=992, currency="EUR", period="month", official_url=URL,
                                          accepted_evidence="Blocked account\n\nScholarship"))
    db.session.commit()
    return {**world, "people": people, "category": cat, "germany": de, "italy": world["it"]["country"]}


def titles(rows):
    return [r.title for r in rows]


def guide(visa, code, **kwargs):
    return v.guide(visa["germany"], visa["people"][code], **kwargs)


def start(visa, code="IN", student="student", **kwargs):
    case = v.create_case(visa[student], visa["germany"], visa["people"][code], **kwargs)
    db.session.commit()
    return case


# ---------------------------------------------------------------------------
# Requirements by nationality, destination, category and level
# ---------------------------------------------------------------------------
def test_each_nationality_gets_its_own_requirements(visa):
    indian, nepalese = guide(visa, "IN"), guide(visa, "NP")
    assert indian.is_ready and nepalese.is_ready
    assert titles(indian.section("eligibility")) == ["For everybody", "Only Indians"]
    assert titles(nepalese.section("eligibility")) == ["For everybody"]
    assert "APS certificate" in titles(indian.documents) and "APS certificate" not in titles(nepalese.documents)
    assert titles(indian.section("fee")) == ["General fee"] and titles(nepalese.section("fee")) == ["Nepal fee"]


def test_nothing_is_assumed_for_an_unrecorded_nationality(visa):
    g = guide(visa, "BR")
    assert g.state == "no_route" and not g.sections and not g.documents and g.finance is None
    assert URL in [url for _, url in g.links]                      # the official page is still offered


def test_states_without_requirements(visa):
    assert v.guide(visa["germany"]).state == "no_nationality"
    assert guide(visa, "DE").state == "own_country"
    assert v.guide(visa["italy"], visa["people"]["IN"]).state == "no_categories"
    add(VisaCategory(country=visa["germany"], name="Language course visa", official_url=URL))
    assert guide(visa, "BR").state == "choose_category"
    assert guide(visa, "IN").category.id == visa["category"].id     # the only one recorded for this nationality
    route = visa["category"].routes[0]
    route.visa_needed = VisaRoute.NOT_REQUIRED
    assert guide(visa, "IN").state == "not_needed" and not guide(visa, "IN").documents
    route.record_status = DeadlineStatus.OUTDATED
    assert guide(visa, "IN").state == "route_outdated" and not guide(visa, "IN").documents
    route.record_status = DeadlineStatus.INACTIVE
    assert guide(visa, "IN").state == "no_route"


def test_a_category_of_another_country_is_ignored(visa):
    other = add(VisaCategory(country=visa["italy"], name="Study visa", official_url=URL))
    assert guide(visa, "IN", category=other).category is None


def test_study_level_selects_rules_and_categories(visa):
    cat = visa["category"]
    cat.documents += [VisaDocumentRule(document_type="transcripts", title="Master records", study_level="Master",
                                       official_url=URL),
                      VisaDocumentRule(document_type="transcripts", title="School records", study_level="Bachelor",
                                       official_url=URL)]
    cat.study_levels = "Bachelor, Master"
    db.session.commit()
    assert "Master records" in titles(guide(visa, "IN", level="Master").documents)
    assert "School records" not in titles(guide(visa, "IN", level="Master").documents)
    assert guide(visa, "IN", level="PhD").category is None


def test_inactive_records_are_hidden(visa):
    visa["category"].rules[0].record_status = DeadlineStatus.INACTIVE
    db.session.commit()
    assert "For everybody" not in titles(guide(visa, "IN").section("eligibility"))


def test_profile_text_is_matched_but_residence_is_never_used(visa):
    assert v.match_nationality(" nepali ").iso_code == "NP" and v.match_nationality("INDIA").iso_code == "IN"
    assert v.match_nationality("Martian") is None and v.match_nationality(None) is None
    assert visa["student"].student_profile.country == "India"
    assert v.profile_nationality(visa["student"].student_profile) is None


# ---------------------------------------------------------------------------
# Trust
# ---------------------------------------------------------------------------
def test_trust_states(visa):
    rule = visa["category"].rules[0]
    assert rule.trust == "unverified" and rule.verification_label == "Awaiting verification"
    rule.last_verified = date.today()
    assert rule.trust == "verified"
    rule.next_review = date.today()
    assert rule.trust == "review"
    rule.record_status = DeadlineStatus.OUTDATED
    assert rule.trust == "outdated"
    counts = guide(visa, "IN").trust_counts
    assert counts["outdated"] == 1 and sum(counts.values()) == len(guide(visa, "IN").records)


# ---------------------------------------------------------------------------
# Financial requirements
# ---------------------------------------------------------------------------
def figure(visa, category, amount, period):
    return add(CostFigure(country_id=visa["germany"].id, category=category, amount=amount, currency="EUR", period=period,
                          source_label="Office", official_url=URL, is_demo=False))


def test_official_minimum_and_estimate_are_separate(visa):
    figure(visa, "living_total", 12000, "year")
    f = guide(visa, "IN").finance
    assert (f.amount, f.currency, f.period_label, f.from_planner) == (992, "EUR", "per month", False)
    assert f.estimate == 1000 and f.estimate_currency == "EUR" and f.estimate_verified is False
    assert f.rule.evidence_list == ["Blocked account", "Scholarship"]


def test_minimum_comes_from_the_planner_when_the_rule_has_none(visa):
    visa["category"].finances[0].minimum_amount = None
    db.session.commit()
    assert guide(visa, "IN").finance.amount is None and guide(visa, "IN").finance.estimate is None
    figure(visa, "proof_of_funds", 950, "month")
    f = guide(visa, "IN").finance
    assert f.amount == 950 and f.from_planner and f.estimate is None     # a minimum is never shown as an estimate


# ---------------------------------------------------------------------------
# Applications, status and history
# ---------------------------------------------------------------------------
def test_create_records_history_and_a_content_free_audit_entry(visa):
    case = start(visa)
    assert case.status == VisaStatus.NOT_STARTED and case.category_id == visa["category"].id
    assert [e.kind for e in case.events] == ["created"]
    entry = AuditLog.query.filter_by(action="visa_case.create").one()
    assert "Germany" not in (entry.note or "")


def test_one_open_application_per_destination(visa):
    case = start(visa)
    with pytest.raises(VisaError):
        v.create_case(visa["student"], visa["germany"], visa["people"]["IN"])
    start(visa, student="other")
    db.session.add(VisaCase(student_id=visa["student"].id, country=visa["germany"], nationality=visa["people"]["IN"]))
    with pytest.raises(IntegrityError):                              # the database refuses a double click as well
        db.session.commit()
    db.session.rollback()
    v.update_case(case, {"status": VisaStatus.WITHDRAWN})
    db.session.commit()
    second = start(visa)
    with pytest.raises(VisaError):
        v.update_case(case, {"status": VisaStatus.PREPARING})
    assert second.is_open


def test_own_country_and_foreign_category_are_refused(visa):
    with pytest.raises(VisaError):
        start(visa, "DE")
    other = add(VisaCategory(country=visa["italy"], name="Study visa", official_url=URL))
    with pytest.raises(VisaError):
        start(visa, category=other)


def test_all_requested_statuses_exist():
    assert list(VisaStatus.LABELS.values()) == [
        "Not started", "Preparing documents", "Documents ready", "Appointment pending", "Appointment booked",
        "Application submitted", "Processing", "Additional documents requested", "Approved", "Rejected", "Withdrawn"]


def test_status_updates_fill_dates_and_keep_history(visa):
    case, today = start(visa), dl.local_today()
    assert v.update_case(case, {"status": VisaStatus.SUBMITTED, "notes": "my secret"}) == 3
    assert case.submitted_on == today
    db.session.commit()
    change = VisaCaseEvent.query.filter_by(case_id=case.id, kind="status").one()
    assert (change.old_value, change.new_value) == ("Not started", "Application submitted")
    assert not any("secret" in f"{e.label}{e.old_value}{e.new_value}" for e in case.events)
    assert v.update_case(case, {"status": VisaStatus.SUBMITTED, "submitted_on": today, "notes": "my secret"}) == 0
    v.update_case(case, {"status": VisaStatus.APPROVED, "submitted_on": today})
    assert case.decided_on == today and not case.is_open
    with pytest.raises(VisaError):
        v.update_case(case, {"status": "granted"})


def test_stage_line(visa):
    case = start(visa)
    case.status = VisaStatus.APPOINTMENT_BOOKED
    states = {key: state for key, _, state in v.stage_states(case)}
    assert states["ready"] == "done" and states["appointment_booked"] == "current" and states["processing"] == "todo"
    case.status = VisaStatus.MORE_DOCUMENTS
    assert v.stage_states(case)[-1][2] == "current"


def test_changing_the_nationality_changes_the_requirements(visa):
    case = start(visa)
    v.change_selection(case, visa["people"]["NP"], case.category, None)
    db.session.commit()
    assert "APS certificate" not in titles(v.case_guide(case).documents)
    assert any(e.label == "Nationality changed" for e in case.events)


# ---------------------------------------------------------------------------
# Checklist
# ---------------------------------------------------------------------------
def entries_of(case):
    return v.checklist(case, v.case_guide(case))


def tick(case, title, status="prepared", **extra):
    entry = next(e for e in entries_of(case) if e.title == title)
    v.save_document(case, entry, {"status": status, **extra})
    db.session.commit()


def test_progress_counts_only_unconditional_requirements(visa):
    case = start(visa)
    p = v.progress(entries_of(case))
    assert (p.total, p.done, p.percent) == (2, 0, 0) and titles(p.missing) == ["Passport", "APS certificate"]
    tick(case, "Passport", expires_on=soon(400), notes="In the drawer")
    tick(case, "Passport", "approved")
    p = v.progress(entries_of(case))
    assert (p.done, p.percent) == (1, 50) and VisaCaseDocument.query.count() == 1


def test_own_documents_and_common_items(visa):
    case = start(visa)
    v.add_document(case, "Cover  letter", "other")
    with pytest.raises(VisaError):
        v.add_document(case, "cover letter", "other")
    added = v.add_common_documents(case, v.case_guide(case))
    db.session.commit()
    assert added == 10                                                # 12 types, passport and language are listed
    assert v.add_common_documents(case, v.case_guide(case)) == 0
    assert next(e for e in entries_of(case) if e.title == "Cover letter").is_personal


def test_a_row_from_an_earlier_selection_is_kept_but_not_counted(visa):
    case = start(visa)
    tick(case, "APS certificate")
    v.change_selection(case, visa["people"]["NP"], case.category, None)
    db.session.commit()
    old = next(e for e in entries_of(case) if e.title == "APS certificate")
    assert old.unlisted and not old.counts and v.progress(entries_of(case)).total == 1


def test_only_own_files_can_be_linked(visa):
    case = start(visa)
    foreign = add(Document(student_id=visa["other"].id, title="Olga's passport", category="passport",
                           original_filename="p.pdf", stored_filename="x.pdf", mime_type="application/pdf", size_bytes=1))
    with pytest.raises(VisaError):
        tick(case, "Passport", document_id=foreign.id)


def test_passport_note(visa):
    case = start(visa)
    assert v.passport_note(entries_of(case), case) is None
    for days, text in ((-1, "has passed"), (100, "within a year")):
        tick(case, "Passport", expires_on=soon(days))
        assert text in v.passport_note(entries_of(case), case)
    case.arrival_deadline = soon(120)
    assert "before your recorded arrival" in v.passport_note(entries_of(case), case)


# ---------------------------------------------------------------------------
# Deadline Center
# ---------------------------------------------------------------------------
def test_visa_dates_reach_the_deadline_center_once(visa):
    case = start(visa)
    v.update_case(case, {"status": VisaStatus.APPOINTMENT_BOOKED, "appointment_date": soon(10), "target_date": soon(20),
                         "documents_due": soon(5), "arrival_deadline": soon(90)})
    tick(case, "Passport", expires_on=soon(200))
    v.add_document(case, "Travel insurance", "insurance", soon(300))
    db.session.commit()
    items = [i for i in dl.student_items(visa["student"]) if i.is_visa]
    assert sorted(i.date for i in items) == [soon(n) for n in (5, 10, 20, 90, 200, 300)]
    assert len({i.key for i in items}) == len(items)
    assert not [i for i in dl.student_items(visa["other"]) if i.is_visa]
    upcoming, appointment = v.next_dates(v.important_dates(visa["student"], case))
    assert upcoming.date == soon(5) and appointment.date == soon(10)


def test_dashboard_summary(visa):
    assert v.dashboard_summary(visa["student"]) is None
    case = start(visa)
    v.update_case(case, {"appointment_date": soon(3)})
    db.session.commit()
    s = v.dashboard_summary(visa["student"])
    assert s["case"].id == case.id and s["appointment"].date == soon(3) and len(s["progress"].missing) == 2


# ---------------------------------------------------------------------------
# Interview practice
# ---------------------------------------------------------------------------
def test_questions_by_destination_and_private_answers(visa):
    general = add(VisaQuestion(topic="purpose", question="Why?"),
                  VisaQuestion(topic="purpose", question="Why Germany?", country=visa["germany"]),
                  VisaQuestion(topic="purpose", question="Hidden?", is_published=False))
    assert [q.question for q in v.questions(visa["italy"])[0][1]] == ["Why?"]
    assert [q.question for q in v.questions(visa["germany"])[0][1]] == ["Why Germany?", "Why?"]
    for text in ("First", "Second"):
        v.save_answer(visa["student"], general, text)
        db.session.commit()
    assert VisaPracticeAnswer.query.one().answer == "Second" and v.answers_of(visa["other"]) == {}
    v.save_answer(visa["student"], general, " ")
    assert VisaPracticeAnswer.query.count() == 0


# ---------------------------------------------------------------------------
# Relationships and constraints
# ---------------------------------------------------------------------------
def test_deleting_a_case_removes_its_rows_and_nothing_else(visa):
    case = start(visa)
    tick(case, "Passport")
    v.delete_case(case, visa["student"])
    db.session.commit()
    assert VisaCase.query.count() == VisaCaseDocument.query.count() == VisaCaseEvent.query.count() == 0
    assert VisaDocumentRule.query.count() == 3


def test_deleting_a_category_keeps_the_students_work(visa):
    case = start(visa)
    tick(case, "Passport")
    db.session.delete(visa["category"])
    db.session.commit()
    db.session.expire_all()
    assert case.category is None and case.documents[0].title == "Passport" and case.documents[0].rule_id is None
    assert VisaRule.query.count() == VisaRoute.query.count() == 0


@pytest.mark.parametrize("row", [
    lambda x: VisaRoute(category_id=x["category"].id, nationality_id=x["people"]["IN"].id),
    lambda x: VisaCategory(country_id=x["germany"].id, name="Student visa"),
    lambda x: VisaNationality(iso_code="IN", country_name="Other", demonym="Other"),
    lambda x: VisaRule(category_id=x["category"].id, section="fee", title="Bad", amount=-1),
])
def test_database_refuses_duplicates_and_bad_amounts(visa, row):
    db.session.add(row(visa))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


# ---------------------------------------------------------------------------
# Starter data
# ---------------------------------------------------------------------------
@pytest.fixture
def loaded(app):
    add(Country(name="Germany", slug="germany", iso_code="DE"),
        Country(name="United Kingdom", slug="united-kingdom", iso_code="GB"))
    added = load_visa_data()
    db.session.commit()
    return added


def test_starter_data_is_sourced_and_never_verified(loaded):
    assert loaded["nationalities"] > 190 and loaded["questions"] and loaded["records"]
    for model in (VisaCategory, VisaRoute, VisaRule, VisaDocumentRule, VisaFinancialRule):
        assert model.query.count()
        for row in model.query:
            assert row.official_url.startswith("https://") and row.source_label and row.admin_notes
            assert row.trust == "unverified", row.name
    assert all(r.minimum_amount is None for r in VisaFinancialRule.query)


def test_starter_data_fits_the_admin_choices(loaded):
    from app.models.visa import VISA_DOCUMENT_TYPES
    assert {r.section for r in VisaRule.query} <= set(VisaRule.SECTIONS)
    assert {r.document_type for r in VisaDocumentRule.query} <= set(VISA_DOCUMENT_TYPES)
    assert {q.topic for q in VisaQuestion.query} == set(VisaQuestion.TOPICS)
    assert {r.visa_needed for r in VisaRoute.query} <= set(VisaRoute.NEEDS)


def test_starter_data_differs_between_indian_and_nepalese_students(loaded):
    germany = Country.query.filter_by(slug="germany").one()
    docs = {code: set(titles(v.guide(germany, VisaNationality.query.filter_by(iso_code=code).one()).documents))
            for code in ("IN", "NP")}
    assert "APS certificate" in docs["IN"] - docs["NP"] and "Citizenship certificate" in docs["NP"] - docs["IN"]


def test_loading_again_changes_nothing(loaded):
    rule = VisaRule.query.first()
    rule.title = "Edited by an administrator"
    db.session.commit()
    assert load_visa_data() == {"nationalities": 0, "questions": 0, "records": 0}
    assert db.session.get(VisaRule, rule.id).title == "Edited by an administrator"
