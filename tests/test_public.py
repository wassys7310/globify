from datetime import date
"""Phase 2: public website, catalogue, search, content and tools."""
import re

import pytest

from app.extensions import db
from app.models import (FAQ, Article, AuditLog, ContactMessage, Country, Notification, Program, Role, Scholarship,
                        University)
from app.services.calculator import estimate_from
from app.services.catalog import like_pattern
from app.services.content import render_article
from app.utils.filters import safe_url
from seed import seed_catalog, seed_content
from tests.conftest import make_user


@pytest.fixture
def catalog(app):
    seed_catalog()
    seed_content()
    db.session.commit()


# ---------------------------------------------------------------------------
# Seed data honours the spec and the "never present demo data as verified" rule
# ---------------------------------------------------------------------------
def test_seed_meets_spec_counts(catalog):
    assert Country.query.count() == 12
    assert University.query.count() >= 25
    assert Program.query.count() >= 40
    assert Scholarship.query.count() >= 20
    assert FAQ.query.count() >= 20
    assert Article.query.filter_by(is_published=True).count() >= 15


def test_seed_is_idempotent(catalog):
    assert seed_catalog() == {"countries": 0, "universities": 0, "programs": 0, "scholarships": 0}
    assert seed_content() == {"faqs": 0, "articles": 0}


def test_seeded_records_are_labelled_demo_and_invent_no_fees(catalog):
    for model in (Country, University, Program, Scholarship):
        for record in model.query:
            assert record.is_demo and not record.is_verified
            assert record.verification_label == "Demo data - verify with official source"
            assert safe_url(record.official_url), f"{record} needs an official source"
    assert Program.query.filter(Program.annual_tuition_eur.isnot(None)).count() == 0
    assert Scholarship.query.filter(Scholarship.status != "check_official").count() == 0


def test_seeded_articles_are_not_marked_as_updated(catalog):
    for article in Article.query:
        assert article.updated_at == article.published_at


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
PUBLIC_PAGES = ["/", "/destinations", "/universities/", "/programs/", "/scholarships/", "/guides", "/faqs",
                "/experts", "/about", "/contact", "/cost-calculator", "/application-checklist", "/privacy",
                "/terms", "/cookies", "/search?q=data"]


@pytest.mark.parametrize("url", PUBLIC_PAGES)
def test_public_pages_render(client, catalog, url):
    assert client.get(url).status_code == 200


def test_public_pages_render_with_empty_catalogue(client):
    for url in PUBLIC_PAGES:
        assert client.get(url).status_code == 200, url


def test_detail_pages_render_with_demo_label(client, catalog):
    uni, program, scholarship = University.query.first(), Program.query.first(), Scholarship.query.first()
    for url in (f"/universities/{uni.id}", f"/programs/{program.id}", f"/scholarships/{scholarship.id}",
                f"/destinations/{uni.country.slug}"):
        html = client.get(url).get_data(as_text=True)
        assert "Demo data - verify with official source" in html, url
        assert 'rel="noopener noreferrer"' in html


def test_missing_records_return_404(client, catalog):
    for url in ("/universities/99999", "/programs/99999", "/scholarships/99999", "/destinations/atlantis",
                "/guides/does-not-exist"):
        assert client.get(url).status_code == 404, url


def test_unpublished_article_is_hidden(client, catalog):
    article = Article.query.first()
    article.is_published = False
    db.session.commit()
    assert client.get(f"/guides/{article.slug}").status_code == 404
    assert article.title not in client.get("/guides").get_data(as_text=True)


def test_homepage_shows_real_counts(client, catalog):
    html = client.get("/").get_data(as_text=True)
    assert f"<strong>{Program.query.count()}</strong>" in html
    assert "Catalogue entries marked" in html


def test_navigation_links_are_live(client, catalog):
    html = client.get("/").get_data(as_text=True)
    for path in ("/destinations", "/universities/", "/programs/", "/scholarships/", "/guides", "/experts",
                 "/faqs", "/privacy", "/cost-calculator"):
        assert f'href="{path}"' in html, path
    assert "footer-soon\" title" not in html  # every footer page now exists


# ---------------------------------------------------------------------------
# Filters, sorting, pagination
# ---------------------------------------------------------------------------
def test_university_country_filter(client, catalog):
    html = client.get("/universities/?country=italy").get_data(as_text=True)
    assert "Politecnico di Milano" in html
    assert "Delft University of Technology" not in html


def test_program_filters_combine(client, catalog):
    html = client.get("/programs/?field=Data+Science&level=Master&country=united-kingdom").get_data(as_text=True)
    assert "Showing 1–1 of 1 programs" in html
    assert "Master of Data Science" not in html  # the Sydney/UBC programs are filtered out


def test_program_duration_filter(client, catalog):
    html = client.get("/programs/?duration=12&view=list").get_data(as_text=True)
    assert "MSc Artificial Intelligence" in html  # Edinburgh / KU Leuven, 12 months
    assert "PhD Computer Science" not in html     # 60 months


def test_tuition_filter_only_matches_verified_figures(client, catalog):
    assert "No programs found" in client.get("/programs/?max_tuition=50000").get_data(as_text=True)
    program = Program.query.first()
    program.annual_tuition_eur = 4000               # a figure on an UNVERIFIED (demo) record...
    db.session.commit()
    assert "No programs found" in client.get("/programs/?max_tuition=5000").get_data(as_text=True)   # ...never matches
    program.is_demo, program.last_verified, program.official_url = False, date.today(), "https://example.org/fees"
    db.session.commit()                             # once verified, it does
    html = client.get("/programs/?max_tuition=5000").get_data(as_text=True)
    assert program.name in html and "Showing 1–1 of 1 programs" in html


