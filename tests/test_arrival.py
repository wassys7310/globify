"""Phase 12: Arrival & Student Life rules: what a student is shown, plans, checklists, the first 30 days, data."""
from datetime import date, time, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.arrival_content import ADVICE, CHECKLIST
from app.extensions import db
from app.models import (Application, ApplicationStatus, ArrivalAirport, ArrivalChecklist, ArrivalChecklistItem,
                        ArrivalContact, ArrivalFlight, ArrivalGuide, ArrivalLink, ArrivalPlan, ArrivalStay, ArrivalTask,
                        BudgetPlan, Country, CountryInfo, Notification, University, VisaCase, VisaNationality)
from app.models.arrival import GUIDE_SECTIONS, GUIDE_TOPICS
from app.models.deadline import DeadlineStatus
from app.services import arrival as a
from app.services import deadlines as dl
from app.services import reminders
from app.services.arrival import ArrivalError
from app.services.arrival_data import load_arrival_data
from tests.test_deadlines import world  # noqa: F401  (fixture: Italy, Germany, two students)
from tests.test_visa import add, soon

URL = "https://arrival.example.gov/guide"


@pytest.fixture
def arrival(world):  # noqa: F811
    """Germany with an airport and some guide records, six suggested tasks, and a second university in another city."""
    de, it = world["de"]["country"], world["it"]["country"]
    other_uni = University(name="Coast University", slug="coast", country=de, city="Coast", website_url="https://coast.example.edu")
    airport = ArrivalAirport(country=de, iata_code="CTY", name="City Airport", city="City", official_url="https://cty.example.org")
    people = {code: VisaNationality(iso_code=code, country_name=name, demonym=demonym)
              for code, name, demonym in (("IN", "India", "Indian"), ("NP", "Nepal", "Nepalese"))}
    db.session.add_all([other_uni, airport, *people.values()])
    db.session.flush()

    def guide(section, title, **extra):
        return ArrivalGuide(country=de, section=section, title=title, detail=f"About {title}", official_url=URL, **extra)
    db.session.add_all([
        guide("transport.overview", "Everywhere"), guide("transport.overview", "City buses", city="City"),
        guide("transport.commute", "Campus shuttle", university=other_uni),
        guide("airport.customs", "City customs", airport=airport),
        guide("work.hours", "For Indians", nationality=people["IN"]), guide("work.hours", "For Nepalese", nationality=people["NP"]),
        guide("emergency.police", "Police", phone="110-1"),
        ArrivalGuide(country=it, section="transport.overview", title="Italian trains", official_url=URL)])

    def item(checklist, title, day, **extra):
        return ArrivalChecklistItem(checklist=checklist, title=title, day_offset=day, **extra)
    items = {i.title: i for i in (
        item("before", "Passport", -60, group="documents", link_to="visa"), item("before", "Book flight", -45, group="travel", link_to="flights"),
        item("arrival", "Reach your room", 0), item("setup", "SIM card", 3), item("month", "Review spending", 20),
        item("setup", "Register address", 10, country=de, official_url=URL), item("setup", "Codice fiscale", 5, country=it, official_url=URL))}
    db.session.add_all(items.values())
    db.session.commit()
    return {**world, "germany": de, "italy": it, "uni": world["de"]["uni"], "coast": other_uni, "airport": airport,
            "people": people, "items": items}


def make_plan(arrival, student="student", day=30, country="germany", **kwargs):
    plan = a.create_plan(arrival[student], arrival[country], arrival_date=soon(day) if day is not None else None, **kwargs)
    db.session.commit()
    return plan


def entry(plan, title):
    return next(e for e in a.entries_of(plan) if e.title == title)


def titles(rows):
    return [r.title for r in rows]


def page_titles(key, **selection):
    country = selection.pop("country")
    return titles(a.topic_page(key, a.Context(country, **selection)).records)


def verify(record):
    record.last_verified, record.is_demo = date.today(), False
    db.session.commit()


# ---------------------------------------------------------------------------
# What is shown for a destination
# ---------------------------------------------------------------------------
def test_records_are_limited_to_the_destination_city_and_university(arrival):
    de = arrival["germany"]
    assert page_titles("transport", country=de) == ["Everywhere"]
    assert page_titles("transport", country=de, city="city") == ["Everywhere", "City buses"]
    assert page_titles("transport", country=de, city="Coast", university=arrival["coast"]) == ["Everywhere", "Campus shuttle"]
    assert page_titles("transport", country=arrival["italy"]) == ["Italian trains"]


