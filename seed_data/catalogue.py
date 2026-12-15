"""Assembles the demo dataset for seed.py.

"core"  the original curated records (used by the automated tests, which rely on a small, fixed
        catalogue for exact assertions);
"full"  core plus the extended demo catalogue and extra demo people (the default for development).

Choose with the SEED_DATASET setting; testing uses "core". Production never seeds demo data.
"""
from . import (content, content_more, countries, countries_more, demo_people, programs, scholarships,
               scholarships_more, universities, universities_americas, universities_asia_pacific,
               universities_europe, universities_mea)
from .catalogue_builder import as_tuple, build_programs

EXTENDED_UNIVERSITIES = (universities_europe.UNIVERSITIES + universities_americas.UNIVERSITIES
                         + universities_asia_pacific.UNIVERSITIES + universities_mea.UNIVERSITIES)
DATASETS = ("core", "full")


def dataset(name="full"):
    if name not in DATASETS:
        raise ValueError(f"Unknown SEED_DATASET {name!r}; use one of {DATASETS}.")
    full = name == "full"
    return {
        "countries": countries.COUNTRIES + (countries_more.COUNTRIES if full else []),
        "universities": universities.UNIVERSITIES + ([as_tuple(u) for u in EXTENDED_UNIVERSITIES] if full else []),
        "programs": programs.PROGRAMS + (build_programs(EXTENDED_UNIVERSITIES) if full else []),
        "scholarships": scholarships.SCHOLARSHIPS + (scholarships_more.SCHOLARSHIPS if full else []),
        "faqs": content.FAQS + (content_more.FAQS if full else []),
        "articles": content.ARTICLES + (content_more.ARTICLES if full else []),
        "people": demo_people if full else None,
    }
