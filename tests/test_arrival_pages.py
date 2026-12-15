"""Phase 12: Arrival & Student Life pages, ownership, admin management, source verification and integration."""
import re
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (ArrivalAirport, ArrivalChecklistItem, ArrivalContact, ArrivalFlight, ArrivalGuide, ArrivalLink,
                        ArrivalPlan, ArrivalStay, ArrivalTask, AuditLog, BudgetPlan, Role, University)
from app.models.deadline import DeadlineStatus
from app.services import arrival as a
from tests.conftest import login, make_user
from tests.test_arrival import URL, arrival, entry, make_plan, verify  # noqa: F401  (arrival is a fixture)
from tests.test_deadlines import world  # noqa: F401  (fixture)
from tests.test_visa import add, soon
from tests.test_visa_pages import page, post

BASE = "/student/arrival"
GUIDES = ("official", "transport", "connectivity", "banking", "health", "daily", "work", "community")


@pytest.fixture
def student(client, arrival):  # noqa: F811
    login(client, "sam@test.io")
    return client


@pytest.fixture
def admin(client, arrival):  # noqa: F811
    make_user(Role.ADMIN, "admin@test.io", "Ada Admin")
    login(client, "admin@test.io")
    return client


def full_plan(arrival, student="student", **kwargs):  # noqa: F811
    """A plan with one row of every kind."""
    plan = make_plan(arrival, student, university=arrival["uni"], **kwargs)
    plan.notes = "Private plan note"
    plan.flights.append(ArrivalFlight(from_airport="Home", to_airport="City", notes="Private flight note"))
    plan.stays.append(ArrivalStay(kind="shared", name="Private room", notes="Private stay note"))
    plan.links.append(ArrivalLink(topic="community", title="Private club", url="https://club.example.org"))
    plan.contacts.append(ArrivalContact(name="Private aunt", phone="+91 12345"))
    a.add_task(plan, "Private task", "month")
    db.session.commit()
    return plan


def every_page(plan):
    root = f"{BASE}/{plan.id}"
    return [f"{BASE}?plan={plan.id}", f"{BASE}/emergency?plan={plan.id}", f"{root}/details", f"{root}/first-30-days",
            *(f"{root}/checklist?show={show}" for show in ("before", "arrival", "setup")), f"{root}/travel",
            f"{root}/flights/new", f"{root}/flights/{plan.flights[0].id}", f"{root}/accommodation",
            f"{root}/accommodation/new", f"{root}/accommodation/{plan.stays[0].id}", *(f"{root}/guide/{key}" for key in GUIDES)]


# ---------------------------------------------------------------------------
# Access, ownership and request safety
# ---------------------------------------------------------------------------
def test_pages_need_a_student_account(client, arrival):  # noqa: F811
    plan = full_plan(arrival)
    paths = [BASE, f"{BASE}/emergency", *every_page(plan)]
    for path in paths:
        response = client.get(path)
        assert response.status_code == 302 and "/login" in response.headers["Location"], path
    make_user(Role.EXPERT, "eva@test.io")
    login(client, "eva@test.io")
    for path in paths:
        assert client.get(path).status_code == 403, path


def test_another_students_plan_does_not_exist(student, arrival):  # noqa: F811
    plan = full_plan(arrival, "other")
    mine = full_plan(arrival)
    for path in every_page(plan):
        page(student, path, 404)
    root, task = f"{BASE}/{plan.id}", f"task-{plan.tasks[0].id}"
    for path in (f"{root}/details", f"{root}/delete", f"{root}/tasks", f"{root}/tasks/{task}/status", f"{root}/tasks/{task}/edit",
                 f"{root}/tasks/{task}/delete", f"{root}/links/work", f"{root}/contacts", f"{root}/flights/new",
                 f"{root}/accommodation/new", *(f"{root}/{kind}/{getattr(plan, kind)[0].id}/delete"
                                                for kind in ("flights", "stays", "links", "contacts"))):
        post(student, path, {"action": "done", "title": "X"}, 404)
    # A row of another plan is not reachable through the student's own plan either.
    for kind in ("flights", "stays", "links", "contacts"):
        post(student, f"{BASE}/{mine.id}/{kind}/{getattr(plan, kind)[0].id}/delete", status=404)
    page(student, f"{BASE}/{mine.id}/flights/{plan.flights[0].id}", 404)
    post(student, f"{BASE}/{mine.id}/tasks/{task}/delete", status=404)
    db.session.expire_all()
    assert all(len(getattr(plan, kind)) == 1 for kind in ("flights", "stays", "links", "contacts", "tasks"))