def test_airport_records_need_that_airport(arrival):
    assert page_titles("airport", country=arrival["germany"]) == []
    topic = a.topic_page("airport", a.Context(arrival["germany"], airport=arrival["airport"]))
    assert titles(topic.records) == ["City customs"] and topic.links[0] == ("City Airport", "https://cty.example.org")


def test_work_rules_of_another_nationality_are_only_announced(arrival):
    de, people = arrival["germany"], arrival["people"]
    indian = a.topic_page("work", a.Context(de, nationality=people["IN"]))
    assert titles(indian.records) == ["For Indians"] and indian.others == 1
    unknown = a.topic_page("work", a.Context(de))
    assert unknown.records == [] and unknown.others == 2


def test_missing_sections_are_named_not_filled(arrival):
    topic = a.topic_page("banking", a.Context(arrival["germany"]))
    assert topic.is_empty and topic.missing == list(GUIDE_TOPICS["banking"][2].values())
    assert topic.advice == ADVICE["banking"]


def test_unpublished_records_disappear_and_outdated_ones_stay_marked(arrival):
    record = ArrivalGuide.query.filter_by(title="Everywhere").one()
    record.record_status = DeadlineStatus.OUTDATED
    db.session.commit()
    shown = a.topic_page("transport", a.Context(arrival["germany"])).records
    assert titles(shown) == ["Everywhere"] and shown[0].is_outdated
    record.record_status = DeadlineStatus.INACTIVE
    db.session.commit()
    assert page_titles("transport", country=arrival["germany"]) == []


def test_a_phone_number_counts_only_while_verified(arrival):
    police = ArrivalGuide.query.filter_by(title="Police").one()
    assert not a.shows_phone(police)
    verify(police)
    assert a.shows_phone(police)
    police.record_status = DeadlineStatus.OUTDATED
    assert not a.shows_phone(police)
    police.record_status, police.is_demo = DeadlineStatus.ACTIVE, True
    assert not a.shows_phone(police)


def test_country_and_university_information_is_reused(app, arrival):
    add(CountryInfo(country=arrival["germany"], topic="healthcare", summary="Checked text", is_demo=False))
    with app.test_request_context():
        related = a.topic_page("health", a.Context(arrival["germany"])).related
        assert [(info.summary, "/germany" in url) for _, info, url in related] == [("Checked text", True)]
        CountryInfo.query.one().is_demo = True                    # demo text is never repeated as information
        assert a.topic_page("health", a.Context(arrival["germany"])).related == []


def test_visa_center_rules_are_reused(visa_world):
    topic = a.topic_page("official", a.Context(visa_world["germany"], nationality=visa_world["people"]["IN"]))
    assert titles(topic.visa_rules) == ["Register"]
    add(ArrivalGuide(country=visa_world["germany"], section="official.address", title="Same page", official_url=visa_world["url"]))
    topic = a.topic_page("official", a.Context(visa_world["germany"], nationality=visa_world["people"]["IN"]))
    assert topic.visa_rules == []                                 # not twice from the same page


@pytest.fixture
def visa_world(request):
    from app.models import VisaRule
    visa = request.getfixturevalue("visa")
    visa["category"].rules.append(VisaRule(section="after", title="Register", official_url="https://visa.example.gov/after"))
    db.session.commit()
    return {**visa, "url": "https://visa.example.gov/after"}


from tests.test_visa import visa  # noqa: E402,F401  (fixture used by visa_world)


def test_coverage_counts_published_records(arrival):
    counts, countries = a.coverage()
    assert titles_of(countries) == ["Germany", "Italy"]
    assert counts[arrival["germany"].id]["transport"] == 3 and counts[arrival["italy"].id]["work"] == 0


def titles_of(countries):
    return [c.name for c in countries]


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------
def test_a_plan_takes_city_and_airport_from_the_university(arrival):
    plan = make_plan(arrival, university=arrival["uni"])
    assert (plan.city, plan.airport, plan.place) == ("City", arrival["airport"], "City, Germany")
    other = make_plan(arrival, "other", university=arrival["coast"])
    assert other.airport is None                                  # no recorded airport serves the city: no guess


