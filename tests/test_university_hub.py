"""University Intelligence Hub: derived facts, structured and separately verified requirements, deadlines and
information, requirement comparison for the signed-in student only, shortlist/compare/country/Finder/search
integration, admin management with verification rules, privacy and performance."""
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import (AdmissionRequirement, Application, AuditLog, Program, ProgramDeadline, Role, Scholarship,
                        ShortlistItem, StudentNote, StudentProfile, University, UniversityInfo)
from app.services import requirements as req, university_hub
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


@pytest.fixture
def polimi(site):
    return University.query.filter_by(short_name="PoliMi").one()


def _page(client, uni):
    response = client.get(f"/universities/{uni.id}")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _section(html, sid):
    start = html.find(f'id="{sid}-title"')
    assert start != -1, sid
    end = html.find('<section class="hub-section', start)
    return html[start:end if end != -1 else None]


def _text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def _verified(**kw):
    return dict(is_demo=False, last_verified=date(2026, 9, 1), official_url="https://example.org/source", **kw)


def _student(email="stu@test.io", **profile):
    user = make_user(Role.STUDENT, email, "Sam Student")
    p = StudentProfile.query.filter_by(user_id=user.id).one()
    for k, v in profile.items():
        setattr(p, k, v)
    db.session.commit()
    return user


# 1-5 ------------------------------------------------------------------------------------------
def test_every_university_renders_all_sections(client, site):
    for uni in University.query.all():
        html = _page(client, uni)
        for sid in ("facts", "overview", "programs", "costs", "requirements", "intakes", "apply", "scholarships",
                    "student-life", "international", "resources", "country", "related"):
            assert f'id="{sid}-title"' in html, (uni.name, sid)


def test_unknown_university_is_404(client, site):
    assert client.get("/universities/999999").status_code == 404


def test_country_relationship_and_link(client, polimi):
    html = _page(client, polimi)
    assert f'href="/destinations/{polimi.country.slug}"' in html
    assert "Milan, Italy" in html and "Studying in Italy" in html


def test_programs_listed_and_counted_from_the_database(client, polimi):
    data = university_hub.summary(polimi)
    expected = Program.query.filter_by(university_id=polimi.id).count()
    assert data["counts"]["programs"] == expected
    assert data["counts"]["fields"] == len({p.field for p in polimi.programs})
    assert all(p.university_id == polimi.id for p in data["programs"])
    assert f"{expected} program" in _page(client, polimi).split('class="hub-main"')[0]


# 6-7 ------------------------------------------------------------------------------------------
def test_scholarships_are_this_universitys_or_its_countrys(polimi):
    data = university_hub.summary(polimi)
    assert all(s.university_id == polimi.id for s in data["own_scholarships"])
    assert all(s.country_id == polimi.country_id and s.university_id is None for s in data["country_scholarships"])
    assert data["own_scholarships"] or data["country_scholarships"]


def test_official_links_are_grouped_and_unsafe_ones_dropped(client, polimi):
    polimi.official_links = ("Admissions office|https://example.org/admissions|Admissions\n"
                             "Apply|https://example.org/apply|Application portal\n"
                             "Bad|javascript:alert(1)|Admissions\n"
                             "Housing|https://example.org/housing|Accommodation")
    db.session.commit()
    html = _page(client, polimi)
    assert "javascript:alert" not in html
    resources = _section(html, "resources")
    assert "Admissions office" in resources and "Application portal" in resources
    assert "https://example.org/housing" in _section(html, "student-life")


def test_admin_rejects_invalid_university_links(app, polimi):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    base = {"name": polimi.name, "country_id": polimi.country_id, "is_demo": "y"}
    for bad in ("Label|ftp://x.org", "Label|https://x.org|Rankings"):
        r = c.post(f"/admin/universities/{polimi.id}/edit", data={**base, "official_links": bad})
        body = r.get_data(as_text=True)
        assert r.status_code == 400 and ("Check this line" in body or "Unknown category" in body)
    assert db.session.get(University, polimi.id).official_links is None


# 9-13. Missing data, demo labels, tuition, deadlines, rankings --------------------------------------
def test_missing_information_is_stated_plainly(client, polimi):
    html = _page(client, polimi)
    assert "Requirement information unavailable." in _section(html, "requirements")
    assert "Requirements vary by program. Check the individual program page." in _section(html, "requirements")
    assert "Deadline information is not currently available." in _section(html, "intakes")
    assert "International student information is not currently available." in _section(html, "international")
    assert "Institution type" in html and "Not specified" in _section(html, "facts")


