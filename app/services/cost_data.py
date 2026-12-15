"""Load the sourced figures in seed_data/cost_figures.py. They start as "Not yet verified" (see that file)."""
from app.extensions import db
from app.models import CostFigure, Country


def load_cost_figures():
    """Add each figure whose country has no figure of that kind yet, so an administrator's entries are never
    changed or duplicated. Returns (added, skipped). The caller commits."""
    from seed_data.cost_figures import PROOF_OF_FUNDS

    added = skipped = 0
    for slug, amount, currency, period, source, url, note in PROOF_OF_FUNDS:
        country = Country.query.filter_by(slug=slug).first()
        if country is None or CostFigure.query.filter_by(country_id=country.id, category="proof_of_funds").first():
            skipped += 1
            continue
        db.session.add(CostFigure(country_id=country.id, category="proof_of_funds", amount=amount, currency=currency,
                                  period=period, source_label=source, official_url=url, note=note, is_demo=False))
        added += 1
    return added, skipped