def test_one_plan_per_destination(arrival):
    make_plan(arrival)
    with pytest.raises(ArrivalError):
        make_plan(arrival)
    make_plan(arrival, country="italy")
    db.session.add(ArrivalPlan(student_id=arrival["student"].id, country_id=arrival["germany"].id))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_university_and_airport_must_be_in_the_destination(arrival):
    with pytest.raises(ArrivalError):
        make_plan(arrival, country="italy", university=arrival["uni"])
    plan = make_plan(arrival, country="italy")
    with pytest.raises(ArrivalError):
        a.update_plan(plan, None, arrival["airport"], "", None, None, "")


def test_suggestions_come_from_accepted_applications_and_visa_cases(arrival):
    student = arrival["student"]
    assert a.suggestions(student) == []
    add(Application(student_id=student.id, program_id=arrival["it"]["program"].id, status=ApplicationStatus.ACCEPTED),
        VisaCase(student_id=student.id, country=arrival["germany"], nationality=arrival["people"]["IN"]))
    assert [(c.name, u.name if u else None) for c, u, _ in a.suggestions(student)] == [
        ("Italy", "University of Italy"), ("Germany", None)]
    make_plan(arrival)
    assert [c.name for c, _, _ in a.suggestions(student)] == ["Italy"]


def test_the_last_flight_sets_the_arrival(arrival):
    plan = make_plan(arrival, day=30)
    plan.flights += [ArrivalFlight(from_airport="A", to_airport="B", departs_on=soon(31), arrives_on=soon(31)),
                     ArrivalFlight(from_airport="B", to_airport="C", departs_on=soon(31), arrives_on=soon(32), arrives_at=time(0, 0))]
    db.session.commit()
    assert (plan.expected_on, plan.expected_at) == (soon(32), time(0, 0))
    assert any("flight date is used" in w for w in a.warnings(plan))


def test_warnings_compare_recorded_dates(arrival):
    plan = make_plan(arrival, day=30)
    assert a.warnings(plan) == []
    plan.stays.append(ArrivalStay(kind="shared", name="Room", status="confirmed", move_in=soon(35)))
    case = VisaCase(student_id=arrival["student"].id, country=arrival["germany"], nationality=arrival["people"]["IN"],
                    arrival_deadline=soon(20))
    found = " ".join(a.warnings(plan, case))
    assert "university arrival deadline" in found and "after you arrive" in found


def test_plans_are_sorted_by_the_next_arrival(arrival):
    later, undated = make_plan(arrival, day=90), make_plan(arrival, country="italy", day=None)
    assert a.plans_of(arrival["student"]) == [later, undated]
    later.arrival_date = soon(-200)
    assert a.plans_of(arrival["student"]) == [undated, later]


def test_accommodation_status_is_the_furthest_option(arrival):
    plan = make_plan(arrival)
    assert a.accommodation_status(plan)[0] is None
    plan.stays += [ArrivalStay(kind="shared", name="One", status="applied"), ArrivalStay(kind="shared", name="Two", status="closed")]
    assert a.accommodation_status(plan)[0] == "applied"


# ---------------------------------------------------------------------------
# Checklists
# ---------------------------------------------------------------------------
def test_checklist_has_general_and_destination_tasks_only(arrival):
    found = titles(a.entries_of(make_plan(arrival)))
    assert "Register address" in found and "Passport" in found and "Codice fiscale" not in found


def test_a_tick_can_be_taken_back_without_losing_notes(arrival):
    plan = make_plan(arrival)
    a.edit_task(entry(plan, "Passport"), "Renew it", soon(5))
    a.set_done(entry(plan, "Passport"), True)
    db.session.commit()
    done = entry(plan, "Passport")
    assert done.is_done and done.row.done_at and a.progress(a.entries_of(plan)).done == 1
    a.set_done(done, False)
    db.session.commit()
    again = entry(plan, "Passport")
    assert not again.is_done and again.row.done_at is None and again.notes == "Renew it" and again.own_date == soon(5)
    assert ArrivalTask.query.count() == 1                         # one row per suggestion


def test_progress_counts_ticks_and_leaves_hidden_tasks_out(arrival):
    plan = make_plan(arrival)
    before = a.progress(a.entries_of(plan), ArrivalChecklist.BEFORE)
    assert (before.done, before.total, before.percent) == (0, 2, 0)
    a.set_done(entry(plan, "Passport"), True)
    a.set_hidden(entry(plan, "Book flight"), True)
    after = a.progress(a.entries_of(plan), ArrivalChecklist.BEFORE)
    assert (after.done, after.total, after.percent) == (1, 1, 100)
    a.set_hidden(entry(plan, "Book flight"), False)
    assert a.progress(a.entries_of(plan), ArrivalChecklist.BEFORE).percent == 50
    assert a.progress([]).percent == 0


