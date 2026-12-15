"""Study Abroad Finder: turn a student's stated preferences into programs, universities,
scholarships and destinations worth exploring, and explain why each one appeared.

This is a discovery tool, not an admission predictor. It never estimates chances of admission,
eligibility, scholarships or visas. It only compares what the student chose with what the
catalogue lists, and says so when information is missing.

Criteria (from the URL, so results can be shared)
------------------------------------------------
fields      program field is one of the chosen fields               (always listed)
level       program degree level equals the chosen level            (always listed)
countries   the university is in one of the chosen countries        (always listed)
language    the program lists one of the chosen languages           (unknown if not listed)
intake      the program lists one of the chosen intake months       (unknown if not listed)
duration    the program lasts at most N months                      (unknown if not listed)
tuition     VERIFIED annual tuition in EUR is at most the maximum   (unknown if not verified)

Fields, level and countries narrow the results in SQL. Language, intake and duration also
narrow them, but programs that don't list that information stay in with an "unknown" status
instead of being hidden. Tuition only removes programs whose verified tuition is above the
maximum; programs without verified tuition stay in as "Tuition information unavailable",
unless the student asks to see only programs with listed tuition.

Grades, English scores and work experience are NOT used to include or exclude anything: the
catalogue lists entry requirements as text, not in a comparable form. They are shown next to
the program's listed requirements with the status "Review official requirements".

Match labels (explicit rules, no percentages)
---------------------------------------------
Strong match     every chosen criterion is confirmed by listed data, and the record is verified
Good match       every chosen criterion is confirmed, but the record is not yet verified
Potential match  nothing contradicts a chosen criterion, but some information is missing
Needs review     at least one chosen criterion is not met (only in broader results)
Listed program   no preferences were chosen, so there is nothing to match
Each card also says, e.g., "4 of 5 chosen criteria confirmed by listed data".

Ordering for "Best match first": label (strong, good, potential, needs review), then more
confirmed criteria, then university name, then program name. Deterministic.
"""
from dataclasses import dataclass, field
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (Article, Country, DegreeLevel, Program, Scholarship, ScholarshipStatus, University)
from app.services.catalog import DURATIONS, ilike
from app.utils.text import slugify

MAX_TUITION = 200_000
MAX_BUDGET = 10_000_000
YEARS_AHEAD = 4
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
SORTS = {"match": "Best match first", "tuition": "Tuition: lowest first (unknown last)",
         "duration": "Duration: shortest first (unknown last)", "university": "University name", "name": "Program name"}

LEVEL_ALIASES = {"masters": "Master", "master's": "Master", "msc": "Master", "ma": "Master", "postgraduate": "Master",
                 "bachelors": "Bachelor", "bachelor's": "Bachelor", "bsc": "Bachelor", "ba": "Bachelor",
                 "undergraduate": "Bachelor", "phd": "PhD", "doctorate": "PhD", "doctoral": "PhD"}

MET, UNKNOWN, NOT_MET = "met", "unknown", "not_met"
LABELS = {"strong": "Strong match", "good": "Good match", "potential": "Potential match", "review": "Needs review",
          "open": "Listed program"}
LABEL_TONES = {"strong": "success", "good": "info", "potential": "neutral", "review": "warning", "open": "neutral"}
LABEL_RANK = {"strong": 0, "good": 1, "potential": 2, "open": 2, "review": 3}


def _tokens(values):
    return sorted({part.strip() for value in values if value for part in value.split(",") if part.strip()})


# ---------------------------------------------------------------------------
# Options: every choice comes from the catalogue
# ---------------------------------------------------------------------------
def options():
    fields = [f for (f,) in db.session.query(Program.field).distinct().order_by(Program.field)]
    levels = [lv for lv in DegreeLevel.ALL
              if db.session.query(Program.id).filter(Program.degree_level == lv).first() is not None]
    countries = (Country.query.filter(Country.universities.any(University.programs.any()))
                 .order_by(Country.name).all())
    languages = _tokens(v for (v,) in db.session.query(Program.language).distinct())
    intake_tokens = set(_tokens(v for (v,) in db.session.query(Program.intake).distinct()))
    intakes = [m for m in MONTHS if m in intake_tokens]
    return {"fields": fields, "levels": levels, "countries": countries, "languages": languages,
            "intakes": intakes, "durations": DURATIONS, "sorts": SORTS}


