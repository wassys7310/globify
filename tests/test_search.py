"""Global search: relevance, filters, URLs, pagination, suggestions, privacy, security, performance."""
import re

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import (FAQ, Application, Article, Country, Message, Program, Role, Scholarship, SearchStat,
                        StudentNote, StudentProfile, University)
from app.services import search as engine
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def site(app):
    seed_catalog()
    seed_content()
    db.session.commit()


def _text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def _page(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    return response.get_data(as_text=True)


def _names(results, kind):
    return [h.name for h in results[kind].hits]


# ---------------------------------------------------------------------------
# 1-2. Page loads, discovery page
# ---------------------------------------------------------------------------
def test_empty_search_shows_discovery_with_real_data(client, site):
    html = _page(client, "/search")
    assert "Try a search" in html and "Browse the catalogue" in html
    assert f"{Program.query.count()} listed" in html and f"{University.query.count()} listed" in html
    assert "Italy" in html and "popular" not in _text(html).lower()   # no invented popularity


def test_short_query_explains_minimum(client, site):
    assert "Enter at least two characters" in _page(client, "/search?q=d")


# ---------------------------------------------------------------------------
# 3-8. Each type, and mixed results
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("query,kind,expected", [
    ("MSc Machine Learning", "program", "MSc Machine Learning"),
    ("Politecnico", "university", "Politecnico di Milano"),
    ("Italy", "country", "Italy"),
    ("DAAD", "scholarship", "DAAD Scholarships"),
    ("statement of purpose", "guide", "Writing a strong statement of purpose"),
    ("scholarships international", "faq", "Are there scholarships for international students?"),
])
def test_each_type_is_searchable(app, site, query, kind, expected):
    with app.test_request_context():
        _, results = engine.run(query)
        assert expected in _names(results, kind)[:3]


def test_multi_type_query_matches_across_fields(app, site):
    with app.test_request_context():
        _, r = engine.run("computer science italy")
        assert _names(r, "program") == ["MSc Computer Science and Engineering"]
        assert set(_names(r, "university")) == {"Politecnico di Milano", "Politecnico di Torino"}
        assert _names(r, "country") == ["Italy"]
        # Italian scholarships open to all fields are relevant to a subject + place search
        assert set(_names(r, "scholarship")) == {"DSU Regional Right-to-Study Grants",
                                                 "Italian Government Scholarships for Foreign Students"}


def test_mixed_results_page_groups_types(client, site):
    html = _page(client, "/search?q=computer+science+italy")
    for heading in ('id="grp-program"', 'id="grp-university"', 'id="grp-scholarship"', 'id="grp-country"'):
        assert heading in html
    assert "6 results" in _text(html)


# ---------------------------------------------------------------------------
# Relevance
# ---------------------------------------------------------------------------
def test_exact_name_ranks_first(app, site):
    with app.test_request_context():
        _, r = engine.run("MSc Machine Learning")
        assert _names(r, "program")[0] == "MSc Machine Learning"


def test_short_words_match_whole_words_only(app, site):
    with app.test_request_context():
        _, r = engine.run("AI")
        assert r["program"].count
        for hit in r["program"].hits:
            text = " ".join(filter(None, (hit.record.name, hit.record.field, hit.record.description))).lower()
            assert "artificial intelligence" in text or re.search(r"\bai\b", text), hit.name
        assert r["country"].count == 0   # "ai" inside "Sustainability" doesn't count


def test_degree_words_match_degree_level(app, site):
    with app.test_request_context():
        _, r = engine.run("masters data science")
        assert r["program"].count and all(h.record.degree_level == "Master" for h in r["program"].hits)
        _, r = engine.run("bachelor data science")
        assert _names(r, "program") == ["BSc Data Science"]


def test_type_words_order_results(app, site):
    with app.test_request_context():
        parsed, r = engine.run("Germany universities")
        assert parsed.type_hints == ["university"] and next(iter(r)) == "university"
        assert all(h.record.country.name == "Germany" for h in r["university"].hits)
        _, r = engine.run("scholarships")
        assert r["scholarship"].count == Scholarship.query.count()


def test_all_fields_rule_needs_a_place_and_a_real_subject(app, site):
    with app.test_request_context():
        _, r = engine.run("data science")
        assert all("all fields" not in (h.record.fields or "").lower() for h in r["scholarship"].hits)
        _, r = engine.run("xyzzyq italy")
        assert r["scholarship"].count == 0


def test_ranking_is_deterministic(app, site):
    with app.test_request_context():
        first = [[h.record.id for h in res.hits] for res in engine.run("engineering")[1].values()]
        second = [[h.record.id for h in res.hits] for res in engine.run("engineering")[1].values()]
        assert first == second


# ---------------------------------------------------------------------------
# 9. Filters
# ---------------------------------------------------------------------------
def test_country_and_degree_filters(client, site):
    html = _page(client, "/search?q=engineering&type=program&country=germany&level=Master")
    count = (Program.query.join(University).join(Country)
             .filter(Country.slug == "germany", Program.degree_level == "Master")
             .filter(db.or_(Program.name.ilike("%engineering%"), Program.field.ilike("%engineering%"),
                            Program.description.ilike("%engineering%"))).count())
    assert f"of {count} programs" in html and "Country: Germany" in html


def test_filters_accept_names_as_well_as_slugs(client, site):
    assert _page(client, "/search?q=engineering&country=Italy").count("Country: Italy") == 1


def test_unknown_filter_values_are_ignored(client, site):
    html = _page(client, "/search?q=engineering&country=atlantis&level=<b>x</b>&status=secret")
    assert "active-filters" not in html and "<b>x</b>" not in html


def test_country_filter_hides_guides_and_faqs_on_all_tab(client, site):
    html = _page(client, "/search?q=scholarship&country=italy")
    assert 'id="grp-guide"' not in html and 'id="grp-faq"' not in html
    assert "Guides and FAQs are hidden while one is set" in html


def test_type_specific_filters_only_on_their_tab(client, site):
    all_tab = _page(client, "/search?q=engineering")
    assert 'id="sf-country"' in all_tab and 'id="sf-field"' not in all_tab
    assert 'id="sf-field"' in _page(client, "/search?q=engineering&type=program")
    assert 'id="sf-status"' in _page(client, "/search?q=scholarship&type=scholarship")


def test_every_filter_option_changes_results(app, site):
    """No decorative filters: each option offered on the program tab narrows or keeps real results."""
    with app.test_request_context():
        for spec, choices in engine.filter_options("program"):
            value = choices[0][0]
            _, r = engine.run("", kind="program", filters={spec.name: value})
            assert r["program"].count <= Program.query.count()
            assert r["program"].count > 0, (spec.name, value)


# ---------------------------------------------------------------------------
# 10-11. URLs and pagination
# ---------------------------------------------------------------------------
def test_state_lives_in_the_url(client, site):
    html = _page(client, "/search?q=engineering&type=program&country=germany&sort=name")
    assert 'value="engineering"' in html
    assert re.search(r'<option value="germany" selected>', html)
    assert re.search(r'<option value="name" selected>', html)
    assert 'aria-current="page"' in html.split('class="search-tabs"')[1].split("</nav>")[0]


def test_pagination(client, site):
    first = _page(client, "/search?q=engineering&type=university")
    second = _page(client, "/search?q=engineering&type=university&page=2")
    assert "Showing 1–20 of" in first and "Showing 21–" in second
    names = lambda h: set(re.findall(r'class="stretched" href="/universities/(\d+)"', h))  # noqa: E731
    assert names(first).isdisjoint(names(second))
    assert "Showing 21–" in _page(client, "/search?q=engineering&type=university&page=999")  # clamped


def test_tab_counts_are_real(client, app, site):
    html = _page(client, "/search?q=engineering")
    with app.test_request_context():
        _, r = engine.run("engineering")
    for kind, result in r.items():
        assert re.search(rf'{engine.PLURALS[kind]} <span class="tab-count">{result.count}</span>', html)


# ---------------------------------------------------------------------------
# 12. No results
# ---------------------------------------------------------------------------
def test_no_results_page(client, site):
    html = _page(client, "/search?q=xyzzyq")
    assert "No matches for “xyzzyq”" in html and "Clear search" in html and "Or browse" in html
    assert 'id="search-filters"' not in html and 'id="grp-' not in html


def test_related_results_only_when_nothing_matches(client, site):
    html = _page(client, "/search?q=xyzzy+italy")
    assert "No exact matches" in html and "matches “italy”" in html
    assert "No exact matches" not in _page(client, "/search?q=computer+science+italy")


# ---------------------------------------------------------------------------
# 13. Suggestions
# ---------------------------------------------------------------------------
def test_suggestions(client, site):
    data = client.get("/api/search/suggest?q=comp").get_json()
    assert 1 <= len(data["results"]) <= 8
    assert {"type", "type_label", "label", "detail", "url"} <= set(data["results"][0])
    assert all(r["url"].startswith("/") for r in data["results"])
    assert client.get("/api/search/suggest?q=c").get_json()["results"] == []
    assert client.get("/api/search/suggest?q=xyzzyq").get_json()["results"] == []


def test_suggestions_respect_type_hints(client, site):
    data = client.get("/api/search/suggest?q=germany+universities").get_json()
    assert data["results"][0]["type"] == "university"


# ---------------------------------------------------------------------------
# 15-16. Privacy: only public information
# ---------------------------------------------------------------------------
def test_private_data_is_never_searchable(client, app, site):
    """Every private record below contains the word; searching it must find none of them."""
    word = "Zanzibarquokka"
    student = make_user(Role.STUDENT, "private@test.io", f"{word} Student")
    expert = make_user(Role.EXPERT, "exp@test.io", f"{word} Expert")
    StudentProfile.query.filter_by(user_id=student.id).one().career_goals = f"{word} career goal"
    program = Program.query.first()
    db.session.add_all([
        Application(student_id=student.id, program_id=program.id, notes=f"{word} application note"),
        Message(sender_id=student.id, recipient_id=expert.id, body=f"{word} private message"),
        StudentNote(student_id=student.id, expert_id=expert.id, body=f"{word} expert note"),
        Article(title=f"{word} unpublished draft", slug="secret-draft", category="Finance", body=word, is_published=False),
        FAQ(question=f"{word} hidden question?", answer=word, is_published=False),
    ])
    db.session.commit()
    private_texts = (f"{word} Student", f"{word} Expert", f"{word} career goal", f"{word} application note",
                     f"{word} private message", f"{word} expert note", f"{word} unpublished draft",
                     f"{word} hidden question")
    as_student = app.test_client()
    login(as_student, "private@test.io")
    for c in (client, as_student):
        html = _page(c, f"/search?q={word}")
        assert "No matches for" in html and 'id="grp-' not in html and "No exact matches" not in html
        for text in private_texts:
            assert text not in html
        assert c.get(f"/api/search/suggest?q={word}").get_json()["results"] == []
    with app.test_request_context():
        _, r = engine.run(word)
        assert all(res.count == 0 and not res.related for res in r.values())


def test_unpublished_content_is_hidden(app, site):
    article = Article.query.first()
    article.is_published = False
    db.session.commit()
    with app.test_request_context():
        _, r = engine.run(article.title)
        assert article.title not in _names(r, "guide")


# ---------------------------------------------------------------------------
# 17-18. Security
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("payload", ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", '"><svg onload=alert(1)>'])
def test_query_is_escaped_everywhere(client, site, payload):
    html = _page(client, "/search?q=" + payload)
    assert payload not in html
    data = client.get("/api/search/suggest?q=" + payload).get_json()
    assert data["query"] == payload[:100] and data["results"] == []


@pytest.mark.parametrize("payload", ["' OR 1=1 --", "%", "_", "\\", "'; DROP TABLE programs; --", "a" * 500, "(((", "*"])
def test_malicious_input_never_errors(client, site, payload):
    assert client.get("/search", query_string={"q": payload}).status_code == 200
    assert client.get("/api/search/suggest", query_string={"q": payload}).status_code == 200
    assert Program.query.count() > 0


def test_like_wildcards_are_literal(client, app, site):
    # Punctuation-only input has no words, so it is not a search (the discovery page is shown) ...
    assert "Try a search" in _page(client, "/search?q=%25%25")
    # ... and a word containing % or _ is matched literally, not as a SQL wildcard.
    with app.test_request_context():
        _, r = engine.run("data%science engineer_ing")
        assert all(res.count == 0 for res in r.values())


def test_highlight_escapes_before_marking(app):
    from app.utils.filters import highlight
    out = str(highlight("<b>AI</b> & Sustainability", ["ai", "<b>"]))
    assert "<b>" not in out.replace("<mark>&lt;b&gt;</mark>", "")
    assert "<mark>AI</mark>" in out and "Sust<mark>" not in out


# ---------------------------------------------------------------------------
# Performance: no N+1
# ---------------------------------------------------------------------------
def test_query_count_does_not_grow_with_results(client, app, site):
    counter = {"n": 0}

    def count(*_args, **_kwargs):
        counter["n"] += 1

    client.get("/search?q=warm+up&type=university")   # one-off costs (connection setup, caches) excluded
    event.listen(db.engine, "before_cursor_execute", count)
    try:
        counter["n"] = 0
        client.get("/search?q=engineering&type=university")          # 20 cards
        many = counter["n"]
        counter["n"] = 0
        client.get("/search?q=aalto&type=university")                # 1 card
        few = counter["n"]
    finally:
        event.remove(db.engine, "before_cursor_execute", count)
    assert many - few <= 2, (many, few)


# ---------------------------------------------------------------------------
# Analytics: anonymous and aggregate
# ---------------------------------------------------------------------------
def test_search_statistics_are_anonymous(client, site):
    client.get("/search?q=Computer+Science")
    client.get("/search?q=computer   science")
    client.get("/search?q=someone@example.com")
    client.get("/search?q=call+3935551234")
    client.get("/search?q=engineering&page=2&type=program")     # pagination isn't a new search
    rows = SearchStat.query.all()
    assert [(r.term, r.searches) for r in rows] == [("computer science", 2)]
    assert {c.name for c in SearchStat.__table__.columns} == {"id", "term", "day", "searches", "last_result_count"}


def test_zero_result_searches_are_reported(client, app, site):
    client.get("/search?q=quantum+basketweaving")
    with app.test_request_context():
        assert ("quantum basketweaving", 1) in [tuple(r) for r in engine.insights()["zero"]]


# ---------------------------------------------------------------------------
# 19-21. Existing features still work from search results
# ---------------------------------------------------------------------------
def test_save_and_compare_from_results(app, site):
    make_user(Role.STUDENT, "searcher@test.io")
    client = app.test_client()
    login(client, "searcher@test.io")
    html = _page(client, "/search?q=MSc+Machine+Learning&type=program")
    program = Program.query.filter_by(name="MSc Machine Learning").first()
    assert f"/student/compare?type=program&amp;ids={program.id}" in html
    assert client.post("/student/shortlist/toggle", json={"type": "program", "id": program.id}).get_json()["saved"]
    assert 'aria-pressed="true"' in _page(client, "/search?q=MSc+Machine+Learning&type=program")
    assert client.get(f"/student/compare?type=program&ids={program.id}").status_code == 200


def test_result_links_use_existing_detail_pages(client, site):
    html = _page(client, "/search?q=italy")
    hrefs = set(re.findall(r'href="(/(?:programs|universities|scholarships|destinations|guides)/[^"#]+)"', html))
    assert hrefs and all(client.get(h).status_code == 200 for h in hrefs)
