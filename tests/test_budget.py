"""Cost & Budget Planner, calculations: costs, catalogue figures, scholarships, currencies, missing data and
affordability. Rates are fixed here; no test uses the network. Pages and saved plans: test_budget_pages.py."""
from datetime import date, timedelta

import pytest
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models import CostFigure, Country, ExchangeRate, Program, ScholarshipAward, University, utcnow
from app.services import budget, exchange
from app.services.cost_data import load_cost_figures
from app.services.exchange import Rates

RATES = Rates({"INR": 100.0, "GBP": 0.8, "CAD": 1.6}, date(2026, 12, 11))
FULL = {"tuition": "6000", "rent": "500", "food": "200", "transport": "50", "insurance": "1200"}
FEED = (b'<?xml version="1.0" encoding="UTF-8"?><gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" '
        b'xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="2026-12-11">'
        b'<Cube currency="INR" rate="100.5"/><Cube currency="GBP" rate="0.8"/></Cube></Cube></gesmes:Envelope>')


@pytest.fixture
def site(app):
    """Three countries, two universities, and one two-year master's in Germany. No cost figures."""
    de = Country(name="Germany", slug="germany", currency="EUR")
    uk = Country(name="United Kingdom", slug="united-kingdom", currency="GBP")
    ke = Country(name="Kenya", slug="kenya", currency="KES")
    tum = University(name="Test Munich", slug="test-munich", country=de, city="Munich")
    ucl = University(name="Test London", slug="test-london", country=uk, city="London")
    msc = Program(name="MSc Test", slug="msc-test", university=tum, degree_level="Master", field="Engineering",
                  duration_months=24)
    db.session.add_all([de, uk, ke, tum, ucl, msc])
    db.session.commit()
    return {"de": de, "uk": uk, "ke": ke, "tum": tum, "ucl": ucl, "msc": msc}


def figure(category, amount, period="month", currency="EUR", verified=True, **kwargs):
    row = CostFigure(category=category, amount=amount, period=period, currency=currency, is_demo=False,
                     official_url="https://example.org/source", last_verified=date(2026, 12, 1) if verified else None,
                     **kwargs)
    db.session.add(row)
    db.session.commit()
    return row


def award(student_id=1, status="awarded", currency="EUR", **kwargs):
    return ScholarshipAward(student_id=student_id, title="Award", status=status, currency=currency,
                            awarded_on=date(2026, 11, 1) if status == "awarded" else None, **kwargs)


def run(args, awards=(), rates=RATES):
    return budget.calculate(budget.parse(args), rates, awards)


def line(result, name):
    return next(item for item in result.lines if item.name == name)


# ---------------------------------------------------------------------------
# Calculations
# ---------------------------------------------------------------------------
def test_monthly_annual_first_year_and_full_degree(site):
    r = run({**FULL, "visa": "75", "travel": "425", "duration": "24"})
    assert r.monthly == 750
    assert r.annual == 750 * 12 + 6000 + 1200
    assert r.first_year.costs == r.annual + 500
    assert r.full.costs == 2 * r.annual + 500
    assert [cost for _, cost in r.years] == [r.annual + 500, r.annual]


def test_part_years(site):
    r = run({**FULL, "duration": "18", "setup": "300"})
    assert r.full.costs == 750 * 18 + (6000 + 1200) * 1.5 + 300
    assert sum(cost for _, cost in r.years) == pytest.approx(r.full.costs)


def test_program_duration_is_used_and_a_short_program_costs_a_full_year_of_tuition(site):
    msc = site["msc"]
    assert run({**FULL, "program": msc.id}).full.months == 24
    assert run({**FULL, "program": msc.id, "duration": "12"}).full.months == 12
    msc.duration_months = 10
    r = run({**FULL, "program": msc.id})
    assert line(r, "tuition").total == 6000                    # not 10/12 of a year's fee
    assert r.full.costs == 750 * 10 + 6000 + 1000


def test_original_calculator_links_keep_their_results(site):
    r = run({"tuition": "3900", "rent": "650", "food": "250", "transport": "30", "visa": "120", "months": "10"})
    assert r.monthly == 930
    assert r.first_year.costs == pytest.approx(9300 + 3900 * 10 / 12 + 120)


def test_without_a_duration_there_is_no_full_degree_cost(site):
    r = run({**FULL, "budget": "1", "budget_currency": "EUR"})
    assert r.full.months is None and r.full.state == budget.UNKNOWN and "duration" in r.full.reason
    assert r.first_year.months == 12


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("value", ["-1", "abc", "nan", "inf", "1e30"])
def test_bad_amounts_are_errors_not_costs(site, value):
    inp = budget.parse({"rent": value, "budget": value, "duration": "24"})
    assert {"rent", "budget"} <= set(inp.errors)
    assert "rent" not in inp.entered and inp.budget is None


