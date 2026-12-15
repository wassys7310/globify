"""Global search across Globify's PUBLIC catalogue and content.

Searchable: programs, universities, scholarships, countries, published guides and published
FAQs. Nothing private (profiles, documents, applications, messages, notes, appointments,
notifications, audit logs) is ever queried here.

How a query is understood
-------------------------
1. The text is lower-cased and split into words (at most MAX_TERMS). Filler words ("in", "for",
   "the"...) are dropped.
2. Type words ("universities", "scholarships", "programs"...) become *type hints*: they put that
   result type first. If the query is ONLY type words ("scholarships"), every record of that type
   is listed.
3. Degree words ("masters", "msc", "bachelor", "phd"...) match a record's degree level as well as
   the literal word.
4. A few documented synonyms expand a word ("ai" also matches "artificial intelligence").
5. Words shorter than three letters must match a whole word, so "ai" does not match "Sustainability".

Matching
--------
A record is a result when EVERY remaining word matches at least one of its searchable fields
(logical AND). Candidates are fetched with parameterised SQL (ILIKE with LIKE wildcards escaped),
then checked and scored in Python. When a type has no full match for a multi-word query, the
records matching the most words are offered separately as clearly labelled "related" results.

Ranking (deterministic; higher first, ties broken by name, then id)
-------------------------------------------------------------------
  +1000  the whole query equals the record's name/title
   +400  the name/title starts with the whole query
   +150  every word appears in the name/title
   +100  the whole phrase (2+ words) appears in the name/title; +50 if it appears in a key field
  per word, the best of:
     +60 whole-word match in the name/title
     +40 partial match in the name/title
     +25 match in a key field (university, country, city, field, degree, category, provider...)
      +6 match in longer text (description, summary, article body, FAQ answer)
     +10 scholarship open to "All fields" (see below)
There is no semantic/AI search: this is transparent keyword matching.

Scholarships open to all fields
-------------------------------
When a search names a place AND a subject (e.g. "computer science italy"), a scholarship whose
fields are "All fields" counts as matching the subject words, so Italian scholarships open to every
subject are found. A word is a subject only if it appears in the catalogue's own subject vocabulary
(program fields, university study areas, scholarship fields, countries' popular fields). Place
words and degree words must still match normally.

Related results
---------------
Only when a multi-word search has no match in ANY type, records matching the most words are shown,
labelled with the words they matched. They never pad a page that already has real results.
"""
import re
from dataclasses import dataclass, field
from math import ceil

from flask import url_for
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import FAQ, Article, Country, DegreeLevel, Program, Scholarship, ScholarshipStatus, University
from app.services.catalog import DURATIONS, MULTI_COUNTRY, clean_query, csv_values, distinct_values, ilike

TYPES = ("program", "university", "scholarship", "country", "guide", "faq")
LABELS = {"program": "Program", "university": "University", "scholarship": "Scholarship",
          "country": "Destination", "guide": "Guide", "faq": "FAQ"}
PLURALS = {"program": "Programs", "university": "Universities", "scholarship": "Scholarships",
           "country": "Destinations", "guide": "Guides", "faq": "FAQs"}
ICONS = {"program": "book", "university": "university", "scholarship": "award", "country": "globe",
         "guide": "newspaper", "faq": "help"}

MIN_QUERY = 2
MAX_TERMS = 8
CANDIDATE_CAP = 2000      # rows fetched per type before scoring; far above the current catalogue
PER_PAGE = 20
ALL_TAB_PREVIEW = {"program": 4, "university": 3, "scholarship": 3, "country": 3, "guide": 3, "faq": 3}
RELATED_LIMIT = 3

STOPWORDS = {"a", "an", "and", "at", "for", "in", "of", "on", "or", "the", "to", "with", "degree", "degrees",
             "course", "courses", "study", "studies", "studying"}
