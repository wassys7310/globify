"""Country Intelligence Hub: derived counts and lists, structured CountryInfo with per-fact verification,
honest missing-data states, grouped official resources, cross-links, admin editing, privacy and performance."""
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import (Application, Country, CountryInfo, Program, Role, Scholarship, StudentNote, University)
from app.services import country_hub
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


def _page(client, slug="germany"):
    response = client.get(f"/destinations/{slug}")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _section(html, section_id):
    start = html.find(f'id="{section_id}-title"')
    assert start != -1, section_id
    end = html.find('<section class="hub-section', start)
    return html[start:end if end != -1 else None]


# 1-2 ----------------------------------------------------------------------------------------
def test_every_country_page_renders(client, site):
    for country in Country.query.all():
        html = _page(client, country.slug)
        for sid in ("facts", "overview", "fields", "universities", "programs", "costs", "scholarships", "apply",
                    "requirements", "visa", "accommodation", "healthcare", "student-life", "work", "after", "resources"):
            assert f'id="{sid}-title"' in html, (country.slug, sid)


def test_unknown_country_is_404(client, site):
    assert client.get("/destinations/atlantis").status_code == 404


# 3-6. Counts and associations come from the database --------------------------------------------
def test_counts_match_the_database(client, site):
    germany = Country.query.filter_by(slug="germany").one()
    unis = University.query.filter_by(country_id=germany.id).count()
    progs = Program.query.join(University).filter(University.country_id == germany.id).count()
    schols = Scholarship.query.filter(db.or_(Scholarship.country_id == germany.id,
                                             Scholarship.university.has(University.country_id == germany.id))).count()
    data = country_hub.summary(germany)
    assert data["counts"] == {"universities": unis, "programs": progs, "scholarships": schols}
    hero = _page(client).split('class="hub-main"')[0]
    assert f"{unis} universities listed" in hero and f"{progs} programs listed" in hero


def test_listed_records_all_belong_to_the_country(site):
    germany = Country.query.filter_by(slug="germany").one()
    data = country_hub.summary(germany)
    assert all(u.country_id == germany.id for u, _ in data["universities"])
    assert all(p.university.country_id == germany.id for p in data["programs"])
    assert all(s.country_id == germany.id or (s.university and s.university.country_id == germany.id)
               for s in data["scholarships"])
    for u, n in data["universities"]:
        assert n == Program.query.filter_by(university_id=u.id).count()


# 7-10. Links into existing features keep the country ---------------------------------------------
def test_field_and_program_links_preserve_the_country(client, site):
    html = _page(client)
    fields = _section(html, "fields")
    links = re.findall(r'href="(/programs/\?[^"]+)"', fields)
    assert links and all("country=germany" in link for link in links)
    first = links[0].replace("&amp;", "&")
    assert client.get(first).status_code == 200
    assert 'href="/programs/?country=germany"' in html and 'href="/universities/?country=germany"' in html
    assert 'href="/scholarships/?country=germany"' in html


def test_finder_and_cost_planner_links(client, site):
    html = _page(client)
    assert 'href="/finder/?country=germany"' in html and 'href="/cost-calculator"' in html
    wizard = client.get("/finder/?country=germany").get_data(as_text=True)
    assert 'value="germany" checked' in wizard                    # the Finder opens with Germany chosen
    assert "Estimate only. Actual costs vary." in _section(html, "costs")


# 11-12. Official links: grouped, validated ------------------------------------------------------
def test_official_links_are_grouped_and_validated(client, site):
    germany = Country.query.filter_by(slug="germany").one()
    germany.official_links = ("Study portal|https://example.org/study|Education\n"
                              "Visas|https://example.org/visa|Immigration\n"
                              "Evil|javascript:alert(1)|Immigration\n"
                              "Plain|https://example.org/plain\n"
                              "Odd category|https://example.org/odd|Nonsense")
    db.session.commit()
    assert [c for c, _ in germany.official_link_groups] == ["Education", "Immigration", "Other official resources"]
    html = _page(client)
    assert "javascript:alert" not in html
    assert "https://example.org/visa" in _section(html, "visa")         # immigration links appear under visas