def test_demo_information_is_labelled(client, polimi):
    html = _page(client, polimi)
    assert "Demo data" in html.split('class="hub-main"')[0]
    assert "General note, not specific to this university" in html      # the seeded generic text


def test_unverified_tuition_is_never_shown(client, polimi):
    program = polimi.programs[0]
    program.annual_tuition_eur = 4321
    db.session.commit()
    html = _page(client, polimi)
    assert "4,321" not in html
    program.is_demo, program.last_verified, program.official_url = False, date.today(), "https://example.org"
    db.session.commit()
    costs = _text(_section(_page(client, polimi), "costs"))
    assert "Tuition varies by program. Verified tuition is listed for 1 program: €4,321 per year." in costs


def test_only_verified_deadlines_appear(client, polimi):
    program = polimi.programs[0]
    db.session.add(ProgramDeadline(program=program, intake="September 2027", deadline=date(2027, 3, 1)))  # demo
    db.session.commit()
    assert "01 Mar 2027" not in _page(client, polimi)
    db.session.add(ProgramDeadline(program=program, intake="September 2027", deadline=date(2027, 4, 15),
                                   applicant_group="Non-EU applicants", **_verified()))
    db.session.commit()
    intakes = _text(_section(_page(client, polimi), "intakes"))
    assert "15 Apr 2027" in intakes and "Non-EU applicants" in intakes and "Last verified 01 Sep 2026" in intakes
    assert "01 Mar 2027" not in intakes


def test_no_rankings_or_statistics(client, site):
    for uni in University.query.limit(10):
        text = _text(_page(client, uni)).lower()
        for phrase in ("ranked", "ranking:", "#1", "acceptance rate", "employment rate", "% international"):
            assert phrase not in text, (uni.name, phrase)


# 14-17. Requirements and comparison -------------------------------------------------------------
@pytest.fixture
def requirements(polimi):
    first_program = polimi.programs[0]                 # load before building objects (avoids a premature autoflush)
    rows = [AdmissionRequirement(university=polimi, kind="gpa", min_value=3.0, scale=4, **_verified()),
            AdmissionRequirement(university=polimi, kind="english", test="IELTS", min_value=6.5),
            AdmissionRequirement(university=polimi, kind="work", min_value=2),
            AdmissionRequirement(university=polimi, kind="document", description="Two recommendation letters"),
            AdmissionRequirement(university=polimi, program=first_program, kind="english", test="TOEFL",
                                 min_value=90)]
    db.session.add_all(rows)
    db.session.commit()
    return rows


def test_requirements_render_for_visitors_without_comparison(client, polimi, requirements):
    html = _section(_page(client, polimi), "requirements")
    assert "At least 3 on a 4 scale" in html and "IELTS 6.5" in html and "Two recommendation letters" in html
    assert "TOEFL 90" in html and polimi.programs[0].name in html          # program-specific table
    assert "Your profile" not in html and "Sign in as a student" in html
    assert "not an admission decision" in html.lower()


def test_comparison_for_the_signed_in_student(app, polimi, requirements):
    _student(gpa=3.2, gpa_scale=4, english_test="IELTS", english_score="6.0", work_experience_years=3)
    c = app.test_client()
    login(c, "stu@test.io")
    text = _text(_section(_page(c, polimi), "requirements"))
    assert "Your profile" in text
    assert "3.2 / 4 Meets listed criterion" in text              # GPA
    assert "IELTS 6.0 Does not meet listed criterion" in text    # English below threshold
    assert "3 years Meets listed criterion" in text              # work
    assert "IELTS 6.0 Needs manual review Different test: scores are not converted" in text   # TOEFL vs IELTS


def test_comparison_rules_never_convert(app, site):
    rule = AdmissionRequirement(kind="gpa", min_value=7.5, scale=10)
    profile = StudentProfile(gpa=3.9, gpa_scale=4)
    assert req.compare(rule, profile)[1] == req.NOT_COMPARABLE
    assert req.compare(AdmissionRequirement(kind="english", test="IELTS", min_value=6.5),
                       StudentProfile(english_test="Planned"))[0] == "Not taken yet"


def test_missing_profile_information_is_not_assumed(app, polimi, requirements):
    _student()                                                   # empty profile
    c = app.test_client()
    login(c, "stu@test.io")
    text = _text(_section(_page(c, polimi), "requirements"))
    assert text.count("Not provided") >= 3 and "Meets listed criterion" not in text


