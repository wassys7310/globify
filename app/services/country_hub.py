"""Country Intelligence Hub: everything a student needs to research one destination, assembled from
the existing catalogue with a fixed number of queries (no per-row queries in templates).

What comes from where
---------------------
* Counts, universities, programs, fields, cities, intake months, teaching languages and verified tuition
  are DERIVED from University / Program / Scholarship records. Nothing is stored twice.
* Structured country facts (visa, accommodation, healthcare, work...) come from CountryInfo, one
  record per topic, each with its own source URL, verification state and last-verified date.
* Country-level free text (description, cost/application/scholarship notes) comes from Country and
  carries the country's verification state.

Honesty rules
-------------
* Tuition figures are shown only when the program is verified (is_demo False and a verification date).
* No deadlines, visa rules, work limits or prices are generated: missing topics say so plainly.
* `summary()` returns plain data so a future country comparison can use it directly.
"""
from collections import Counter

from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (Article, Country, CountryInfo, ExpertProfile, Program, Scholarship, University, User)
from app.services.catalog import ilike

UNIVERSITY_LIMIT = 8
PROGRAM_LIMIT = 8
PROGRAM_POOL = 200
SCHOLARSHIP_LIMIT = 6
GUIDE_LIMIT = 4
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")

# General planning steps. Deliberately not country-specific legal claims.
GENERAL_STEPS = (
    ("Choose programs", "Shortlist programs that fit your field, level, language and budget."),
    ("Check requirements", "Read each program's official entry, language and document requirements."),
    ("Prepare documents", "Transcripts, CV, statement of purpose, references and test results, as each program asks."),
    ("Submit applications", "Apply through the route each university or program specifies."),
    ("Follow your applications", "Track decisions, interviews and any conditions attached to offers."),
    ("Apply for funding", "Scholarship calls often have their own, sometimes earlier, deadlines."),
    ("Prepare your visa or residence application", "Follow the official immigration guidance once you have an offer."),
)


def _verified(model):
    return (model.is_demo.is_(False)) & model.last_verified.isnot(None)


def _tokens(values):
    return Counter(part.strip() for value in values if value for part in value.split(",") if part.strip())


def _round_robin(programs, limit):
    by_university = {}
    for p in programs:
        by_university.setdefault(p.university_id, []).append(p)
    queues = list(by_university.values())
    picked = []
    while queues and len(picked) < limit:
        for queue in list(queues):
            if len(picked) >= limit:
                break
            picked.append(queue.pop(0))
            if not queue:
                queues.remove(queue)
    return picked


def summary(country):
    """Structured data for one country page. Query count does not depend on catalogue size."""
    in_country = University.country_id == country.id

    # --- universities with program counts (one aggregate query) ---------------------------------------
    program_count = func.count(Program.id).label("programs")
    uni_rows = (db.session.query(University, program_count)
                .outerjoin(Program, Program.university_id == University.id)
                .filter(in_country).group_by(University.id)
                .order_by(program_count.desc(), University.name).all())
    universities = [(u, n) for u, n in uni_rows]
    cities = Counter(u.city for u, _ in universities if u.city)

    # --- program facts (one lightweight query over the columns we need) --------------------------------
    rows = (db.session.query(Program.degree_level, Program.field, Program.language, Program.intake)
            .join(University).filter(in_country).all())
    levels = Counter(level for level, _, _, _ in rows)
    fields = Counter(f for _, f, _, _ in rows)
    languages = _tokens(lang for _, _, lang, _ in rows)
    months = _tokens(intake for _, _, _, intake in rows)
    tuition = (db.session.query(func.count(Program.id), func.min(Program.annual_tuition_eur),
                                func.max(Program.annual_tuition_eur))
               .join(University).filter(in_country, _verified(Program), Program.annual_tuition_eur.isnot(None))
               .one())

    # A sample across universities: one bounded query, then one program from each university in turn
    # (verified programs first), so a single university can't fill the whole list.
    pool = (Program.query.join(University).filter(in_country)
            .options(joinedload(Program.university))
            .order_by(_verified(Program).desc(), University.name, Program.name)
            .limit(PROGRAM_POOL).all())
    programs = _round_robin(pool, PROGRAM_LIMIT)

    # --- scholarships for this country or its universities --------------------------------------------
    scholarship_filter = or_(Scholarship.country_id == country.id,
                             Scholarship.university.has(University.country_id == country.id))
    scholarship_total = Scholarship.query.filter(scholarship_filter).count()
    scholarships = (Scholarship.query.filter(scholarship_filter)
                    .options(joinedload(Scholarship.country), joinedload(Scholarship.university))
                    .order_by(_verified(Scholarship).desc(), Scholarship.name).limit(SCHOLARSHIP_LIMIT).all())

    # --- popular fields: editorial list, linked to listed programs where they exist ---------------------
    popular = []
    for label in country.popular_field_list:
        exact = next((f for f in fields if f.lower() == label.lower()), None)
        popular.append({"label": label, "field": exact, "count": fields.get(exact, 0) if exact else 0})

    guides = (Article.query.filter(Article.is_published.is_(True),
                                   or_(ilike(Article.title, country.name), ilike(Article.summary, country.name)))
              .order_by(Article.published_at.desc()).limit(GUIDE_LIMIT).all())
    experts = (ExpertProfile.query.join(User, ExpertProfile.user_id == User.id)
               .filter(User.is_active_account.is_(True), ilike(ExpertProfile.countries, country.name)).count())

    info = {item.topic: item for item in CountryInfo.query.filter_by(country_id=country.id).all()}

    return {
        "counts": {"universities": len(universities), "programs": len(rows), "scholarships": scholarship_total},
        "universities": universities[:UNIVERSITY_LIMIT],
        "programs": programs,
        "levels": [(level, levels[level]) for level in ("Bachelor", "Master", "PhD", "Other") if levels.get(level)],
        "fields": fields.most_common(10),
        "popular": popular,
        "languages_taught": [lang for lang, _ in languages.most_common()],
        "intake_months": [m for m in MONTHS if m in months],
        "tuition": {"verified_programs": tuition[0], "min": tuition[1], "max": tuition[2]},
        "scholarships": scholarships,
        "cities": cities.most_common(6),
        "guides": guides,
        "experts": experts,
        "info": info,
        "link_groups": country.official_link_groups,
        "steps": GENERAL_STEPS,
    }


def structured(country):
    """Plain, JSON-friendly facts for a future country comparison (no templates, no markup)."""
    data = summary(country)
    return {
        "name": country.name, "slug": country.slug, "region": country.region, "currency": country.currency,
        "languages": country.languages, "degree_levels": country.degree_level_list,
        "verified": country.is_verified, "counts": data["counts"],
        "levels": dict(data["levels"]), "intake_months": data["intake_months"],
        "languages_taught": data["languages_taught"], "tuition": data["tuition"],
        "topics": {topic: {"summary": item.summary, "verified": item.is_verified,
                           "last_verified": item.last_verified.isoformat() if item.last_verified else None,
                           "source": item.official_url}
                   for topic, item in data["info"].items()},
    }


def country_or_404(slug):
    return Country.query.filter_by(slug=slug).first_or_404()