def test_admin_rejects_invalid_official_links_and_categories(app, site):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    country = Country.query.filter_by(slug="germany").one()
    base = {"name": country.name, "is_demo": "y"}
    for bad, message in (("Label|ftp://x.org", "Check this line"), ("Label|https://x.org|Tourism", "Unknown category")):
        r = c.post(f"/admin/countries/{country.id}/edit", data={**base, "official_links": bad})
        assert message in r.get_data(as_text=True)
    ok = c.post(f"/admin/countries/{country.id}/edit",
                data={**base, "official_links": "Visas|https://example.org/v|Immigration", "currency": "eur"})
    assert ok.status_code == 302
    db.session.refresh(country)
    assert country.currency == "EUR" and country.links_in("Immigration") == [("Visas", "https://example.org/v")]


# 13-17. Missing and demo information is honest ----------------------------------------------------
def test_missing_topics_say_so_without_inventing_anything(client, site):
    html = _page(client, "united-kingdom")
    assert "Visa information is not currently available in the Globify catalogue." in _section(html, "visa")
    assert "Visa rules can change." in _section(html, "visa")
    assert "Part-time work information is not currently available." in _section(html, "work")
    assert "Accommodation information is not available yet." in _section(html, "accommodation")
    assert "Healthcare information is not available yet." in _section(html, "healthcare")
    assert "Country-level tuition estimate is not available." in _section(html, "costs")
    assert "Deadlines vary by university and program." in _section(html, "apply")
    visa = re.sub(r"<[^>]+>", " ", _section(html, "visa"))
    assert not re.search(r"\b\d+\s*hours\b|£|€\s?\d|\$\s?\d|\bdays\b", visa)       # no invented limits or fees


def test_demo_data_is_visibly_labelled(client, site):
    html = _page(client)
    assert "Demo data" in html.split('class="hub-main"')[0]        # hero status
    assert 'class="verify-note is-demo' in html


def test_unverified_tuition_is_never_shown_as_a_price(client, site):
    program = Program.query.join(University).join(Country).filter(Country.slug == "germany").first()
    program.annual_tuition_eur = 1234                            # a figure exists, but it is NOT verified
    db.session.commit()
    costs = _section(_page(client), "costs")
    programs = _section(_page(client), "programs")
    assert "1,234" not in costs and "1,234" not in programs
    assert "No program in Germany has verified tuition" in costs
    program.is_demo, program.last_verified, program.official_url = False, date.today(), "https://example.org"
    db.session.commit()
    costs = " ".join(_section(_page(client), "costs").split())
    assert "Verified tuition is listed for 1 program: €1,234 per year." in costs


def test_verified_country_information_shows_its_source_and_date(client, site):
    germany = Country.query.filter_by(slug="germany").one()
    db.session.add(CountryInfo(country=germany, topic="visa", summary="Official visa summary for testing.",
                               source_label="Test Ministry", official_url="https://example.org/visa-source",
                               last_verified=date(2026, 9, 1), is_demo=False))
    db.session.add(CountryInfo(country=germany, topic="accommodation", summary="Demo accommodation note."))
    db.session.commit()
    html = _page(client)
    visa = _section(html, "visa")
    assert "Official visa summary for testing." in visa and "Last verified 01 Sep 2026" in visa
    assert "https://example.org/visa-source" in visa and "Test Ministry" in visa and "Verified" in visa
    accommodation = _section(html, "accommodation")
    assert "Demo accommodation note." in accommodation and "Demo data" in accommodation
    assert "Verify with the official source" in accommodation