def test_private_data_never_appears(app, client, polimi, requirements):
    owner = _student("owner@test.io", gpa=3.77, gpa_scale=4, english_test="IELTS", english_score="7.5")
    expert = make_user(Role.EXPERT, "exp@test.io", "Eva Expert")
    db.session.add(Application(student_id=owner.id, program_id=polimi.programs[0].id, notes="SECRET-NOTE"))
    db.session.add(StudentNote(student_id=owner.id, expert_id=expert.id, body="SECRET-EXPERT-NOTE"))
    db.session.commit()
    other = _student("other@test.io")
    viewers = [client]
    c = app.test_client()
    login(c, "other@test.io")
    viewers.append(c)
    for viewer in viewers:
        html = _page(viewer, polimi)
        for secret in ("3.77", "IELTS 7.5", "SECRET-NOTE", "SECRET-EXPERT-NOTE", "owner@test.io"):
            assert secret not in html
    assert other.id != owner.id


# 18-20. Shortlist and compare ------------------------------------------------------------------
def test_shortlist_from_the_hub_without_duplicates(app, polimi):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    html = _page(c, polimi)
    assert 'data-kind="university"' in html or "shortlist" in html.lower()
    assert c.post("/student/shortlist/toggle", json={"type": "university", "id": polimi.id}).get_json()["saved"]
    assert 'aria-pressed="true"' in _page(c, polimi)
    for _ in range(2):   # toggling again removes it, then saves it once more: never a second row
        c.post("/student/shortlist/toggle", json={"type": "university", "id": polimi.id})
    items = ShortlistItem.query.filter_by(item_type="university", university_id=polimi.id)
    assert items.count() == 1
    from sqlalchemy.exc import IntegrityError                    # and the database itself refuses a duplicate
    db.session.add(ShortlistItem(student_id=items.first().student_id, item_type="university", university_id=polimi.id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_visitors_are_sent_to_log_in_to_shortlist(client, polimi):
    html = _page(client, polimi)
    assert "/login" in html.split('class="hub-main"')[0]


def test_compare_integration(app, polimi):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    assert f'href="/student/compare?type=university&amp;ids={polimi.id}"' in _page(c, polimi)
    compare = c.get(f"/student/compare?type=university&ids={polimi.id}")
    assert compare.status_code == 200 and polimi.name in compare.get_data(as_text=True)


# 21-25. Links into the ecosystem ----------------------------------------------------------------
def test_program_finder_links_keep_the_university(client, polimi):
    html = _page(client, polimi)
    assert f'href="/programs/?university={polimi.id}"' in html
    listing = client.get(f"/programs/?university={polimi.id}").get_data(as_text=True)
    others = [p.name for p in Program.query.filter(Program.university_id != polimi.id)
              if p.name not in {q.name for q in polimi.programs}]
    assert all(name not in listing for name in others[:10])
    assert 'name="university" value="%d"' % polimi.id in _section(html, "programs")   # filter form reuses /programs/


def test_scholarship_and_cost_planner_links(client, polimi):
    html = _page(client, polimi)
    assert f'href="/scholarships/?country={polimi.country.slug}"' in html and 'href="/cost-calculator"' in html
    assert "Estimate only. Actual costs vary." in html


def test_global_search_still_finds_universities(client, polimi):
    html = client.get("/search?q=Politecnico+di+Milano&type=university").get_data(as_text=True)
    assert f'href="/universities/{polimi.id}"' in html


def test_finder_still_links_to_university_pages(client, polimi):
    html = client.get("/finder/results?field=Computer+Science&country=italy").get_data(as_text=True)
    assert f'href="/universities/{polimi.id}"' in html


# 26-29. Admin -------------------------------------------------------------------------------
@pytest.fixture
def admin_client(app, site):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    return c


def test_admin_manages_university_intelligence(admin_client, polimi):
    c = admin_client
    r = c.post("/admin/university_info/new", data={"university_id": polimi.id, "topic": "international",
                                                    "summary": "International office runs orientation.", "is_demo": "y"})
    assert r.status_code == 302
    r = c.post("/admin/requirements/new", data={"university_id": polimi.id, "program_id": 0, "kind": "english",
                                                 "test": "IELTS", "min_value": "6.5", "is_demo": "y"})
    assert r.status_code == 302
    r = c.post("/admin/deadlines/new", data={"program_id": polimi.programs[0].id, "intake": "September 2027",
                                              "deadline": "2027-03-01", "official_url": "https://example.org/d",
                                              "last_verified": date.today().isoformat()})
    assert r.status_code == 302
    html = _page(c, polimi)
    assert "International office runs orientation." in html and "IELTS 6.5" in html and "01 Mar 2027" in html
    for entity in ("university_info", "admission_requirement", "program_deadline"):
        assert AuditLog.query.filter_by(entity_type=entity).count() >= 1, entity


def test_verification_and_consistency_rules(admin_client, site):
    c = admin_client
    polimi = University.query.filter_by(short_name="PoliMi").one()
    other_program = Program.query.filter(Program.university_id != polimi.id).first()
    cases = [
        ({"kind": "gpa", "min_value": "12", "scale": "10", "is_demo": "y"}, "cannot be higher than the scale"),
        ({"kind": "gpa", "min_value": "3", "is_demo": "y"}, "needs a value and a grading scale"),
        ({"kind": "english", "min_value": "6.5", "is_demo": "y"}, "needs a test and a minimum score"),
        ({"kind": "document", "is_demo": "y"}, "Describe this requirement"),
        ({"kind": "document", "description": "CV", "program_id": other_program.id, "is_demo": "y"},
         "Choose a program at the selected university"),
        ({"kind": "document", "description": "CV"}, "Add the official source URL"),              # unsourced "verified"
        ({"kind": "document", "description": "CV", "official_url": "https://example.org",
          "last_verified": (date.today() + timedelta(days=2)).isoformat()}, "cannot be in the future"),
    ]
    for data, message in cases:
        r = c.post("/admin/requirements/new", data={"university_id": polimi.id, "program_id": 0, **data})
        assert message in r.get_data(as_text=True), message
    assert AdmissionRequirement.query.count() == 0


@pytest.mark.parametrize("role", [Role.STUDENT, Role.EXPERT])
def test_non_admins_cannot_modify(app, polimi, role):
    make_user(role, "nope@test.io")
    c = app.test_client()
    login(c, "nope@test.io")
    for url in ("/admin/university_info", "/admin/requirements/new", "/admin/deadlines", f"/admin/universities/{polimi.id}/edit"):
        assert c.get(url).status_code == 403, url
    assert c.post("/admin/requirements/new", data={"university_id": polimi.id, "kind": "document",
                                                    "description": "x", "is_demo": "y"}).status_code == 403
    assert AdmissionRequirement.query.count() == 0


# 30. Performance -----------------------------------------------------------------------------
def test_query_count_does_not_grow_with_programs(app, client, polimi):
    counter = {"n": 0}

    def count(*_a, **_k):
        counter["n"] += 1

    def queries():
        counter["n"] = 0
        event.listen(db.engine, "before_cursor_execute", count)
        try:
            client.get(f"/universities/{polimi.id}")
        finally:
            event.remove(db.engine, "before_cursor_execute", count)
        return counter["n"]

    client.get(f"/universities/{polimi.id}")
    before = queries()
    for i in range(80):
        db.session.add(Program(university=polimi, name=f"MSc Test {i}", slug=f"msc-test-polimi-{i}",
                               degree_level="Master", field=f"Field {i % 9}", intake="September"))
    db.session.add_all([ProgramDeadline(program=polimi.programs[0], intake=f"Intake {i}", deadline=date(2027, 1, 1 + i),
                                        **_verified()) for i in range(10)])
    db.session.commit()
    after = queries()
    assert after - before <= 3, (before, after)


def test_structured_summary_is_plain_data(polimi):
    import json
    json.dumps(university_hub.structured(polimi))


# 31-36. Existing features ----------------------------------------------------------------------
@pytest.mark.parametrize("url", ["/destinations/italy", "/finder/", "/finder/results?field=Physics", "/universities/",
                                 "/programs/", "/search?q=milan", "/login"])
def test_existing_public_features(client, site, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("role,url", [(Role.STUDENT, "/student/dashboard"), (Role.EXPERT, "/expert/dashboard"),
                                      (Role.ADMIN, "/admin/dashboard")])
def test_existing_workspaces(app, site, role, url):
    make_user(role, "who@test.io")
    c = app.test_client()
    login(c, "who@test.io")
    assert c.get(url).status_code == 200


def test_scholarship_model_untouched(site):
    assert Scholarship.query.count() > 0 and UniversityInfo.query.count() == 0


@pytest.mark.parametrize("role", [Role.EXPERT, Role.ADMIN])
def test_compare_is_not_offered_to_staff(app, polimi, role):
    """Regression: comparison is student-only, so staff must not get a link that answers 403."""
    make_user(role, "staff@test.io")
    c = app.test_client()
    login(c, "staff@test.io")
    assert "/student/compare" not in _page(c, polimi)
