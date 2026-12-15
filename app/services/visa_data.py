"""Load the Visa Center's starter data: nationalities, practice questions and the sourced records in
seed_data/visa_information.py. Every sourced record starts as "Awaiting verification" (see that file)."""
from app.extensions import db
from app.models import (Country, VisaCategory, VisaDocumentRule, VisaFinancialRule, VisaNationality, VisaQuestion,
                        VisaRoute, VisaRule)


def _source(url):
    from seed_data.visa_information import SOURCES
    label, notes = SOURCES[url]
    return {"official_url": url, "source_label": label, "admin_notes": notes, "is_demo": False}


def _load_nationalities():
    from seed_data.nationalities import NATIONALITIES
    codes = {code for (code,) in db.session.query(VisaNationality.iso_code)}
    names = {name.lower() for (name,) in db.session.query(VisaNationality.country_name)}
    new = [row for row in NATIONALITIES if row[0] not in codes and row[1].lower() not in names]
    db.session.add_all(VisaNationality(iso_code=code, country_name=name, demonym=demonym, aliases=aliases)
                       for code, name, demonym, aliases in new)
    return len(new)


def _load_questions():
    from seed_data.visa_information import QUESTIONS
    if VisaQuestion.query.first() is not None:        # an administrator may have removed some on purpose
        return 0
    db.session.add_all(VisaQuestion(topic=topic, question=question, guidance=guidance, sort_order=10 * n)
                       for n, (topic, question, guidance) in enumerate(QUESTIONS, 1))
    return len(QUESTIONS)


def _load_category(data, country, nationalities):
    def who(code):
        return nationalities[code] if code else None

    category = VisaCategory(country=country, name=data["name"], description=data["description"], **_source(data["url"]))
    for code, (needed, summary, url) in data["routes"].items():
        category.routes.append(VisaRoute(nationality=who(code), visa_needed=needed, summary=summary, **_source(url)))
    for n, (code, section, title, detail, url, *money) in enumerate(data["rules"], 1):
        amount, currency = money or (None, None)
        category.rules.append(VisaRule(nationality=who(code), section=section, title=title, detail=detail, amount=amount,
                                       currency=currency, sort_order=10 * n, **_source(url)))
    for n, (code, kind, title, detail, url, *condition) in enumerate(data["documents"], 1):
        category.documents.append(VisaDocumentRule(
            nationality=who(code), document_type=kind, title=title, detail=detail, is_required=True,
            condition=condition[0] if condition else None, sort_order=10 * n, **_source(url)))
    for code, url, evidence, tuition, scholarship in data["finances"]:
        category.finances.append(VisaFinancialRule(
            nationality=who(code), accepted_evidence="\n".join(evidence), tuition_rule=tuition,
            scholarship_rule=scholarship, **_source(url)))
    db.session.add(category)
    return (1 + len(category.routes) + len(category.rules) + len(category.documents) + len(category.finances))


def load_visa_data():
    """Add what is missing. A destination that already has any visa category is left alone, so an administrator's work
    is never changed or duplicated. Returns {"nationalities", "questions", "records"}. The caller commits."""
    from seed_data.visa_information import CATEGORIES
    added = {"nationalities": _load_nationalities(), "questions": _load_questions(), "records": 0}
    db.session.flush()
    nationalities = {n.iso_code: n for n in VisaNationality.query}
    for data in CATEGORIES:
        country = Country.query.filter_by(slug=data["country"]).first()
        if country is None or VisaCategory.query.filter_by(country_id=country.id).first() is not None:
            continue
        added["records"] += _load_category(data, country, nationalities)
    db.session.flush()
    return added
