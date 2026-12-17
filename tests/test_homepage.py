"""Public homepage redesign: real links only, real data only, working search, honest states."""
import re
from datetime import date
from urllib.parse import urlparse

import pytest

from app.extensions import db
from app.models import Article, Country, ExpertProfile, Program, Role, Scholarship, University
from app.utils import destinations
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    expert = make_user(Role.EXPERT, "advisor@test.io", "Ada Advisor")
    expert.expert_profile.title = "Senior Advisor"
    expert.expert_profile.is_available = True
    db.session.commit()


def _home(client):
    response = client.get("/")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _links(html):
    return {h.replace("&amp;", "&") for h in re.findall(r'href="([^"#][^"]*)"', html)
            if h.startswith("/") and not h.startswith("/static/")}


# ---------------------------------------------------------------------------
# Every link and button leads somewhere real
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("role", [None, Role.STUDENT, Role.EXPERT, Role.ADMIN])
def test_every_homepage_link_resolves(app, site, role):
    client = app.test_client()
    if role:
        make_user(role, f"home-{role}@test.io")
        login(client, f"home-{role}@test.io")
    html = _home(client)
    links = _links(html)
    # Experts and admins see fewer public menus (by design), so their homepage has fewer links.
    assert len(links) > (50 if role in (None, Role.STUDENT) else 40)
    for href in links:
        status = client.get(href).status_code
        assert status in (200, 302), (href, status)


def test_no_empty_or_javascript_links(client, site):
    html = _home(client)
    assert 'href=""' not in html and 'href="#"' not in html and "javascript:" not in html
    for form_action in re.findall(r'<form[^>]*action="([^"]+)"', html):
        assert urlparse(form_action).path in (
            "/search", "/programs/", "/universities/", "/scholarships/", "/logout"), form_action


def test_deadline_center_is_a_working_menu_link(client, site):
    """Phase 10 built the last planned menu item, so it is now a link and no longer marked "Soon"."""
    html = _home(client)
    assert '/student/deadlines"' in html and "Deadline Center" in html and "Deadline tracker" not in html


def test_planned_features_are_marked_and_not_links(client, site, monkeypatch):
    """No planned item is left in the real menu, so the marking is checked with an example one."""
    from app import navigation
    real = navigation.public_menu

    def with_planned_item():
        planned = navigation.MenuLink("Planned tool", "Not built yet", "calendar", soon=True)
        return [navigation.MenuGroup(g.key, g.label, g.links + (planned,), g.active) if g.key == "resources" else g
                for g in real()]
    monkeypatch.setitem(client.application.jinja_env.globals, "public_menu", with_planned_item)
    html = _home(client)
    soon_blocks = re.findall(r'<span class="menu-link is-soon" aria-disabled="true">(.*?)</span>\s*</li>', html, re.S)
    assert soon_blocks and all("<a " not in block for block in soon_blocks)
    assert "Requirement checker" in html and "Soon" in html
    assert "Automatic checker coming later" not in html        # the checker exists since Phase 8


def test_footer_has_no_placeholders_and_disclaimer_anchor_exists(client, site):
    html = _home(client)
    assert "footer-soon" not in html and "LinkedIn" not in html
    assert 'href="/terms#disclaimer"' in html
    assert 'id="disclaimer"' in client.get("/terms").get_data(as_text=True)


# ---------------------------------------------------------------------------
# Navigation reflects what exists
# ---------------------------------------------------------------------------
def test_menu_groups_and_guide_topics(client, site):
    html = _home(client)
    for key in ("resources", "about"):
        assert f'aria-controls="menu-{key}"' in html
    header = html.split("<main")[0]
    for href in ("/universities/", "/destinations", "/programs/", "/scholarships/"):   # direct links, no menu to open
        assert f'class="menu-direct' in header and f'href="{href}"' in header, href
    for href in ("/guides?category=Documents", "/guides?category=Visa+Information",
                 "/guides?category=Student+Life&q=accommodation", "/guides?category=Student+Life&q=arrival"):
        assert f'href="{href}"' in html.replace("&amp;", "&"), href


def test_guide_topics_disappear_without_content(client, site):
    Article.query.filter_by(category="Student Life").update({"is_published": False})
    db.session.commit()
    html = _home(client).replace("&amp;", "&")
    assert "category=Student+Life" not in html
    assert "/guides?category=Documents" in html   # other topics unaffected


@pytest.mark.parametrize("role,shown", [(None, True), (Role.STUDENT, True), (Role.EXPERT, False), (Role.ADMIN, False)])
def test_student_only_tools_follow_role(app, site, role, shown):
    client = app.test_client()
    if role:
        make_user(role, f"tools-{role}@test.io")
        login(client, f"tools-{role}@test.io")
    html = _home(client)
    assert ('href="/student/roadmap"' in html) is shown
    assert ("/student/compare?type=" in html) is shown


