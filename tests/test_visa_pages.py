"""Phase 11: Visa Center pages, ownership, admin management, source verification and integration."""
import re
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (AuditLog, Role, VisaCase, VisaCaseDocument, VisaCategory, VisaDocumentRule, VisaFinancialRule,
                        VisaNationality, VisaPracticeAnswer, VisaQuestion, VisaRoute, VisaRule)
from app.models.deadline import DeadlineStatus
from tests.conftest import login, make_user
from tests.test_deadlines import world  # noqa: F401  (fixture)
from tests.test_visa import URL, add, soon, start, visa  # noqa: F401  (visa is a fixture)

BASE = "/student/visa"
TODAY = date.today()


@pytest.fixture
def student(client, visa):  # noqa: F811
    login(client, "sam@test.io")
    return client


@pytest.fixture
def admin(client, visa):  # noqa: F811
    make_user(Role.ADMIN, "admin@test.io", "Ada Admin")
    login(client, "admin@test.io")
    return client


def page(client, path, status=200):
    response = client.get(path)
    assert response.status_code == status, (path, response.status_code)
    return response.get_data(as_text=True)


def post(client, path, data=None, status=302):
    response = client.post(path, data=data or {})
    assert response.status_code == status, (path, response.status_code)
    return response


# ---------------------------------------------------------------------------
# Access and ownership
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", [BASE, f"{BASE}/requirements", f"{BASE}/interview"])
def test_pages_need_a_student_account(client, visa, path):  # noqa: F811
    response = client.get(path)
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    make_user(Role.EXPERT, "eva@test.io")
    login(client, "eva@test.io")
    assert client.get(path).status_code == 403


def test_another_students_application_does_not_exist(student, visa):  # noqa: F811
    case = start(visa, student="other")
    case.notes = "Olga's private note"
    db.session.commit()
    rule = visa["category"].documents[0].id
    root = f"{BASE}/cases/{case.id}"
    for path in (root, f"{root}/documents", f"{BASE}?case={case.id}", f"{BASE}/requirements?case={case.id}",
                 f"{BASE}/interview?case={case.id}"):
        page(student, path, 404)
    for path in (root, f"{root}/details", f"{root}/delete", f"{root}/documents/rule-{rule}", f"{root}/documents/add",
                 f"{root}/documents/common", f"{root}/documents/rule-{rule}/delete"):
        post(student, path, {"status": "approved"}, 404)
    assert db.session.get(VisaCase, case.id).status == "not_started"
    assert "Olga" not in page(student, BASE)


def test_administrators_never_see_a_students_case(admin, visa):  # noqa: F811
    case = start(visa)
    case.notes = "Sam's private note"
    db.session.commit()
    for path in ("/admin/visa", "/admin/visa?view=coverage", "/admin/audit-log",
                 f"/admin/visa/preview?country={visa['germany'].id}&nationality={visa['people']['IN'].id}"):
        response = admin.get(path)
        assert "private note" not in response.get_data(as_text=True)
    assert admin.get(f"{BASE}/cases/{case.id}").status_code == 403


def test_posts_need_a_csrf_token(app, student, visa):  # noqa: F811
    app.config["WTF_CSRF_ENABLED"] = True
    post(student, f"{BASE}/cases", {"country": visa["germany"].id, "nationality": visa["people"]["IN"].id}, 400)
    assert VisaCase.query.count() == 0


def test_every_student_form_carries_a_csrf_token(app, student, visa):  # noqa: F811
    app.config["WTF_CSRF_ENABLED"] = True
    case = start(visa)
    add(VisaQuestion(topic="general", question="Why?"))
    for path in (BASE, f"{BASE}/cases/{case.id}", f"{BASE}/cases/{case.id}/documents", f"{BASE}/interview"):
        forms = re.findall(r'<form[^>]*method="post".*?</form>', page(student, path), re.S | re.I)
        assert forms and all("csrf_token" in f for f in forms), path


# ---------------------------------------------------------------------------
# Requirements
# ---------------------------------------------------------------------------
def requirements(client, visa, code, country="germany"):  # noqa: F811
    return page(client, f"{BASE}/requirements?country={visa[country].id}&nationality={visa['people'][code].id}")