def test_administrators_never_see_private_plans(admin, arrival):  # noqa: F811
    plan = full_plan(arrival)
    student_id = arrival["student"].id
    for path in ("/admin/arrival", "/admin/arrival?view=coverage", "/admin/audit-log", f"/admin/users/{student_id}",
                 f"/admin/arrival/preview?country={arrival['germany'].id}&topic=emergency"):
        response = admin.get(path)
        assert "Private" not in response.get_data(as_text=True), path
    for path in every_page(plan):
        assert admin.get(path).status_code == 403, path


def test_posts_need_a_csrf_token_and_every_form_has_one(app, student, arrival):  # noqa: F811
    plan = full_plan(arrival)
    app.config["WTF_CSRF_ENABLED"] = True
    post(student, f"{BASE}/plans", {"country": arrival["italy"].id}, 400)
    post(student, f"{BASE}/{plan.id}/delete", status=400)
    assert ArrivalPlan.query.count() == 1
    for path in (f"{BASE}?new=1", *every_page(plan)):
        for form in re.findall(r'<form[^>]*method="post".*?</form>', page(student, path), re.S | re.I):
            assert "csrf_token" in form, path


def test_changes_are_refused_over_get(student, arrival):  # noqa: F811
    plan = full_plan(arrival)
    for path in (f"{BASE}/plans", f"{BASE}/{plan.id}/delete", f"{BASE}/{plan.id}/tasks", f"{BASE}/{plan.id}/contacts"):
        page(student, path, 405)


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "data:text/html,x", "https://bank.example@evil.example", "ftp://x.org",
                                 "https://", "//evil.example", "https://a b.org"])
def test_unsafe_addresses_are_refused(student, arrival, bad):  # noqa: F811
    plan = make_plan(arrival)
    post(student, f"{BASE}/{plan.id}/links/work", {"title": "Link", "url": bad})
    post(student, f"{BASE}/{plan.id}/flights/new", {"status": "planned", "from_airport": "A", "to_airport": "B", "url": bad}, 400)
    assert ArrivalLink.query.count() == 0 and ArrivalFlight.query.count() == 0


