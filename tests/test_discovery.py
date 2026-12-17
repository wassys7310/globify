"""Design phase 2: discovery listings, shared cards, filters and the tabbed detail pages."""
import re
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import Country, Program, ProgramDeadline, Scholarship, University
from app.services import catalog as catalog_service
from tests.conftest import login
from tests.test_public import catalog  # noqa: F401  (fixture)

LISTS = ("/universities/", "/programs/", "/scholarships/", "/destinations")
CREDIT = "Developed By Waseem Akram | Software Engineer"


def _get(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    return response.get_data(as_text=True)


def _details():
    return (f"/universities/{University.query.first().id}", f"/programs/{Program.query.first().id}",
            f"/scholarships/{Scholarship.query.first().id}", f"/destinations/{Country.query.first().slug}")


def _verify(program, tuition):
    program.annual_tuition_eur, program.official_url = tuition, "https://example.org/program"
    program.is_demo, program.last_verified = False, date.today()


# ---------------- Listings ----------------

@pytest.mark.parametrize("url", LISTS)
def test_listings_have_the_live_regions_and_work_as_plain_forms(client, catalog, url):
    html = _get(client, url)
    for part in ("data-live-root", "data-live-form", 'data-live="results"', "data-total=", 'id="f-q"', "js/catalog.js"):
        assert part in html, part
    assert html.count("<h1") == 1 and CREDIT in html
    assert re.search(r'<form id="filter-form"[^>]*method="get"', html)


@pytest.mark.parametrize("url", LISTS[:3])
def test_filter_drawer_markup(client, catalog, url):
    html = _get(client, url)
    assert "data-filter-drawer" in html and "data-drawer-close" in html and "data-drawer-apply" in html
    assert re.search(r'<button[^>]*data-drawer-open[^>]*aria-expanded="false"', html)


def test_empty_catalogue_listings_render(client):
    for url in LISTS:
        _get(client, url)


def test_university_type_filter_appears_only_with_recorded_types(client, catalog):
    assert "No institution types have been recorded yet" in _get(client, "/universities/")
    university = University.query.first()
    university.institution_type = "Public"
    db.session.commit()
    html = _get(client, "/universities/?type=Public")
    assert "Showing 1–1 of 1 universities" in html and university.name in html
    assert "No institution types have been recorded yet" not in html
    total = University.query.count()
    assert f"of {total} universities" in _get(client, "/universities/?type=Imaginary")


def test_university_tuition_filter_uses_verified_program_fees_only(client, catalog):
    assert 'name="max_tuition"' not in _get(client, "/universities/")       # nothing to filter by yet
    cheap, dear = University.query.filter(University.programs.any()).limit(2).all()
    _verify(cheap.programs[0], 1500)
    _verify(dear.programs[0], 30000)
    db.session.commit()
    html = _get(client, "/universities/?max_tuition=5000")
    assert "Showing 1–1 of 1 universities" in html and cheap.name in html
    assert "€1,500 per year" in html
    # An unverified figure never counts.
    cheap.programs[0].last_verified = None
    db.session.commit()
    assert "No universities found" in _get(client, "/universities/?max_tuition=5000")


def test_lowest_tuition_sort_puts_verified_fees_first(client, catalog):
    last = University.query.filter(University.programs.any()).order_by(University.name.desc()).first()
    _verify(last.programs[0], 900)
    db.session.commit()
    html = _get(client, "/universities/?sort=tuition")
    first = re.search(r'class="entity-title"><a class="stretched" href="/universities/(\d+)"', html)
    assert int(first.group(1)) == last.id


def test_cities_and_universities_follow_the_chosen_country(app, catalog):
    everywhere = catalog_service.university_options()["cities"]
    german = catalog_service.university_options("germany")["cities"]
    assert german and set(german) < set(everywhere)
    ids = [int(value) for value, _ in catalog_service.program_options("germany")["universities"]]
    assert ids and {db.session.get(University, i).country.slug for i in ids} == {"germany"}


def test_university_chips_remove_one_filter_each(client, catalog):
    html = _get(client, "/universities/?country=germany&level=Master&sort=programs").replace("&amp;", "&")
    chips = re.findall(r'class="filter-chip" href="([^"]+)"', html)
    assert len(chips) == 2
    assert any("level=Master" in c and "country=" not in c for c in chips)
    assert any("country=germany" in c and "level=" not in c for c in chips)
    assert 'href="/universities/">Clear all filters' in html


def test_destination_search_region_and_sort(client, catalog):
    assert "Study in" not in _get(client, "/destinations?q=zzzz") and "No destinations match" in _get(client, "/destinations?q=zzzz")
    html = _get(client, "/destinations?q=german")
    assert ">Germany</a>" in html
    region = Country.query.filter_by(slug="germany").one().region
    html = client.get("/destinations", query_string={"region": region}).get_data(as_text=True)
    names = re.findall(r'class="dest-name"><a class="stretched" href="/destinations/([\w-]+)"', html)
    assert set(names) == {c.slug for c in Country.query.filter_by(region=region)}
    html = _get(client, "/destinations?sort=universities")
    names = re.findall(r'class="dest-name"><a class="stretched" href="/destinations/([\w-]+)"', html)
    sizes = [len(Country.query.filter_by(slug=n).one().universities) for n in names]
    assert sizes == sorted(sizes, reverse=True)


# ---------------- Cards ----------------

def test_cards_never_invent_missing_facts(client, catalog):
    universities, programs, scholarships = (_get(client, u) for u in LISTS[:3])
    assert "Tuition not verified yet" in universities and "Type not recorded yet" in universities
    assert "Tuition and deadline not specified yet" in programs
    assert "Deadline not specified" in scholarships and "date-tile" not in scholarships
    for html in (universities, programs, scholarships):
        assert "Demo data" in html


def test_program_card_shows_the_next_verified_deadline_only(client, catalog):
    program = Program.query.order_by(Program.name).first()
    when = date.today() + timedelta(days=40)
    deadline = ProgramDeadline(program_id=program.id, intake="September", deadline=when, is_demo=False,
                               last_verified=date.today(), official_url="https://example.org/dates")
    db.session.add(deadline)
    db.session.commit()
    url = f"/programs/?university={program.university_id}"
    assert "Next verified deadline" in _get(client, url)
    deadline.last_verified = None
    db.session.commit()
    assert "Next verified deadline" not in _get(client, url)


@pytest.mark.parametrize("url", LISTS[:3])
def test_compare_is_for_visitors_and_students(client, users, catalog, url):
    assert "data-compare=" in _get(client, url)
    login(client, "expert@test.io")
    assert "data-compare=" not in _get(client, url)


# ---------------- Detail pages ----------------

def test_detail_tabs_point_at_their_panels(client, catalog):
    for url in _details():
        html = _get(client, url)
        tabs = re.findall(r'class="hub-tab" id="tab-([\w-]+)" href="#panel-([\w-]+)"', html)
        panels = re.findall(r'class="hub-panel" id="panel-([\w-]+)" data-panel', html)
        assert len(tabs) >= 6 and [a for a, _ in tabs] == [b for _, b in tabs] == panels, url
        # Every link into this page has a target, and no id is used twice.
        ids = re.findall(r'\sid="([^"]+)"', html)
        assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]
        assert all(target in ids for target in re.findall(r'href="#([\w-]+)"', html)), url
        assert html.count("<h1") == 1 and CREDIT in html


def test_record_card_counts_what_is_really_there(client, catalog):
    for url in _details():
        html = _get(client, url)
        have, total = map(int, re.search(r"<strong>(\d+) of (\d+)</strong> topics have information", html).groups())
        assert html.count('<li class="is-there">') == have and html.count('<li class="is-not">') == total - have


def test_panels_are_readable_without_javascript(client, catalog):
    for url in _details():
        assert not re.search(r'class="hub-panel"[^>]*hidden', _get(client, url)), url


def test_scholarship_hero_marks_a_missing_deadline(client, catalog):
    html = _get(client, f"/scholarships/{Scholarship.query.first().id}").split('class="hub-main"')[0]
    assert "No verified deadline yet" in html and "date-tile" not in html


def test_compare_page_is_titled_by_kind(client, users, catalog):
    login(client, "student@test.io")
    ids = [s.id for s in Scholarship.query.limit(2)]
    assert "Compare scholarships" in _get(client, f"/student/compare?type=scholarship&ids={ids[0]}&ids={ids[1]}")