def test_requirements_differ_by_nationality(student, visa):  # noqa: F811
    indian, nepalese = requirements(student, visa, "IN"), requirements(student, visa, "NP")
    assert "APS certificate" in indian and "APS certificate" not in nepalese
    assert "Awaiting verification" in indian and URL in indian
    assert "APS certificate" not in requirements(student, visa, "BR")


def test_requirements_filter_by_destination_and_bad_arguments(student, visa):  # noqa: F811
    assert "APS certificate" not in requirements(student, visa, "IN", "italy")
    for query in ("country=abc&nationality=-1", "country=999999", "country=&nationality=", "country=1&category=x&level=Z"):
        page(student, f"{BASE}/requirements?{query}")


def test_outdated_text_is_not_shown(student, visa):  # noqa: F811
    rule = visa["category"].rules[1]
    rule.detail, rule.record_status = "An old statement", DeadlineStatus.OUTDATED
    db.session.commit()
    assert "An old statement" not in requirements(student, visa, "IN")


def test_admin_notes_never_reach_students(student, visa):  # noqa: F811
    for row in (visa["category"], *visa["category"].rules, *visa["category"].documents, *visa["category"].finances):
        row.admin_notes = "INTERNAL-NOTE"
    db.session.commit()
    start(visa)
    for path in (BASE, f"{BASE}/requirements"):
        assert "INTERNAL-NOTE" not in page(student, path)


def test_financial_section_separates_minimum_and_estimate(student, visa):  # noqa: F811
    html = requirements(student, visa, "IN")
    assert "992" in html and "Blocked account" in html
    assert "stimated living" in html and "minimum" in html.lower()


def test_recorded_text_is_escaped(student, visa):  # noqa: F811
    visa["category"].rules[0].title = "<script>alert(1)</script>"
    db.session.commit()
    html = requirements(student, visa, "IN")
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
def test_start_track_and_delete(student, visa):  # noqa: F811
    data = {"country": visa["germany"].id, "nationality": visa["people"]["IN"].id, "level": "Master"}
    post(student, f"{BASE}/cases", data)
    case = VisaCase.query.one()
    assert (case.student_id, case.study_level) == (visa["student"].id, "Master")
    post(student, f"{BASE}/cases", data)
    assert VisaCase.query.count() == 1
    html = page(student, BASE)
    assert "Germany" in html and "Indian" in html and "Not started" in html
    root = f"{BASE}/cases/{case.id}"
    post(student, root, {"status": "appointment_booked"}, 400)                 # a booked appointment needs a date
    post(student, root, {"status": "appointment_booked", "appointment_date": soon(9).isoformat(),
                         "appointment_time": "10:30", "appointment_place": "New Delhi", "notes": "Bring copies"})
    html = page(student, root)
    assert "New Delhi" in html and "Bring copies" in html and "Status changed" in html
    post(student, f"{root}/delete")
    assert VisaCase.query.count() == 0


@pytest.mark.parametrize("bad", [
    {"status": "granted"}, {"status": "preparing", "target_date": "2099-01-01"},
    {"status": "submitted", "submitted_on": "tomorrow"}, {"status": "preparing", "appointment_time": "10:00"},
    {"status": "submitted", "submitted_on": (TODAY + timedelta(days=9)).isoformat()},
    {"status": "preparing", "notes": "x" * 4001},
])
def test_invalid_tracker_input_is_refused(student, visa, bad):  # noqa: F811
    case = start(visa)
    post(student, f"{BASE}/cases/{case.id}", bad, 400)
    db.session.expire_all()
    assert case.status == "not_started" and len(case.events) == 1


@pytest.mark.parametrize("change", [{"country": 99999}, {"country": ""}, {"nationality": ""}, {"nationality": "x"},
                                    {"level": "Kindergarten"}])
def test_invalid_start_is_refused(student, visa, change):  # noqa: F811
    post(student, f"{BASE}/cases", {"country": visa["germany"].id, "nationality": visa["people"]["IN"].id, **change})
    assert VisaCase.query.count() == 0


def test_changing_the_details(student, visa):  # noqa: F811
    case = start(visa)
    post(student, f"{BASE}/cases/{case.id}/details",
         {"nationality": visa["people"]["NP"].id, "category": visa["category"].id, "level": ""})
    assert "APS certificate" not in page(student, f"{BASE}/cases/{case.id}/documents")