# ---------------------------------------------------------------------------
# Criteria
# ---------------------------------------------------------------------------
@dataclass
class Criteria:
    fields: list = field(default_factory=list)
    level: str = ""
    countries: list = field(default_factory=list)        # slugs
    languages: list = field(default_factory=list)
    intakes: list = field(default_factory=list)          # month names
    max_duration: int = None
    max_tuition: int = None                              # EUR, compared with verified tuition only
    tuition_listed_only: bool = False
    budget: int = None                                   # total yearly budget: planning only
    living: int = None                                   # yearly living budget: planning only (no living costs stored)
    currency: str = "EUR"
    year: int = None                                     # planning only: programs list months, not years
    scholarships: bool = True
    ignored: list = field(default_factory=list)          # URL values that weren't valid

    @property
    def chosen(self):
        """Criteria that narrow or evaluate programs, in display order."""
        keys = []
        if self.fields:
            keys.append("field")
        if self.level:
            keys.append("level")
        if self.countries:
            keys.append("country")
        if self.languages:
            keys.append("language")
        if self.intakes:
            keys.append("intake")
        if self.max_duration:
            keys.append("duration")
        if self.max_tuition is not None:
            keys.append("tuition")
        return keys

    def to_args(self, **overrides):
        """URL parameters for these criteria (lists become repeated parameters)."""
        args = {"field": self.fields, "level": self.level, "country": self.countries, "language": self.languages,
                "intake": self.intakes, "duration": self.max_duration, "max_tuition": self.max_tuition,
                "listed_tuition": "1" if self.tuition_listed_only else None, "budget": self.budget,
                "living": self.living,
                "currency": self.currency if (self.budget is not None or self.living is not None) else None, "year": self.year,
                "scholarships": None if self.scholarships else "0"}
        args.update(overrides)
        return {k: v for k, v in args.items() if v not in (None, "", [], ())}