def test_recorded_flights_are_a_hint_and_never_a_tick(arrival):
    plan = make_plan(arrival)
    plan.flights.append(ArrivalFlight(from_airport="A", to_airport="B", status="booked"))
    flight = entry(plan, "Book flight")
    assert flight.hint == "1 flight saved, 1 booked" and not flight.is_done


def test_personal_tasks(arrival):
    plan = make_plan(arrival)
    a.add_task(plan, "  Pick up   keys ", "arrival", notes="At 5")
    db.session.commit()
    mine = entry(plan, "Pick up keys")
    assert mine.is_personal and mine.notes == "At 5" and mine.group is None
    with pytest.raises(ArrivalError):
        a.add_task(plan, "pick up KEYS", "arrival")
    with pytest.raises(ArrivalError):
        a.set_hidden(mine, True)
    with pytest.raises(ArrivalError):
        a.add_task(plan, "X", "nonsense")
    plan.tasks += [ArrivalTask(title=f"T{n}", checklist="month", is_done=False, is_hidden=False) for n in range(a.MAX_TASKS)]
    with pytest.raises(ArrivalError, match="up to"):
        a.add_task(plan, "One more", "month")


def test_a_withdrawn_suggestion_keeps_what_the_student_wrote(arrival):
    plan = make_plan(arrival)
    a.edit_task(entry(plan, "SIM card"), "Compare offers")
    db.session.commit()
    db.session.delete(arrival["items"]["SIM card"])
    db.session.commit()
    db.session.expire_all()
    kept = entry(plan, "SIM card")
    assert kept.is_personal and kept.notes == "Compare offers" and kept.checklist == "setup"


# ---------------------------------------------------------------------------
# First 30 days
# ---------------------------------------------------------------------------
def test_dates_follow_each_students_own_arrival(arrival):
    first, second = make_plan(arrival, day=30), make_plan(arrival, "other", day=50)
    assert entry(first, "SIM card").due == soon(33) and entry(second, "SIM card").due == soon(53)
    first.arrival_date = soon(40)
    assert entry(first, "SIM card").due == soon(43)
    first.arrival_date = None
    assert entry(first, "SIM card").due is None and entry(first, "SIM card").period == "week1"


def test_planner_periods_cover_the_whole_month(arrival):
    plan = make_plan(arrival)
    by_key = {key: titles(rows) for key, _, rows, _ in a.planner(a.entries_of(plan))}
    assert by_key == {"day1": ["Reach your room"], "week1": ["SIM card"], "week2": ["Register address"],
                      "weeks34": ["Review spending"]}
    for day in range(31):
        covered = [key for key, _, first, last, _ in a.PERIODS if first is not None and first <= day and (last is None or day <= last)]
        assert len(covered) == 1, day


def test_a_task_moves_by_date_or_by_period(arrival):
    plan = make_plan(arrival, day=30)
    a.edit_task(entry(plan, "SIM card"), due_date=soon(30))
    assert entry(plan, "SIM card").period == "day1"
    a.edit_task(entry(plan, "SIM card"), period="weeks34")
    moved = entry(plan, "SIM card")
    assert moved.period == "weeks34" and moved.own_date is None and moved.due == soon(52)
    with pytest.raises(ArrivalError):
        a.edit_task(moved, period="early")
    a.edit_task(moved, due_date=soon(100))
    assert entry(plan, "SIM card").period == "later"
    a.edit_task(entry(plan, "Reach your room"), due_date=soon(1))
    assert entry(plan, "Reach your room").period == "early"


def test_a_late_start_has_no_missed_suggestions(arrival):
    plan = make_plan(arrival, day=10)                             # 60 days before is long past
    assert entry(plan, "Passport").due >= soon(-1) and not entry(plan, "Book flight").due > soon(10)


# ---------------------------------------------------------------------------
# Money
# ---------------------------------------------------------------------------
def test_estimates_come_from_the_budget_planner(arrival):
    student, de = arrival["student"], arrival["germany"]
    assert a.money_for(de, student).estimate is None
    budget = BudgetPlan(student_id=student.id, country_id=de.id, name="Mine", currency="EUR",
                        budget_currency="EUR", budget_period="month", costs={})
    db.session.add(budget)
    db.session.commit()
    assert a.money_for(de, student).plan == budget
    stay = ArrivalStay(kind="shared", name="R", cost=300, currency="EUR", period="week")
    assert stay.monthly_cost == pytest.approx(1300)
    assert a.share_of_budget(stay, a.Money(estimate=2600, currency="EUR")) == 50
    assert a.share_of_budget(stay, a.Money()) is None
    assert a.share_of_budget(ArrivalStay(cost=10, currency="EUR", period="night"), a.Money(estimate=100, currency="EUR")) is None