TYPE_WORDS = {
    **dict.fromkeys(("program", "programs", "programme", "programmes"), "program"),
    **dict.fromkeys(("university", "universities", "uni", "unis", "college", "colleges"), "university"),
    **dict.fromkeys(("scholarship", "scholarships", "funding", "grant", "grants", "bursary", "bursaries"),
                    "scholarship"),
    **dict.fromkeys(("country", "countries", "destination", "destinations"), "country"),
    **dict.fromkeys(("guide", "guides", "article", "articles"), "guide"),
    **dict.fromkeys(("faq", "faqs"), "faq"),
}
DEGREE_WORDS = {
    # "mba" is deliberately absent: an MBA is one specific degree, not a synonym for any master's.
    **dict.fromkeys(("master", "masters", "msc", "meng", "postgraduate"), DegreeLevel.MASTER),
    **dict.fromkeys(("bachelor", "bachelors", "bsc", "undergraduate"), DegreeLevel.BACHELOR),
    **dict.fromkeys(("phd", "doctorate", "doctoral"), DegreeLevel.PHD),
}
SYNONYMS = {
    "ai": ("artificial intelligence",),
    "ml": ("machine learning",),
    "cs": ("computer science",),
    "uk": ("united kingdom",),
    "usa": ("united states",),
    "maths": ("mathematics",),
    "math": ("mathematics",),
}

SORTS = {"relevance": "Most relevant", "name": "Name (A-Z)"}


# ---------------------------------------------------------------------------
# Query parsing
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Term:
    word: str
    alternatives: tuple          # any of these satisfies the term
    degree: str = None           # degree level the word implies, if any

    def matches(self, text):
        return any(_contains(text, alt) for alt in self.alternatives)


@dataclass
class ParsedQuery:
    raw: str = ""
    terms: list = field(default_factory=list)
    type_hints: list = field(default_factory=list)
    type_only: bool = False      # the query was nothing but type words

    @property
    def text(self):
        return " ".join(t.word for t in self.terms)

    @property
    def words(self):
        return [t.word for t in self.terms]


def _contains(text, needle):
    """Short words (< 3 letters) must match a whole word; longer ones may match inside a word."""
    if not text:
        return False
    if len(needle) < 3:
        return re.search(rf"(?<![\w]){re.escape(needle)}(?![\w])", text) is not None
    return needle in text


def _word_match(text, needle):
    return bool(text) and re.search(rf"(?<![\w]){re.escape(needle)}", text) is not None


def parse(raw):
    raw = clean_query(raw)
    words = re.findall(r"[\w][\w'.+-]*", raw.lower())[: MAX_TERMS * 2]
    parsed = ParsedQuery(raw=raw)
    for word in words:
        word = word.strip("'.")
        if not word or word in STOPWORDS:
            continue
        if word in TYPE_WORDS:
            if TYPE_WORDS[word] not in parsed.type_hints:
                parsed.type_hints.append(TYPE_WORDS[word])
            continue
        alternatives = [word, *SYNONYMS.get(word, ())]
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            alternatives.append(word[:-1])          # "sciences" also matches "science"
        term = Term(word, tuple(dict.fromkeys(alternatives)), DEGREE_WORDS.get(word))
        if all(t.word != word for t in parsed.terms):
            parsed.terms.append(term)
        if len(parsed.terms) >= MAX_TERMS:
            break
    parsed.type_only = bool(parsed.type_hints) and not parsed.terms
    return parsed


# ---------------------------------------------------------------------------
# Per-type configuration: SQL columns (for candidate retrieval) mirror the Python fields (for scoring)
# ---------------------------------------------------------------------------
def _place_words():
    """Lower-cased country names and regions: words in these are places, not subjects."""
    from flask import g, has_request_context
    if has_request_context() and "search_places" in g:
        return g.search_places
    places = set()
    for name, region in db.session.query(Country.name, Country.region):
        places.update(re.findall(r"\w+", (name or "").lower()))
        places.update(re.findall(r"\w+", (region or "").lower()))
    places.update({"international", "multiple", "uk", "usa", "europe", "european"})
    if has_request_context():
        g.search_places = places
    return places


