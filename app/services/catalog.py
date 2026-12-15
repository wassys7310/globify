"""Search and filtering for the public catalogue (countries, universities, programs, scholarships).

All filters come from query-string values chosen by the visitor. Every value is
checked against the known option lists before it reaches a query, and free-text
search escapes LIKE wildcards so "%" or "_" are matched literally.
"""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (AdmissionRequirement, Country, DegreeLevel, Program, ProgramDeadline, Scholarship,
                        ScholarshipDeadline, ScholarshipRequirement, ScholarshipStatus, University)
from app.models.base import split_csv

PER_PAGE = 12
MAX_QUERY_LENGTH = 100
VIEW_MODES = ("grid", "list")


def clean_query(value):
    return (value or "").strip()[:MAX_QUERY_LENGTH]


def like_pattern(term):
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def ilike(column, term):
    return column.ilike(like_pattern(term), escape="\\")


def contains_item(column, value):
    """Match one entry inside a comma-separated text column."""
    return ilike(column, value)


def pick(value, allowed, default=None):
    return value if value in allowed else default


def paginate(query, args, per_page=PER_PAGE):
    """Paginate, clamping out-of-range page numbers to the last page instead of showing an empty page."""
    page_number = positive_int(args.get("page"), 1)
    page = query.paginate(page=page_number, per_page=per_page, error_out=False)
    if page.pages and page_number > page.pages:
        page = query.paginate(page=page.pages, per_page=per_page, error_out=False)
    return page


def view_mode(args):
    return pick(args.get("view"), VIEW_MODES, "grid")


