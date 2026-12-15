"""Program Intelligence + Advanced Program Finder: SQL filters and URL state, verified-only tuition, program
hub sections, requirement comparison for the signed-in student only, verified deadlines, scholarship scopes,
shortlist/compare/Finder/search integration, admin management with verification rules, privacy, performance."""
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import (AdmissionRequirement, Application, AuditLog, Country, Program, ProgramDeadline, ProgramInfo,
                        Role, Scholarship, ShortlistItem, StudentNote, StudentProfile, University)
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


@pytest.fixture
def program(site):
    return (Program.query.join(University).filter(University.short_name == "PoliMi")
            .order_by(Program.id).first())


def _listing(client, query=""):
    response = client.get(f"/programs/?{query}")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _names(html):
    return set(re.findall(r'class="stretched" href="/programs/\d+">([^<]+)</a>', html))


def _page(client, p):
    response = client.get(f"/programs/{p.id}")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _section(html, sid):
    start = html.find(f'id="{sid}-title"')
    assert start != -1, sid
    end = html.find('<section class="hub-section', start)
    return html[start:end if end != -1 else None]


def _text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def _verify(obj, **kw):
    obj.is_demo, obj.last_verified, obj.official_url = False, date(2026, 9, 1), "https://example.org/source"
    for k, v in kw.items():
        setattr(obj, k, v)


def _student(email="stu@test.io", **profile):
    user = make_user(Role.STUDENT, email, "Sam Student")
    p = StudentProfile.query.filter_by(user_id=user.id).one()
    for k, v in profile.items():
        setattr(p, k, v)
    db.session.commit()
    return user


def _all_count(**filters):
    from werkzeug.datastructures import MultiDict
    from app.services import catalog
    return catalog.program_query(catalog.program_filters(MultiDict(filters))).count()


# 1-14. Advanced Program Finder -------------------------------------------------------------------
def test_finder_renders_and_counts(client, site):
    html = _listing(client)
    assert f"{Program.query.count()} programs" in html and "Show only" in html


def test_keyword_matches_names_country_and_description(app, site):
    italy = _all_count(q="italy")
    assert italy == Program.query.join(University).join(Country).filter(Country.name == "Italy").count()
    p = Program.query.first()
    p.specialization = "Quantum Widgets"
    db.session.commit()
    assert _all_count(q="quantum widgets") == 1


@pytest.mark.parametrize("key,value,check", [
    ("country", "germany", lambda p: p.university.country.slug == "germany"),
    ("level", "Master", lambda p: p.degree_level == "Master"),
    ("field", "Computer Science", lambda p: p.field == "Computer Science"),
    ("language", "French", lambda p: "French" in p.language),
    ("intake", "February", lambda p: "February" in (p.intake or "")),
    ("duration", "12", lambda p: p.duration_months <= 12),
])
def test_single_filters(app, site, key, value, check):
    from werkzeug.datastructures import MultiDict
    from app.services import catalog
    rows = catalog.program_query(catalog.program_filters(MultiDict({key: value}))).all()
    assert rows and all(check(p) for p in rows)


def test_university_filter(app, site):
    uni = University.query.filter_by(short_name="PoliMi").one()
    assert _all_count(university=str(uni.id)) == Program.query.filter_by(university_id=uni.id).count()


def test_tuition_range_uses_verified_figures_only(app, site):
    a, b, c = Program.query.order_by(Program.id).limit(3).all()
    a.annual_tuition_eur, b.annual_tuition_eur, c.annual_tuition_eur = 3000, 9000, 5000
    _verify(a)
    _verify(b)                        # c has a figure but is NOT verified
    db.session.commit()
    assert _all_count(max_tuition="10000") == 2
    assert _all_count(min_tuition="4000", max_tuition="10000") == 1
    from werkzeug.datastructures import MultiDict
    from app.services import catalog
    order = [p.id for p in catalog.program_query(catalog.program_filters(MultiDict({"sort": "tuition"}))).limit(3)]
    assert order[:2] == [a.id, b.id]          # verified figures first, lowest first
    assert c.id not in order[:2]              # an unverified figure never sorts as a confirmed price


def test_filters_combine(app, site):
    n = _all_count(country="italy", level="Master", field="Computer Science", language="English")
    assert n == (Program.query.join(University).join(Country)
                 .filter(Country.slug == "italy", Program.degree_level == "Master",
                         Program.field == "Computer Science", Program.language.like("%English%")).count())


def test_scholarship_and_verified_filters(app, site):
    p = Program.query.order_by(Program.id).first()
    _verify(p)
    db.session.commit()
    assert _all_count(verified="1") == 1
    with_schol = _all_count(scholarships="1")
    uni_ids = {s.university_id for s in Scholarship.query.filter(Scholarship.university_id.isnot(None))}
    assert with_schol == Program.query.filter(Program.university_id.in_(uni_ids)).count()