@pytest.mark.parametrize("value", ["0", "73", "-4", "1.5", "x", "²"])
def test_bad_durations(site, value):
    assert "duration" in budget.parse({"duration": value}).errors


def test_rupee_budgets_can_be_large(site):
    assert budget.parse({"budget": "25,00,000", "budget_currency": "INR"}).budget == 2500000
    assert "budget" in budget.parse({"budget": "2500000", "budget_currency": "EUR"}).errors


def test_selection_must_belong_together(site):
    inp = budget.parse({"country": "germany", "university": site["ucl"].id, "program": site["msc"].id})
    assert "university" in inp.errors and inp.university != site["ucl"]
    inp = budget.parse({"program": site["msc"].id})
    assert inp.university == site["tum"] and inp.country == site["de"]
    assert "country" in budget.parse({"country": "atlantis"}).errors


def test_currency_follows_the_destination_unless_chosen(site):
    assert budget.parse({"country": "united-kingdom"}).currency == "GBP"
    assert budget.parse({"country": "united-kingdom", "currency": "INR"}).currency == "INR"
    assert budget.parse({"currency": "ZZZ"}).currency == "EUR"


def test_params_reproduce_the_input(site):
    args = {**FULL, "program": str(site["msc"].id), "duration": "30", "budget": "99.5", "budget_currency": "GBP",
            "budget_period": "total", "accommodation": "shared", "paid": "10", "food": "0"}
    inp = budget.parse(args)
    again = budget.parse(budget.params(inp))
    assert again == inp and again.entered["food"] == 0


# ---------------------------------------------------------------------------
# Catalogue figures
# ---------------------------------------------------------------------------
def test_missing_figures_stay_missing(site):
    r = run({"country": "germany", "duration": "24", "budget": "1000000", "budget_currency": "EUR"})
    assert r.known_lines == [] and r.full.costs == 0
    assert r.full.state == budget.UNKNOWN
    assert len(r.full.missing) == 5


def test_demo_figures_and_figures_without_a_source_are_never_used(site):
    figure("food", 250, country_id=site["de"].id).is_demo = True
    figure("rent", 500, country_id=site["de"].id).official_url = None
    db.session.commit()
    assert run({"country": "germany"}).known_lines == []


def test_the_most_specific_figure_wins_and_typed_values_win_over_all(site):
    de, tum, msc = site["de"], site["tum"], site["msc"]
    figure("tuition", 1000, "year", country_id=de.id)
    assert line(run({"program": msc.id}), "tuition").amount == 1000
    figure("tuition", 1500, "semester", university_id=tum.id)
    assert line(run({"program": msc.id}), "tuition").amount == 3000
    figure("tuition", 9000, "total", program_id=msc.id, verified=False)
    found = line(run({"program": msc.id}), "tuition")
    assert found.amount == 4500 and found.total == 9000 and not found.verified
    typed = line(run({"program": msc.id, "tuition": "0"}), "tuition")
    assert typed.known and typed.amount == 0


def test_verified_program_tuition_is_used_and_unverified_is_not(site):
    msc = site["msc"]
    msc.annual_tuition_eur = 8000
    assert not line(run({"program": msc.id}), "tuition").known
    msc.is_demo, msc.last_verified, msc.official_url = False, date(2026, 12, 1), "https://example.org"
    found = line(run({"program": msc.id}), "tuition")
    assert found.amount == 8000 and found.verified


def test_tuition_for_another_degree_level_is_not_used(site):
    figure("tuition", 500, "year", country_id=site["de"].id, degree_level="Bachelor")
    assert not line(run({"program": site["msc"].id}), "tuition").known


def test_accommodation_preference(site):
    de = site["de"].id
    figure("rent", 400, country_id=de, accommodation="university")
    figure("rent", 900, country_id=de, accommodation="private")
    assert line(run({"country": "germany", "accommodation": "private"}), "rent").amount == 900
    r = run({"country": "germany", "accommodation": "homestay"})
    assert not line(r, "rent").known


def test_one_combined_living_figure_replaces_the_monthly_lines(site):
    figure("proof_of_funds", 11904, "year", country_id=site["de"].id)
    r = run({"country": "germany", "duration": "24"})
    assert r.monthly == pytest.approx(992) and r.uses_minimum
    assert not any(item.name in budget.MONTHLY for item in r.lines)
    assert len(r.full.missing) == 2                                        # tuition and insurance
    r = run({"country": "germany", "rent": "600"})                         # never mixed with typed monthly costs
    assert r.monthly == 600 and not r.uses_minimum