def _subject_words():
    """Words from the catalogue's subject vocabulary (fields, study areas, popular fields)."""
    from flask import g, has_request_context
    if has_request_context() and "search_subjects" in g:
        return g.search_subjects
    words = set()
    for column in (Program.field, University.study_areas, Scholarship.fields, Country.popular_fields):
        for (value,) in db.session.query(column).filter(column.isnot(None)).distinct():
            words.update(re.findall(r"\w+", value.lower()))
    words -= {"all", "fields", "and", "of"}
    if has_request_context():
        g.search_subjects = words
    return words


def _is_place(term):
    return any(alt in _place_words() for alt in term.alternatives)


def _is_subject(term):
    return (not term.degree and not _is_place(term)
            and any(set(alt.split()) <= _subject_words() for alt in term.alternatives))


def _all_fields_applies(parsed):
    return any(_is_place(t) for t in parsed.terms) and any(_is_subject(t) for t in parsed.terms)


def _lower(*parts):
    return " ".join(p for p in parts if p).lower()


def _program_fields(p):
    u = p.university
    return {"primary": _lower(p.name),
            "key": _lower(p.field, p.degree_level, p.language, u.name, u.short_name, u.city, u.country.name),
            "text": _lower(p.description, p.intake),
            "levels": {p.degree_level}}


def _university_fields(u):
    return {"primary": _lower(u.name, u.short_name),
            "key": _lower(u.city, u.country.name, u.study_areas, u.degree_levels),
            "text": _lower(u.description),
            "levels": set(u.degree_level_list)}


def _country_fields(c):
    return {"primary": _lower(c.name),
            "key": _lower(c.region, c.languages, c.popular_fields, c.degree_levels),
            "text": _lower(c.description),
            "levels": set(c.degree_level_list)}


def _scholarship_fields(s):
    return {"primary": _lower(s.name),
            "key": _lower(s.provider, s.fields, s.degree_levels, s.funding_type,
                          s.country.name if s.country else "multiple countries international",
                          s.university.name if s.university else None),
            "text": _lower(s.description, s.eligibility),
            "levels": set(s.degree_level_list)}


def _guide_fields(a):
    return {"primary": _lower(a.title), "key": _lower(a.category, a.summary), "text": _lower(a.body), "levels": set()}


def _faq_fields(f):
    return {"primary": _lower(f.question), "key": _lower(f.category), "text": _lower(f.answer), "levels": set()}


def _base_query(kind):
    """Public records only, with the relations the result cards need loaded up front (no N+1)."""
    if kind == "program":
        return (Program.query.join(Program.university).join(University.country)
                .options(joinedload(Program.university).joinedload(University.country)))
    if kind == "university":
        return (University.query.join(University.country)
                .options(joinedload(University.country), selectinload(University.programs)))
    if kind == "scholarship":
        return (Scholarship.query.outerjoin(Scholarship.country).outerjoin(Scholarship.university)
                .options(joinedload(Scholarship.country), joinedload(Scholarship.university)))
    if kind == "country":
        return Country.query.options(selectinload(Country.universities))
    if kind == "guide":
        return Article.query.filter(Article.is_published.is_(True))
    return FAQ.query.filter(FAQ.is_published.is_(True))


def _sql_columns(kind):
    if kind == "program":
        return [Program.name, Program.field, Program.specialization, Program.degree_level, Program.language,
                Program.description, Program.intake, University.name, University.short_name, University.city, Country.name]
    if kind == "university":
        return [University.name, University.short_name, University.city, University.study_areas,
                University.degree_levels, University.description, Country.name]
    if kind == "scholarship":
        return [Scholarship.name, Scholarship.provider, Scholarship.fields, Scholarship.degree_levels,
                Scholarship.funding_type, Scholarship.scholarship_type, Scholarship.description, Scholarship.eligibility,
                Country.name,
                University.name]
    if kind == "country":
        return [Country.name, Country.region, Country.languages, Country.popular_fields, Country.degree_levels,
                Country.description]
    if kind == "guide":
        return [Article.title, Article.category, Article.summary, Article.body]
    return [FAQ.question, FAQ.category, FAQ.answer]


