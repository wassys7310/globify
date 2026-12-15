"""Scholarship Intelligence + Scholarship Finder: SQL filters and URL state, funding coverage, verified deadlines,
listed criteria and matching for the signed-in student only, dashboard, shortlist, compare, connections to
programs/universities/countries, global search, admin with verification rules, privacy and performance."""
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import event
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models import (AuditLog, Country, Program, Role, Scholarship, ScholarshipBenefit, ScholarshipDeadline,
                        ScholarshipRequirement, ShortlistItem, StudentNote, StudentProfile, University)
from app.services import catalog, scholarship_hub
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


@pytest.fixture
def sch(site):
    """A university-specific scholarship in Italy (from the core seed)."""
    return Scholarship.query.filter(Scholarship.university_id.isnot(None)).order_by(Scholarship.id).first()


def _verify(obj):
    obj.is_demo, obj.last_verified, obj.official_url = False, date(2026, 9, 1), "https://example.org/source"
    return obj


def _count(**kw):
    return catalog.scholarship_query(catalog.scholarship_filters(MultiDict(kw))).count()


def _page(client, s):
    r = client.get(f"/scholarships/{s.id}")
    assert r.status_code == 200
    return r.get_data(as_text=True)


def _section(html, sid):
    start = html.find(f'id="{sid}-title"')
    assert start != -1, sid
    end = html.find('<section class="hub-section', start)
    return html[start:end if end != -1 else None]


def _text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def _student(email="stu@test.io", **profile):
    user = make_user(Role.STUDENT, email, "Sam Student")
    p = StudentProfile.query.filter_by(user_id=user.id).one()
    for k, v in profile.items():
        setattr(p, k, v)
    db.session.commit()
    return user


# 1-14. Scholarship Finder ---------------------------------------------------------------------
def test_finder_renders(client, site):
    html = client.get("/scholarships/").get_data(as_text=True)
    assert f"{Scholarship.query.count()} scholarships" in html and "Verified deadline" in html


def test_keyword_matches_name_provider_country_and_university(site, sch):
    assert _count(q=sch.name) >= 1
    assert _count(q=sch.university.name) >= 1
    italy = Country.query.filter_by(slug="italy").one()
    assert _count(q="Italy") >= Scholarship.query.filter_by(country_id=italy.id).count()


def test_country_university_program_degree_field_filters(site, sch):
    assert _count(country="italy") == Scholarship.query.join(Country).filter(Country.slug == "italy").count()
    assert _count(university=str(sch.university_id)) == Scholarship.query.filter_by(university_id=sch.university_id).count()
    program = Program.query.filter_by(university_id=sch.university_id).first()
    rows = catalog.scholarship_query(catalog.scholarship_filters(MultiDict({"program": str(program.id)}))).all()
    assert sch in rows and all(s.program_id == program.id or s.university_id == sch.university_id
                               or (s.country_id == sch.country_id and s.university_id is None) for s in rows)
    assert all("Master" in s.degree_level_list for s in
               catalog.scholarship_query(catalog.scholarship_filters(MultiDict({"level": "Master"}))))
    assert _count(field="Engineering") >= 1


def test_type_funding_and_fully_funded_filters(site, sch):
    sch.scholarship_type = "university"
    other = Scholarship.query.filter(Scholarship.id != sch.id).first()
    other.fully_funded = True
    db.session.commit()
    assert _count(type="university") == 1 and _count(fully_funded="1") == 1
    assert _count(funding=sch.funding_type) == Scholarship.query.filter_by(funding_type=sch.funding_type).count()


def test_deadline_filter_uses_verified_deadlines_only(site, sch):
    db.session.add(ScholarshipDeadline(scholarship=sch, round_label="Demo", deadline=date.today() + timedelta(days=10)))
    db.session.commit()
    assert _count(deadline="30") == 0                                     # not verified: never counts
    db.session.add(_verify(ScholarshipDeadline(scholarship=sch, round_label="2027", deadline=date.today() + timedelta(days=20))))
    db.session.commit()
    assert _count(deadline="30") == 1 and _count(deadline="upcoming") == 1
    first = catalog.scholarship_query(catalog.scholarship_filters(MultiDict({"sort": "deadline"}))).first()
    assert first.id == sch.id                                              # soonest verified deadline first


def test_multiple_filters_chips_and_clear(client, site):
    html = client.get("/scholarships/?country=italy&level=Master&verified=1&sort=status").get_data(as_text=True)
    chips = re.findall(r'class="filter-chip" href="([^"]+)"', html)
    assert len(chips) == 3 and all("sort=status" in c for c in chips)
    assert 'href="/scholarships/">Clear all filters' in html