# ---------------------------------------------------------------------------
# Scholarships
# ---------------------------------------------------------------------------
def test_full_waiver_pays_tuition_only(site):
    r = run({**FULL, "duration": "24"}, [award(tuition_percent=100)])
    assert r.full.funding == 12000 and r.first_year.funding == 6000


def test_partial_waivers(site):
    args = {**FULL, "duration": "24"}
    assert run(args, [award(tuition_percent=25)]).full.funding == 3000
    assert run(args, [award(tuition_amount=1000)]).full.funding == 2000
    assert run(args, [award(tuition_amount=50000)]).full.funding == 12000     # capped


def test_fixed_grants_and_stipends(site):
    args = {**FULL, "duration": "24"}
    assert run(args, [award(grant_amount=2500, grant_period="once")]).full.funding == 2500
    assert run(args, [award(grant_amount=2500, grant_period="year")]).full.funding == 5000
    assert run(args, [award(stipend_monthly=300, covers_months=12)]).full.funding == 3600
    everything = run(args, [award(stipend_monthly=5000), award(grant_amount=10**6, grant_period="once")])
    assert everything.full.net == 0 and everything.full.funding == pytest.approx(everything.full.costs)


def test_two_awards_never_pay_the_same_cost_twice(site):
    r = run({**FULL, "duration": "24"}, [award(tuition_percent=100), award(tuition_percent=100)])
    assert r.full.funding == 12000


def test_an_application_is_not_an_award(site):
    r = run({**FULL, "duration": "24"}, [award(status="applied", tuition_percent=100)])
    assert r.full.funding == 0


def test_awards_count_only_where_they_are_valid(site):
    there = award(university_id=site["ucl"].id, tuition_percent=100)
    there.university = site["ucl"]
    assert run({**FULL, "program": site["msc"].id}, [there]).full.funding == 0
    there.university_id, there.university = site["tum"].id, site["tum"]
    assert run({**FULL, "program": site["msc"].id}, [there]).full.funding == 12000


def test_awards_in_another_currency(site):
    args = {**FULL, "duration": "12"}
    r = run(args, [award(currency="INR", grant_amount=100000, grant_period="once")])
    assert r.full.funding == pytest.approx(1000)
    r = run(args, [award(currency="KES", grant_amount=100000, grant_period="once")])
    assert r.full.funding == 0 and "rate" in r.awards[0].reason


def test_a_full_waiver_settles_unknown_tuition(site):
    args = {**FULL, "duration": "24", "budget": "50000", "budget_currency": "EUR", "budget_period": "total"}
    del args["tuition"]
    assert run(args).full.state == budget.UNKNOWN
    assert run(args, [award(tuition_percent=100)]).full.state == budget.COVERED
    partly = run(args, [award(tuition_percent=100, covers_months=12)])
    assert partly.first_year.state == budget.COVERED and partly.full.state == budget.UNKNOWN


# ---------------------------------------------------------------------------
# Currencies
# ---------------------------------------------------------------------------
def test_conversion_goes_through_the_euro():
    assert RATES.convert(8, "GBP", "INR") == pytest.approx(1000)
    assert RATES.convert(5, "INR", "INR") == 5
    assert RATES.convert(5, "KES", "INR") is None
    assert Rates({}).convert(5, "EUR", "INR") is None


def test_rates_are_stored_with_their_date_and_source(app):
    assert exchange.latest().rate_date is None
    assert exchange.update_rates(FEED) == (date(2026, 12, 11), 2)
    exchange.update_rates(FEED)                                             # same day: updated, not duplicated
    db.session.commit()
    assert ExchangeRate.query.count() == 2
    rates = exchange.latest()
    assert rates.rate_date == date(2026, 12, 11) and rates.source == "European Central Bank"
    assert rates.rate("EUR", "INR") == 100.5


@pytest.mark.parametrize("payload", [b"", b"<html>", b"<a time='2026-12-11'/>", b"<!DOCTYPE a><a/>", b"x" * 300_000,
                                     b"<a time='soon'><b currency='INR' rate='1'/></a>"],
                         ids=["empty", "broken", "no-rates", "doctype", "huge", "bad-date"])
def test_bad_rate_responses_are_rejected(app, payload):
    with pytest.raises(exchange.RatesUnavailable):
        exchange.update_rates(payload)
    assert ExchangeRate.query.count() == 0


