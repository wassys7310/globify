"""Cost & Budget Planner, pages: the planner, country comparison, catalogue pages, saved plans, scholarship records,
permissions and administration."""
import re
from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from app.extensions import db
from app.models import BudgetPlan, CostFigure, Role, Scholarship, ScholarshipAward
from app.services import budget, exchange
from tests.conftest import login, make_user
from tests.test_budget import FEED, FULL, award, figure, site  # noqa: F401  (site is a fixture)

AWARD = {"scholarship_id": "0", "title": "My award", "country_id": "0", "university_id": "0", "status": "awarded",
         "awarded_on": "2026-11-01", "currency": "EUR", "tuition_percent": "50", "grant_period": "year"}


def text(response):
    return " ".join(re.sub(r"<[^>]+>", " ", response.get_data(as_text=True)).split())


@pytest.fixture
def student(client, users):
    login(client, "student@test.io")
    return users[Role.STUDENT]


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------
def test_planner_page_and_live_results_agree(client, site):
    query = {**FULL, "program": site["msc"].id, "budget": "40000", "budget_currency": "EUR", "budget_period": "total"}
    page = client.get("/cost-calculator", query_string=query).get_data(as_text=True)
    partial = client.get("/cost-calculator", query_string={**query, "partial": "1"}).get_data(as_text=True)
    assert "<html" in page and "<html" not in partial
    for html in (page, partial):
        assert html.count("Your budget covers the estimate") == 2 and "€32,400" in html
    assert 'for="calc-rent"' in page and 'id="calc-rent"' in page


def test_planner_shows_errors_and_escapes_input(client, site):
    body = client.get("/cost-calculator", query_string={"rent": '"><script>x', "name": "<b>"}).get_data(as_text=True)
    assert "Enter an amount between 0 and 1,000,000." in body and "<script>x" not in body


def test_dependent_menus(client, site):
    data = client.get("/cost-calculator/options?country=germany").get_json()
    assert data["currency"] == "EUR" and "Test Munich" in str(data["universities"])
    assert "Test London" not in str(data["universities"])
    data = client.get(f"/cost-calculator/options?university={site['tum'].id}").get_json()
    assert "MSc Test" in str(data["programs"]) and "24" in str(data["programs"])
    assert client.get("/cost-calculator/options?country=x&university=abc").get_json()["programs"] == []


def test_unverified_and_verified_figures_are_labelled(client, site):
    figure("food", 250, country_id=site["de"].id, verified=False)
    assert "Not yet verified" in text(client.get("/cost-calculator?country=germany&partial=1"))
    CostFigure.query.one().last_verified = date(2026, 12, 1)
    db.session.commit()
    assert "Not yet verified" not in text(client.get("/cost-calculator?country=germany&partial=1"))


def test_page_shows_the_converted_amount_with_rate_date(client, site):
    exchange.update_rates(FEED)
    db.session.commit()
    body = text(client.get("/cost-calculator", query_string={"country": "germany", "rent": "100"}))
    assert "₹10,050" in body and "11 Dec 2026" in body and "European Central Bank" in body


def test_listed_scholarships_are_shown_but_never_subtracted(client, site):
    db.session.add(Scholarship(name="Listed Award", slug="listed-award", country=site["de"], fully_funded=True))
    db.session.commit()
    query = {**FULL, "country": "germany", "duration": "24"}
    body = text(client.get("/cost-calculator", query_string=query))
    assert "Listed Award" in body and "€32,400" in body
    assert budget.calculate(budget.parse(query), exchange.latest()).full.funding == 0


def test_country_comparison(client, site):
    exchange.update_rates(FEED)
    figure("proof_of_funds", 1203, currency="GBP", country_id=site["uk"].id)
    body = text(client.get("/cost-calculator/compare", query_string=MultiDict([
        ("country", "germany"), ("country", "united-kingdom"), ("duration", "12"), ("budget", "1000000"),
        ("tuition_germany", "0"), ("living_total_germany", "900"), ("insurance_germany", "1400"),
        ("tuition_united-kingdom", "20000")])))
    for row in ("Tuition per year", "Living costs per month", "First-year cost", "Full-degree cost"):
        assert row in body
    assert "£1,203" in body and "€12,200" in body and "Funding gap" in body and "At least £34,436" in body


