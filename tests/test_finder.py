"""Study Abroad Finder: filtering, transparent matching, honesty about missing data, profile
integration without silent changes, privacy, security and performance."""
import re
from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import event
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models import AuditLog, Country, Program, Role, ShortlistItem, StudentProfile, University
from app.services import finder
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user

GOOD = {"field": ["Computer Science"], "level": "Master", "country": ["italy"], "language": ["English"],
        "gpa": "8.1", "gpa_scale": "10", "english_test": "IELTS", "english_score": "7.0", "currency": "EUR",
        "scholarships": "y"}


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


@pytest.fixture
def student(app, site):
    user = make_user(Role.STUDENT, "finder@test.io", "Fiona Finder")
    profile = StudentProfile.query.filter_by(user_id=user.id).one()
    profile.preferred_fields, profile.preferred_degree = "Data Science", "Master"
    profile.preferred_countries, profile.gpa, profile.gpa_scale = "Germany, Netherlands", 3.6, 4.0
    profile.english_test, profile.english_score = "TOEFL", "101"
    profile.budget_annual, profile.budget_currency = 18000, "EUR"
    db.session.commit()
    return user


def _run(app, **params):
    with app.test_request_context():
        c = finder.read_criteria(MultiDict([(k, v) for k, vals in params.items()
                                            for v in (vals if isinstance(vals, list) else [vals])]))
        return c, finder.match_programs(c)