# ---------------------------------------------------------------------------
# Checklist
# ---------------------------------------------------------------------------
def test_checklist_operations(student, visa):  # noqa: F811
    case = start(visa)
    root, rule = f"{BASE}/cases/{case.id}/documents", visa["category"].documents[0]
    post(student, f"{root}/rule-{rule.id}", {"status": "prepared", "expires_on": soon(500).isoformat(), "notes": "Copy made"})
    post(student, f"{root}/rule-{rule.id}", {"status": "submitted"})            # the quick button keeps the rest
    row = VisaCaseDocument.query.one()
    assert (row.status, row.notes, row.expires_on) == ("submitted", "Copy made", soon(500))
    post(student, f"{root}/rule-{rule.id}", {"status": "stamped"})
    post(student, f"{root}/rule-{rule.id}", {"status": "prepared", "document_id": "12345"})
    assert VisaCaseDocument.query.one().status == "submitted"
    post(student, f"{root}/add", {"title": "Cover letter", "document_type": "other"})
    own = VisaCaseDocument.query.filter_by(title="Cover letter").one()
    post(student, f"{root}/rule-{rule.id}/delete", status=400)                  # an official requirement stays
    post(student, f"{root}/row-{own.id}/delete")
    post(student, f"{root}/row-{own.id}", {"status": "prepared"}, 404)
    post(student, f"{root}/common")
    html = page(student, root)
    assert "Copy made" in html and "not an official requirement" in html


# ---------------------------------------------------------------------------
# Interview, dashboard, Deadline Center
# ---------------------------------------------------------------------------
def test_interview_practice(student, visa):  # noqa: F811
    q = add(VisaQuestion(topic="funding", question="Who pays?", guidance="Say who."))
    hidden = add(VisaQuestion(topic="funding", question="Secret?", is_published=False))
    html = page(student, f"{BASE}/interview")
    assert "Who pays?" in html and "Secret?" not in html
    assert "Tell the truth" in html and "does not guarantee a visa" in html
    post(student, f"{BASE}/interview/{q.id}", {"answer": "My parents"})
    assert "My parents" in page(student, f"{BASE}/interview")
    post(student, f"{BASE}/interview/{q.id}", {"answer": "x" * 5001})
    assert VisaPracticeAnswer.query.one().answer == "My parents"
    post(student, f"{BASE}/interview/{hidden.id}", {"answer": "?"}, 404)


def test_dashboard_card_and_deadline_center(student, visa):  # noqa: F811
    assert BASE in page(student, "/student/dashboard")
    case = start(visa)
    case.appointment_date = soon(6)
    db.session.commit()
    html = page(student, "/student/dashboard")
    assert "Visa Center" in html and "Germany" in html and f"{soon(6):%d %b %Y}" in html
    html = page(student, "/student/deadlines")
    assert f"{soon(6):%d %b %Y}" in html and "ppointment" in html


def test_country_page_links_to_the_requirements(client, visa):  # noqa: F811
    assert f"{BASE}/requirements?country={visa['germany'].id}" in page(client, "/destinations/germany")


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------
KEYS = ["visa_nationalities", "visa_categories", "visa_routes", "visa_rules", "visa_documents", "visa_finances",
        "visa_questions"]


@pytest.mark.parametrize("path", ["/admin/visa", "/admin/visa/preview", *[f"/admin/{k}" for k in KEYS],
                                  *[f"/admin/{k}/new" for k in KEYS]])
def test_admin_pages_need_an_administrator(student, path):
    assert student.get(path).status_code == 403


@pytest.mark.parametrize("who", ["student", "expert"])
def test_only_administrators_can_change_visa_records(client, visa, who):  # noqa: F811
    make_user(Role.EXPERT, "eva@test.io")
    login(client, "sam@test.io" if who == "student" else "eva@test.io")
    rule = visa["category"].rules[0].id
    for path in (f"/admin/visa_rules/{rule}/verify", f"/admin/visa_rules/{rule}/delete", f"/admin/visa_rules/{rule}/edit",
                 f"/admin/visa/visa_rules/{rule}/status", "/admin/visa_rules/new"):
        post(client, path, {"status": "outdated"}, 403)
    assert db.session.get(VisaRule, rule).trust == "unverified"


