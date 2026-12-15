"""Integrity of the extended ("full") demo dataset: size, uniqueness, references, honesty rules,
idempotency, demo activity and the searches the dataset is meant to support.

The rest of the suite uses the small "core" dataset (TestingConfig.SEED_DATASET) so its exact
assertions stay stable; these tests seed "full" explicitly.
"""
import re
from collections import Counter

import pytest

from app.extensions import db
from app.models import (FAQ, Application, Article, Country, Program, Role, Scholarship, ScholarshipStatus,
                        ShortlistItem, University, User)
from app.services import search
from seed import seed_activity, seed_catalog, seed_content, seed_messages, seed_users, seed_workspace
from seed_data import catalogue, demo_people


def _seed_all():
    totals = Counter()
    for fn in (seed_users,):
        totals["users"] += fn(dataset="full")
    for fn in (seed_catalog, seed_content, seed_activity, seed_workspace, seed_messages):
        totals.update(fn(dataset="full"))
    db.session.commit()
    return totals


@pytest.fixture(scope="module")
def full(app_module):
    return _seed_all()


@pytest.fixture(scope="module")
def app_module(tmp_path_factory):
    from app import create_app
    application = create_app("testing")
    application.config["UPLOAD_FOLDER"] = str(tmp_path_factory.mktemp("uploads"))   # sample PDFs stay out of the repo
    ctx = application.app_context()
    ctx.push()
    db.create_all()
    yield application
    db.session.remove()
    db.drop_all()
    ctx.pop()


# ---------------------------------------------------------------- size
def test_counts_are_within_the_targets(full):
    assert 40 <= Country.query.count() <= 60
    assert 150 <= University.query.count() <= 250
    assert 500 <= Program.query.count() <= 1000
    assert 100 <= Scholarship.query.count() <= 200
    assert FAQ.query.count() >= 50
    assert Article.query.count() >= 30
    assert 10 <= User.query.filter_by(role=Role.STUDENT).count() <= 15
    assert 8 <= User.query.filter_by(role=Role.EXPERT).count() <= 12


def test_all_regions_levels_and_many_fields_are_covered(full):
    regions = {c.region for c in Country.query}
    for region in ("Western Europe", "North America", "Oceania", "East Asia", "Middle East", "Africa", "Latin America"):
        assert region in regions
    assert {p.degree_level for p in Program.query} >= {"Bachelor", "Master", "PhD"}
    assert db.session.query(Program.field).distinct().count() >= 35
    languages = {t.strip() for (lang,) in db.session.query(Program.language).distinct() for t in lang.split(",")}
    assert len(languages) >= 10


# ---------------------------------------------------------------- uniqueness and references
@pytest.mark.parametrize("model", [Country, University, Program, Scholarship, Article])
def test_no_duplicate_slugs(full, model):
    slugs = [s for (s,) in db.session.query(model.slug)]
    assert len(slugs) == len(set(slugs))


def test_no_duplicate_university_names_or_short_names(full):
    names = [n for (n,) in db.session.query(University.name)]
    shorts = [n for (n,) in db.session.query(University.short_name)]
    assert len(names) == len(set(names)) and len(shorts) == len(set(shorts))


def test_references_are_valid(full):
    assert all(u.country is not None for u in University.query)
    assert all(p.university is not None for p in Program.query)
    for s in Scholarship.query:
        if s.university_id:
            assert s.university is not None and (s.country_id is None or s.university.country_id == s.country_id)
        if s.country_id:
            assert s.country is not None


def test_links_are_well_formed(full):
    for u in University.query:
        assert u.website_url.startswith("https://"), u.name
    for s in Scholarship.query:
        assert s.official_url.startswith("https://"), s.slug
    for c in Country.query:
        for line in (c.official_links or "").splitlines():
            label, _, url = line.partition("|")
            assert label.strip() and url.strip().startswith("https://"), c.slug


# ---------------------------------------------------------------- honesty rules
def test_nothing_is_marked_verified_or_given_invented_figures(full):
    for model in (Country, University, Program, Scholarship):
        assert model.query.filter(model.is_demo.is_(False)).count() == 0
        assert model.query.filter(model.last_verified.isnot(None)).count() == 0
    assert Program.query.filter(Program.annual_tuition_eur.isnot(None)).count() == 0
    assert Scholarship.query.filter(Scholarship.status != ScholarshipStatus.CHECK_OFFICIAL).count() == 0
    assert User.query.filter_by(is_demo=False).count() == 0


def test_generated_programs_record_no_requirements(full):
    generated = Program.query.filter(Program.description.like("%unverified demo record%")).all()
    assert len(generated) > 500
    assert all(p.requirements is None for p in generated)