def test_menus_are_accessible_disclosures(client, site):
    html = _home(client)
    triggers = re.findall(r'<button class="menu-trigger[^"]*" type="button" aria-expanded="false"\s+aria-controls="(menu-\w+)"', html)
    assert len(triggers) == 2
    for panel_id in triggers:
        assert f'id="{panel_id}" hidden' in html
    assert 'role="menu"' not in html.split("<main")[0]   # site navigation, not an application menu


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def test_hero_search_uses_existing_backends(client, site):
    html = _home(client)
    assert 'action="/search"' in html and "data-search-box" in html
    finder = re.search(r'<form class="finder-filters"[^>]*action="([^"]+)"', html).group(1)
    assert finder == "/programs/"
    for name in ("q", "country", "level", "field"):
        assert f'name="{name}"' in html


def test_program_finder_filters_work(client, site):
    results = client.get("/programs/?country=italy&level=Master").get_data(as_text=True)
    italy_masters = (Program.query.join(University).join(Country)
                     .filter(Country.slug == "italy", Program.degree_level == "Master").count())
    assert f"of {italy_masters} programs" in results


def test_finder_options_come_from_the_database(client, site):
    html = _home(client)
    for country in Country.query:
        assert f'<option value="{country.slug}">{country.name}</option>' in html
    for (field,) in db.session.query(Program.field).distinct():
        assert f'<option value="{field}">' in html


# ---------------------------------------------------------------------------
# Real data only
# ---------------------------------------------------------------------------
def test_counts_match_the_database(client, site):
    html = _home(client)
    for count, label in ((Country.query.count(), "destinations"), (University.query.count(), "universities"),
                         (Program.query.count(), "programs"), (Scholarship.query.count(), "scholarships"),
                         (Article.query.filter_by(is_published=True).count(), "guides")):
        assert f"<strong>{count}</strong> {label}" in html


def test_no_invented_claims(client, site):
    text = re.sub(r"<[^>]+>", " ", _home(client)).lower()
    for phrase in ("success rate", "% of students", "top ranked", "ranked #", "guaranteed admission", "you are eligible",
                   "5 stars", "rating", "testimonial"):
        assert phrase not in text, phrase


def test_unverified_programs_say_so(client, site):
    html = _home(client)
    assert "Tuition and deadline not specified yet" in html
    assert "Demo data" in html


def test_verified_program_shows_its_tuition(client, site):
    program = (Program.query.join(University).filter(University.is_featured.is_(True)).order_by(Program.name).first())
    program.annual_tuition_eur, program.official_url = 3900, "https://example.org/program"
    program.last_verified, program.is_demo = date.today(), False
    db.session.commit()
    html = _home(client)
    # The card shows tuition as a labelled fact (design phase 2).
    assert re.search(r"Tuition</dt><dd>€3,900 per year</dd>", html) and "Verified" in html


def test_experts_show_only_stored_information(client, site):
    html = _home(client)
    assert "Ada Advisor" in html and "Senior Advisor" in html
    profile = ExpertProfile.query.join(ExpertProfile.user).filter_by(email="advisor@test.io").one()
    profile.is_available = False
    db.session.commit()
    assert "Ada Advisor" not in _home(client)


def test_guides_show_three_different_categories(client, site):
    html = _home(client)
    section = html.split('id="guides-title"')[1].split("</section>")[0]
    kickers = re.findall(r'<span class="entity-kicker">([^<]+)</span>', section)
    assert len(kickers) == 3 and len(set(kickers)) == 3


def test_sections_are_omitted_when_empty(client, app):
    html = _home(client)                       # empty database
    for heading in ("Featured universities", "Programs to explore", "Guides for every stage", "Common questions"):
        assert heading not in html
    assert "Everything you need to get started" in html


# ---------------------------------------------------------------------------
# Structure and assets
# ---------------------------------------------------------------------------
def test_heading_structure(client, site):
    html = _home(client)
    main = html.split("<main")[1].split("</main>")[0]
    assert main.count("<h1") == 1
    levels = [int(n) for n in re.findall(r"<h([1-6])", main)]
    assert all(b - a <= 1 for a, b in zip(levels, levels[1:])), "heading levels must not skip"


def test_homepage_stylesheet_is_page_specific(client, site):
    assert "css/home.css" in _home(client)
    assert "css/home.css" not in client.get("/programs/").get_data(as_text=True)


def test_repeated_card_actions_have_distinct_accessible_names(client, site):
    html = _home(client)
    compare_names = re.findall(r'Compare</span><span class="visually-hidden"> ([^<]+)</span>', html)
    assert len(compare_names) == len(set(compare_names)) > 1


def test_journey_stages_never_link_to_empty_guide_lists(client, site):
    Article.query.filter(Article.category.in_(["Visa Information", "Student Life"])).update(
        {"is_published": False}, synchronize_session=False)
    db.session.commit()
    html = _home(client).replace("&amp;", "&")
    assert "Read visa guides" not in html and "Read arrival guides" not in html
    assert html.count("Guides for this stage are on the way") == 2
    assert "category=Visa+Information" not in html