def test_no_generated_deadlines(client, site):
    apply = re.sub(r"<[^>]+>", " ", _section(_page(client), "apply"))
    assert not re.search(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d", apply)
    assert "not specific rules for Germany" in apply


# 18. Privacy --------------------------------------------------------------------------------
def test_no_private_data_appears(app, client, site):
    student = make_user(Role.STUDENT, "private@test.io", "Priscilla Private")
    expert = make_user(Role.EXPERT, "adviser@test.io", "Adam Adviser")
    program = Program.query.join(University).join(Country).filter(Country.slug == "germany").first()
    db.session.add(Application(student_id=student.id, program_id=program.id, notes="SECRET-APPLICATION-NOTE"))
    db.session.add(StudentNote(student_id=student.id, expert_id=expert.id, body="SECRET-EXPERT-NOTE"))
    db.session.commit()
    for viewer in (client, app.test_client()):
        html = _page(viewer)
        for secret in ("Priscilla", "private@test.io", "SECRET-APPLICATION-NOTE", "SECRET-EXPERT-NOTE"):
            assert secret not in html


# Admin: structured information is edited through the existing admin, with verification rules -----
def test_admin_country_information_crud_and_verification_rules(app, site):
    make_user(Role.ADMIN, "adm@test.io")
    c = app.test_client()
    login(c, "adm@test.io")
    germany = Country.query.filter_by(slug="germany").one()
    base = {"country_id": germany.id, "topic": "healthcare", "summary": "From the official source."}
    future = c.post("/admin/country_info/new", data={**base, "official_url": "https://example.org",
                                                     "last_verified": (date.today() + timedelta(days=3)).isoformat()})
    assert "cannot be in the future" in future.get_data(as_text=True)
    unsourced = c.post("/admin/country_info/new", data=base)             # is_demo unchecked = verified
    assert "Add the official source URL" in unsourced.get_data(as_text=True)
    ok = c.post("/admin/country_info/new", data={**base, "is_demo": "y"})
    assert ok.status_code == 302
    info = CountryInfo.query.filter_by(country_id=germany.id, topic="healthcare").one()
    assert info.is_demo and not info.is_verified
    from app.models import AuditLog
    assert AuditLog.query.filter_by(entity_type="country_info").count() >= 1
    assert "From the official source." in _section(_page(app.test_client()), "healthcare")


def test_non_admins_cannot_edit_country_information(app, site):
    make_user(Role.EXPERT, "exp@test.io")
    c = app.test_client()
    login(c, "exp@test.io")
    assert c.get("/admin/country_info").status_code == 403


# Performance --------------------------------------------------------------------------------
def test_query_count_does_not_grow_with_the_catalogue(app, client, site):
    counter = {"n": 0}

    def count(*_a, **_k):
        counter["n"] += 1

    def queries(slug):
        counter["n"] = 0
        event.listen(db.engine, "before_cursor_execute", count)
        try:
            client.get(f"/destinations/{slug}")
        finally:
            event.remove(db.engine, "before_cursor_execute", count)
        return counter["n"]

    client.get("/destinations/germany")
    small = queries("austria")
    germany = Country.query.filter_by(slug="germany").one()
    for i in range(15):                                   # a much bigger catalogue for Germany
        uni = University(country=germany, name=f"Test University {i}", slug=f"test-university-{i}", city=f"City {i}")
        db.session.add(uni)
        for j in range(4):
            db.session.add(Program(university=uni, name=f"MSc Test {i}-{j}", slug=f"msc-test-{i}-{j}",
                                   degree_level="Master", field="Physics"))
    db.session.commit()
    big = queries("germany")
    assert big - small <= 3, (small, big)


# Structured data for a future comparison ----------------------------------------------------------
def test_structured_summary_is_plain_data(site):
    import json
    data = country_hub.structured(Country.query.filter_by(slug="germany").one())
    json.dumps(data)                                       # serialisable: no model objects or markup
    assert data["currency"] == "EUR" and data["counts"]["programs"] > 0 and "topics" in data


# 19. Mobile structure ----------------------------------------------------------------------
def test_mobile_structure(client, site):
    html = _page(client)
    assert 'name="viewport"' in html and "hub.css" in html and "hub.js" in html
    assert html.count("<h1") == 1 and 'aria-label="On this page"' in html


# 20-22. Existing features ---------------------------------------------------------------------
@pytest.mark.parametrize("url", ["/destinations", "/programs/?country=germany", "/universities/?country=germany",
                                 "/scholarships/?country=germany", "/finder/results?country=germany",
                                 "/search?q=germany", "/cost-calculator", "/application-checklist"])
def test_existing_features_still_work(client, site, url):
    assert client.get(url).status_code == 200


def test_country_names_read_naturally_in_sentences(client, site):
    html = _page(client, "united-kingdom")
    assert '<h1 class="hub-name">Study in the United Kingdom</h1>' in html
    assert "Study in United Kingdom" not in html
    assert '<h1 class="hub-name">Study in Germany</h1>' in _page(client, "germany")