def positive_int(value, default=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


# ---------------------------------------------------------------------------
# Option lists for filter controls (built from the data, so they never go stale)
# ---------------------------------------------------------------------------
def country_options():
    return Country.query.order_by(Country.name).all()


def country_choices(extra=()):
    return [(c.slug, c.name) for c in country_options()] + list(extra)


def distinct_values(column):
    rows = db.session.query(column).filter(column.isnot(None), column != "").distinct().all()
    return sorted({row[0] for row in rows})


def csv_values(column):
    values = set()
    for (raw,) in db.session.query(column).filter(column.isnot(None)).all():
        values.update(split_csv(raw))
    return sorted(values)


def active_count(filters):
    """How many filters are set (the sort order is not a filter)."""
    return sum(1 for key, value in filters.items() if key != "sort" and value)


def catalogue_totals():
    """Size of the whole catalogue, for the page headers. One query."""
    countries, universities, programs, scholarships = db.session.query(*[
        db.select(func.count(model.id)).scalar_subquery()
        for model in (Country, University, Program, Scholarship)]).one()
    return {"countries": countries, "universities": universities, "programs": programs, "scholarships": scholarships}


# ---------------------------------------------------------------------------
# Destinations
# ---------------------------------------------------------------------------
DESTINATION_SORTS = {"name": "Name (A-Z)", "universities": "Most universities listed",
                     "programs": "Most programs listed"}


def destination_filters(args):
    return {
        "q": clean_query(args.get("q")),
        "region": pick(args.get("region"), distinct_values(Country.region), ""),
        "sort": pick(args.get("sort"), DESTINATION_SORTS, "name"),
    }


def destination_query(f):
    query = Country.query
    if f["q"]:
        query = query.filter(or_(ilike(Country.name, f["q"]), ilike(Country.languages, f["q"]),
                                 ilike(Country.popular_fields, f["q"]), ilike(Country.region, f["q"]),
                                 Country.universities.any(ilike(University.city, f["q"]))))
    if f["region"]:
        query = query.filter(Country.region == f["region"])
    if f["sort"] in ("universities", "programs"):
        counted = University.id if f["sort"] == "universities" else Program.id
        counts = db.session.query(University.country_id, func.count(counted).label("n"))
        if f["sort"] == "programs":
            counts = counts.join(Program, Program.university_id == University.id)
        counts = counts.group_by(University.country_id).subquery()
        query = (query.outerjoin(counts, counts.c.country_id == Country.id)
                 .order_by(func.coalesce(counts.c.n, 0).desc(), Country.name))
    else:
        query = query.order_by(Country.name)
    return query


# ---------------------------------------------------------------------------
# Universities
# ---------------------------------------------------------------------------
UNIVERSITY_SORTS = {"name": "Name (A-Z)", "country": "Country", "programs": "Most programs listed",
                    "tuition": "Lowest verified tuition"}


def institution_types():
    """Institution types recorded in the catalogue (e.g. "Public"); empty until any are added."""
    return distinct_values(University.institution_type)


def university_filters(args):
    countries = {c.slug for c in country_options()}
    return {
        "q": clean_query(args.get("q")),
        "country": pick(args.get("country"), countries, ""),
        "city": clean_query(args.get("city")),
        "level": pick(args.get("level"), DegreeLevel.ALL, ""),
        "area": clean_query(args.get("area")),
        "type": pick(args.get("type"), institution_types(), ""),
        "min_tuition": positive_int(args.get("min_tuition")),
        "max_tuition": positive_int(args.get("max_tuition")),
        "sort": pick(args.get("sort"), UNIVERSITY_SORTS, "name"),
    }


def university_query(f):
    """Every filter runs in SQL. Tuition uses VERIFIED program figures only: a university matches a tuition range
    when at least one of its programs has a verified fee inside it."""
    query = University.query.join(Country)
    if f["q"]:
        query = query.filter(or_(ilike(University.name, f["q"]), ilike(University.short_name, f["q"]),
                                 ilike(University.city, f["q"]), ilike(University.study_areas, f["q"])))
    if f["country"]:
        query = query.filter(Country.slug == f["country"])
    if f["city"]:
        query = query.filter(ilike(University.city, f["city"]))
    if f["level"]:
        query = query.filter(contains_item(University.degree_levels, f["level"]))
    if f["area"]:
        query = query.filter(contains_item(University.study_areas, f["area"]))
    if f["type"]:
        query = query.filter(University.institution_type == f["type"])
    if f["min_tuition"] is not None or f["max_tuition"] is not None:
        fee = [_program_verified(), Program.annual_tuition_eur.isnot(None)]
        if f["min_tuition"] is not None:
            fee.append(Program.annual_tuition_eur >= f["min_tuition"])
        if f["max_tuition"] is not None:
            fee.append(Program.annual_tuition_eur <= f["max_tuition"])
        query = query.filter(University.programs.any(and_(*fee)))

    if f["sort"] == "country":
        query = query.order_by(Country.name, University.name)
    elif f["sort"] == "programs":
        counts = (db.session.query(Program.university_id, func.count(Program.id).label("n"))
                  .group_by(Program.university_id).subquery())
        query = (query.outerjoin(counts, counts.c.university_id == University.id)
                 .order_by(func.coalesce(counts.c.n, 0).desc(), University.name))
    elif f["sort"] == "tuition":
        # Lowest verified fee first; universities without one come last and are never treated as free.
        fees = (db.session.query(Program.university_id, func.min(Program.annual_tuition_eur).label("fee"))
                .filter(_program_verified(), Program.annual_tuition_eur.isnot(None))
                .group_by(Program.university_id).subquery())
        query = (query.outerjoin(fees, fees.c.university_id == University.id)
                 .order_by(fees.c.fee.is_(None), fees.c.fee, University.name))
    else:
        query = query.order_by(University.name)
    return query


def university_options(country=""):
    """`country` (a slug) limits the city list to that country, so the two filters never contradict each other."""
    cities = db.session.query(University.city).filter(University.city.isnot(None), University.city != "")
    if country:
        cities = cities.join(Country).filter(Country.slug == country)
    return {
        "countries": country_choices(),
        "levels": DegreeLevel.ALL[:3],
        "areas": csv_values(University.study_areas),
        "cities": sorted({city for (city,) in cities.distinct()}),
        "types": institution_types(),
        "has_verified_tuition": has_verified_tuition(),
        "sorts": UNIVERSITY_SORTS,
    }


def university_card_facts(university_ids):
    """{university id: {"programs", "fee_min", "fee_max", "scholarships"}} for one page of cards, in two queries.
    The tuition range covers verified programs only."""
    if not university_ids:
        return {}
    facts = {i: {"programs": 0, "fee_min": None, "fee_max": None, "scholarships": 0} for i in university_ids}
    fee = case((_program_verified(), Program.annual_tuition_eur), else_=None)
    for uid, programs, low, high in (db.session.query(Program.university_id, func.count(Program.id), func.min(fee),
                                                      func.max(fee))
                                     .filter(Program.university_id.in_(university_ids))
                                     .group_by(Program.university_id)):
        facts[uid].update(programs=programs, fee_min=low, fee_max=high)
    for uid, total in (db.session.query(Scholarship.university_id, func.count())
                       .filter(Scholarship.university_id.in_(university_ids)).group_by(Scholarship.university_id)):
        facts[uid]["scholarships"] = total
    return facts


# ---------------------------------------------------------------------------
# Programs
# ---------------------------------------------------------------------------
PROGRAM_SORTS = {"relevance": "Relevance", "name": "Name (A-Z)", "university": "University",
                 "duration": "Shortest first", "tuition": "Lowest verified tuition"}
SCHOLARSHIP_FILTER = "Program or university scholarships listed"
VERIFIED_FILTER = "Verified information only"
DURATIONS = {"12": "Up to 1 year", "24": "Up to 2 years", "36": "Up to 3 years", "48": "Up to 4 years"}


def program_filters(args):
    countries = {c.slug for c in country_options()}
    return {
        "q": clean_query(args.get("q")),
        "country": pick(args.get("country"), countries, ""),
        "university": positive_int(args.get("university")),
        "level": pick(args.get("level"), DegreeLevel.ALL, ""),
        "field": clean_query(args.get("field")),
        "language": clean_query(args.get("language")),
        "duration": pick(args.get("duration"), DURATIONS, ""),
        "intake": clean_query(args.get("intake")),
        "min_tuition": positive_int(args.get("min_tuition")),
        "max_tuition": positive_int(args.get("max_tuition")),
        "specialization": clean_query(args.get("specialization")),
        "mode": pick(args.get("mode"), Program.STUDY_MODES, ""),
        "scholarships": "1" if args.get("scholarships") == "1" else "",
        "verified": "1" if args.get("verified") == "1" else "",
        # With a keyword, the default order is relevance; otherwise alphabetical.
        "sort": pick(args.get("sort"), PROGRAM_SORTS, "relevance" if clean_query(args.get("q")) else "name"),
    }


def _program_verified():
    return Program.is_demo.is_(False) & Program.last_verified.isnot(None)


def program_query(f):
    """Program Finder query. Every filter runs in SQL; nothing is loaded into Python to filter.

    Tuition filters and the tuition sort use VERIFIED figures only: an unverified figure never matches a
    budget or sorts as a confirmed price. "Scholarships" means a program-specific or university-wide
    scholarship is listed (country-wide ones apply to almost every program, so they would filter nothing).
    """
    query = Program.query.join(University).join(Country).options(
        joinedload(Program.university).joinedload(University.country))
    if f["q"]:
        query = query.filter(or_(ilike(Program.name, f["q"]), ilike(Program.field, f["q"]),
                                 ilike(Program.specialization, f["q"]), ilike(Program.description, f["q"]),
                                 ilike(University.name, f["q"]), ilike(University.city, f["q"]),
                                 ilike(Country.name, f["q"])))
    if f["country"]:
        query = query.filter(Country.slug == f["country"])
    if f["university"]:
        query = query.filter(Program.university_id == f["university"])
    if f["level"]:
        query = query.filter(Program.degree_level == f["level"])
    if f["field"]:
        query = query.filter(Program.field == f["field"])
    if f["language"]:
        query = query.filter(ilike(Program.language, f["language"]))
    if f["duration"]:
        query = query.filter(Program.duration_months <= int(f["duration"]))
    if f["intake"]:
        query = query.filter(ilike(Program.intake, f["intake"]))
    if f["min_tuition"] is not None or f["max_tuition"] is not None:
        # Only records with a VERIFIED figure can match a tuition range.
        query = query.filter(_program_verified(), Program.annual_tuition_eur.isnot(None))
        if f["min_tuition"] is not None:
            query = query.filter(Program.annual_tuition_eur >= f["min_tuition"])
        if f["max_tuition"] is not None:
            query = query.filter(Program.annual_tuition_eur <= f["max_tuition"])
    if f["specialization"]:
        query = query.filter(ilike(Program.specialization, f["specialization"]))
    if f["mode"]:
        query = query.filter(Program.study_mode == f["mode"])
    if f["scholarships"]:
        query = query.filter(or_(Program.scholarships.any(),
                                 University.scholarships.any(Scholarship.program_id.is_(None))))
    if f["verified"]:
        query = query.filter(_program_verified())

    if f["sort"] == "relevance" and f["q"]:
        # Deterministic: exact name, then name starting with the keyword, then name containing it, then the rest.
        term = f["q"].lower()
        query = query.order_by(case((func.lower(Program.name) == term, 0),
                                    (func.lower(Program.name).like(f"{term}%"), 1),
                                    (func.lower(Program.name).like(f"%{term}%"), 2), else_=3),
                               Program.name, University.name)
    elif f["sort"] == "university":
        query = query.order_by(University.name, Program.name)
    elif f["sort"] == "duration":
        query = query.order_by(Program.duration_months.is_(None), Program.duration_months, Program.name)
    elif f["sort"] == "tuition":
        # Verified tuition first (lowest first); unverified or missing tuition last, never treated as zero.
        verified_fee = case((_program_verified(), Program.annual_tuition_eur), else_=None)
        query = query.order_by(verified_fee.is_(None), verified_fee, Program.name)
    else:
        query = query.order_by(Program.name, University.name)
    return query


def has_verified_tuition():
    return (db.session.query(Program.id).filter(_program_verified(), Program.annual_tuition_eur.isnot(None)).first()
            is not None)


def program_options(country=""):
    """`country` (a slug) limits the university list to that country."""
    universities = University.query.order_by(University.name)
    if country:
        universities = universities.join(Country).filter(Country.slug == country)
    return {
        "countries": country_choices(),
        "universities": [(u.id, u.name) for u in universities],
        "levels": DegreeLevel.ALL,
        "fields": distinct_values(Program.field),
        "languages": sorted({part for raw in distinct_values(Program.language) for part in split_csv(raw)}),
        "specializations": distinct_values(Program.specialization),
        "modes": [m for m in Program.STUDY_MODES
                  if db.session.query(Program.id).filter(Program.study_mode == m).first() is not None],
        "intakes": sorted({part for raw in distinct_values(Program.intake) for part in split_csv(raw)}),
        "durations": DURATIONS,
        "sorts": PROGRAM_SORTS,
        "has_verified_tuition": has_verified_tuition(),
    }


def program_card_facts(program_ids):
    """{program id: {"next_deadline": date or None, "requirements": number of listed requirements}} for one page of
    cards, in two queries. Only verified application deadlines that have not passed are shown."""
    if not program_ids:
        return {}
    facts = {i: {"next_deadline": None, "requirements": 0} for i in program_ids}
    for pid, when in (db.session.query(ProgramDeadline.program_id, func.min(ProgramDeadline.deadline))
                      .filter(ProgramDeadline.program_id.in_(program_ids), ProgramDeadline.published(),
                              ProgramDeadline.kind == "application", ProgramDeadline.deadline >= date.today())
                      .group_by(ProgramDeadline.program_id)):
        facts[pid]["next_deadline"] = when
    for pid, total in (db.session.query(AdmissionRequirement.program_id, func.count())
                       .filter(AdmissionRequirement.program_id.in_(program_ids))
                       .group_by(AdmissionRequirement.program_id)):
        facts[pid]["requirements"] = total
    return facts


# ---------------------------------------------------------------------------
# Scholarships
# ---------------------------------------------------------------------------
SCHOLARSHIP_SORTS = {"name": "Name (A-Z)", "status": "Status", "country": "Country",
                     "deadline": "Soonest verified deadline"}
DEADLINE_WINDOWS = {"30": "Within 30 days", "90": "Within 90 days", "upcoming": "Any upcoming verified deadline"}
MULTI_COUNTRY = "international"


def scholarship_filters(args):
    countries = {c.slug for c in country_options()} | {MULTI_COUNTRY}
    return {
        "q": clean_query(args.get("q")),
        "country": pick(args.get("country"), countries, ""),
        "level": pick(args.get("level"), DegreeLevel.ALL, ""),
        "field": clean_query(args.get("field")),
        "funding": clean_query(args.get("funding")),
        "status": pick(args.get("status"), ScholarshipStatus.LABELS, ""),
        "university": positive_int(args.get("university")),
        "program": positive_int(args.get("program")),
        "type": pick(args.get("type"), Scholarship.TYPES, ""),
        "fully_funded": "1" if args.get("fully_funded") == "1" else "",
        "deadline": pick(args.get("deadline"), DEADLINE_WINDOWS, ""),
        "nationality": clean_query(args.get("nationality")),
        "verified": "1" if args.get("verified") == "1" else "",
        "sort": pick(args.get("sort"), SCHOLARSHIP_SORTS, "name"),
    }


def scholarship_query(f):
    query = Scholarship.query.outerjoin(Country, Scholarship.country_id == Country.id)
    if f["q"]:
        query = query.filter(or_(ilike(Scholarship.name, f["q"]), ilike(Scholarship.provider, f["q"]),
                                 ilike(Scholarship.fields, f["q"]), ilike(Scholarship.description, f["q"]),
                                 ilike(Country.name, f["q"]),
                                 Scholarship.university.has(ilike(University.name, f["q"]))))
    if f["country"] == MULTI_COUNTRY:
        query = query.filter(Scholarship.country_id.is_(None))
    elif f["country"]:
        query = query.filter(Country.slug == f["country"])
    if f["level"]:
        query = query.filter(contains_item(Scholarship.degree_levels, f["level"]))
    if f["field"]:
        query = query.filter(contains_item(Scholarship.fields, f["field"]))
    if f["funding"]:
        query = query.filter(Scholarship.funding_type == f["funding"])
    if f["status"]:
        query = query.filter(Scholarship.status == f["status"])
    if f["university"]:
        query = query.filter(Scholarship.university_id == f["university"])
    if f["program"]:
        # Scholarships genuinely connected to the program: its own, its university's, or its country's.
        program = db.session.get(Program, f["program"])
        if program is None:
            query = query.filter(db.false())
        else:
            uni = program.university
            query = query.filter(or_(Scholarship.program_id == program.id,
                                     (Scholarship.university_id == uni.id) & Scholarship.program_id.is_(None),
                                     (Scholarship.country_id == uni.country_id) & Scholarship.university_id.is_(None)
                                     & Scholarship.program_id.is_(None)))
    if f["type"]:
        query = query.filter(Scholarship.scholarship_type == f["type"])
    if f["fully_funded"]:
        query = query.filter(Scholarship.fully_funded.is_(True))       # only when explicitly recorded
    if f["nationality"]:
        # Mentioned in a listed nationality criterion or in the eligible-nationalities text (a text match only).
        query = query.filter(or_(Scholarship.criteria.any((ScholarshipRequirement.kind == "nationality")
                                                          & ilike(ScholarshipRequirement.description, f["nationality"])),
                                 ilike(Scholarship.eligible_nationalities, f["nationality"])))
    if f["verified"]:
        query = query.filter(Scholarship.is_demo.is_(False), Scholarship.last_verified.isnot(None))
    next_deadline = None
    if f["deadline"] or f["sort"] == "deadline":
        # Soonest upcoming VERIFIED deadline per scholarship (deadlines that aren't verified never count).
        today = date.today()
        next_deadline = (db.session.query(ScholarshipDeadline.scholarship_id.label("sid"),
                                          func.min(ScholarshipDeadline.deadline).label("next_deadline"))
                         .filter(ScholarshipDeadline.published(), ScholarshipDeadline.kind == "application",
                                 ScholarshipDeadline.deadline >= today)
                         .group_by(ScholarshipDeadline.scholarship_id).subquery())
        query = query.outerjoin(next_deadline, next_deadline.c.sid == Scholarship.id)
        if f["deadline"]:
            query = query.filter(next_deadline.c.next_deadline.isnot(None))
            if f["deadline"] != "upcoming":
                query = query.filter(next_deadline.c.next_deadline <= today + timedelta(days=int(f["deadline"])))

    if f["sort"] == "deadline":
        query = query.order_by(next_deadline.c.next_deadline.is_(None), next_deadline.c.next_deadline, Scholarship.name)
    elif f["sort"] == "status":
        order = db.case({ScholarshipStatus.OPEN: 0, ScholarshipStatus.UPCOMING: 1,
                         ScholarshipStatus.CHECK_OFFICIAL: 2, ScholarshipStatus.CLOSED: 3},
                        value=Scholarship.status, else_=4)
        query = query.order_by(order, Scholarship.name)
    elif f["sort"] == "country":
        query = query.order_by(Country.name.is_(None), Country.name, Scholarship.name)
    else:
        query = query.order_by(Scholarship.name)
    return query


def scholarship_options():
    return {
        "countries": country_choices([(MULTI_COUNTRY, "Multiple countries")]),
        "levels": DegreeLevel.ALL[:3],
        "fields": csv_values(Scholarship.fields),
        "fundings": distinct_values(Scholarship.funding_type),
        "statuses": ScholarshipStatus.LABELS,
        "sorts": SCHOLARSHIP_SORTS,
        "universities": [(u.id, u.name) for u in University.query.filter(University.scholarships.any())
                         .order_by(University.name)],
        "types": [(k, v) for k, v in Scholarship.TYPES.items()
                  if db.session.query(Scholarship.id).filter(Scholarship.scholarship_type == k).first() is not None],
        "has_fully_funded": db.session.query(Scholarship.id).filter(Scholarship.fully_funded.is_(True)).first() is not None,
        "deadlines": DEADLINE_WINDOWS,
    }


def related_scholarships(country=None, university=None, limit=6):
    """Scholarships for a university, then its country, then multi-country ones."""
    conditions = [Scholarship.country_id.is_(None)]
    if country is not None:
        conditions.append(Scholarship.country_id == country.id)
    if university is not None:
        conditions.append(Scholarship.university_id == university.id)
    ranking = db.case(
        (Scholarship.university_id == (university.id if university else -1), 0),
        (Scholarship.country_id == (country.id if country else -1), 1),
        else_=2,
    )
    return (Scholarship.query.filter(or_(*conditions))
            .filter(or_(Scholarship.university_id.is_(None),
                        Scholarship.university_id == (university.id if university else -1)))
            .order_by(ranking, Scholarship.name).limit(limit).all())


# ---------------------------------------------------------------------------
# Global search
# ---------------------------------------------------------------------------
@dataclass
class SearchHit:
    kind: str
    label: str
    detail: str
    url: str

    def to_dict(self):
        return {"type": self.kind, "label": self.label, "detail": self.detail, "url": self.url}


SEARCH_KINDS = ("country", "university", "program", "scholarship", "guide")
KIND_LABELS = {"country": "Destination", "university": "University", "program": "Program",
               "scholarship": "Scholarship", "guide": "Guide"}
KIND_PLURALS = {"country": "Destinations", "university": "Universities", "program": "Programs",
                "scholarship": "Scholarships", "guide": "Guides"}


def global_search(term, limit_per_kind=5):
    """Backwards-compatible wrapper: {kind: [SearchHit]} using the ranked engine in services/search.py."""
    from app.services import search as engine
    results = {kind: [] for kind in SEARCH_KINDS}
    if len(clean_query(term)) < 2:
        return results
    _, ranked = engine.run(term)
    for kind in SEARCH_KINDS:
        for hit in ranked[kind].hits[:limit_per_kind]:
            results[kind].append(SearchHit(kind, hit.name, engine.detail_for_hit(hit), engine.url_for_hit(hit)))
    return results


def suggestions(term, limit=8):
    """Backwards-compatible wrapper around services.search.suggest (best matches, mixed types)."""
    from app.services import search as engine
    return [SearchHit(h.kind, h.name, engine.detail_for_hit(h), engine.url_for_hit(h))
            for h in engine.suggest(term, limit=limit)]


def _filter_chips(f, endpoint, labels, text_for, default_sorts):
    """[(label, value text, URL without this filter)] for each active filter, so each can be removed on its own."""
    from flask import url_for
    active = {k: v for k, v in f.items() if k != "sort" and v not in ("", None)}
    chips = []
    for key, value in active.items():
        remaining = {k: v for k, v in active.items() if k != key}
        if f["sort"] not in default_sorts:
            remaining["sort"] = f["sort"]
        chips.append((labels.get(key, key), text_for(key, value), url_for(endpoint, **remaining)))
    return chips


UNIVERSITY_FILTER_LABELS = {"q": "Search", "country": "Country", "city": "City", "level": "Degree",
                            "area": "Study area", "type": "Type", "min_tuition": "Tuition from",
                            "max_tuition": "Tuition up to"}


def university_filter_chips(f, options):
    countries = dict(options["countries"])

    def text(key, value):
        if key in ("min_tuition", "max_tuition"):
            return f"€{value:,}"
        return countries.get(value, value) if key == "country" else value
    return _filter_chips(f, "universities.index", UNIVERSITY_FILTER_LABELS, text, ("name",))


PROGRAM_FILTER_LABELS = {"q": "Search", "country": "Country", "university": "University", "level": "Degree",
                         "field": "Field", "language": "Language", "duration": "Duration", "intake": "Intake",
                         "min_tuition": "Tuition from", "max_tuition": "Tuition up to",
                         "specialization": "Specialization", "mode": "Study mode", "scholarships": "Scholarships",
                         "verified": "Verification"}


def _university_name(options, university_id):
    """The chosen university's name, also when the university list is limited to another country."""
    name = dict(options["universities"]).get(university_id)
    if name is None:
        university = db.session.get(University, university_id)
        name = university.name if university else university_id
    return name


def program_filter_chips(f, options):
    names = {"country": dict(options["countries"]), "duration": DURATIONS}
    special = {"scholarships": SCHOLARSHIP_FILTER, "verified": VERIFIED_FILTER}

    def text(key, value):
        if key in ("min_tuition", "max_tuition"):
            return f"€{value:,}"
        if key == "university":
            return _university_name(options, value)
        return special.get(key) or names.get(key, {}).get(value, value)
    return _filter_chips(f, "programs.index", PROGRAM_FILTER_LABELS, text, ("name", "relevance"))


def programs_with_scholarships(program_ids):
    """Ids (from the given page of programs) with a program-specific or university-wide scholarship.
    One query for the whole page, so result cards never query per program."""
    if not program_ids:
        return set()
    rows = (db.session.query(Program.id).filter(Program.id.in_(program_ids))
            .filter(or_(Program.scholarships.any(),
                        Program.university.has(University.scholarships.any(Scholarship.program_id.is_(None))))))
    return {pid for (pid,) in rows}


SCHOLARSHIP_FILTER_LABELS = {"q": "Search", "country": "Country", "level": "Degree", "field": "Field",
                             "funding": "Funding", "status": "Status", "university": "University",
                             "program": "Program", "type": "Type", "fully_funded": "Funding",
                             "deadline": "Deadline", "nationality": "Nationality", "verified": "Verification"}


def scholarship_filter_chips(f, options):
    names = {"country": dict(options["countries"]), "university": dict(options["universities"]),
             "type": Scholarship.TYPES, "status": ScholarshipStatus.LABELS, "deadline": DEADLINE_WINDOWS}
    special = {"fully_funded": "Explicitly fully funded", "verified": "Verified information only"}

    def text(key, value):
        if key == "program":
            program = db.session.get(Program, value)
            return program.name if program else str(value)
        return special.get(key) or names.get(key, {}).get(value, value)
    return _filter_chips(f, "scholarships.index", SCHOLARSHIP_FILTER_LABELS, text, ("name",))