# ---------------------------------------------------------------------------
# Deadline Center and reminders
# ---------------------------------------------------------------------------
def test_arrival_dates_appear_in_the_deadline_center(arrival):
    student = arrival["student"]
    plan = make_plan(arrival, day=7)
    a.edit_task(entry(plan, "SIM card"), due_date=soon(3))
    db.session.commit()
    found = {i.source: i for i in dl.student_items(student) if i.is_arrival}
    assert set(found) == {"arrival_date", "arrival_task"}         # suggested dates are not deadlines
    assert found["arrival_task"].date == soon(3) and found["arrival_date"].date == soon(7)
    assert not [i for i in dl.student_items(arrival["other"]) if i.is_arrival]
    a.set_done(entry(plan, "SIM card"), True)
    db.session.commit()
    assert not [i for i in dl.student_items(student) if i.source == "arrival_task" and i.status in ("upcoming", "due_soon", "overdue")]


def test_reminders_are_sent_once_and_again_after_a_new_date(arrival):
    plan = make_plan(arrival, day=7)
    a.edit_task(entry(plan, "SIM card"), due_date=soon(7))
    db.session.commit()
    reminders.send_reminders()
    db.session.commit()
    sent = Notification.query.filter_by(user_id=arrival["student"].id).count()
    assert sent == 2
    reminders.send_reminders()
    db.session.commit()
    assert Notification.query.filter_by(user_id=arrival["student"].id).count() == sent
    plan.arrival_date = soon(1)
    db.session.commit()
    reminders.send_reminders()
    db.session.commit()
    assert Notification.query.filter_by(user_id=arrival["student"].id).count() == sent + 1


# ---------------------------------------------------------------------------
# Database rules
# ---------------------------------------------------------------------------
def test_deleting_a_plan_removes_its_records_only(arrival):
    plan, other = make_plan(arrival), make_plan(arrival, "other")
    for p in (plan, other):
        p.flights.append(ArrivalFlight(from_airport="A", to_airport="B"))
        p.stays.append(ArrivalStay(kind="shared", name="R"))
        p.links.append(ArrivalLink(topic="work", title="L", url=URL))
        p.contacts.append(ArrivalContact(name="C", phone="1"))
        a.add_task(p, "Mine", "month")
    db.session.commit()
    a.delete_plan(plan, arrival["student"])
    db.session.commit()
    for model in (ArrivalPlan, ArrivalFlight, ArrivalStay, ArrivalLink, ArrivalContact, ArrivalTask):
        assert model.query.count() == 1, model
    assert ArrivalChecklistItem.query.count() == 7


def test_removing_a_university_never_widens_its_records(arrival):
    plan = make_plan(arrival, university=arrival["coast"])
    db.session.delete(arrival["coast"])
    db.session.commit()
    db.session.expire_all()
    assert ArrivalGuide.query.filter_by(title="Campus shuttle").first() is None
    assert plan.university_id is None and ArrivalPlan.query.count() == 1


def test_a_destination_with_plans_cannot_be_deleted(arrival):
    make_plan(arrival)
    from app.services import admin_crud
    assert any("arrival plan" in reason for reason in admin_crud.blockers(arrival["germany"]))


@pytest.mark.parametrize("bad", [
    lambda p: ArrivalStay(plan=p, kind="shared", name="R", cost=-1), lambda p: ArrivalStay(plan=p, kind="shared", name="R", deposit=-1),
    lambda p: ArrivalFlight(plan=p, from_airport="A")])
def test_the_database_refuses_impossible_rows(arrival, bad):
    plan = make_plan(arrival)
    db.session.add(bad(plan))
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_duplicate_links_and_airports_are_refused(arrival):
    plan = make_plan(arrival)
    add(ArrivalLink(plan=plan, topic="work", title="L", url=URL))
    db.session.add(ArrivalLink(plan=plan, topic="work", title="Again", url=URL))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    db.session.add(ArrivalAirport(country=arrival["germany"], iata_code="CTY", name="X", city="X"))
    with pytest.raises(IntegrityError):
        db.session.commit()