def test_chips_url_state_and_clear(client, site):
    html = _listing(client, "country=italy&level=Master&sort=duration")
    chips = re.findall(r'class="filter-chip" href="([^"]+)"', html)
    assert len(chips) == 2 and all("sort=duration" in c for c in chips)            # removing one keeps the rest
    assert any("level=Master" in c and "country" not in c for c in chips)
    assert 'href="/programs/">Clear all filters' in html
    assert 'value="Master" selected' in html or 'value="Master"  selected' in html  # the form keeps the state


def test_hostile_parameters(client, site):
    html = _listing(client, "q=%3Cscript%3Ealert(1)%3C%2Fscript%3E&mode=Hacker&min_tuition=-5&sort=evil&scholarships=2")
    assert "<script>alert(1)</script>" not in html


def test_relevance_is_the_default_for_keywords(app, site):
    from werkzeug.datastructures import MultiDict
    from app.services import catalog
    f = catalog.program_filters(MultiDict({"q": "computer science"}))
    assert f["sort"] == "relevance"
    first = catalog.program_query(f).first()
    assert first.name.lower().startswith("computer science") or "computer science" in first.name.lower()


# 15-18. Program detail -------------------------------------------------------------------------
def test_every_program_renders_every_section(client, site):
    for p in Program.query.all():
        html = _page(client, p)
        for sid in ("facts", "overview", "curriculum", "requirements", "tuition", "other-costs", "intakes",
                    "scholarships", "apply", "resources", "university", "country", "related"):
            assert f'id="{sid}-title"' in html, (p.name, sid)


def test_unknown_program_is_404(client, site):
    assert client.get("/programs/999999").status_code == 404


def test_university_and_country_links(client, program):
    html = _page(client, program)
    assert f'href="/universities/{program.university_id}"' in html
    assert f'href="/destinations/{program.university.country.slug}"' in html


def test_university_hub_links_back_to_the_program(client, program):
    html = client.get(f"/universities/{program.university_id}").get_data(as_text=True)
    assert f'href="/programs/{program.id}"' in html


# 19-22. Requirements and comparison -------------------------------------------------------------
@pytest.fixture
def requirements(program):
    uni = program.university
    rows = [AdmissionRequirement(university=uni, program=program, kind="gpa", min_value=3.0, scale=4),
            AdmissionRequirement(university=uni, program=program, kind="english", test="IELTS", min_value=6.5),
            AdmissionRequirement(university=uni, kind="document", description="Two recommendation letters")]
    _verify(rows[0])
    db.session.add_all(rows)
    db.session.commit()
    return rows


def test_requirements_render_by_scope(client, program, requirements):
    html = _page(client, program)
    req = _section(html, "requirements")
    specific, general = req.split("General university requirements", 1)
    assert "At least 3 on a 4 scale" in specific and "IELTS 6.5" in specific
    assert "Two recommendation letters" in general and "Your profile" not in req


def test_requirement_comparison_for_the_student(app, program, requirements):
    _student(gpa=3.2, gpa_scale=4, english_test="IELTS", english_score="6.0")
    c = app.test_client()
    login(c, "stu@test.io")
    text = _text(_section(_page(c, program), "requirements"))
    assert "3.2 / 4 Meets listed criterion" in text and "IELTS 6.0 Does not meet listed criterion" in text
    assert "not an admission decision" in text.lower()


def test_missing_profile_data_is_not_assumed(app, program, requirements):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    text = _text(_section(_page(c, program), "requirements"))
    assert "Not provided" in text and "Information missing" in text and "Meets listed criterion" not in text


def test_missing_requirements_are_stated(client, program):
    req = _text(_section(_page(client, program), "requirements"))
    assert "Requirement information unavailable." in req


# 23-26. Tuition and deadlines -----------------------------------------------------------------
def test_tuition_only_when_verified(client, program):
    program.annual_tuition_eur = 4321
    db.session.commit()
    html = _page(client, program)
    assert "4,321" not in html and "Tuition information is not currently available." in html
    _verify(program)
    db.session.commit()
    tuition = _text(_section(_page(client, program), "tuition"))
    assert "€4,321" in tuition and "Per year" in tuition and "Last verified 01 Sep 2026" in tuition


def test_only_verified_deadlines(client, program):
    db.session.add(ProgramDeadline(program=program, intake="September 2027", deadline=date(2027, 3, 1)))
    db.session.commit()
    intakes = _section(_page(client, program), "intakes")
    assert "01 Mar 2027" not in intakes and "Deadline information is not currently available." in intakes
    d = ProgramDeadline(program=program, intake="September 2027", deadline=date(2027, 4, 15))
    _verify(d)
    db.session.add(d)
    db.session.commit()
    assert "15 Apr 2027" in _text(_section(_page(client, program), "intakes"))