def test_comparison_page_states(client, site):
    assert "Choose at least two countries" in text(client.get("/cost-calculator/compare"))
    assert "Choose one more country" in text(client.get("/cost-calculator/compare?country=germany"))
    body = text(client.get("/cost-calculator/compare?country=germany&country=kenya"))
    assert "Insufficient information" in body and "Not available" in body


def test_catalogue_pages_show_figures_and_full_degree_cost(client, site):
    msc = site["msc"]
    assert "Estimated full-degree cost" in text(client.get(f"/programs/{msc.id}"))
    figure("tuition", 5000, "year", program_id=msc.id)
    figure("transport", 49, university_id=site["tum"].id)
    figure("food", 250, country_id=site["de"].id)
    assert "€10,000" in text(client.get(f"/programs/{msc.id}"))
    assert "€49" in text(client.get(f"/universities/{site['tum'].id}"))
    html = client.get("/destinations/germany").get_data(as_text=True)
    assert "€250" in html and "/cost-calculator?country=germany" in html


# ---------------------------------------------------------------------------
# Saved plans
# ---------------------------------------------------------------------------
def test_plan_life_cycle(client, site, student):
    data = {**FULL, "program": site["msc"].id, "budget": "20000", "budget_currency": "EUR", "paid": "444",
            "visa": "0", "name": "  Plan  A "}
    response = client.post("/student/budget/save", data=data)
    plan = BudgetPlan.query.one()
    assert response.location.endswith(f"/student/budget/{plan.id}")
    assert plan.name == "Plan A" and plan.student_id == student.id and plan.costs["rent"] == 500
    body = text(client.get(response.location))
    assert "Plan A" in body and "€32,400" in body

    edit = client.get(f"/student/budget/{plan.id}/edit")
    page = client.get(edit.location).get_data(as_text=True)
    assert 'value="444"' in page                                           # every saved value returns to the form
    assert re.search(r'name="visa"[^>]*value="0"', page)
    assert 'value="500"' in page and f"/student/budget/{plan.id}/update" in page
    client.post(f"/student/budget/{plan.id}/update", data={**data, "rent": "700", "name": "Plan B"})
    assert BudgetPlan.query.count() == 1 and plan.costs["rent"] == 700 and plan.name == "Plan B"

    assert client.get(f"/student/budget/{plan.id}/delete").status_code == 405
    client.post(f"/student/budget/{plan.id}/delete")
    assert BudgetPlan.query.count() == 0


def test_invalid_plans_are_not_saved_and_keep_what_was_typed(client, site, student):
    response = client.post("/student/budget/save", data={**FULL, "rent": "-5", "country": "germany"})
    assert BudgetPlan.query.count() == 0
    page = client.get(response.location).get_data(as_text=True)
    assert "Enter an amount between" in page and 'value="-5"' in page and 'value="6000"' in page
    client.post("/student/budget/save", data={})
    assert BudgetPlan.query.count() == 0


def test_plan_limit(client, site, student, monkeypatch):
    monkeypatch.setattr(budget, "MAX_PLANS", 1)
    for _ in range(2):
        client.post("/student/budget/save", data=FULL)
    assert BudgetPlan.query.count() == 1


def test_students_cannot_reach_each_others_plans_or_awards(client, site, student):
    other = make_user(Role.STUDENT, "other@test.io", "Olga Other")
    plan = BudgetPlan(student_id=other.id)
    budget.store(plan, budget.parse({**FULL, "duration": "24"}), "Private plan")
    theirs = award(other.id, tuition_percent=100)
    db.session.add_all([plan, theirs])
    db.session.commit()
    for method, url in (("get", f"/student/budget/{plan.id}"), ("get", f"/student/budget/{plan.id}/edit"),
                        ("post", f"/student/budget/{plan.id}/update"), ("post", f"/student/budget/{plan.id}/delete"),
                        ("get", f"/cost-calculator?plan={plan.id}"),
                        ("get", f"/student/budget/awards/{theirs.id}/edit"),
                        ("post", f"/student/budget/awards/{theirs.id}/edit"),
                        ("post", f"/student/budget/awards/{theirs.id}/delete")):
        response = getattr(client, method)(url, **({"data": FULL} if method == "post" else {}))
        assert response.status_code == 404, url
    assert "Private plan" not in text(client.get("/student/budget"))
    assert BudgetPlan.query.count() == 1 and ScholarshipAward.query.count() == 1