def test_hostile_parameters(client, site):
    html = client.get("/scholarships/?q=%3Cscript%3Ex&type=evil&deadline=7&university=x&program=999999").get_data(as_text=True)
    assert "<script>x" not in html


# 15-22. Detail page ---------------------------------------------------------------------------
def test_every_scholarship_renders_every_section(client, site):
    for s in Scholarship.query.all():
        html = _page(client, s)
        for sid in ("overview", "eligibility", "funding", "deadline", "application", "documents", "source",
                    "programs", "connections"):
            assert f'id="{sid}-title"' in html, (s.name, sid)


def test_unknown_scholarship_404(client, site):
    assert client.get("/scholarships/999999").status_code == 404


def test_funding_coverage_never_overstated(client, sch):
    db.session.add_all([ScholarshipBenefit(scholarship=sch, item="tuition", status="covered"),
                        ScholarshipBenefit(scholarship=sch, item="living", status="partial", detail="up to €700 per month")])
    db.session.commit()
    funding = _text(_section(_page(client, sch), "funding"))
    assert "Tuition Covered" in funding and "Living allowance Partly covered up to €700 per month" in funding
    assert "Accommodation Not specified" in funding and "Fully funded" not in funding


def test_missing_and_verified_deadlines(client, sch):
    html = _page(client, sch)
    assert "Deadline information is not currently available." in _section(html, "deadline")
    db.session.add(_verify(ScholarshipDeadline(scholarship=sch, round_label="2027/28 call", deadline=date(2027, 2, 1))))
    db.session.commit()
    deadline = _text(_section(_page(client, sch), "deadline"))
    assert "2027/28 call" in deadline and "01 Feb 2027" in deadline and "Last verified 01 Sep 2026" in deadline


def test_apply_button_only_with_an_official_application_url(client, sch):
    assert "Apply officially" not in _page(client, sch)
    sch.application_url = "https://example.org/apply"
    db.session.commit()
    assert 'href="https://example.org/apply"' in _page(client, sch).split('class="hub-main"')[0]
    sch.application_url = "javascript:alert(1)"
    db.session.commit()
    assert "javascript:alert" not in _page(client, sch)


def test_demo_label_and_source(client, sch):
    html = _page(client, sch)
    assert "Demo data" in html.split('class="hub-main"')[0] and "Not verified" in _section(html, "source")


# 23-25. Matching ------------------------------------------------------------------------------
@pytest.fixture
def criteria(sch):
    rows = [ScholarshipRequirement(scholarship=sch, kind="nationality", description="Indian\nBrazilian"),
            ScholarshipRequirement(scholarship=sch, kind="english", test="IELTS", min_value=6.5),
            ScholarshipRequirement(scholarship=sch, kind="document", description="Research proposal")]
    db.session.add_all(rows)
    db.session.commit()
    return rows


def test_student_matching_with_explicit_labels(app, sch, criteria):
    # Every listed scope is filled in, so nothing is "missing" (the scholarship lists specific fields).
    _student(nationality="Indian", english_test="IELTS", english_score="7.0", preferred_degree="Master",
             preferred_countries=sch.country.name, preferred_fields=sch.field_list[0])
    c = app.test_client()
    login(c, "stu@test.io")
    html = _page(c, sch)
    match = _text(_section(html, "match"))
    # A listed document can't be checked automatically, so the honest label is "Potential match".
    assert "Potential match" in match and "not a prediction" in match
    eligibility = _text(_section(html, "eligibility"))
    assert "Indian / India Meets listed criterion" in eligibility and "IELTS 7.0 Meets listed criterion" in eligibility
    assert "Research proposal" in _section(html, "documents")
    db.session.delete(criteria[2])                       # only comparable criteria left, all met
    db.session.commit()
    assert "Matches listed criteria" in _text(_section(_page(c, sch), "match"))


def test_below_threshold_needs_review(app, sch, criteria):
    _student(nationality="Indian", english_test="IELTS", english_score="6.0")
    c = app.test_client()
    login(c, "stu@test.io")
    assert "Needs review" in _text(_section(_page(c, sch), "match"))


def test_missing_profile_information_is_not_ineligible(app, sch, criteria):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    match = _text(_section(_page(c, sch), "match"))
    assert "Missing information" in match and "never means you are not eligible" in match


def test_missing_scholarship_criteria(client, sch):
    assert "Structured eligibility criteria are not available." in _section(_page(client, sch), "eligibility")