def test_no_fabricated_deadline_or_prediction(client, site):
    for p in Program.query.limit(15):
        text = _text(_page(client, p)).lower()
        for phrase in ("chance of admission", "you are eligible", "guaranteed", "acceptance rate", "ranked"):
            assert phrase not in text
        intakes = _text(_section(_page(client, p), "intakes"))
        assert not re.search(r"\b\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) 20\d\d\b", intakes)


# 27-28. Scholarships ---------------------------------------------------------------------------
def test_scholarship_scopes(client, program):
    uni = program.university
    s = Scholarship(name="Program Test Award", slug="program-test-award", provider="Test", program=program,
                    university=uni, country=uni.country)
    db.session.add(s)
    db.session.commit()
    assert s.scope == "Program-specific"
    html = _section(_page(client, program), "scholarships")
    specific = html.split("University-wide")[0]
    assert "Program Test Award" in specific and "Potential scholarship opportunities" in html
    other = Program.query.filter(Program.university_id == uni.id, Program.id != program.id).first()
    assert "Program Test Award" not in _page(client, other)


# 29-31. Shortlist and compare ------------------------------------------------------------------
def test_shortlist_and_duplicates(app, program):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    assert c.post("/student/shortlist/toggle", json={"type": "program", "id": program.id}).get_json()["saved"]
    assert 'aria-pressed="true"' in _page(c, program)
    from sqlalchemy.exc import IntegrityError
    student_id = ShortlistItem.query.first().student_id
    db.session.add(ShortlistItem(student_id=student_id, item_type="program", program_id=program.id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_compare_shows_factual_rows_only(app, program, requirements):
    _student()
    c = app.test_client()
    login(c, "stu@test.io")
    other = Program.query.filter(Program.id != program.id).first()
    html = c.get(f"/student/compare?type=program&ids={program.id}&ids={other.id}").get_data(as_text=True)
    for row in ("Verified deadlines", "Listed requirements", "Scholarships (program or university)", "Study mode"):
        assert row in html
    assert "IELTS 6.5" in html
    text = _text(html).lower()
    for phrase in ("winner", "overall score", "best program", "ranked"):
        assert phrase not in text, phrase


def test_compare_hidden_for_staff(app, program):
    make_user(Role.EXPERT, "exp@test.io")
    c = app.test_client()
    login(c, "exp@test.io")
    assert "/student/compare" not in _page(c, program)


# 32-33. Finder and search ---------------------------------------------------------------------
def test_saved_preferences_panel(app, program):
    _student(preferred_fields=program.field, preferred_degree=program.degree_level,
             preferred_countries=program.university.country.name)
    c = app.test_client()
    login(c, "stu@test.io")
    match = _text(_section(_page(c, program), "match"))
    assert "3 of 4 of your saved preferences are confirmed" in match       # budget not set: not counted as confirmed
    assert "not a prediction of admission" in match


def test_finder_and_search_link_to_programs(client, program):
    finder = client.get("/finder/results?field=" + program.field.replace(" ", "+")).get_data(as_text=True)
    assert f'href="/programs/{program.id}"' in finder
    search = client.get("/search?q=" + program.name.replace(" ", "+") + "&type=program").get_data(as_text=True)
    assert f'href="/programs/{program.id}"' in search


# 34-35. Official links -------------------------------------------------------------------------
def test_official_links_and_apply_button(client, program):
    program.official_links = ("Apply online|https://example.org/apply|Application portal\n"
                              "Handbook|https://example.org/handbook|Program handbook\n"
                              "Evil|javascript:alert(1)|Application portal")
    db.session.commit()
    html = _page(client, program)
    assert "javascript:alert" not in html
    assert 'href="https://example.org/apply"' in html.split('class="hub-main"')[0]      # Apply in the hero
    assert "Program handbook" in _section(html, "resources")


def test_no_apply_button_without_a_portal(client, program):
    assert "Apply (official portal)" not in _page(client, program)


def test_admin_rejects_invalid_program_links(app, program):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    base = {"name": program.name, "university_id": program.university_id, "degree_level": program.degree_level,
            "field": program.field, "is_demo": "y"}
    for bad in ("Apply|ftp://x.org", "Apply|https://x.org|Ranking"):
        r = c.post(f"/admin/programs/{program.id}/edit", data={**base, "official_links": bad})
        assert r.status_code == 400
    assert db.session.get(Program, program.id).official_links is None


# 36. Demo labels -------------------------------------------------------------------------------
def test_demo_data_is_labelled(client, program):
    html = _page(client, program)
    assert "Demo data" in html.split('class="hub-main"')[0] and "General note, not specific to this program" in html


# 37-39. Admin ---------------------------------------------------------------------------------
def test_admin_manages_program_intelligence(app, program):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    base = {"name": program.name, "university_id": program.university_id, "degree_level": program.degree_level,
            "field": program.field, "is_demo": "y", "specialization": "Robotics track", "study_mode": "Full-time"}
    assert c.post(f"/admin/programs/{program.id}/edit", data=base).status_code == 302
    r = c.post("/admin/program_info/new", data={"program_id": program.id, "topic": "curriculum",
                                                 "summary": "Core modules listed by the official page.", "is_demo": "y"})
    assert r.status_code == 302
    html = _page(c, program)
    assert "Robotics track" in html and "Full-time" in html and "Core modules listed by the official page." in html
    assert AuditLog.query.filter_by(entity_type="program_info").count() == 1
    future = c.post("/admin/program_info/new", data={"program_id": program.id, "topic": "other_costs", "summary": "x",
                                                      "official_url": "https://example.org",
                                                      "last_verified": (date.today() + timedelta(days=1)).isoformat()})
    assert "cannot be in the future" in future.get_data(as_text=True)


def test_scholarship_program_must_match_its_university(app, program):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    other_uni = University.query.filter(University.id != program.university_id).first()
    r = c.post("/admin/scholarships/new", data={"name": "Mismatch", "provider": "X", "university_id": other_uni.id,
                                                "program_id": program.id, "status": "check_official", "is_demo": "y"})
    assert "must belong to the selected university" in r.get_data(as_text=True)


@pytest.mark.parametrize("role", [Role.STUDENT, Role.EXPERT])
def test_non_admins_cannot_modify(app, program, role):
    make_user(role, "nope@test.io")
    c = app.test_client()
    login(c, "nope@test.io")
    assert c.get("/admin/program_info").status_code == 403
    assert c.post(f"/admin/programs/{program.id}/edit", data={"name": "Hacked"}).status_code == 403
    assert ProgramInfo.query.count() == 0 and db.session.get(Program, program.id).name != "Hacked"


# 40. Privacy ----------------------------------------------------------------------------------
def test_private_data_never_appears(app, client, program, requirements):
    owner = _student("owner@test.io", gpa=3.77, gpa_scale=4)
    expert = make_user(Role.EXPERT, "adviser@test.io")
    db.session.add(Application(student_id=owner.id, program_id=program.id, notes="SECRET-NOTE"))
    db.session.add(StudentNote(student_id=owner.id, expert_id=expert.id, body="SECRET-EXPERT-NOTE"))
    db.session.commit()
    _student("other@test.io")
    viewer = app.test_client()
    login(viewer, "other@test.io")
    for c in (client, viewer):
        html = _page(c, program)
        for secret in ("3.77", "SECRET-NOTE", "SECRET-EXPERT-NOTE", "owner@test.io"):
            assert secret not in html


# 41. Performance ------------------------------------------------------------------------------
def _count_queries(client, url):
    counter = {"n": 0}

    def count(*_a, **_k):
        counter["n"] += 1

    event.listen(db.engine, "before_cursor_execute", count)
    try:
        client.get(url)
    finally:
        event.remove(db.engine, "before_cursor_execute", count)
    return counter["n"]


def test_no_n_plus_one(app, client, program):
    client.get(f"/programs/{program.id}")
    client.get("/programs/")
    detail_before, listing_before = _count_queries(client, f"/programs/{program.id}"), _count_queries(client, "/programs/")
    uni = program.university
    for i in range(60):
        db.session.add(Program(university=uni, name=f"MSc Load {i}", slug=f"msc-load-{i}", degree_level="Master",
                               field=program.field, intake="September"))
    db.session.commit()
    assert _count_queries(client, f"/programs/{program.id}") - detail_before <= 2
    assert _count_queries(client, "/programs/") - listing_before <= 2


# 42-48. Existing features ---------------------------------------------------------------------
@pytest.mark.parametrize("url", ["/universities/1", "/destinations/italy", "/finder/", "/finder/results?field=Physics",
                                 "/search?q=milan", "/login", "/scholarships/"])
def test_existing_public_features(client, site, url):
    assert client.get(url).status_code == 200


@pytest.mark.parametrize("role,url", [(Role.STUDENT, "/student/dashboard"), (Role.EXPERT, "/expert/dashboard"),
                                      (Role.ADMIN, "/admin/dashboard")])
def test_existing_workspaces(app, site, role, url):
    make_user(role, "who@test.io")
    c = app.test_client()
    login(c, "who@test.io")
    assert c.get(url).status_code == 200