def test_automatic_refresh_is_throttled_and_never_breaks_a_page(client, app, site, monkeypatch):
    calls = []

    def fail():
        calls.append(1)
        raise exchange.RatesUnavailable("offline")
    monkeypatch.setattr(exchange, "fetch_feed", fail)
    monkeypatch.setattr(exchange, "_last_attempt", None)
    client.get("/cost-calculator")
    assert calls == []                                                      # switched off while testing
    app.config["EXCHANGE_RATE_AUTO_UPDATE"] = True
    assert client.get("/cost-calculator").status_code == 200
    assert client.get("/cost-calculator").status_code == 200
    assert len(calls) == 1


def test_fresh_rates_are_not_fetched_again(app, monkeypatch):
    exchange.update_rates(FEED)
    db.session.commit()
    app.config["EXCHANGE_RATE_AUTO_UPDATE"] = True
    monkeypatch.setattr(exchange, "_last_attempt", None)
    monkeypatch.setattr(exchange, "fetch_feed", lambda: pytest.fail("should not fetch"))
    exchange.refresh_if_old()
    old = utcnow() - timedelta(days=2)
    ExchangeRate.query.update({"fetched_at": old})
    db.session.commit()
    monkeypatch.setattr(exchange, "fetch_feed", lambda: FEED)
    exchange.refresh_if_old()
    assert ExchangeRate.query.filter(ExchangeRate.fetched_at > old + timedelta(days=1)).count() == 2


# ---------------------------------------------------------------------------
# Affordability
# ---------------------------------------------------------------------------
def test_budget_covers_the_estimate(site):
    r = run({**FULL, "duration": "24", "budget": "2000000", "budget_currency": "INR"})        # 20,000 EUR a year
    assert r.first_year.state == budget.COVERED and r.first_year.difference == 20000 - 16200
    assert r.full.state == budget.COVERED and r.full.difference == 40000 - 32400


def test_funding_gap_after_scholarships(site):
    r = run({**FULL, "duration": "24", "budget": "20000", "budget_currency": "EUR", "budget_period": "total"},
            [award(tuition_percent=50)])
    assert r.full.state == budget.GAP and abs(r.full.difference) == 32400 - 6000 - 20000 and not r.full.at_least


def test_a_gap_is_reported_even_when_costs_are_missing(site):
    r = run({"rent": "900", "duration": "24", "budget": "1000", "budget_currency": "EUR"})
    assert r.full.state == budget.GAP and r.full.at_least


@pytest.mark.parametrize("missing", budget.ESSENTIAL)
def test_never_covered_while_an_essential_cost_is_missing(site, missing):
    args = {k: v for k, v in FULL.items() if k != missing}
    r = run({**args, "duration": "24", "budget": "900000", "budget_currency": "EUR"})
    assert r.full.state == budget.UNKNOWN and r.full.missing == [budget.FIELDS[missing].label]


def test_no_budget_or_no_rate_is_insufficient_information(site):
    assert run({**FULL, "duration": "12"}).full.state == budget.UNKNOWN
    r = run({**FULL, "duration": "12", "budget": "999999", "budget_currency": "KES"})
    assert r.full.state == budget.UNKNOWN


def test_remaining_expenses_subtract_funding_and_payments(site):
    r = run({**FULL, "duration": "12", "paid": "1000"}, [award(tuition_percent=100)])
    assert r.remaining == 16200 - 6000 - 1000


def test_covered_names_the_costs_that_are_not_included(site):
    r = run({**FULL, "visa": "75", "duration": "12", "budget": "90000", "budget_currency": "EUR"})
    assert r.full.state == budget.COVERED
    assert budget.FIELDS["travel"].label in r.left_out and budget.FIELDS["visa"].label not in r.left_out


def test_comparison_rules(app, site):
    args = MultiDict([("country", s) for s in ("germany", "germany", "kenya", "nowhere")] + [("budget", "x")])
    results, errors = budget.compare(args, RATES)
    assert [r.input.country.slug for r in results] == ["germany", "kenya"] and "budget" in errors


def test_loading_official_figures_is_repeatable_and_unverified(app, site):
    added = load_cost_figures()
    added = added[0] if isinstance(added, tuple) else added
    db.session.commit()
    assert added == 2                                                       # Germany and the United Kingdom
    assert all(not f.is_verified and not f.is_demo and f.official_url.startswith("https://") for f in CostFigure.query)
    load_cost_figures()
    db.session.commit()
    assert CostFigure.query.count() == 2