def _level_column(kind):
    return {"program": Program.degree_level, "university": University.degree_levels,
            "scholarship": Scholarship.degree_levels, "country": Country.degree_levels}.get(kind)


def _term_condition(kind, term, all_fields_rule=False):
    """SQL superset for one term; the exact rule (whole words for short terms) is applied in Python."""
    parts = [ilike(col, alt) for col in _sql_columns(kind) for alt in term.alternatives]
    if kind == "scholarship" and any("multiple" in a or "international" in a for a in term.alternatives):
        parts.append(Scholarship.country_id.is_(None))
    if kind == "scholarship" and all_fields_rule and _is_subject(term):
        parts.append(ilike(Scholarship.fields, "all fields"))
    level_col = _level_column(kind)
    if term.degree and level_col is not None:
        parts.append(ilike(level_col, term.degree))
    return or_(*parts)


FIELD_BUILDERS = {"program": _program_fields, "university": _university_fields, "country": _country_fields,
                  "scholarship": _scholarship_fields, "guide": _guide_fields, "faq": _faq_fields}


def _name(record):
    return getattr(record, "name", None) or getattr(record, "title", None) or getattr(record, "question", "")


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
def score(record, kind, parsed):
    """Return (score, matched_words) for one record."""
    f = FIELD_BUILDERS[kind](record)
    total, matched, in_primary = 0, [], 0
    query_text = parsed.text
    name = _name(record).lower()
    if query_text and name == query_text:
        total += 1000
    elif query_text and name.startswith(query_text):
        total += 400
    if len(parsed.terms) >= 2:
        if query_text in f["primary"]:
            total += 100
        elif query_text in f["key"]:
            total += 50
    all_fields = kind == "scholarship" and "all fields" in f["key"] and _all_fields_applies(parsed)
    for term in parsed.terms:
        best = 0
        for alt in term.alternatives:
            if _contains(f["primary"], alt):
                best = max(best, 60 if _word_match(f["primary"], alt) else 40)
            elif _contains(f["key"], alt):
                best = max(best, 25)
            elif _contains(f["text"], alt):
                best = max(best, 6)
        if term.degree and term.degree in f["levels"]:
            best = max(best, 25)
        if not best and all_fields and _is_subject(term):
            best = 10
        if best:
            matched.append(term.word)
            total += best
            in_primary += best >= 40
    if parsed.terms and in_primary == len(parsed.terms):
        total += 150
    return total, matched


# ---------------------------------------------------------------------------
# Filters (only ones the database can actually answer)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FilterSpec:
    name: str
    label: str
    applies_to: tuple


FILTERS = (
    FilterSpec("country", "Country", ("program", "university", "scholarship", "country")),
    FilterSpec("level", "Degree", ("program", "university", "scholarship", "country")),
    FilterSpec("field", "Field of study", ("program",)),
    FilterSpec("language", "Language", ("program",)),
    FilterSpec("duration", "Duration", ("program",)),
    FilterSpec("intake", "Intake", ("program",)),
    FilterSpec("area", "Study area", ("university",)),
    FilterSpec("funding", "Funding type", ("scholarship",)),
    FilterSpec("status", "Scholarship status", ("scholarship",)),
    FilterSpec("region", "Region", ("country",)),
    FilterSpec("category", "Category", ("guide", "faq")),
)
SHARED_FILTERS = ("country", "level")   # the ones offered on the "All" tab