def test_no_amounts_or_dates_in_new_scholarships(full):
    from seed_data import scholarships_more
    for row in scholarships_more.SCHOLARSHIPS:
        text = " ".join(str(v) for v in row.values())
        assert not re.search(r"[€$£]\s?\d|\d{1,3}(,\d{3})+|\b20\d\d\b", text), row["slug"]


def test_generated_descriptions_avoid_common_search_words(full):
    from seed_data.catalogue_builder import DESCRIPTION
    for word in ("data", "science", "engineering", "business", "computer"):
        assert not re.search(rf"\b{word}\b", DESCRIPTION.lower()), word


# ---------------------------------------------------------------- idempotency and activity
def test_seeding_again_creates_nothing(full):
    again = _seed_all()
    assert sum(again.values()) == 0


def test_every_demo_activity_reference_resolves(full):
    def program(name, short):
        return Program.query.join(University).filter(Program.name == name, University.short_name == short).first()

    for email, plan in demo_people.ACTIVITY.items():
        student = User.query.filter_by(email=email).one()
        for key in plan["programs"] + [a[0] for a in plan["applications"]]:
            assert program(*key) is not None, (email, key)
        for slug in plan["scholarships"]:
            assert Scholarship.query.filter_by(slug=slug).first() is not None, slug
        assert Application.query.filter_by(student_id=student.id).count() == len(plan["applications"])
        assert ShortlistItem.query.filter_by(student_id=student.id).count() >= len(plan["programs"])


def test_personas_vary_as_intended(full):
    profiles = [u.student_profile for u in User.query.filter_by(role=Role.STUDENT)]
    assert len({p.gpa_scale for p in profiles if p.gpa_scale}) >= 4
    assert len({p.english_test for p in profiles if p.english_test}) >= 4
    assert any(p.english_score is None for p in profiles)
    completion = {p.completion_percentage() for p in profiles}
    assert 100 in completion and min(completion) < 50
    statuses = {a.status for a in Application.query}
    assert len(statuses) >= 9


def test_core_dataset_is_unchanged_for_the_other_tests():
    core = catalogue.dataset("core")
    assert (len(core["countries"]), len(core["universities"]), len(core["programs"]), len(core["scholarships"])) \
        == (12, 32, 46, 22)
    assert core["people"] is None


def test_unknown_dataset_is_rejected():
    with pytest.raises(ValueError):
        catalogue.dataset("everything")


# ---------------------------------------------------------------- the searches the data should support
@pytest.mark.parametrize("query,expected_country,expected_words", [
    ("Computer Science Germany", "Germany", ("computer",)),
    ("AI Italy", "Italy", ("artificial intelligence", "computer")),
    ("Data Science Netherlands", "Netherlands", ("data science",)),
    ("Mechanical Engineering Canada", "Canada", ("mechanical",)),
    ("Business France", "France", ("business", "mba", "management", "finance")),
    ("Cybersecurity Ireland", "Ireland", ("cybersecurity",)),
    ("Electrical Engineering Sweden", "Sweden", ("electr",)),
    ("MBA UK", "United Kingdom", ("mba",)),
])
def test_example_searches_return_relevant_programs(full, query, expected_country, expected_words):
    _, results = search.run(query)
    hits = results["program"].hits
    assert hits, query
    for hit in hits:
        p = hit.record
        assert p.university.country.name == expected_country
        # A program also matches through its university's name (e.g. "business" at ESSEC Business School).
        text = f"{p.name} {p.field} {p.university.name}".lower()
        assert any(w in text for w in expected_words), (query, p.name)


def test_mba_is_a_specific_degree_not_any_masters(full):
    _, results = search.run("MBA UK")
    assert results["program"].count == Program.query.join(University).join(Country).filter(
        Program.name == "MBA", Country.name == "United Kingdom").count() >= 3


@pytest.mark.parametrize("country", ["Germany", "Italy"])
def test_scholarship_searches(full, country):
    _, results = search.run(f"scholarships {country}")
    assert results["scholarship"].count >= 3


@pytest.mark.parametrize("args,field", [
    ("field=Computer+Science&country=germany", "Computer Science"),
    ("field=Public+Health&level=Master", "Public Health"),
    ("field=Mechanical+Engineering&country=canada", "Mechanical Engineering"),
    ("field=Cybersecurity&country=ireland", "Cybersecurity"),
])
def test_finder_works_on_the_full_dataset(full, app_module, args, field):
    html = app_module.test_client().get("/finder/results?" + args).get_data(as_text=True)
    count = int(re.search(r"<dt>Programs</dt><dd>(\d+)</dd>", html).group(1))
    assert count > 0 and field in html
    assert "Strong match" not in html.split('class="finder-list"')[1]   # nothing is verified, so never "strong"
