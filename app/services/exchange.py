"""Currency conversion with the European Central Bank's daily euro reference rates.

* Rates are stored with their publication date and source, and every conversion reports the date it used.
* The ECB publishes rates on working days for about 30 currencies. A currency it does not publish cannot be
  converted here: the planner says so and never falls back to a guessed or fixed rate.
* Reference rates are for information. Banks and card providers charge their own rates and fees.
"""
import logging
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from xml.etree import ElementTree

from flask import current_app
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import ExchangeRate, utcnow

log = logging.getLogger(__name__)

BASE = "EUR"
SOURCE = "European Central Bank"
SOURCE_URL = "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html"
FEED_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
TIMEOUT = 4
MAX_BYTES = 200_000
REFRESH_AFTER = timedelta(hours=12)
RETRY_SECONDS = 30 * 60
STALE_AFTER_DAYS = 7
_last_attempt = None      # monotonic time of this process's last automatic fetch


class RatesUnavailable(Exception):
    """The rates could not be fetched or were not in the expected format."""


def fetch_feed():
    request = urllib.request.Request(FEED_URL, headers={"User-Agent": "exchange-rate-client"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read(MAX_BYTES + 1)
    except (OSError, ValueError) as exc:         # URLError, timeouts and TLS errors are all OSErrors
        raise RatesUnavailable(f"Could not reach the {SOURCE}: {exc}") from exc


def parse_feed(payload):
    """(rate date, {currency: units per euro}) from the ECB XML."""
    if len(payload) > MAX_BYTES or b"<!DOCTYPE" in payload or b"<!ENTITY" in payload:
        raise RatesUnavailable("Unexpected exchange-rate response.")
    try:
        root = ElementTree.fromstring(payload)
        day = next(el for el in root.iter() if el.get("time"))
        rates = {el.get("currency"): float(el.get("rate")) for el in day if el.get("currency")}
        rate_date = datetime.strptime(day.get("time"), "%Y-%m-%d").date()
    except (ElementTree.ParseError, StopIteration, TypeError, ValueError) as exc:
        raise RatesUnavailable("Unexpected exchange-rate response.") from exc
    rates = {code: rate for code, rate in rates.items() if len(code) == 3 and 0 < rate < float("inf")}
    if not rates:
        raise RatesUnavailable("The exchange-rate response had no rates.")
    return rate_date, rates


def update_rates(payload=None):
    """Fetch and store the latest rates. Returns (rate date, number of currencies). The caller commits."""
    rate_date, rates = parse_feed(payload if payload is not None else fetch_feed())
    known = {row.currency: row for row in ExchangeRate.query.filter_by(rate_date=rate_date)}
    for code, rate in rates.items():
        row = known.get(code)
        if row is None:
            row = ExchangeRate(currency=code, rate_date=rate_date)
            db.session.add(row)
        row.rate, row.source, row.fetched_at = rate, SOURCE, utcnow()
    return rate_date, len(rates)


def refresh_if_old():
    """Update when the stored rates are old. Never raises: pages keep working with the rates already stored."""
    global _last_attempt
    if not current_app.config.get("EXCHANGE_RATE_AUTO_UPDATE"):
        return
    if _last_attempt is not None and time.monotonic() - _last_attempt < RETRY_SECONDS:
        return
    newest = db.session.query(func.max(ExchangeRate.fetched_at)).scalar()
    if newest is not None and utcnow() - newest < REFRESH_AFTER:
        return
    _last_attempt = time.monotonic()
    try:
        update_rates()
        db.session.commit()
    except (RatesUnavailable, SQLAlchemyError) as exc:
        db.session.rollback()
        log.warning("Exchange rates were not updated: %s", exc)


@dataclass(frozen=True)
class Rates:
    """The newest stored set of rates."""
    per_euro: dict
    rate_date: date = None
    source: str = SOURCE
    source_url: str = SOURCE_URL

    def rate(self, source, target):
        """Units of `target` for one unit of `source`, or None when either currency has no published rate."""
        if source == target:
            return 1.0
        per_euro = {BASE: 1.0, **self.per_euro}
        if source not in per_euro or target not in per_euro:
            return None
        return per_euro[target] / per_euro[source]

    def convert(self, amount, source, target):
        rate = self.rate(source, target)
        return None if amount is None or rate is None else amount * rate

    @property
    def is_stale(self):
        return self.rate_date is not None and (date.today() - self.rate_date).days > STALE_AFTER_DAYS


def latest():
    newest = db.session.query(func.max(ExchangeRate.rate_date)).scalar()
    if newest is None:
        return Rates({})
    return Rates({r.currency: r.rate for r in ExchangeRate.query.filter_by(rate_date=newest)}, newest)