def filter_options(kind):
    """Choices for each filter shown for this tab, built from the data (only the ones this tab needs)."""
    def countries():
        rows = [(c.slug, c.name) for c in Country.query.order_by(Country.name)]
        return rows + ([(MULTI_COUNTRY, "Multiple countries")] if kind == "scholarship" else [])

    builders = {
        "country": countries,
        "level": lambda: [(lv, lv) for lv in DegreeLevel.ALL],
        "field": lambda: [(v, v) for v in distinct_values(Program.field)],
        "language": lambda: [(v, v) for v in distinct_values(Program.language)],
        "duration": lambda: list(DURATIONS.items()),
        "intake": lambda: [(v, v) for v in sorted({p.strip() for raw in distinct_values(Program.intake)
                                                    for p in raw.split(",") if p.strip()})],
        "area": lambda: [(v, v) for v in csv_values(University.study_areas)],
        "funding": lambda: [(v, v) for v in distinct_values(Scholarship.funding_type)],
        "status": lambda: list(ScholarshipStatus.LABELS.items()),
        "region": lambda: [(v, v) for v in distinct_values(Country.region)],
        "category": lambda: [(v, v) for v in sorted({*distinct_values(Article.category if kind == "guide" else FAQ.category)})],
    }
    names = SHARED_FILTERS if kind == "all" else [f.name for f in FILTERS if kind in f.applies_to]
    specs = {f.name: f for f in FILTERS}
    result = []
    for name in names:
        choices = builders[name]()
        if choices:
            result.append((specs[name], choices))
    return result


def read_filters(args, kind):
    """Validated filter values for this tab. Unknown values are ignored, never passed to SQL."""
    active = {}
    for spec, choices in filter_options(kind):
        raw = (args.get(spec.name) or "").strip()
        if not raw:
            continue
        by_value = {str(v).lower(): v for v, _ in choices}
        by_label = {str(label).lower(): v for v, label in choices}
        value = by_value.get(raw.lower()) or by_label.get(raw.lower())   # accept "italy" or "Italy"
        if value is not None:
            active[spec.name] = value
    return active


def _apply_filters(query, kind, filters):
    for name, value in filters.items():
        spec = next(f for f in FILTERS if f.name == name)
        if kind not in spec.applies_to:
            continue
        if name == "country":
            if kind == "scholarship" and value == MULTI_COUNTRY:
                query = query.filter(Scholarship.country_id.is_(None))
            else:
                query = query.filter(Country.slug == value)
        elif name == "level":
            col = _level_column(kind)
            query = query.filter(col == value) if kind == "program" else query.filter(ilike(col, value))
        elif name == "field":
            query = query.filter(Program.field == value)
        elif name == "language":
            query = query.filter(Program.language == value)
        elif name == "duration":
            query = query.filter(Program.duration_months <= int(value))
        elif name == "intake":
            query = query.filter(ilike(Program.intake, value))
        elif name == "area":
            query = query.filter(ilike(University.study_areas, value))
        elif name == "funding":
            query = query.filter(Scholarship.funding_type == value)
        elif name == "status":
            query = query.filter(Scholarship.status == value)
        elif name == "region":
            query = query.filter(Country.region == value)
        elif name == "category":
            query = query.filter((Article.category if kind == "guide" else FAQ.category) == value)
    return query


def _excluded_by_filters(kind, filters):
    """A type that a chosen filter can't describe (e.g. guides with a country filter) is left out."""
    return any(kind not in next(f for f in FILTERS if f.name == name).applies_to for name in filters)


# ---------------------------------------------------------------------------
# Running a search
# ---------------------------------------------------------------------------
@dataclass
class Hit:
    kind: str
    record: object
    score: int
    matched: list

    @property
    def name(self):
        return _name(self.record)


@dataclass
class TypeResult:
    kind: str
    hits: list                  # full matches, ranked
    related: list = field(default_factory=list)   # partial matches, only when there are no full ones

    @property
    def count(self):
        return len(self.hits)