def test_multi_country_scholarship_filter(client, catalog):
    html = client.get("/scholarships/?country=international").get_data(as_text=True)
    assert "Erasmus Mundus" in html
    assert "Chevening" not in html


def test_invalid_filter_values_are_ignored(client, catalog):
    for url in ("/universities/?country=<b>zz</b>&q=<b>zz</b>&sort=drop&level=Wizard&view=3d",
                "/programs/?university=abc&duration=7&max_tuition=-5&page=-1",
                "/scholarships/?status=secret"):
        response = client.get(url)
        assert response.status_code == 200
        assert "<b>zz</b>" not in response.get_data(as_text=True)


def test_like_wildcards_are_escaped(client, catalog):
    assert like_pattern("100%_x") == "%100\\%\\_x%"
    assert "No universities found" in client.get("/universities/?q=%25").get_data(as_text=True)


def test_out_of_range_page_is_clamped(client, catalog):
    html = client.get("/programs/?page=999").get_data(as_text=True)
    assert "Showing 37–46 of 46 programs" in html


@pytest.mark.parametrize("sort", ["name", "university", "duration", "tuition"])
def test_program_sorts(client, catalog, sort):
    assert client.get(f"/programs/?sort={sort}").status_code == 200


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def test_search_suggest_api(client, catalog):
    data = client.get("/api/search/suggest?q=delft").get_json()
    labels = [r["label"] for r in data["results"]]
    assert "Delft University of Technology" in labels
    assert all(r["url"].startswith("/") for r in data["results"])


def test_search_requires_two_characters(client, catalog):
    assert client.get("/api/search/suggest?q=d").get_json()["results"] == []
    assert "Enter at least two characters" in client.get("/search?q=d").get_data(as_text=True)


def test_search_finds_guides_and_escapes_query(client, catalog):
    html = client.get("/search?q=statement").get_data(as_text=True)
    visible = re.sub(r"</?mark>", "", html)          # matches are highlighted with <mark>
    assert "Writing a strong statement of purpose" in visible
    html = client.get('/search?q=<img src=x onerror=alert(1)>').get_data(as_text=True)
    assert "<img src=x" not in html


# ---------------------------------------------------------------------------
# Contact form
# ---------------------------------------------------------------------------
CONTACT = {"name": "Maria Lopez", "email": "Maria@Example.org", "topic": "General question",
           "subject": "Question about intakes", "message": "Hello, do most programs have a spring intake too?"}


def test_contact_form_stores_message_and_notifies_admins(client, app):
    admin = make_user(Role.ADMIN, "admin@test.io", "Ada Admin")
    response = client.post("/contact", data=CONTACT)
    assert response.status_code == 302
    msg = ContactMessage.query.one()
    assert msg.email == "maria@example.org" and msg.status == "new"
    assert Notification.query.filter_by(user_id=admin.id).count() == 1
    assert AuditLog.query.filter_by(action="contact.create").count() == 1


def test_contact_form_validation(client, app):
    response = client.post("/contact", data={**CONTACT, "email": "not-an-email", "message": "short"})
    assert response.status_code == 400
    assert ContactMessage.query.count() == 0


def test_contact_honeypot_stores_nothing(client, app):
    response = client.post("/contact", data={**CONTACT, "website": "http://spam.example"})
    assert response.status_code == 302
    assert ContactMessage.query.count() == 0


def test_contact_rate_limit(client, app):
    for _ in range(3):
        assert client.post("/contact", data=CONTACT).status_code == 302
    assert client.post("/contact", data=CONTACT).status_code == 429
    assert ContactMessage.query.count() == 3


def test_contact_prefills_correction_topic(client, app):
    html = client.get("/contact?topic=Report+incorrect+information&subject=Correction").get_data(as_text=True)
    assert '<option selected value="Report incorrect information">' in html


# ---------------------------------------------------------------------------
# Tools and helpers
# ---------------------------------------------------------------------------
def test_cost_estimate_arithmetic():
    est = estimate_from({"tuition": "3900", "rent": "650", "food": "250", "transport": "30", "visa": "120",
                         "months": "10", "currency": "gbp"})
    assert est.currency == "GBP"
    assert est.monthly_living == 930
    assert est.living_for_period == 9300
    assert est.yearly_total == 9300 + 3900 * 10 / 12
    assert est.first_year_total == est.yearly_total + 120


def test_cost_estimate_rejects_bad_input():
    est = estimate_from({"rent": "-5", "food": "abc", "months": "99", "currency": "XXX"})
    assert est.currency == "EUR" and est.months == 24
    assert set(est.errors) == {"rent", "food"}
    assert est.first_year_total == 0


def test_cost_calculator_page_shows_disclaimer(client):
    html = client.get("/cost-calculator?rent=500").get_data(as_text=True)
    assert "Estimate only. Actual costs vary." in html
    assert "€6,000" in html


def test_article_renderer_escapes_html():
    html, headings = render_article("## Intro\n<script>alert(1)</script>\n\n- **bold** [x](javascript:alert(1))\n- [ok](https://example.org)")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'href="javascript' not in html
    assert 'href="https://example.org"' in html and "<strong>bold</strong>" in html
    assert headings == [("intro", "Intro")]


def test_safe_url_blocks_script_urls():
    assert safe_url("javascript:alert(1)") is None
    assert safe_url(" data:text/html,x") is None
    assert safe_url("https://www.polimi.it") == "https://www.polimi.it"


def test_university_logo_initials_never_truncate_words(catalog):
    labels = {u.short_name: u.logo_initials for u in University.query}
    assert labels["TU Delft"] == "TUD" and labels["KU Leuven"] == "KUL"
    assert labels["Sorbonne"] == "SU" and labels["PoliMi"] == "PoliMi"