def _int(raw, low, high):
    try:
        value = int(str(raw).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return value if low <= value <= high else None


def read_criteria(args, opts=None):
    """Validate URL parameters against the catalogue. Invalid values are dropped and reported."""
    opts = opts or options()
    c = Criteria()
    country_slugs = {co.slug: co.slug for co in opts["countries"]}
    country_slugs.update({co.name.lower(): co.slug for co in opts["countries"]})

    def pick_many(name, allowed):
        chosen = []
        for raw in args.getlist(name):
            value = allowed.get(raw.strip().lower()) if raw else None
            if value is None:
                if raw.strip():
                    c.ignored.append(name)
            elif value not in chosen:
                chosen.append(value)
        return chosen

    # Fields accept their name ("Computer Science") or a slug ("computer-science").
    c.fields = pick_many("field", {**{slugify(f): f for f in opts["fields"]}, **{f.lower(): f for f in opts["fields"]}})
    c.countries = pick_many("country", country_slugs)
    c.languages = pick_many("language", {v.lower(): v for v in opts["languages"]})
    c.intakes = pick_many("intake", {v.lower(): v for v in opts["intakes"]})
    # "degree" is accepted as an alias of "level", with everyday spellings ("masters", "phd").
    raw_level = (args.get("level") or args.get("degree") or "").strip()
    if raw_level:
        aliases = {lv.lower(): lv for lv in opts["levels"]}
        for word, level in LEVEL_ALIASES.items():
            if level in opts["levels"]:
                aliases.setdefault(word, level)
        match = aliases.get(raw_level.lower())
        c.level = match or ""
        if not match:
            c.ignored.append("level")
    for name, attr, low, high in (("duration", "max_duration", 1, 120), ("max_tuition", "max_tuition", 0, MAX_TUITION),
                                  ("budget", "budget", 0, MAX_BUDGET), ("living", "living", 0, MAX_BUDGET)):
        raw = args.get(name)
        if raw not in (None, ""):
            value = _int(raw, low, high)
            if value is None:
                c.ignored.append(name)
            elif name == "duration" and str(value) not in DURATIONS:
                c.ignored.append(name)
            else:
                setattr(c, attr, value)
    currency = (args.get("currency") or "EUR").upper()
    from app.services.calculator import CURRENCIES
    c.currency = currency if currency in CURRENCIES else "EUR"
    from datetime import date
    this_year = date.today().year
    raw_year = args.get("year")
    if raw_year:
        year = _int(raw_year, this_year, this_year + YEARS_AHEAD)
        if year is None:
            c.ignored.append("year")
        c.year = year
    c.tuition_listed_only = args.get("listed_tuition") == "1" and c.max_tuition is not None
    c.scholarships = args.get("scholarships") != "0"
    return c


# ---------------------------------------------------------------------------
# Program retrieval (SQL does the narrowing)
# ---------------------------------------------------------------------------
def _base_query():
    return (Program.query.join(Program.university).join(University.country)
            .options(joinedload(Program.university).joinedload(University.country)))


def _apply(query, c, skip=()):
    if c.fields and "field" not in skip:
        query = query.filter(Program.field.in_(c.fields))
    if c.level and "level" not in skip:
        query = query.filter(Program.degree_level == c.level)
    if c.countries and "country" not in skip:
        query = query.filter(Country.slug.in_(c.countries))
    if c.languages and "language" not in skip:
        query = query.filter(or_(Program.language.is_(None), Program.language == "",
                                 *[ilike(Program.language, lang) for lang in c.languages]))
    if c.intakes and "intake" not in skip:
        query = query.filter(or_(Program.intake.is_(None), Program.intake == "",
                                 *[ilike(Program.intake, month) for month in c.intakes]))
    if c.max_duration and "duration" not in skip:
        query = query.filter(or_(Program.duration_months.is_(None), Program.duration_months <= c.max_duration))
    if c.max_tuition is not None and "tuition" not in skip:
        verified = (Program.is_demo.is_(False)) & Program.last_verified.isnot(None) & Program.annual_tuition_eur.isnot(None)
        within = verified & (Program.annual_tuition_eur <= c.max_tuition)
        query = query.filter(within if c.tuition_listed_only else or_(~verified, within))
    return query


# ---------------------------------------------------------------------------
# Transparent evaluation
# ---------------------------------------------------------------------------
@dataclass
class Check:
    key: str
    label: str
    status: str
    detail: str = ""


def verified_tuition(program):
    if program.is_verified and program.annual_tuition_eur is not None:
        return program.annual_tuition_eur
    return None


def evaluate(program, c):
    checks = []
    if c.fields:
        checks.append(Check("field", "Field", MET if program.field in c.fields else NOT_MET, program.field))
    if c.level:
        checks.append(Check("level", "Degree", MET if program.degree_level == c.level else NOT_MET, program.degree_level))
    if c.countries:
        ok = program.university.country.slug in c.countries
        checks.append(Check("country", "Country", MET if ok else NOT_MET, program.university.country.name))
    if c.languages:
        listed = _tokens([program.language])
        if not listed:
            checks.append(Check("language", "Language", UNKNOWN, "Language of instruction not listed"))
        else:
            ok = any(lang in listed for lang in c.languages)
            checks.append(Check("language", "Language", MET if ok else NOT_MET, ", ".join(listed)))
    if c.intakes:
        listed = _tokens([program.intake])
        if not listed:
            checks.append(Check("intake", "Intake", UNKNOWN, "Intake not listed"))
        else:
            ok = any(m in listed for m in c.intakes)
            checks.append(Check("intake", "Intake", MET if ok else NOT_MET, ", ".join(listed)))
    if c.max_duration:
        if program.duration_months is None:
            checks.append(Check("duration", "Duration", UNKNOWN, "Duration not listed"))
        else:
            ok = program.duration_months <= c.max_duration
            checks.append(Check("duration", "Duration", MET if ok else NOT_MET, program.duration_label))
    if c.max_tuition is not None:
        tuition = verified_tuition(program)
        if tuition is None:
            checks.append(Check("tuition", "Tuition", UNKNOWN, "Tuition information unavailable"))
        else:
            ok = tuition <= c.max_tuition
            checks.append(Check("tuition", "Tuition", MET if ok else NOT_MET, f"€{tuition:,} per year (verified)"))
    return checks


def label_for(checks, verified):
    if not checks:
        return "open"       # nothing was chosen, so nothing can be "matched"
    if any(ch.status == NOT_MET for ch in checks):
        return "review"
    if any(ch.status == UNKNOWN for ch in checks):
        return "potential"
    return "strong" if verified else "good"


@dataclass
class ProgramMatch:
    program: object
    checks: list
    label: str

    @property
    def confirmed(self):
        return sum(ch.status == MET for ch in self.checks)

    @property
    def summary(self):
        if not self.checks:
            return "No preferences chosen"
        return f"{self.confirmed} of {len(self.checks)} chosen criteria confirmed by listed data"


def _sort(matches, sort):
    def base(m):
        return (m.program.university.name.lower(), m.program.name.lower(), m.program.id)
    if sort == "tuition":
        # Unknown tuition is sorted LAST, never treated as zero.
        return sorted(matches, key=lambda m: (verified_tuition(m.program) is None, verified_tuition(m.program) or 0, base(m)))
    if sort == "duration":
        return sorted(matches, key=lambda m: (m.program.duration_months is None, m.program.duration_months or 0, base(m)))
    if sort == "university":
        return sorted(matches, key=base)
    if sort == "name":
        return sorted(matches, key=lambda m: (m.program.name.lower(), base(m)))
    return sorted(matches, key=lambda m: (LABEL_RANK[m.label], -m.confirmed, *base(m)))


def match_programs(c, sort="match", skip=()):
    rows = _apply(_base_query(), c, skip).all()
    matches = []
    for program in rows:
        checks = evaluate(program, c)
        matches.append(ProgramMatch(program, checks, label_for(checks, program.is_verified)))
    return _sort(matches, sort)


def count_programs(c, skip=()):
    return _apply(Program.query.join(Program.university).join(University.country), c, skip).count()


# ---------------------------------------------------------------------------
# Related results derived from the matched programs
# ---------------------------------------------------------------------------
def universities_for(matches):
    grouped = {}
    for m in matches:
        u = m.program.university
        grouped.setdefault(u.id, [u, 0])[1] += 1
    return sorted(grouped.values(), key=lambda pair: (-pair[1], pair[0].name.lower()))


def countries_for(matches):
    grouped = {}
    for m in matches:
        co = m.program.university.country
        grouped.setdefault(co.id, [co, 0])[1] += 1
    if grouped:
        # Country cards show a university count: load every country's universities in ONE query (no N+1).
        from sqlalchemy.orm import selectinload
        Country.query.filter(Country.id.in_(grouped)).options(selectinload(Country.universities)).all()
    return sorted(grouped.values(), key=lambda pair: (-pair[1], pair[0].name.lower()))


def scholarships_for(c, matches):
    """Potential opportunities: same destinations (or multi-country), degree and field (or all fields).
    Closed calls are left out. Eligibility is always for the student to confirm with the provider."""
    query = (Scholarship.query.outerjoin(Scholarship.country)
             .options(joinedload(Scholarship.country), joinedload(Scholarship.university))
             .filter(Scholarship.status != ScholarshipStatus.CLOSED))
    slugs = c.countries or sorted({m.program.university.country.slug for m in matches})
    if slugs:
        query = query.filter(or_(Scholarship.country_id.is_(None), Country.slug.in_(slugs)))
    if c.level:
        query = query.filter(or_(Scholarship.degree_levels.is_(None), ilike(Scholarship.degree_levels, c.level)))
    if c.fields:
        query = query.filter(or_(Scholarship.fields.is_(None), ilike(Scholarship.fields, "all fields"),
                                 *[ilike(Scholarship.fields, f) for f in c.fields]))
    university_ids = {m.program.university_id for m in matches}
    rows = query.all()
    # A university's own scholarship is only relevant if one of its programs matched.
    rows = [s for s in rows if s.university_id is None or s.university_id in university_ids]
    return sorted(rows, key=lambda s: (s.country_id is None, s.name.lower()))


def guides_for(c):
    names = [co.name for co in Country.query.filter(Country.slug.in_(c.countries))] if c.countries else []
    if not names:
        return []
    return (Article.query.filter(Article.is_published.is_(True), or_(*[ilike(Article.title, n) for n in names]))
            .order_by(Article.title).limit(3).all())


# ---------------------------------------------------------------------------
# Broader results: exact counts for relaxing ONE criterion at a time
# ---------------------------------------------------------------------------
RELAX_LABELS = {"field": "Remove the field filter", "level": "Any degree level", "country": "Any country",
                "language": "Any language", "intake": "Any intake", "duration": "Any duration",
                "tuition": "No tuition limit"}


def relax_options(c):
    """[(key, label, count)] for each chosen criterion whose removal alone returns programs."""
    out = []
    for key in c.chosen:
        n = count_programs(c, skip=(key,))
        if n:
            out.append((key, RELAX_LABELS[key], n))
    return sorted(out, key=lambda item: -item[2])


def keep_only_options(c):
    """When no single relaxation helps: [(key, label, count)] for searching on ONE criterion alone."""
    out = []
    for key in c.chosen:
        n = count_programs(c, skip=tuple(k for k in c.chosen if k != key))
        if n:
            out.append((key, KEEP_ONLY_LABELS[key], n))
    return sorted(out, key=lambda item: -item[2])


KEEP_ONLY_LABELS = {"field": "Only the field", "level": "Only the degree level", "country": "Only the countries",
                    "language": "Only the language", "intake": "Only the intake", "duration": "Only the duration",
                    "tuition": "Only the tuition limit"}


def only(c, key):
    """URL args keeping just one criterion (plus display-only settings)."""
    args = c.to_args()
    for other in c.chosen:
        if other != key:
            for param in _PARAMS[other]:
                args.pop(param, None)
    return args


_PARAMS = {"field": ("field",), "level": ("level",), "country": ("country",), "language": ("language",),
           "intake": ("intake",), "duration": ("duration",), "tuition": ("max_tuition", "listed_tuition")}


# ---------------------------------------------------------------------------
# Related fields: an explicit, optional way to broaden a field choice
# ---------------------------------------------------------------------------
# Rule (deterministic): for a one-word field such as "Engineering", related fields are those containing
# that word ("Civil Engineering", "Aerospace Engineering"...). For a longer field, related fields share
# its FIRST word ("Computer Science" -> "Computer Engineering"; "Business Administration" ->
# "Business Analytics"). Nothing is added unless the student follows the suggestion.
def related_fields(c, opts):
    all_fields = opts["fields"]
    related = []
    for chosen in c.fields:
        words = chosen.split()
        key = words[0].lower()
        for f in all_fields:
            if f in c.fields or f in related:
                continue
            f_words = [w.lower() for w in f.split()]
            if (len(words) == 1 and key in f_words) or (len(words) > 1 and f_words[0] == key):
                related.append(f)
    return related


def with_related(c, opts):
    """(url args including related fields, related field names, extra program count) or None."""
    related = related_fields(c, opts)
    if not related:
        return None
    wider = Criteria(**{**c.__dict__, "fields": c.fields + related, "ignored": []})
    extra = count_programs(wider) - count_programs(c)
    if extra <= 0:
        return None
    return wider.to_args(), related, extra


def without(c, key):
    """URL args for the same search without one criterion."""
    mapping = {"field": {"field": None}, "level": {"level": None}, "country": {"country": None},
               "language": {"language": None}, "intake": {"intake": None}, "duration": {"duration": None},
               "tuition": {"max_tuition": None, "listed_tuition": None}}
    return c.to_args(**mapping[key])


# ---------------------------------------------------------------------------
# Data-quality facts shown in "Why am I seeing these results?"
# ---------------------------------------------------------------------------
def data_notes(matches, requirement_data=None):
    """`requirement_data` is {program id: requirements.data_status(...)} for the programs on this page."""
    total = len(matches)
    shown = list((requirement_data or {}).values())
    return {
        "total": total,
        "verified": sum(m.program.is_verified for m in matches),
        "tuition_known": sum(verified_tuition(m.program) is not None for m in matches),
        "page_programs": len(shown),
        "structured_requirements": sum(1 for d in shown if d["total"]),
    }


class PersonalValues:
    """The Finder's personal answers (this search or the saved profile) shaped like a profile, so the unified
    requirement checker can compare them. Nationality and date of birth come only from a student's own profile."""

    def __init__(self, info, profile=None):
        for name, (value, _source) in info.items():
            setattr(self, name, value)
        self.english_section_min = getattr(profile, "english_section_min", None)
        self.nationality = getattr(profile, "nationality", None)
        self.country = getattr(profile, "country", None)
        self.date_of_birth = getattr(profile, "date_of_birth", None)


def requirement_checks(programs, info, profile=None, documents=None):
    """{program id: {"status": data_status, "checks": [Check]}} for the programs on one results page: one query
    for all their structured requirements (services/requirements.py), never one per program."""
    from app.services import requirements as req_service

    listed = req_service.program_requirements(programs)
    person = PersonalValues(info, profile)
    return {pid: {"status": req_service.data_status(reqs), "checks": req_service.rows(reqs, person, documents)}
            for pid, reqs in listed.items()}


# ---------------------------------------------------------------------------
# Personal information: from this search (session) or the saved profile, never from the URL
# ---------------------------------------------------------------------------
PERSONAL_FIELDS = ("current_education", "field_of_study", "gpa", "gpa_scale", "english_test", "english_score",
                   "work_experience_years")
SESSION_KEY = "finder_personal"


def personal_info(profile, session_values):
    """{field: (value, source)} where source is "search" (this search only), "profile" or None."""
    session_values = session_values or {}
    info = {}
    for name in PERSONAL_FIELDS:
        if name in session_values:
            info[name] = (session_values[name], "search")
        elif profile is not None and getattr(profile, name) not in (None, ""):
            info[name] = (getattr(profile, name), "profile")
        else:
            info[name] = (None, None)
    return info


def _fmt_number(value):
    return f"{value:g}" if isinstance(value, (int, float)) else str(value)


def requirement_rows(program, info):
    """Side-by-side view of listed requirements and the student's information. The catalogue lists
    requirements as text, so nothing is judged automatically: statuses only say what to do next."""
    gpa, scale = info["gpa"][0], info["gpa_scale"][0]
    test, score = info["english_test"][0], info["english_score"][0]
    years = info["work_experience_years"][0]
    listed = (program.requirements or "").strip()
    listed_text = listed if listed else "Not listed"
    rows = [
        ("Academic record", listed_text,
         f"GPA {_fmt_number(gpa)}" + (f" / {_fmt_number(scale)}" if scale else "") if gpa is not None else "Not provided",
         "Review official requirements" if gpa is not None else "Information missing"),
        ("English", "Not listed in a comparable form" if listed else "Not listed",
         (f"{test} {score}".strip() if test not in (None, "Planned") else ("Test planned" if test == "Planned" else "Not provided")),
         "Review official requirements" if test not in (None, "Planned") else "Information missing"),
        ("Work experience", "Not specified",
         f"{_fmt_number(years)} year{'' if years == 1 else 's'}" if years is not None else "Not provided",
         "Not specified by the program" if years is not None else "Information missing"),
    ]
    return rows


# ---------------------------------------------------------------------------
# Saving a search to the profile (only when the student explicitly asks)
# ---------------------------------------------------------------------------
AUTUMN = {"July", "August", "September", "October", "November"}
SPRING = {"December", "January", "February", "March", "April", "May", "June"}


def intake_preference(months):
    """Map chosen months onto the profile's intake choices."""
    chosen = set(months)
    if not chosen:
        return None
    if chosen <= AUTUMN:
        return "September / autumn"
    if chosen <= SPRING:
        return "January / February / spring"
    return "Flexible"


def profile_changes(profile, c, personal):
    """{profile field: (current value, new value)} that saving this search would change."""
    country_names = [co.name for co in Country.query.filter(Country.slug.in_(c.countries)).order_by(Country.name)]
    proposed = {}
    if c.fields:
        proposed["preferred_fields"] = ", ".join(c.fields)
    if c.level and c.level in ("Bachelor", "Master", "PhD"):
        proposed["preferred_degree"] = c.level
    if country_names:
        proposed["preferred_countries"] = ", ".join(country_names)
    if c.intakes:
        proposed["preferred_intake"] = intake_preference(c.intakes)
    if c.budget is not None:
        proposed["budget_annual"] = c.budget
        proposed["budget_currency"] = c.currency
    for name in PERSONAL_FIELDS:
        # A blank answer in one search never clears saved profile data.
        if (personal or {}).get(name) is not None:
            proposed[name] = personal[name]
    changes = {}
    for name, value in proposed.items():
        current = getattr(profile, name)
        if current != value:
            changes[name] = (current, value)
    return changes


FIELD_LABELS = {"preferred_fields": "Fields", "preferred_degree": "Degree", "preferred_countries": "Countries",
                "preferred_intake": "Intake", "budget_annual": "Yearly budget", "budget_currency": "Budget currency",
                "current_education": "Current education", "field_of_study": "Field of study", "gpa": "GPA",
                "gpa_scale": "Grading scale", "english_test": "English test", "english_score": "English score",
                "work_experience_years": "Work experience (years)"}