def search_type(kind, parsed, filters, sort="relevance", cap=CANDIDATE_CAP, with_related=False):
    if _excluded_by_filters(kind, filters):
        return TypeResult(kind, [])
    query = _apply_filters(_base_query(kind), kind, filters)
    browse = not parsed.terms
    if browse:
        rows = query.limit(cap).all()
        hits = [Hit(kind, r, 0, []) for r in rows]
    else:
        rule = _all_fields_applies(parsed)
        conditions = [_term_condition(kind, t, rule) for t in parsed.terms]
        rows = query.filter(and_(*conditions)).limit(cap).all()
        hits = []
        for record in rows:
            points, matched = score(record, kind, parsed)
            if len(matched) == len(parsed.terms):
                hits.append(Hit(kind, record, points, matched))
    if sort == "name" or browse:
        hits.sort(key=lambda h: (h.name.lower(), h.record.id))
    else:
        hits.sort(key=lambda h: (-h.score, h.name.lower(), h.record.id))

    related = []
    if not hits and with_related and len(parsed.terms) >= 2:
        rows = query.filter(or_(*[_term_condition(kind, t, _all_fields_applies(parsed))
                                  for t in parsed.terms])).limit(300).all()
        scored = [Hit(kind, r, *score(r, kind, parsed)) for r in rows]
        scored = [h for h in scored if h.matched]
        if scored:
            best = max(len(h.matched) for h in scored)
            related = sorted((h for h in scored if len(h.matched) == best),
                             key=lambda h: (-h.score, h.name.lower(), h.record.id))[:RELATED_LIMIT]
    return TypeResult(kind, hits, related)


def _literal(parsed):
    """The query's own words as plain terms (used when a query is only type words)."""
    words = [w for w in re.findall(r"\w+", parsed.raw.lower()) if w not in STOPWORDS][:MAX_TERMS]
    return ParsedQuery(raw=parsed.raw, terms=[Term(w, (w, w[:-1]) if len(w) > 4 and w.endswith("s") else (w,))
                                             for w in dict.fromkeys(words)])


def run(raw_query, *, kind="all", filters=None, sort="relevance"):
    """Search every type (or one). Returns (parsed, {kind: TypeResult}) with types in display order."""
    parsed = parse(raw_query)
    filters = filters or {}
    kinds = TYPES if kind == "all" else (kind,)
    if parsed.type_only and kind == "all":
        # "scholarships" on its own: list every scholarship; other types match the word itself.
        results = {k: search_type(k, ParsedQuery(), filters, "name") if k in parsed.type_hints
                   else search_type(k, _literal(parsed), filters, sort, with_related=False) for k in TYPES}
    else:
        results = {k: search_type(k, parsed, filters, sort) for k in kinds}
        if len(parsed.terms) >= 2 and not any(r.hits for r in results.values()):
            results = {k: search_type(k, parsed, filters, sort, with_related=True) for k in kinds}
    order = sorted(results, key=lambda k: (k not in parsed.type_hints, TYPES.index(k)))
    return parsed, {k: results[k] for k in order}


def suggest(raw_query, limit=8, per_type=3):
    """Small, fast result set for the search box: best matches, at most `per_type` of each type."""
    parsed = parse(raw_query)
    if len(parsed.raw) < MIN_QUERY or not (parsed.terms or parsed.type_hints):
        return []
    if parsed.type_only:
        _, results = run(raw_query)
    else:
        results = {k: search_type(k, parsed, {}, cap=200, with_related=False) for k in TYPES if k != "faq"}
    picks = []
    for kind, result in results.items():
        if kind == "faq":
            continue
        picks.extend(result.hits[:per_type])
    boost = {k: 0 if k in parsed.type_hints else 1 for k in TYPES}
    picks.sort(key=lambda h: (boost[h.kind], -h.score, TYPES.index(h.kind), h.name.lower()))
    return picks[:limit]