# 26-28. Shortlist and compare ------------------------------------------------------------------
def test_shortlist_and_duplicates(app, sch):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    assert c.post("/student/shortlist/toggle", json={"type": "scholarship", "id": sch.id}).get_json()["saved"]
    from sqlalchemy.exc import IntegrityError
    db.session.add(ShortlistItem(student_id=ShortlistItem.query.first().student_id, item_type="scholarship",
                                 scholarship_id=sch.id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_compare_is_factual(app, sch, criteria):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    other = Scholarship.query.filter(Scholarship.id != sch.id).first()
    db.session.add(ScholarshipBenefit(scholarship=sch, item="travel", status="covered"))
    db.session.commit()
    html = c.get(f"/student/compare?type=scholarship&ids={sch.id}&ids={other.id}").get_data(as_text=True)
    text = _text(html).lower()
    assert "living allowance" in text and "next verified deadline" in text and "ielts 6.5" in text
    for phrase in ("winner", "best scholarship", "overall score"):
        assert phrase not in text


# 29-32. Connections and search -----------------------------------------------------------------
def test_program_connection_both_ways(client, sch):
    program = Program.query.filter_by(university_id=sch.university_id).first()
    sch.program = program
    db.session.commit()
    assert f'href="/programs/{program.id}"' in _section(_page(client, sch), "programs")
    program_page = client.get(f"/programs/{program.id}").get_data(as_text=True)
    assert sch.name in program_page


def test_university_and_country_connections(client, sch):
    html = _page(client, sch)
    assert f'href="/universities/{sch.university_id}"' in html and f'href="/destinations/{sch.country.slug}"' in html
    assert sch.name in client.get(f"/universities/{sch.university_id}").get_data(as_text=True)
    assert sch.name in client.get(f"/destinations/{sch.country.slug}").get_data(as_text=True)


def test_multi_country_scholarship_has_no_invented_programs(site):
    s = Scholarship.query.filter(Scholarship.country_id.is_(None)).first()
    assert scholarship_hub.related_programs(s) == ([], 0)


def test_global_search_finds_scholarships(client, sch):
    html = client.get("/search?q=" + sch.name.replace(" ", "+") + "&type=scholarship").get_data(as_text=True)
    assert f'href="/scholarships/{sch.id}"' in html


# Dashboard -----------------------------------------------------------------------------------
def test_dashboard_scholarship_panel(app, sch, criteria):
    user = _student()
    db.session.add(ShortlistItem(student_id=user.id, item_type="scholarship", scholarship_id=sch.id))
    db.session.add(_verify(ScholarshipDeadline(scholarship=sch, round_label="Main round", deadline=date.today() + timedelta(days=15))))
    db.session.commit()
    c = app.test_client()
    login(c, "stu@test.io")
    c.get(f"/scholarships/{sch.id}")                                     # recently viewed
    text = _text(c.get("/student/dashboard").get_data(as_text=True))
    assert "Saved scholarships 1" in text and "Main round" in text
    assert "Add your English test" in text and "Recently viewed" in text
    assert "Add your nationality" not in text            # the test profile has a country to compare with
    profile = StudentProfile.query.filter_by(user_id=user.id).one()
    profile.country = None
    db.session.commit()
    assert "Add your nationality" in _text(c.get("/student/dashboard").get_data(as_text=True))


# 33-35. Admin --------------------------------------------------------------------------------
@pytest.fixture
def admin(app, site):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    return c


def test_admin_manages_scholarship_intelligence(admin, sch):
    base = {"name": sch.name, "provider": sch.provider or "X", "status": sch.status, "is_demo": "y",
            "country_id": sch.country_id or 0, "university_id": sch.university_id or 0, "program_id": 0}
    r = admin.post(f"/admin/scholarships/{sch.id}/edit", data={**base, "scholarship_type": "university",
                   "fully_funded": "yes", "application_url": "https://example.org/apply", "intake_info": "September"})
    assert r.status_code == 302
    db.session.refresh(sch)
    assert (sch.scholarship_type, sch.fully_funded, sch.application_url) == ("university", True, "https://example.org/apply")
    assert admin.post("/admin/scholarship_benefits/new", data={"scholarship_id": sch.id, "item": "tuition",
                                                               "status": "covered", "is_demo": "y"}).status_code == 302
    assert admin.post("/admin/scholarship_criteria/new", data={"scholarship_id": sch.id, "kind": "english", "test": "IELTS",
                                                               "min_value": "6.5", "is_demo": "y"}).status_code == 302
    assert admin.post("/admin/scholarship_deadlines/new", data={"scholarship_id": sch.id, "round_label": "R1",
                      "deadline": "2027-03-01", "official_url": "https://example.org/d",
                      "last_verified": date.today().isoformat()}).status_code == 302
    for entity in ("scholarship", "scholarship_benefit", "scholarship_requirement", "scholarship_deadline"):
        assert AuditLog.query.filter_by(entity_type=entity).count() >= 1, entity


@pytest.mark.parametrize("data,message", [
    ({"item": "living", "status": "covered", "detail": "up to €500 per month", "is_demo": "y"}, "is partial coverage"),
    ({"item": "tuition", "status": "covered", "official_url": "https://example.org",
      "last_verified": (date.today() + timedelta(days=1)).isoformat()}, "cannot be in the future"),
    ({"item": "tuition", "status": "covered"}, "Add the official source URL"),
])
def test_funding_verification_rules(admin, sch, data, message):
    r = admin.post("/admin/scholarship_benefits/new", data={"scholarship_id": sch.id, **data})
    assert message in r.get_data(as_text=True) and ScholarshipBenefit.query.count() == 0


def test_criterion_and_url_rules(admin, sch):
    r = admin.post("/admin/scholarship_criteria/new", data={"scholarship_id": sch.id, "kind": "gpa", "min_value": "12",
                                                             "scale": "10", "is_demo": "y"})
    assert "cannot be higher than the scale" in r.get_data(as_text=True)
    r = admin.post(f"/admin/scholarships/{sch.id}/edit", data={"name": sch.name, "status": sch.status, "is_demo": "y",
                   "application_url": "javascript:alert(1)"})
    assert r.status_code == 400 and db.session.get(Scholarship, sch.id).application_url is None


@pytest.mark.parametrize("role", [Role.STUDENT, Role.EXPERT])
def test_non_admins_cannot_modify(app, sch, role):
    make_user(role, "nope@test.io")
    c = app.test_client()
    login(c, "nope@test.io")
    for url in ("/admin/scholarship_benefits", "/admin/scholarship_criteria/new", f"/admin/scholarships/{sch.id}/edit"):
        assert c.get(url).status_code == 403
    assert c.post("/admin/scholarship_benefits/new", data={"scholarship_id": sch.id, "item": "tuition",
                                                           "status": "covered", "is_demo": "y"}).status_code == 403
    assert ScholarshipBenefit.query.count() == 0


# 36-37. Privacy and security --------------------------------------------------------------------
def test_private_data_never_appears(app, client, sch, criteria):
    owner = _student("owner@test.io", nationality="Brazilian", english_test="IELTS", english_score="7.5")
    expert = make_user(Role.EXPERT, "adviser@test.io")
    db.session.add(StudentNote(student_id=owner.id, expert_id=expert.id, body="SECRET-EXPERT-NOTE"))
    db.session.commit()
    _student("other@test.io")
    viewer = app.test_client()
    login(viewer, "other@test.io")
    for c in (client, viewer):
        html = _page(c, sch)
        for secret in ("IELTS 7.5", "SECRET-EXPERT-NOTE", "owner@test.io", "Brazilian Meets"):
            assert secret not in html


def test_compare_not_offered_to_staff(app, sch):
    make_user(Role.EXPERT, "exp@test.io")
    c = app.test_client()
    login(c, "exp@test.io")
    assert "/student/compare" not in _page(c, sch)


# 38. Performance ------------------------------------------------------------------------------
def _queries(client, url):
    n = {"q": 0}

    def count(*_a, **_k):
        n["q"] += 1

    event.listen(db.engine, "before_cursor_execute", count)
    try:
        client.get(url)
    finally:
        event.remove(db.engine, "before_cursor_execute", count)
    return n["q"]


def test_no_n_plus_one(app, client, sch):
    client.get("/scholarships/")
    client.get(f"/scholarships/{sch.id}")
    listing, detail = _queries(client, "/scholarships/"), _queries(client, f"/scholarships/{sch.id}")
    for s in Scholarship.query.limit(12):
        db.session.add(ScholarshipBenefit(scholarship=s, item="tuition", status="covered"))
        db.session.add(_verify(ScholarshipDeadline(scholarship=s, round_label="R", deadline=date.today() + timedelta(days=9))))
    for i in range(8):
        db.session.add(ScholarshipRequirement(scholarship=sch, kind="document", description=f"Doc {i}"))
    db.session.commit()
    assert _queries(client, "/scholarships/") - listing <= 2
    assert _queries(client, f"/scholarships/{sch.id}") - detail <= 2


# 39-46. Existing features ---------------------------------------------------------------------
@pytest.mark.parametrize("url", ["/programs/1", "/universities/1", "/destinations/italy", "/finder/",
                                 "/finder/results?field=Physics", "/programs/", "/login"])
def test_existing_public_features(client, site, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("role,url", [(Role.STUDENT, "/student/dashboard"), (Role.EXPERT, "/expert/dashboard"),
                                      (Role.ADMIN, "/admin/dashboard")])
def test_existing_workspaces(app, site, role, url):
    make_user(role, "who@test.io")
    c = app.test_client()
    login(c, "who@test.io")
    assert c.get(url).status_code == 200


def test_university_model_untouched(site):
    assert University.query.count() > 0