def test_saved_plans_need_a_student_account(client, users, site):
    assert "/login" in client.get("/student/budget").location
    assert "/login" in client.post("/student/budget/save", data=FULL).location
    assert client.get("/cost-calculator").status_code == 200
    login(client, "expert@test.io")
    assert client.get("/student/budget").status_code == 403
    assert client.post("/student/budget/save", data=FULL).status_code == 403
    assert client.get("/cost-calculator").status_code == 200
    assert BudgetPlan.query.count() == 0


def test_saving_requires_a_csrf_token(app, client, site, student):
    app.config["WTF_CSRF_ENABLED"] = True
    assert client.post("/student/budget/save", data=FULL).status_code == 400
    assert client.post("/student/budget/awards/new", data=AWARD).status_code == 400
    assert BudgetPlan.query.count() == 0 and ScholarshipAward.query.count() == 0
    page = client.get("/cost-calculator?rent=5").get_data(as_text=True)
    tag = re.search(r'<button[^>]*formaction="/student/budget/save"[^>]*>', page).group(0)
    token = re.search(r'value="([^"]+)"', tag).group(1)
    assert client.post("/student/budget/save", data={**FULL, "csrf_token": token}).status_code == 302
    assert BudgetPlan.query.count() == 1


# ---------------------------------------------------------------------------
# The student's own scholarship records
# ---------------------------------------------------------------------------
def test_recording_an_award_changes_the_dashboard(client, site, student):
    client.post("/student/budget/save", data={**FULL, "duration": "24"})
    assert client.post("/student/budget/awards/new", data=AWARD).status_code == 302
    mine = ScholarshipAward.query.one()
    assert mine.student_id == student.id
    assert "€26,400" in text(client.get("/student/budget"))                # 32,400 less half the tuition
    client.post(f"/student/budget/awards/{mine.id}/edit", data={**AWARD, "status": "applied"})
    assert mine.status == "applied"
    assert "€26,400" not in text(client.get("/student/budget"))
    client.post(f"/student/budget/awards/{mine.id}/delete")
    assert ScholarshipAward.query.count() == 0


def test_a_catalogue_scholarship_keeps_its_own_scope(client, site, student):
    listed = Scholarship(name="TUM Award", slug="tum-award", university=site["tum"], country=site["de"])
    db.session.add(listed)
    db.session.commit()
    client.post("/student/budget/awards/new",
                data={**AWARD, "scholarship_id": listed.id, "university_id": site["ucl"].id})
    mine = ScholarshipAward.query.one()
    assert mine.title == "TUM Award" and mine.university_id == site["tum"].id


@pytest.mark.parametrize("change", [{"awarded_on": ""}, {"awarded_on": "2999-01-01"}, {"title": ""},
                                    {"tuition_percent": "101"}, {"tuition_percent": ""}, {"grant_amount": "-1"},
                                    {"stipend_monthly": "nan"}, {"tuition_percent": "nan"}, {"currency": "ZZZ"},
                                    {"covers_months": "0"}, {"scholarship_id": "999"}, {"status": "won"}])
def test_award_validation(client, site, student, change):
    client.post("/student/budget/awards/new", data={**AWARD, **change})
    assert ScholarshipAward.query.count() == 0


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------
def test_admin_manages_cost_figures(client, site, users):
    login(client, "admin@test.io")
    data = {"country_id": site["de"].id, "university_id": 0, "program_id": 0, "category": "food", "amount": "250.50",
            "currency": "eur", "period": "month", "official_url": "https://example.org", "last_verified": "2026-12-01"}
    assert client.post("/admin/cost_figures/new", data=data).status_code == 302
    row = CostFigure.query.one()
    assert row.currency == "EUR" and row.amount == 250.5 and row.is_verified
    assert client.get("/admin/cost_figures").status_code == 200
    assert client.get(f"/admin/cost_figures/{row.id}/edit").status_code == 200
    for bad in ({"country_id": 0}, {"university_id": site["tum"].id}, {"period": "once"}, {"amount": "-1"},
                {"currency": "E1R"}):
        client.post("/admin/cost_figures/new", data={**data, **bad})
        assert CostFigure.query.count() == 1, bad


def test_only_admins_manage_cost_figures(client, site, student):
    assert client.get("/admin/cost_figures").status_code == 403