# ---------------------------------------------------------------------------
# Presentation helpers
# ---------------------------------------------------------------------------
def url_for_hit(hit):
    r = hit.record
    if hit.kind == "program":
        return url_for("programs.detail", program_id=r.id)
    if hit.kind == "university":
        return url_for("universities.detail", university_id=r.id)
    if hit.kind == "scholarship":
        return url_for("scholarships.detail", scholarship_id=r.id)
    if hit.kind == "country":
        return url_for("main.country", slug=r.slug)
    if hit.kind == "guide":
        return url_for("main.guide", slug=r.slug)
    return url_for("main.faqs") + f"#faq-item-{r.id}"


def detail_for_hit(hit):
    r = hit.record
    if hit.kind == "program":
        return f"{r.degree_level} · {r.university.name} · {r.university.country.name}"
    if hit.kind == "university":
        return f"{r.city}, {r.country.name}" if r.city else r.country.name
    if hit.kind == "scholarship":
        return " · ".join(p for p in (r.provider, r.country.name if r.country else "Multiple countries") if p)
    if hit.kind == "country":
        return r.region or "Destination"
    if hit.kind == "guide":
        return r.category
    return r.category or "FAQ"


def program_counts_by_country(country_ids):
    if not country_ids:
        return {}
    return dict(db.session.query(University.country_id, func.count(Program.id))
                .join(Program, Program.university_id == University.id)
                .filter(University.country_id.in_(country_ids))
                .group_by(University.country_id).all())


class ListPage:
    """Pagination over an in-memory ranked list, compatible with the `pagination` macro."""

    def __init__(self, items, page, per_page=PER_PAGE):
        self.total = len(items)
        self.per_page = per_page
        self.pages = max(1, ceil(self.total / per_page))
        self.page = min(max(page, 1), self.pages)
        start = (self.page - 1) * per_page
        self.items = items[start:start + per_page]
        self.first = start + 1 if self.total else 0
        self.last = start + len(self.items)
        self.has_prev, self.has_next = self.page > 1, self.page < self.pages
        self.prev_num, self.next_num = self.page - 1, self.page + 1

    def iter_pages(self, left_edge=1, left_current=1, right_current=2, right_edge=1):
        last = 0
        for num in range(1, self.pages + 1):
            if (num <= left_edge or self.page - left_current - 1 < num < self.page + right_current
                    or num > self.pages - right_edge):
                if last + 1 != num:
                    yield None
                yield num
                last = num


def highlight_terms(parsed):
    """Words to highlight in results (synonym phrases included)."""
    return sorted({alt for t in parsed.terms for alt in t.alternatives}, key=len, reverse=True)


# ---------------------------------------------------------------------------
# Anonymous aggregate statistics
# ---------------------------------------------------------------------------
_PERSONAL = re.compile(r"@|\d{6,}")


def record(parsed, result_count):
    """Count a search (no user, IP or session). Personal-looking queries are skipped. Never raises."""
    from datetime import date
    from app.models import SearchStat
    text = " ".join(parsed.raw.lower().split())[:100]
    if len(text) < MIN_QUERY or _PERSONAL.search(text):
        return
    try:
        row = SearchStat.query.filter_by(term=text, day=date.today()).first()
        if row is None:
            row = SearchStat(term=text, day=date.today(), searches=0)
            db.session.add(row)
        row.searches += 1
        row.last_result_count = result_count
        db.session.commit()
    except Exception:  # noqa: BLE001 - statistics must never break search
        db.session.rollback()


def insights(days=30, limit=10):
    """Top searches and searches that found nothing, over the last `days` days (for admins)."""
    from datetime import date, timedelta
    from app.models import SearchStat
    since = date.today() - timedelta(days=days)
    total = func.sum(SearchStat.searches).label("n")
    top = (db.session.query(SearchStat.term, total).filter(SearchStat.day >= since)
           .group_by(SearchStat.term).order_by(total.desc(), SearchStat.term).limit(limit).all())
    zero = (db.session.query(SearchStat.term, total).filter(SearchStat.day >= since, SearchStat.last_result_count == 0)
            .group_by(SearchStat.term).order_by(total.desc(), SearchStat.term).limit(limit).all())
    return {"top": top, "zero": zero, "days": days}