# ---------------------------------------------------------------------------
# Starter data
# ---------------------------------------------------------------------------
@pytest.fixture
def starter(app):
    add(Country(name="Germany", slug="germany", iso_code="DE"), Country(name="United Kingdom", slug="united-kingdom", iso_code="GB"),
        VisaNationality(iso_code="NP", country_name="Nepal", demonym="Nepalese"))
    added = load_arrival_data()
    db.session.commit()
    return added


def test_starter_records_all_wait_for_verification(starter):
    assert starter["records"] == ArrivalGuide.query.count() and starter["airports"] == ArrivalAirport.query.count()
    for model in (ArrivalGuide, ArrivalAirport, ArrivalChecklistItem):
        for row in model.query:
            assert row.last_verified is None and not row.is_verified, row
            if getattr(row, "country_id", None):
                assert row.official_url.startswith("https://") and row.source_label and row.admin_notes, row
    for record in ArrivalGuide.query:
        assert record.section in GUIDE_SECTIONS and len(record.title) <= 160
        assert not a.shows_phone(record)
        assert bool(record.phone) <= record.section.startswith("emergency.")


def test_starter_emergency_numbers_match_their_sources(starter):
    numbers = {(r.country.slug, r.city, r.phone) for r in ArrivalGuide.query if r.phone}
    assert numbers == {("germany", None, "112"), ("germany", "Berlin", "110"), ("germany", None, "116117"),
                       ("united-kingdom", None, "999"), ("united-kingdom", None, "112"), ("united-kingdom", None, "111")}


def test_starter_text_never_reveals_an_unverified_number(starter):
    """A record with a number hides its text until it is verified. Nothing else may repeat a number."""
    import re
    number = re.compile(r"(?<![\d,.])(999|112|111|110|116 ?117)(?![\d,])")
    for record in ArrivalGuide.query:
        assert not number.search(record.title), record
        assert record.phone or not number.search(record.detail), record
    for task in ArrivalChecklistItem.query:
        assert not number.search(f"{task.title} {task.detail}"), task


def test_one_number_for_all_services_leaves_nothing_missing(arrival):
    de = arrival["germany"]
    assert "Ambulance" in a.topic_page("emergency", a.Context(de)).missing
    add(ArrivalGuide(country=de, section="emergency.general", title="All services", official_url=URL))
    missing = a.topic_page("emergency", a.Context(de)).missing
    assert "Ambulance" not in missing and "Lost passport" in missing


def test_starter_data_is_added_once_and_leaves_changes_alone(starter):
    record = ArrivalGuide.query.first()
    record.title = "Edited by an administrator"
    db.session.delete(ArrivalChecklistItem.query.filter_by(country_id=None).first())
    db.session.commit()
    tasks = ArrivalChecklistItem.query.count()
    assert load_arrival_data() == {"tasks": 0, "airports": 0, "records": 0}
    assert ArrivalChecklistItem.query.count() == tasks


def test_a_record_for_an_unknown_nationality_is_skipped_not_widened(app):
    add(Country(name="Germany", slug="germany", iso_code="DE"))
    load_arrival_data()
    assert ArrivalGuide.query.filter_by(section="emergency.embassy").count() == 0


def test_general_tasks_cover_the_requested_topics():
    text = " ".join(title.lower() for _, _, title, *_ in CHECKLIST)
    for word in ("passport", "visa", "admission", "academic", "insurance", "accommodation", "flight", "emergency", "copies",
                 "baggage", "currency", "medicine", "cloth", "adapter", "sim", "bank", "route to the university", "orientation", "grocer",
                 "routine", "budget"):
        assert word in text, word
    keys = [(checklist, title) for checklist, _, title, *_ in CHECKLIST]
    assert len(keys) == len(set(keys))
    for checklist, group, _, _, day, link in CHECKLIST:
        assert checklist in ArrivalChecklist.LISTS and (link or "") in ArrivalChecklist.LINKS
        assert (group in ArrivalChecklist.GROUPS) == (checklist == "before")
        assert day is None or (day < 0) == (checklist == "before")


def test_advice_covers_every_topic_without_numbers_to_call():
    assert set(ADVICE) == set(GUIDE_TOPICS)
    text = " ".join(line for topic in ADVICE.values() for _, lines in topic for line in lines)
    for number in ("112", "999", "911", "110"):
        assert number not in text
    assert "€" not in text and "£" not in text
