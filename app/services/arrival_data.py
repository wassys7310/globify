"""Load the starter data of Arrival & Student Life: Globify's general checklist tasks and the sourced records in
seed_data/arrival_information.py. Every sourced record starts as "Awaiting verification" (see that file)."""
from app.arrival_content import CHECKLIST
from app.extensions import db
from app.models import ArrivalAirport, ArrivalChecklistItem, ArrivalGuide, Country, VisaNationality


def _source(url):
    from seed_data.arrival_information import SOURCES
    label, notes = SOURCES[url]
    return {"official_url": url, "source_label": label, "admin_notes": notes, "is_demo": False}


def _load_checklist():
    if ArrivalChecklistItem.query.filter_by(country_id=None).first() is not None:   # may have been edited on purpose
        return 0
    db.session.add_all(ArrivalChecklistItem(
        checklist=checklist, group=group, title=title, detail=detail, day_offset=day, link_to=link or None, sort_order=10 * n,
        is_demo=False)
        for n, (checklist, group, title, detail, day, link) in enumerate(CHECKLIST, 1))
    return len(CHECKLIST)


def _has_records(country):
    return any(model.query.filter_by(country_id=country.id).first() is not None
               for model in (ArrivalAirport, ArrivalGuide, ArrivalChecklistItem))


def load_arrival_data():
    """Add what is missing. A destination that already has any arrival record is left alone, so an administrator's work is
    never changed or duplicated. Returns {"tasks", "airports", "records"}. The caller commits."""
    from seed_data.arrival_information import DESTINATIONS
    added = {"tasks": _load_checklist(), "airports": 0, "records": 0}
    nationalities = {n.iso_code: n for n in VisaNationality.query}
    codes = {code for (code,) in db.session.query(ArrivalAirport.iata_code)}
    for data in DESTINATIONS:
        country = Country.query.filter_by(slug=data["country"]).first()
        if country is None or _has_records(country):
            continue
        for code, name, city, serves, url in data["airports"]:
            if code not in codes:
                db.session.add(ArrivalAirport(country=country, iata_code=code, name=name, city=city, serves=serves,
                                              **_source(url)))
                added["airports"] += 1
        for n, (section, title, detail, url, *rest) in enumerate(data["guides"], 1):
            options = dict(rest[0]) if rest else {}
            code = options.pop("nationality", None)
            if code and code not in nationalities:        # never widen a record to every nationality
                continue
            db.session.add(ArrivalGuide(country=country, section=section, title=title, detail=detail, sort_order=10 * n,
                                        nationality=nationalities.get(code), **options, **_source(url)))
            added["records"] += 1
        for n, (checklist, group, title, detail, day, link, url) in enumerate(data["tasks"], 1):
            db.session.add(ArrivalChecklistItem(
                country=country, checklist=checklist, group=group, title=title, detail=detail, day_offset=day, link_to=link,
                sort_order=10 * n, **_source(url)))
            added["tasks"] += 1
    db.session.flush()
    return added