def test_admin_screens_open(admin, visa):  # noqa: F811
    add(VisaQuestion(topic="general", question="Why?"))
    for key in KEYS:
        assert f"/admin/{key}/new" in page(admin, f"/admin/{key}")
        page(admin, f"/admin/{key}/new")
    cat = visa["category"]
    for key, row in (("visa_nationalities", visa["people"]["IN"]), ("visa_categories", cat), ("visa_routes", cat.routes[0]),
                     ("visa_rules", cat.rules[0]), ("visa_documents", cat.documents[0]), ("visa_finances", cat.finances[0])):
        page(admin, f"/admin/{key}/{row.id}/edit")
    for view in ("unverified", "review", "outdated", "verified", "inactive", "coverage", "nonsense"):
        page(admin, f"/admin/visa?view={view}")
    for query in ("trust=verified", "trust=unverified", "nationality=all", f"nationality={visa['people']['IN'].id}",
                  f"country={visa['germany'].id}", "q=fee", "section=fee"):
        page(admin, f"/admin/visa_rules?{query}")


SOURCE = {"source_label": "Office", "official_url": URL, "record_status": "active"}


def test_admin_builds_a_new_combination(admin, visa):  # noqa: F811
    it, brazil = visa["italy"].id, visa["people"]["BR"].id
    post(admin, "/admin/visa_nationalities/new", {"iso_code": "lk", "country_name": "Sri Lanka", "demonym": "Sri Lankan",
                                                  "is_active": "y"})
    assert VisaNationality.query.filter_by(iso_code="LK").one().is_active
    post(admin, "/admin/visa_categories/new", {"country_id": it, "name": "Study visa (D)", "study_levels": "Master", **SOURCE})
    cat = VisaCategory.query.filter_by(country_id=it).one()
    post(admin, "/admin/visa_routes/new", {"category_id": cat.id, "nationality_id": brazil, "visa_needed": "required", **SOURCE})
    scope = {"category_id": cat.id, "nationality_id": brazil, "study_level": "", "sort_order": 10, **SOURCE}
    post(admin, "/admin/visa_rules/new", {**scope, "section": "processing", "title": "Four weeks"})
    post(admin, "/admin/visa_rules/new", {**scope, "section": "fee", "title": "Fee", "amount": "50", "currency": "eur"})
    post(admin, "/admin/visa_documents/new", {**scope, "document_type": "passport", "title": "Passport copy", "is_required": "y"})
    post(admin, "/admin/visa_finances/new", {**scope, "minimum_amount": "500", "currency": "EUR", "period": "month"})
    assert VisaRule.query.filter_by(title="Fee").one().currency == "EUR"
    html = page(admin, f"/admin/visa/preview?country={it}&nationality={brazil}")
    for text in ("Four weeks", "Passport copy", "500", "Awaiting verification"):
        assert text in html
    assert "Four weeks" not in page(admin, f"/admin/visa/preview?country={it}&nationality={visa['people']['NP'].id}")


def rule_form(rule, **changes):
    data = {"category_id": rule.category_id, "nationality_id": rule.nationality_id or 0, "study_level": "",
            "section": rule.section, "title": rule.title, "detail": rule.detail or "", "sort_order": rule.sort_order,
            "amount": "" if rule.amount is None else rule.amount, "currency": rule.currency or "",
            "official_url": rule.official_url or "", "record_status": rule.record_status, "source_label": "",
            "last_verified": rule.last_verified.isoformat() if rule.last_verified else "", "next_review": "",
            "admin_notes": ""}
    return {**data, **changes}


@pytest.mark.parametrize("change", [
    {"title": ""}, {"official_url": ""}, {"official_url": "javascript:alert(1)"}, {"section": "horoscope"},
    {"last_verified": (TODAY + timedelta(days=2)).isoformat()}, {"amount": "10", "currency": "EUR"},
    {"category_id": 9999}, {"nationality_id": 9999}, {"record_status": "verified"},
    {"last_verified": TODAY.isoformat(), "next_review": TODAY.isoformat()},
])
def test_invalid_rules_are_refused(admin, visa, change):  # noqa: F811
    before = VisaRule.query.count()
    data = {**rule_form(visa["category"].rules[0]), "title": "New one", **change}
    response = admin.post("/admin/visa_rules/new", data=data)
    assert response.status_code != 302 and VisaRule.query.count() == before