def test_save_buttons_name_their_item(app, site):
    make_user(Role.STUDENT, "saver@test.io")
    client = app.test_client()
    login(client, "saver@test.io")
    html = _home(client)
    labels = re.findall(r'aria-label="(Save [^"]+ to shortlist)"', html)
    assert len(labels) > 10 and len(labels) == len(set(labels))
    visitor = app.test_client().get("/").get_data(as_text=True)
    assert re.search(r'aria-label="Log in to save [^"]+"', visitor)


# ---------------------------------------------------------------------------
# Design phase 1: hero, destination explorer, journey, credit
# ---------------------------------------------------------------------------
def test_hero_wording_and_search_tabs(client, site):
    html = _home(client)
    title = re.search(r'<h1[^>]*id="hero-title"[^>]*>(.*?)</h1>', html, re.S).group(1)
    assert " ".join(re.sub(r"<[^>]+>", "", title).split()) == "Your Global Education Journey Starts Here."
    assert ("Discover the right universities, explore opportunities, find scholarships and manage your entire "
            "study abroad journey in one place.") in html
    hero = html.split('class="home-hero"')[1].split("</section>")[0]
    for path in ("/search", "/programs/", "/universities/", "/scholarships/"):
        assert f'method="get" action="{path}"' in hero, path
    assert hero.count('role="tab"') == 4 and hero.count('role="tabpanel"') == 4


@pytest.mark.parametrize("path", ["/universities/", "/scholarships/"])
def test_new_hero_tabs_send_parameters_the_lists_understand(client, site, path):
    """Each field in the tab filters the list: the result is smaller than the full list, never larger."""
    hero = _home(client).split('class="home-hero"')[1].split("</section>")[0]
    form = hero.split(f'action="{path}"')[1].split("</form>")[0]
    names = re.findall(r'<(?:input|select)[^>]*name="([^"]+)"', form)
    assert "q" in names and len(names) == 3

    def total(query=""):
        html = client.get(path + query).get_data(as_text=True)
        counted = re.search(r"Showing \d+\D+\d+ of ([\d,]+)", html)
        return int(counted.group(1).replace(",", "")) if counted else 0      # no line when nothing matches
    everything = total()
    for name in names[1:]:
        options = re.search(rf'<select[^>]*name="{name}".*?</select>', form, re.S).group(0)
        values = [v for v in re.findall(r'<option value="([^"]+)"', options)]
        assert values and any(total(f"?{name}={v}") < everything for v in values[:6]), name


def test_destination_explorer_matches_the_database(client, site):
    html = _home(client).split('id="destinations"')[1].split("</section>")[0]
    countries = {c.slug: c for c in Country.query.all()}
    assert {s for s in re.findall(r'class="stretched" href="/destinations/([^"]+)"', html)} == set(countries)
    for key, label, names in destinations.REGION_GROUPS:
        listed = sum(1 for c in countries.values() if c.region in names)
        if listed:
            assert re.search(rf'data-region="{key}"[^>]*>{label} <span class="region-count">{listed}</span>', html), key
            assert len(re.findall(rf'data-in="[^"]*\b{key}\b', html)) == listed


def test_every_flag_is_a_real_file_and_the_rest_fall_back_to_a_code(client, site):
    html = _home(client)
    for src in set(re.findall(r'src="(/static/images/flags/[^"?]+)', html)):
        assert client.get(src).status_code == 200, src
    assert destinations.flag_file("gb") == "images/flags/gb.svg"
    assert destinations.flag_file("XX") is None and destinations.flag_file(None) is None
    for country in Country.query.all():
        assert destinations.region_group(country.region), country.region
        assert destinations.capital(country.iso_code), country.iso_code


def test_globe_stops_cross_the_world_and_need_a_flag(client, site):
    stops = destinations.globe_stops(Country.query.all(), limit=8)
    assert len(stops) == 8 == len({c.id for c, _lat, _lng in stops})
    with_flag = {destinations.region_group(c.region) for c in Country.query.all() if destinations.flag_file(c.iso_code)}
    assert {destinations.region_group(c.region) for c, _lat, _lng in stops} == with_flag and len(with_flag) >= 3
    assert all(destinations.flag_file(c.iso_code) and abs(lat) <= 90 and abs(lng) <= 180 for c, lat, lng in stops)
    assert destinations.globe_stops([]) == []


def test_journey_has_the_seven_stops_in_order(client, site):
    html = _home(client)
    assert re.findall(r'class="route-name">([^<]+)<', html) == [
        "Explore", "Shortlist", "Apply", "Documents", "Visa", "Travel", "Arrive"]
    stops = re.findall(r'id="(stop-[^"]+)" aria-controls="([^"]+)"', html)
    assert all(f'id="{panel}" aria-labelledby="{tab}"' in html for tab, panel in stops)


def test_homepage_credit_and_single_theme_toggle(client, site):
    html = _home(client)
    assert html.split("<footer")[1].count("Developed By Waseem Akram | Software Engineer") == 1
    assert html.count("data-theme-toggle") == 1