def _html(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    return response.get_data(as_text=True)


# 1-3. Page, valid submit, invalid input ------------------------------------------------------
def test_finder_page_loads_with_catalogue_choices(client, site):
    html = _html(client, "/finder/")
    assert html.count('data-step="') == 8
    for (f,) in db.session.query(Program.field).distinct():
        assert f'value="{f}"' in html
    assert 'name="level" value="Other"' not in html   # no degree option without programs


def test_valid_submission_redirects_to_shareable_results(client, site):
    response = client.post("/finder/", data=GOOD)
    assert response.status_code == 302
    query = parse_qs(urlparse(response.headers["Location"]).query)
    assert query == {"field": ["Computer Science"], "level": ["Master"], "country": ["italy"], "language": ["English"]}


@pytest.mark.parametrize("data,message", [
    ({"gpa": "12", "gpa_scale": "10"}, "cannot be higher than the grading scale"),
    ({"gpa": "3.2"}, "Choose the grading scale"),
    ({"english_score": "7"}, "Choose which test"),
    ({"max_tuition": "-5"}, "Enter an amount"),
    ({"work_experience_years": "90"}, "0 to 50"),
    ({"max_tuition": "20000", "budget": "5000", "currency": "EUR"}, "lower than your maximum tuition"),
    ({"field": ["Astrology"]}, "is not a valid option"),
])
def test_invalid_input_is_rejected(client, site, data, message):
    response = client.post("/finder/", data=data)
    assert response.status_code == 400 and message in response.get_data(as_text=True)


# 4-10. Filtering ----------------------------------------------------------------------------
def test_field_degree_country_filters(app, site):
    _, matches = _run(app, field="Data Science", level="Master", country=["germany", "netherlands"])
    assert matches and all(m.program.field == "Data Science" and m.program.degree_level == "Master"
                           and m.program.university.country.slug in ("germany", "netherlands") for m in matches)
    expected = (Program.query.join(University).join(Country)
                .filter(Program.field == "Data Science", Program.degree_level == "Master",
                        Country.slug.in_(["germany", "netherlands"])).count())
    assert len(matches) == expected


def test_language_filter(app, site):
    _, matches = _run(app, language="French")
    assert matches and all("French" in m.program.language for m in matches)


def test_intake_filter(app, site):
    _, matches = _run(app, intake="February")
    assert matches and all("February" in m.program.intake for m in matches)


def test_duration_filter(app, site):
    _, matches = _run(app, duration="12")
    assert matches and all(m.program.duration_months <= 12 for m in matches)


def _verify(program, tuition):
    program.annual_tuition_eur, program.official_url = tuition, "https://example.org"
    program.last_verified, program.is_demo = date.today(), False


def test_budget_filter_uses_verified_tuition_only(app, site):
    cs = Program.query.filter_by(field="Computer Science").order_by(Program.id).all()
    _verify(cs[0], 3000)
    _verify(cs[1], 30000)
    db.session.commit()
    _, matches = _run(app, field="Computer Science", max_tuition="10000")
    by_id = {m.program.id: m for m in matches}
    assert cs[1].id not in by_id                                   # verified and above the limit
    assert by_id[cs[0].id].label == "strong"                       # verified and within: every criterion confirmed
    assert by_id[cs[2].id].label == "potential"                    # unknown tuition stays, marked as unknown
    tuition = next(ch for ch in by_id[cs[2].id].checks if ch.key == "tuition")
    assert tuition.status == finder.UNKNOWN and tuition.detail == "Tuition information unavailable"
    _, strict = _run(app, field="Computer Science", max_tuition="10000", listed_tuition="1")
    assert [m.program.id for m in strict] == [cs[0].id]


def test_multiple_criteria_combine(app, site):
    _, matches = _run(app, field="Computer Science", level="Master", country="italy", language="English")
    assert [m.program.name for m in matches] == ["MSc Computer Science and Engineering"]
    assert matches[0].summary == "4 of 4 chosen criteria confirmed by listed data"
    assert matches[0].label == "good"            # confirmed, but the record isn't verified


# 11-14. Determinism, missing data, no results, broader results ---------------------------------
def test_matching_is_deterministic(app, site):
    first = [m.program.id for m in _run(app, level="Master")[1]]
    second = [m.program.id for m in _run(app, level="Master")[1]]
    assert first == second and len(first) > 5


def test_missing_data_is_unknown_not_matched(app, site):
    program = Program.query.filter_by(field="Physics").first()
    program.language = None
    db.session.commit()
    _, matches = _run(app, field="Physics", language="English")
    m = next(m for m in matches if m.program.id == program.id)
    assert m.label == "potential"
    assert next(ch for ch in m.checks if ch.key == "language").status == finder.UNKNOWN


def test_no_preferences_are_not_called_matches(app, client, site):
    _, matches = _run(app)
    assert len(matches) == Program.query.count() and {m.label for m in matches} == {"open"}
    html = _html(client, "/finder/results")
    cards = html.split('class="finder-list"')[1]
    assert "No preferences chosen" in cards and "Good match" not in cards and "Listed program" in cards


def test_no_results_suggests_relaxing_without_changing_criteria(client, site):
    html = _html(client, "/finder/results?field=Computer+Science&max_tuition=1000&listed_tuition=1")
    assert "No exact matches found" in html and "Your choices have not been changed" in html
    link = re.search(r'href="([^"]+)">No tuition limit</a> <span class="text-muted">shows (\d+) programs', html)
    assert link
    relaxed = _html(client, link.group(1).replace("&amp;", "&"))
    assert f"<dd>{link.group(2)}</dd>" in relaxed


def test_keep_only_suggestions_when_single_relaxation_fails(client, site):
    html = _html(client, "/finder/results?field=Psychology&level=PhD&country=italy")
    assert "Removing any single choice still finds nothing" in html and "Only the countries" in html


# 15-18. Visitors, students, profile integrity -------------------------------------------------
def test_visitor_can_use_finder_and_is_invited_to_register(client, site):
    html = _html(client, "/finder/results?field=Data+Science")
    assert "Create an account to save your preferences" in html
    assert "Save these preferences to my profile" not in html


def test_student_profile_prefills_wizard(app, student):
    c = app.test_client()
    login(c, "finder@test.io")
    html = _html(c, "/finder/")
    assert 'value="Data Science" checked' in html and 'value="germany" checked' in html
    assert re.search(r'id="gpa"[^>]*value="3.60"', html) and "From your profile" in html


def test_finder_never_changes_the_profile_without_saving(app, student):
    c = app.test_client()
    login(c, "finder@test.io")
    before = {k: getattr(student.student_profile, k) for k in finder.FIELD_LABELS}
    c.post("/finder/", data={**GOOD, "gpa": "9.2", "english_score": "8.0", "budget": "25000"})
    _html(c, "/finder/results?field=Computer+Science&level=Master&country=italy&budget=25000")
    db.session.expire_all()
    after = {k: getattr(db.session.get(StudentProfile, student.student_profile.id), k) for k in finder.FIELD_LABELS}
    assert before == after
    assert AuditLog.query.filter_by(entity_type="student_profile").count() == 0


def test_results_show_temporary_vs_saved_information(app, student):
    c = app.test_client()
    login(c, "finder@test.io")
    html = _html(c, "/finder/results?field=Data+Science")
    assert "GPA 3.6 / 4" in html and "Profile</span>" in html
    c.post("/finder/", data={**GOOD, "gpa": "9.2"})
    html = _html(c, "/finder/results?field=Computer+Science&level=Master&country=italy")
    assert "GPA 9.2 / 10" in html and "This search</span>" in html
    assert "These changes affect this search only" in html and "(now: 3.6)" in html


def test_save_to_profile_on_explicit_request(app, student):
    c = app.test_client()
    login(c, "finder@test.io")
    c.post("/finder/", data={**GOOD, "gpa": "9.2", "intake": ["September"]})
    response = c.post("/finder/save", data={"field": "Computer Science", "level": "Master", "country": "italy",
                                            "intake": "September"})
    assert response.status_code == 302
    p = db.session.get(StudentProfile, student.student_profile.id)
    assert (p.preferred_fields, p.preferred_countries, p.preferred_intake) == ("Computer Science", "Italy",
                                                                              "September / autumn")
    assert (p.gpa, p.gpa_scale, p.english_test, p.english_score) == (9.2, 10.0, "IELTS", "7.0")
    assert p.budget_annual == 18000                 # not part of this search: untouched
    assert AuditLog.query.filter_by(entity_type="student_profile").count() >= 5


def test_blank_answers_never_clear_saved_profile_data(app, student):
    c = app.test_client()
    login(c, "finder@test.io")
    c.post("/finder/", data={"field": ["Data Science"], "currency": "EUR"})   # GPA and test left blank
    c.post("/finder/save", data={"field": "Data Science"})
    p = db.session.get(StudentProfile, student.student_profile.id)
    assert (p.gpa, p.english_test) == (3.6, "TOEFL")


def test_save_requires_a_student(app, site):
    anon = app.test_client()
    assert "/login" in anon.post("/finder/save", data={"field": "Data Science"}).headers["Location"]
    make_user(Role.EXPERT, "xp@test.io")
    expert = app.test_client()
    login(expert, "xp@test.io")
    assert expert.post("/finder/save", data={"field": "Data Science"}).status_code == 403


def test_forget_clears_this_search(app, site):
    c = app.test_client()
    c.post("/finder/", data=GOOD)
    assert "GPA 8.1 / 10" in _html(c, "/finder/results?field=Computer+Science")
    c.post("/finder/forget", data={"field": "Computer Science"})
    assert "GPA 8.1" not in _html(c, "/finder/results?field=Computer+Science")


# 19-20. Shortlist, compare, applications -------------------------------------------------------
def test_results_reuse_shortlist_compare_and_applications(app, student):
    c = app.test_client()
    login(c, "finder@test.io")
    html = _html(c, "/finder/results?field=Data+Science&level=Master")
    program = Program.query.filter_by(field="Data Science", degree_level="Master").first()
    assert f"/student/compare?type=program&amp;ids={program.id}" in html and "Track application" in html
    assert c.post("/student/shortlist/toggle", json={"type": "program", "id": program.id}).get_json()["saved"]
    assert ShortlistItem.query.count() == 1
    assert 'aria-pressed="true"' in _html(c, "/finder/results?field=Data+Science&level=Master")


# 21-23. Privacy and security ---------------------------------------------------------------
def test_personal_information_never_in_urls(app, site):
    c = app.test_client()
    location = c.post("/finder/", data=GOOD).headers["Location"]
    assert "8.1" not in location and "IELTS" not in location and "gpa" not in location
    html = _html(c, location)
    for href in re.findall(r'href="([^"]+)"', html):
        assert "gpa" not in href and "english" not in href


def test_other_students_information_is_never_shown(app, student):
    other = app.test_client()
    make_user(Role.STUDENT, "other@test.io", "Otto Other")
    login(other, "other@test.io")
    html = _html(other, "/finder/results?field=Data+Science")
    assert "3.6" not in html and "TOEFL" not in html and "Fiona" not in html
    assert "No grades or test scores given" in html


@pytest.mark.parametrize("query", [
    "field=<script>alert(1)</script>", "country=atlantis&level=Wizard", "max_tuition=-5&duration=7&year=1990",
    "field=' OR 1=1 --", "page=-3&sort=evil", "country=%25&field=_", "max_tuition=9999999999999", "budget=abc&currency=XYZ",
])
def test_malicious_parameters_are_handled(client, site, query):
    html = _html(client, "/finder/results?" + query)
    assert "<script>alert(1)</script>" not in html
    if any(bad in query for bad in ("script", "atlantis", "-5", "OR 1", "%25", "9999999999999", "abc")):
        assert "weren't recognised and were ignored" in html


def test_post_requires_csrf(app, site):
    app.config["WTF_CSRF_ENABLED"] = True
    c = app.test_client()
    assert c.post("/finder/", data=GOOD).status_code == 400
    assert c.post("/finder/forget").status_code == 400


# Performance ---------------------------------------------------------------------------------
def test_results_query_count_does_not_grow_with_programs(app, client, site):
    counter = {"n": 0}

    def count(*_a, **_k):
        counter["n"] += 1

    client.get("/finder/results?field=Physics")
    event.listen(db.engine, "before_cursor_execute", count)
    try:
        counter["n"] = 0
        client.get("/finder/results")                       # every program
        many = counter["n"]
        counter["n"] = 0
        client.get("/finder/results?field=Physics")         # one or two programs
        few = counter["n"]
    finally:
        event.remove(db.engine, "before_cursor_execute", count)
    assert many - few <= 3, (many, few)


# Honest wording ------------------------------------------------------------------------------
def test_no_overpromising_language(client, site):
    text = re.sub(r"<[^>]+>", " ", _html(client, "/finder/results?field=Computer+Science&level=Master")).lower()
    for phrase in ("you will get", "guaranteed", "you qualify", "chance of admission", "likely to be accepted",
                   "probability", "you are eligible"):
        assert phrase not in text, phrase
    assert "potential scholarship opportunities" in text and "based on the information currently available" in text


# Correction-phase additions ------------------------------------------------------------------
def test_brief_style_url_parameters_are_understood(app, site):
    c, matches = _run(app, field="computer-science", degree="masters", country="italy")
    assert (c.fields, c.level, c.countries, c.ignored) == (["Computer Science"], "Master", ["italy"], [])
    assert matches and all(m.program.field == "Computer Science" for m in matches)


def test_related_fields_are_offered_but_never_applied_silently(app, client, site):
    c, exact = _run(app, field="Engineering")
    with app.test_request_context():
        args, related, extra = finder.with_related(c, finder.options())
    assert "Automotive Engineering" in related and extra > 0
    assert all(m.program.field == "Engineering" for m in exact)          # the search itself is unchanged
    html = _html(client, "/finder/results?field=Engineering")
    assert "Related fields could widen your search" in html and f"Include them ({extra} more program" in html


def test_living_budget_is_a_planning_note_only(app, client, site):
    _, without_living = _run(app, field="Physics")
    _, with_living = _run(app, field="Physics", living="9000", currency="EUR")
    assert [m.program.id for m in with_living] == [m.program.id for m in without_living]
    html = _html(client, "/finder/results?field=Physics&living=9000&currency=EUR")
    assert "Living €9,000 per year" in html and "planning notes" in html
    response = client.post("/finder/", data={"budget": "8000", "living": "9000", "currency": "EUR"})
    assert response.status_code == 400 and "lower than your living-cost budget" in response.get_data(as_text=True)


def test_cards_show_what_is_not_specified(client, site):
    html = _html(client, "/finder/results?field=Physics")
    cards = html.split('class="finder-list"')[1]
    assert "English requirement not specified" in cards and "Tuition information unavailable" in cards
    assert "Based on the information currently available" in cards


def test_explicit_use_my_profile_and_blank_modes(app, student):
    c = app.test_client()
    login(c, "finder@test.io")
    c.post("/finder/", data={**GOOD, "gpa": "9.2"})                     # an edited search in this session
    assert re.search(r'id="gpa"[^>]*value="9.20"', _html(c, "/finder/"))
    assert re.search(r'id="gpa"[^>]*value="3.60"', _html(c, "/finder/?start=profile"))
    blank = _html(c, "/finder/?start=blank")
    assert not re.search(r'id="gpa"[^>]*value="[^"]+"', blank) and "From your profile</span>" not in blank
    assert "Use my profile instead" in _html(c, "/finder/results?field=Data+Science")
    c.post("/finder/forget", data={"field": "Data Science"})
    assert "GPA 3.6 / 4" in _html(c, "/finder/results?field=Data+Science")   # back to the saved profile