def test_text_is_escaped_and_links_are_isolated(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    attack = "<script>alert(1)</script>"
    post(student, f"{BASE}/{plan.id}/contacts", {"name": attack, "kind": "family", "phone": "123"})
    post(student, f"{BASE}/{plan.id}/links/work", {"title": attack, "url": "https://ok.example.org"})
    post(student, f"{BASE}/{plan.id}/tasks", {"title": attack, "checklist": "month"})
    for path in (f"{BASE}/emergency?plan={plan.id}", f"{BASE}/{plan.id}/guide/work", f"{BASE}/{plan.id}/first-30-days"):
        text = page(student, path)
        assert attack not in text and "&lt;script&gt;" in text
    link = re.search(r'<a[^>]*https://ok\.example\.org[^>]*>', page(student, f"{BASE}/{plan.id}/guide/work")).group()
    assert "noopener" in link


def test_after_a_tick_the_student_stays_on_this_site(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    key = entry(plan, "Passport").key
    response = post(student, f"{BASE}/{plan.id}/tasks/{key}/status", {"action": "done", "next": "https://evil.example/"})
    assert "evil" not in response.headers["Location"]


# ---------------------------------------------------------------------------
# Dashboard and plan
# ---------------------------------------------------------------------------
def test_starting_a_plan(student, arrival):  # noqa: F811
    assert "No arrival plan yet." in page(student, BASE)
    post(student, f"{BASE}/plans", {"country": ""})
    post(student, f"{BASE}/plans", {"country": "999999"})
    assert ArrivalPlan.query.count() == 0
    post(student, f"{BASE}/plans", {"country": arrival["germany"].id, "university": arrival["uni"].id, "arrival_date": soon(20).isoformat()})
    post(student, f"{BASE}/plans", {"country": arrival["germany"].id})                       # no duplicate
    plan = ArrivalPlan.query.one()
    assert plan.student_id == arrival["student"].id and plan.city == "City" and plan.arrival_date == soon(20)


def test_dashboard_shows_everything_asked_for(student, arrival):  # noqa: F811
    plan = full_plan(arrival, day=20)
    verify(ArrivalGuide.query.filter_by(title="Police").one())
    text = page(student, BASE)
    for expected in ("City, Germany", "University of Germany", "Expected arrival", "City Airport (CTY)", "Accommodation", "Researching",
                     "Before you travel", "On arrival", "Local setup", "Upcoming tasks", "Important contacts", "First 30 days",
                     "First 24 hours", "Third and fourth weeks", "Private aunt", "110-1", "20</strong> days", "0 of 7 tasks done"):
        assert expected in text, expected
    assert "Italian trains" not in text and str(plan.id) in text


def test_plan_details_are_validated(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    path = f"{BASE}/{plan.id}/details"
    it_uni = arrival["it"]["uni"].id
    empty = {"university": "", "airport": "", "city": "", "arrival_date": "", "arrival_time": "", "notes": ""}
    for bad in ({"university": it_uni}, {"airport": "999"}, {"arrival_date": "1999-01-01"}, {"arrival_time": "10:00"},
                {"city": "x" * 81}, {"arrival_date": "tomorrow"}):
        post(student, path, {**empty, **bad}, 400)
    post(student, path, {"university": arrival["coast"].id, "airport": arrival["airport"].id, "arrival_date": soon(9).isoformat(),
                         "arrival_time": "00:00", "notes": "Hello"})
    db.session.expire_all()
    assert (plan.city, plan.airport, plan.arrival_date, plan.arrival_time.hour, plan.notes) == (
        "Coast", arrival["airport"], soon(9), 0, "Hello")


def test_deleting_a_plan(student, arrival):  # noqa: F811
    plan, other = full_plan(arrival), full_plan(arrival, "other")
    post(student, f"{BASE}/{plan.id}/delete")
    assert [p.id for p in ArrivalPlan.query] == [other.id] and ArrivalFlight.query.count() == 1


# ---------------------------------------------------------------------------
# Checklists and first 30 days
# ---------------------------------------------------------------------------
def test_tick_restore_hide_and_bring_back(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    path, key = f"{BASE}/{plan.id}/checklist", entry(plan, "Passport").key
    for action, text in (("done", "50% complete"), ("open", "0% complete"), ("hide", "Removed from your list (1)"), ("show", "0% complete")):
        post(student, f"{BASE}/{plan.id}/tasks/{key}/status", {"action": action})
        assert text in page(student, path), action
    post(student, f"{BASE}/{plan.id}/tasks/{key}/status", {"action": "explode"}, 400)
    for missing in ("item-999", "task-1", "nonsense"):
        post(student, f"{BASE}/{plan.id}/tasks/{missing}/status", {"action": "done"}, 404)
    italian = arrival["items"]["Codice fiscale"].id
    post(student, f"{BASE}/{plan.id}/tasks/item-{italian}/status", {"action": "done"}, 404)


def test_personal_task_from_start_to_end(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    root = f"{BASE}/{plan.id}/tasks"
    post(student, root, {"title": "Buy a coat", "checklist": "before", "group": "personal", "notes": "Warm"})
    task = ArrivalTask.query.one()
    key = f"task-{task.id}"
    text = page(student, f"{BASE}/{plan.id}/checklist")
    assert "Buy a coat" in text and "Warm" in text and "Your own task" in text
    post(student, f"{root}/{key}/edit", {"notes": "Blue", "due_date": soon(5).isoformat()})
    post(student, f"{root}/{key}/status", {"action": "done"})
    db.session.expire_all()
    assert (task.notes, task.due_date, task.is_done) == ("Blue", soon(5), True)
    post(student, f"{root}/{key}/delete")
    assert ArrivalTask.query.count() == 0
    post(student, f"{root}/{entry(plan, 'Passport').key}/delete", status=400)     # suggestions are hidden instead
    for bad in ({"title": ""}, {"title": "x" * 161}, {"title": "X", "checklist": "zzz"}, {"title": "X", "due_date": "1990-01-01"}):
        post(student, root, {"checklist": "month", **bad})
    assert ArrivalTask.query.count() == 0


def test_planner_moves_and_adds_tasks(student, arrival):  # noqa: F811
    plan = make_plan(arrival, day=30)
    text = page(student, f"{BASE}/{plan.id}/first-30-days")
    for heading in ("First 24 hours", "First week", "Second week", "Third and fourth weeks"):
        assert heading in text
    assert "Passport" not in text
    key = entry(plan, "SIM card").key
    response = post(student, f"{BASE}/{plan.id}/tasks/{key}/edit", {"period": "week2", "notes": "", "from": "planner"})
    assert "first-30-days" in response.headers["Location"]
    db.session.expire_all()
    assert entry(plan, "SIM card").period == "week2"
    post(student, f"{BASE}/{plan.id}/tasks", {"title": "Visit museum", "checklist": "month", "period": "weeks34", "from": "planner"})
    assert entry(plan, "Visit museum").due == soon(52)


# ---------------------------------------------------------------------------
# Flights, airport, accommodation
# ---------------------------------------------------------------------------
def test_flights_are_saved_and_checked(student, arrival):  # noqa: F811
    plan = make_plan(arrival, university=arrival["uni"])
    path = f"{BASE}/{plan.id}/flights/new"
    good = {"status": "booked", "airline": "Air Test", "flight_number": "at 12", "from_airport": "Home", "to_airport": "City Airport",
            "departs_on": soon(20).isoformat(), "departs_at": "22:00", "arrives_on": soon(21).isoformat(), "arrives_at": "00:00",
            "baggage": "1 x 23 kg", "url": "https://air.example.org", "notes": "Aisle"}
    for bad in ({"from_airport": ""}, {"status": "x"}, {"arrives_on": soon(40).isoformat()}, {"departs_on": ""}, {"flight_number": "A-<1"}):
        post(student, path, {**good, **bad}, 400)
    post(student, path, good)
    flight = ArrivalFlight.query.one()
    assert flight.flight_number == "AT 12" and flight.arrives_at.hour == 0
    text = page(student, f"{BASE}/{plan.id}/travel")
    for expected in ("Air Test AT 12", "1 x 23 kg", "Booked", "City customs", "https://cty.example.org", "Awaiting verification"):
        assert expected in text, expected
    post(student, f"{BASE}/{plan.id}/flights/{flight.id}", {**good, "airline": "", "url": ""})
    db.session.expire_all()
    assert flight.airline is None and flight.url is None
    post(student, f"{BASE}/{plan.id}/flights/{flight.id}/delete")
    assert ArrivalFlight.query.count() == 0


def test_flight_limit(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    plan.flights += [ArrivalFlight(from_airport="A", to_airport="B") for _ in range(a.MAX_FLIGHTS)]
    db.session.commit()
    post(student, f"{BASE}/{plan.id}/flights/new", {"status": "planned", "from_airport": "A", "to_airport": "B"})
    assert ArrivalFlight.query.count() == a.MAX_FLIGHTS


def test_accommodation_options_are_compared_not_invented(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    assert "Globify does not list rooms or rents" in page(student, f"{BASE}/{plan.id}/accommodation")
    path = f"{BASE}/{plan.id}/accommodation/new"
    good = {"name": "Hall A", "kind": "residence", "status": "offered", "cost": "300", "currency": "eur", "period": "week",
            "deposit": "500", "distance_km": "2.5", "move_in": soon(30).isoformat(), "checks": ["viewed", "landlord"]}
    for bad in ({"name": ""}, {"cost": "-1"}, {"currency": ""}, {"currency": "EURO"}, {"period": ""}, {"kind": "castle"},
                {"move_out": soon(5).isoformat()}, {"checks": ["hack"]}, {"distance_km": "-3"}):
        post(student, path, {**good, **bad}, 400)
    post(student, path, good)
    stay = ArrivalStay.query.one()
    assert (stay.currency, stay.check_list, float(stay.cost)) == ("EUR", ["viewed", "landlord"], 300)
    text = page(student, f"{BASE}/{plan.id}/accommodation")
    for expected in ("Hall A", "2 of 6", "per week", "2.5 km", "Still open", "Offer received"):
        assert expected in text, expected
    edit = f"{BASE}/{plan.id}/accommodation/{stay.id}"
    assert 'value="viewed" checked' in page(student, edit)
    post(student, edit, {**dict.fromkeys(good, ""), "name": "Hall A", "kind": "residence", "status": "confirmed", "checks": []})
    db.session.expire_all()
    assert (stay.status, stay.cost, stay.currency, stay.checks) == ("confirmed", None, None, None)


# ---------------------------------------------------------------------------
# Living guide
# ---------------------------------------------------------------------------
def test_every_guide_page_says_what_is_missing(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    for key in GUIDES:
        text = page(student, f"{BASE}/{plan.id}/guide/{key}")
        assert "Not recorded for Germany yet" in text and "General advice from Globify" in text, key
    for key in ("airport", "emergency", "nonsense"):
        page(student, f"{BASE}/{plan.id}/guide/{key}", 404)


def test_transport_shows_source_and_verification(student, arrival):  # noqa: F811
    plan = make_plan(arrival, university=arrival["uni"])
    path = f"{BASE}/{plan.id}/guide/transport"
    text = page(student, path)
    assert "City buses" in text and "Campus shuttle" not in text and URL in text and "Awaiting verification" in text
    verify(ArrivalGuide.query.filter_by(title="City buses").one())
    assert "Verified" in page(student, path)
    record = ArrivalGuide.query.filter_by(title="City buses").one()
    record.record_status = DeadlineStatus.OUTDATED
    db.session.commit()
    text = page(student, path)
    assert "About City buses" not in text and "marked as outdated" in text


def test_work_page_warns_about_visa_conditions(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    text = page(student, f"{BASE}/{plan.id}/guide/work")
    assert "Your own visa or permit decides" in text and "For Nepalese" not in text
    assert "only for another nationality or visa type" in text


def test_banking_page_promises_nothing_and_links_the_budget(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    text = page(student, f"{BASE}/{plan.id}/guide/banking")
    assert "Nothing here promises that an account will be opened" in text and "Cost and budget planner" in text
    budget = add(BudgetPlan(student_id=arrival["student"].id, country_id=arrival["germany"].id, name="Mine", currency="EUR",
                        budget_currency="EUR", budget_period="month", costs={}))
    assert f"/student/budget/{budget.id}" in page(student, f"{BASE}/{plan.id}/guide/daily")


def test_links_are_saved_once_per_topic(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    data = {"title": "Chess club", "url": "https://union.example.edu/chess", "notes": "Tuesdays"}
    for _ in range(2):
        post(student, f"{BASE}/{plan.id}/links/community", data)
    post(student, f"{BASE}/{plan.id}/links/emergency", data, 404)
    link = ArrivalLink.query.one()
    assert "Chess club" in page(student, f"{BASE}/{plan.id}/guide/community")
    assert "Chess club" not in page(student, f"{BASE}/{plan.id}/guide/work")
    post(student, f"{BASE}/{plan.id}/links/{link.id}/delete")
    assert ArrivalLink.query.count() == 0


# ---------------------------------------------------------------------------
# Emergency center
# ---------------------------------------------------------------------------
def test_emergency_center_warns_and_hides_unverified_numbers(student, arrival):  # noqa: F811
    path = f"{BASE}/emergency?country={arrival['germany'].id}"
    text = page(student, path)
    assert "Globify is not an emergency service" in text
    assert "110-1" not in text and "has not checked it yet" in text and URL in text
    assert "About Police" not in text                            # the text could repeat the number
    police = ArrivalGuide.query.filter_by(title="Police").one()
    verify(police)
    assert 'href="tel:110-1"' in page(student, path)
    police.record_status = DeadlineStatus.OUTDATED
    db.session.commit()
    assert "110-1" not in page(student, path)


def test_emergency_center_never_borrows_from_another_country(student, arrival):  # noqa: F811
    verify(ArrivalGuide.query.filter_by(title="Police").one())
    text = page(student, f"{BASE}/emergency?country={arrival['italy'].id}")
    assert "110-1" not in text and "No emergency number is recorded for Italy" in text
    for query in ("", "?country=abc", "?country=999999", "?country="):
        assert "Globify is not an emergency service" in page(student, f"{BASE}/emergency{query}")


def test_contacts(student, arrival):  # noqa: F811
    plan = make_plan(arrival)
    path = f"{BASE}/{plan.id}/contacts"
    for bad in ({"phone": ""}, {"phone": "call me"}, {"email": "nope"}, {"kind": "x"}, {"name": ""}):
        post(student, path, {"name": "Mum", "kind": "family", "phone": "+91 123", **bad})
    assert ArrivalContact.query.count() == 0
    post(student, path, {"name": "Mum", "kind": "family", "phone": "+91 (123) 45", "email": "mum@test.io"})
    text = page(student, f"{BASE}/emergency?plan={plan.id}")
    assert "+91 (123) 45" in text and "mailto:mum@test.io" in text


# ---------------------------------------------------------------------------
# Integration with the rest of Globify
# ---------------------------------------------------------------------------
def test_student_dashboard_roadmap_country_and_navigation(student, arrival):  # noqa: F811
    assert "No arrival plan yet." in page(student, "/student/dashboard")
    plan = full_plan(arrival, day=12)
    text = page(student, "/student/dashboard")
    assert "City, Germany" in text and "in 12 days" in text and "Emergency center" in text
    assert "Plan your arrival" in page(student, "/student/roadmap")
    plan_row = entry(plan, "SIM card")
    a.edit_task(plan_row, due_date=soon(4))
    db.session.commit()
    text = page(student, "/student/deadlines")
    assert "SIM card" in text
    task = ArrivalTask.query.filter_by(title="SIM card").one()
    assert "Open arrival plan" in page(student, f"/student/deadlines/item/arrival_task/{task.id}")


def test_another_students_arrival_dates_are_not_in_the_deadline_center(student, arrival):  # noqa: F811
    plan = full_plan(arrival, "other", day=12)
    page(student, f"/student/deadlines/item/arrival_date/{plan.id}", 404)


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------
ADMIN_PAGES = ("/admin/arrival", "/admin/arrival/preview", "/admin/arrival_guides", "/admin/arrival_guides/new", "/admin/arrival_airports",
               "/admin/arrival_airports/new", "/admin/arrival_items", "/admin/arrival_items/new")


def guide_data(arrival, **extra):  # noqa: F811
    return {"country_id": arrival["germany"].id, "section": "banking.account", "title": "Accounts", "detail": "Text", "sort_order": 10,
            "official_url": URL, "source_label": "Source", "record_status": "active", "city": "", "university_id": 0, "airport_id": 0,
            "nationality_id": 0, "visa_category_id": 0, **extra}


def test_only_administrators_manage_records(student, arrival):  # noqa: F811
    guide = ArrivalGuide.query.first()
    for path in ADMIN_PAGES:
        assert student.get(path).status_code == 403, path
    for path in ("/admin/arrival_guides/new", f"/admin/arrival_guides/{guide.id}/edit", f"/admin/arrival_guides/{guide.id}/delete",
                 f"/admin/arrival_guides/{guide.id}/verify", f"/admin/arrival/arrival_guides/{guide.id}/status"):
        post(student, path, {"status": "inactive"}, 403)
    assert ArrivalGuide.query.count() == 8


def test_admin_pages_open(admin, arrival):  # noqa: F811
    for path in (*ADMIN_PAGES, *(f"/admin/arrival?view={v}" for v in ("review", "outdated", "verified", "inactive", "coverage", "zzz")),
                 f"/admin/arrival_guides?country={arrival['germany'].id}&topic=work&q=indian",
                 f"/admin/arrival_guides/{ArrivalGuide.query.first().id}/edit", f"/admin/arrival_airports/{arrival['airport'].id}/edit",
                 f"/admin/arrival_items/{arrival['items']['Passport'].id}/edit"):
        page(admin, path)
    assert "1 emergency number is hidden from students" in page(admin, "/admin/arrival")


def test_admin_adds_edits_and_deletes_a_record(admin, arrival):  # noqa: F811
    post(admin, "/admin/arrival_guides/new", guide_data(arrival))
    record = ArrivalGuide.query.filter_by(title="Accounts").one()
    assert record.city is None and record.university_id is None and not record.is_verified
    post(admin, f"/admin/arrival_guides/{record.id}/edit", guide_data(arrival, title="Bank accounts", city="City"))
    db.session.expire_all()
    assert (record.title, record.city) == ("Bank accounts", "City")
    assert AuditLog.query.filter_by(entity_type="arrival_guide", entity_id=record.id).count() >= 2
    post(admin, f"/admin/arrival_guides/{record.id}/delete")
    assert ArrivalGuide.query.filter_by(title="Bank accounts").first() is None


def test_admin_form_rules(admin, arrival):  # noqa: F811
    path = "/admin/arrival_guides/new"
    before = ArrivalGuide.query.count()
    for bad in ({"official_url": ""}, {"official_url": "javascript:alert(1)"}, {"official_url": "https://a.org@b.org"}, {"title": ""},
                {"section": "nope.nope"}, {"university_id": arrival["it"]["uni"].id}, {"country_id": arrival["italy"].id, "airport_id": arrival["airport"].id},
                {"phone": "112"}, {"section": "emergency.police", "phone": "call the police"},
                {"last_verified": (date.today() + timedelta(days=3)).isoformat()},
                {"section": "transport.overview", "title": "EVERYWHERE"}):
        response = admin.post(path, data=guide_data(arrival, **bad))
        assert response.status_code != 302, bad
    assert ArrivalGuide.query.count() == before
    post(admin, path, guide_data(arrival, official_url="", record_status="inactive"))     # a draft may wait for its source
    assert admin.post("/admin/arrival_airports/new", data={"country_id": arrival["germany"].id, "iata_code": "cty", "name": "X", "city": "X",
                                                           "official_url": URL, "record_status": "active"}).status_code != 302


def test_checklist_task_rules(admin, arrival):  # noqa: F811
    path = "/admin/arrival_items/new"
    good = {"country_id": 0, "checklist": "month", "title": "Join the library", "day_offset": "9", "link_to": "", "group": "",
            "sort_order": 10, "record_status": "active"}
    for bad in ({"country_id": arrival["germany"].id}, {"checklist": "before"}, {"day_offset": "-2"}, {"title": "review SPENDING"},
                {"record_status": "outdated"}):
        assert admin.post(path, data={**good, **bad}).status_code != 302, bad
    post(admin, path, good)
    task = ArrivalChecklistItem.query.filter_by(title="Join the library").one()
    plan = make_plan(arrival)
    assert task.country_id is None and entry(plan, "Join the library").day_offset == 9


def test_verification_is_explicit_and_lost_when_the_text_changes(admin, arrival):  # noqa: F811
    post(admin, "/admin/arrival_guides/new", guide_data(arrival))
    record = ArrivalGuide.query.filter_by(title="Accounts").one()
    post(admin, f"/admin/arrival_guides/{record.id}/verify")
    db.session.expire_all()
    assert record.is_verified and record.next_review > date.today()
    checked = date.today() - timedelta(days=1)                    # corrections on the day of the check are still that check
    record.last_verified = checked
    db.session.commit()
    changed = guide_data(arrival, detail="Another statement", last_verified=record.last_verified.isoformat(),
                         next_review=record.next_review.isoformat())
    response = admin.post(f"/admin/arrival_guides/{record.id}/edit", data=changed)
    db.session.expire_all()
    assert response.status_code != 302 and record.detail == "Text"
    post(admin, f"/admin/arrival_guides/{record.id}/edit", {**changed, "last_verified": "", "next_review": ""})
    db.session.expire_all()
    assert record.detail == "Another statement" and not record.is_verified


def test_publish_unpublish_and_outdated(admin, arrival):  # noqa: F811
    record = ArrivalGuide.query.filter_by(title="Everywhere").one()
    path = f"/admin/arrival/arrival_guides/{record.id}/status"

    def state(status):
        post(admin, path, {"status": status})
        db.session.expire_all()
        return record.record_status
    assert state("inactive") == "inactive" and state("active") == "active" and state("outdated") == "outdated"
    assert state("active") == "outdated"                          # needs a new check, not a click
    post(admin, f"/admin/arrival_guides/{record.id}/verify")
    db.session.expire_all()
    assert record.record_status == "active" and record.is_verified
    assert state("rubbish") == "active"
    post(admin, "/admin/arrival/nonsense/1/status", {"status": "active"}, 404)
    post(admin, "/admin/arrival/arrival_guides/999/status", {"status": "active"}, 404)
    general = arrival["items"]["Passport"]
    post(admin, f"/admin/arrival/arrival_items/{general.id}/status", {"status": "outdated"})
    assert general.record_status == "active"
    post(admin, f"/admin/arrival/arrival_items/{general.id}/status", {"status": "inactive"})
    assert "Passport" not in [e.title for e in a.entries_of(make_plan(arrival))]


def test_preview_follows_the_selection(admin, arrival):  # noqa: F811
    root = f"/admin/arrival/preview?country={arrival['germany'].id}"
    assert "City buses" in page(admin, f"{root}&topic=transport&city=City")
    assert "City buses" not in page(admin, f"{root}&topic=transport")
    assert "Campus shuttle" in page(admin, f"{root}&topic=transport&university={arrival['coast'].id}")
    assert "110-1" not in page(admin, f"{root}&topic=emergency")
    assert "Campus shuttle" not in page(admin, f"/admin/arrival/preview?country={arrival['italy'].id}&topic=transport&university={arrival['coast'].id}")


def test_airport_with_guides_cannot_change_country(admin, arrival):  # noqa: F811
    airport = arrival["airport"]
    data = {"country_id": arrival["italy"].id, "iata_code": "CTY", "name": "City Airport", "city": "City", "official_url": URL,
            "record_status": "active"}
    assert admin.post(f"/admin/arrival_airports/{airport.id}/edit", data=data).status_code != 302
    db.session.expire_all()
    assert ArrivalAirport.query.one().country_id == arrival["germany"].id
    assert University.query.count() == 3