def test_duplicates_are_refused_even_for_all_applicants(admin, visa):  # noqa: F811
    cat, people = visa["category"], visa["people"]
    admin.post("/admin/visa_rules/new", data=rule_form(cat.rules[0]))
    admin.post("/admin/visa_documents/new", data={"category_id": cat.id, "nationality_id": 0, "study_level": "",
                                                  "sort_order": 1, "document_type": "passport", "title": "Passport", **SOURCE})
    admin.post("/admin/visa_finances/new", data={"category_id": cat.id, "nationality_id": 0, "study_level": "",
                                                 "sort_order": 1, **SOURCE})
    admin.post("/admin/visa_routes/new", data={"category_id": cat.id, "nationality_id": people["IN"].id,
                                               "visa_needed": "required", **SOURCE})
    admin.post("/admin/visa_routes/new", data={"category_id": cat.id, "nationality_id": people["DE"].id,
                                               "visa_needed": "required", **SOURCE})      # its own country
    admin.post("/admin/visa_categories/new", data={"country_id": visa["germany"].id, "name": "student VISA", **SOURCE})
    assert [m.query.count() for m in (VisaRule, VisaDocumentRule, VisaFinancialRule, VisaRoute, VisaCategory)] == [4, 3, 1, 2, 1]


# ---------------------------------------------------------------------------
# Source verification
# ---------------------------------------------------------------------------
def test_nothing_is_verified_by_saving(admin, visa):  # noqa: F811
    rule = visa["category"].rules[0]
    post(admin, f"/admin/visa_rules/{rule.id}/edit", rule_form(rule, detail="New text"))
    assert db.session.get(VisaRule, rule.id).trust == "unverified"


def test_verify_and_change_need_a_new_check(admin, visa):  # noqa: F811
    rule = visa["category"].rules[0]
    post(admin, f"/admin/visa_rules/{rule.id}/verify")
    db.session.expire_all()
    assert rule.trust == "verified" and rule.last_verified == TODAY and rule.next_review > TODAY
    rule.last_verified = TODAY - timedelta(days=30)
    db.session.commit()
    path = f"/admin/visa_rules/{rule.id}/edit"
    assert admin.post(path, data=rule_form(rule, detail="Changed")).status_code != 302
    post(admin, path, rule_form(rule, admin_notes="Only a note"))                 # not checked content
    post(admin, path, rule_form(rule, detail="Changed", last_verified=""))
    db.session.expire_all()
    assert rule.detail == "Changed" and rule.trust == "unverified"


def test_a_record_without_a_source_cannot_be_verified(admin, visa):  # noqa: F811
    rule = add(VisaRule(category=visa["category"], section="after", title="No source"))
    admin.post(f"/admin/visa_rules/{rule.id}/verify")
    db.session.expire_all()
    assert rule.last_verified is None


def test_mark_outdated_and_revive(admin, visa):  # noqa: F811
    rule = visa["category"].rules[0]
    path = f"/admin/visa/visa_rules/{rule.id}/status"
    post(admin, path, {"status": "outdated"})
    db.session.expire_all()
    assert rule.is_outdated and AuditLog.query.filter_by(entity_type="visa_rule").count()
    assert "For everybody" in page(admin, "/admin/visa?view=outdated")
    post(admin, path, {"status": "active"})                                       # only a new check revives it
    db.session.expire_all()
    assert rule.is_outdated
    post(admin, f"/admin/visa_rules/{rule.id}/verify")
    db.session.expire_all()
    assert rule.trust == "verified"
    post(admin, path, {"status": "nonsense"})
    post(admin, f"/admin/visa/users/{rule.id}/status", {"status": "outdated"}, 404)
    post(admin, "/admin/visa/visa_rules/9999/status", {"status": "outdated"}, 404)


def test_a_category_in_use_is_not_deleted_by_accident(admin, visa):  # noqa: F811
    start(visa)
    admin.post(f"/admin/visa_categories/{visa['category'].id}/delete")
    admin.post(f"/admin/visa_nationalities/{visa['people']['IN'].id}/delete")
    assert VisaCategory.query.count() == 1 and VisaNationality.query.filter_by(iso_code="IN").count() == 1
