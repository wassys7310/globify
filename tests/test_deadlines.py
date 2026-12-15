"""Phase 10: Deadline Center rules: statuses, filters, calendar data, reminders and preparation timelines."""
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (Application, ApplicationStatus, Country, Notification, Program, ProgramDeadline, ReminderLog,
                        Role, Scholarship, ScholarshipAward, ScholarshipDeadline, ShortlistItem, Task, TaskStatus,
                        University, UniversityDeadline)
from app.models.deadline import STALE_AFTER_DAYS, DeadlineStatus
from app.services import deadlines as dl
from app.services import reminders
from app.services import tasks as task_service
from app.services import timeline
from tests.conftest import make_user

TODAY = date(2027, 1, 10)
LONG_AGO = datetime(2026, 1, 1)
SOURCE = "https://www.example.edu/apply"


def verified(record, **extra):
    record.official_url, record.last_verified, record.is_demo = SOURCE, date(2026, 12, 1), False
    for name, value in extra.items():
        setattr(record, name, value)
    db.session.add(record)
    db.session.commit()
    return record


def days(n):
    return TODAY + timedelta(days=n)


@pytest.fixture
def world(app):
    """Two countries, each with a university and a program, one scholarship, and two students."""
    out = {}
    for code, name in (("it", "Italy"), ("de", "Germany")):
        country = Country(name=name, slug=name.lower(), iso_code=code.upper())
        uni = University(name=f"University of {name}", slug=f"uni-{code}", country=country, city="City")
        program = Program(name=f"Data Science {name}", slug=f"ds-{code}", university=uni, degree_level="Master",
                          field="Data Science", official_url=SOURCE)
        db.session.add_all([country, uni, program])
        out[code] = {"country": country, "uni": uni, "program": program}
    out["scholarship"] = Scholarship(name="Merit Grant", slug="merit-grant", country=out["it"]["country"],
                                     official_url=SOURCE)
    db.session.add(out["scholarship"])
    db.session.commit()
    out["student"] = make_user(Role.STUDENT, "sam@test.io", "Sam Student")
    out["other"] = make_user(Role.STUDENT, "olga@test.io", "Olga Other")
    return out


def save(student, when=LONG_AGO, **target):
    """Shortlist something, e.g. program=..., as it would have been done on `when`."""
    (kind, obj), = target.items()
    item = ShortlistItem(student_id=student.id, item_type=kind, created_at=when, **{f"{kind}_id": obj.id})
    db.session.add(item)
    db.session.commit()
    return item


def track(student, program, status=ApplicationStatus.PREPARING, target=None, when=LONG_AGO):
    app = Application(student_id=student.id, program_id=program.id, status=status, personal_deadline=target,
                      created_at=when)
    db.session.add(app)
    db.session.commit()
    return app


def task(student, due, title="Order transcripts", when=LONG_AGO, **extra):
    t = task_service.create(student.id, student, title=title, due_date=due, **extra)
    t.created_at = when
    db.session.commit()
    return t


def program_deadline(world, due, code="it", **extra):
    return verified(ProgramDeadline(program_id=world[code]["program"].id, intake="September 2027", deadline=due), **extra)


def items(world, **kwargs):
    return dl.student_items(world["student"], TODAY, **kwargs)


# ---------------------------------------------------------------------------
# What is shown, and its status
# ---------------------------------------------------------------------------
def test_only_verified_active_dates_of_followed_items_are_listed(world):
    save(world["student"], program=world["it"]["program"])
    demo = ProgramDeadline(program_id=world["it"]["program"].id, intake="Demo", deadline=days(5))
    unchecked = ProgramDeadline(program_id=world["it"]["program"].id, intake="Unchecked", deadline=days(5), is_demo=False)
    db.session.add_all([demo, unchecked])
    program_deadline(world, days(6), record_status=DeadlineStatus.OUTDATED)
    program_deadline(world, days(7), record_status=DeadlineStatus.INACTIVE)
    program_deadline(world, days(8), code="de")                       # not saved by the student
    shown = program_deadline(world, days(9))
    assert [(i.source, i.id) for i in items(world)] == [("program", shown.id)]
    assert items(world)[0].is_official and items(world)[0].nature_label == "Official deadline"


@pytest.mark.parametrize("offset,status", [(-1, "passed"), (0, "today"), (1, "soon"), (14, "soon"), (15, "upcoming")])
def test_upcoming_calculation_for_official_dates(world, offset, status):
    save(world["student"], program=world["it"]["program"])
    program_deadline(world, days(offset))
    item, = items(world)
    assert (item.status, item.days_left) == (status, offset)


@pytest.mark.parametrize("offset,status", [(-3, "overdue"), (0, "today"), (3, "soon"), (40, "upcoming")])
def test_task_and_target_date_statuses(world, offset, status):
    task(world["student"], days(offset))
    track(world["student"], world["it"]["program"], target=days(offset))
    assert {i.source: i.status for i in items(world)} == {"task": status, "target": status}


def test_finished_work_is_completed_not_overdue(world):
    done = task(world["student"], days(-5))
    task_service.set_status(done, world["student"], TaskStatus.DONE)
    track(world["student"], world["it"]["program"], ApplicationStatus.SUBMITTED, target=days(-5))
    program_deadline(world, days(-2))
    assert {i.status for i in items(world)} == {"completed"}


def test_missed_official_deadline_is_overdue_only_for_an_unsent_application(world):
    program_deadline(world, days(-2))
    save(world["student"], program=world["it"]["program"])
    assert items(world)[0].status == "passed"                         # only saved: nothing was missed
    app = track(world["student"], world["it"]["program"])
    assert items(world)[0].status == "overdue"
    later = program_deadline(world, days(30))                          # another round is still open
    assert {i.id: i.status for i in items(world)}[later.id] == "upcoming"
    assert "overdue" not in {i.status for i in items(world)}
    app.status = ApplicationStatus.WITHDRAWN
    db.session.commit()
    assert "overdue" not in {i.status for i in items(world)}


def test_scholarship_deadline_is_completed_by_the_students_own_record(world):
    save(world["student"], scholarship=world["scholarship"])
    verified(ScholarshipDeadline(scholarship_id=world["scholarship"].id, round_label="2027", deadline=days(5)))
    assert items(world)[0].status == "soon"
    db.session.add(ScholarshipAward(student_id=world["student"].id, scholarship_id=world["scholarship"].id,
                                    title="Merit Grant", status="applied", currency="EUR"))
    db.session.commit()
    assert items(world)[0].status == "completed"


def test_university_dates_reach_students_who_saved_one_of_its_programs(world):
    save(world["student"], program=world["it"]["program"])
    d = verified(UniversityDeadline(university_id=world["it"]["uni"].id, deadline=days(20), kind="document",
                                    title="Upload certified documents", timezone="Europe/Rome"))
    item, = items(world)
    assert (item.source, item.id, item.category, item.title) == ("university", d.id, "document",
                                                                 "Upload certified documents")
    assert item.timezone == "Europe/Rome" and item.country.name == "Italy"


def test_today_is_taken_in_the_deadlines_own_time_zone(monkeypatch):
    """At 11:00 UTC it is already the next day in Kiritimati (UTC+14) and still the day before in Pago Pago."""
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2027-01-10T10:30:00+00:00").astimezone(tz)
    monkeypatch.setattr(dl, "datetime", Fixed)
    assert dl.today_for("Pacific/Kiritimati") == date(2027, 1, 11)
    assert dl.today_for("Pacific/Pago_Pago") == date(2027, 1, 9)
    assert dl.today_for("Europe/Rome") == date(2027, 1, 10)


def test_missing_and_outdated_dates_are_reported_without_a_date(world):
    save(world["student"], program=world["it"]["program"])
    save(world["student"], scholarship=world["scholarship"])
    old = program_deadline(world, days(20), record_status=DeadlineStatus.OUTDATED)
    missing, outdated = dl.unrecorded(world["student"], items(world), today=TODAY)
    assert {(kind, t.name) for kind, t in missing} == {("program", "Data Science Italy"), ("scholarship", "Merit Grant")}
    assert [(s, r.id) for s, r in outdated] == [("program", old.id)]
    old.record_status = DeadlineStatus.ACTIVE
    db.session.commit()
    missing, outdated = dl.unrecorded(world["student"], items(world), today=TODAY)
    assert [kind for kind, _ in missing] == ["scholarship"] and outdated == []


def test_a_verification_gets_stale(world):
    d = program_deadline(world, days(1), last_verified=date.today() - timedelta(days=STALE_AFTER_DAYS))
    assert not d.is_stale
    d.last_verified -= timedelta(days=1)
    assert d.is_stale


def test_the_list_needs_a_fixed_number_of_queries(world):
    from sqlalchemy import event
    student = world["student"]

    def count():
        db.session.expire_all()
        seen = []
        listener = lambda *args: seen.append(args[2])  # noqa: E731
        event.listen(db.engine, "before_cursor_execute", listener)
        for i in dl.student_items(student, TODAY):
            assert i.context is not None
        event.remove(db.engine, "before_cursor_execute", listener)
        return len(seen)

    save(student, program=world["it"]["program"])
    program_deadline(world, days(3))
    task(student, days(4), related=("program", world["it"]["program"].id))
    first = count()
    save(student, program=world["de"]["program"])
    for n in range(6):
        program_deadline(world, days(10 + n), code="de")
        task(student, days(5 + n), related=("program", world["de"]["program"].id))
    assert count() <= first


# ---------------------------------------------------------------------------
# Filters and calendar
# ---------------------------------------------------------------------------
@pytest.fixture
def mixed(world):
    s = world["student"]
    save(s, program=world["it"]["program"])
    save(s, program=world["de"]["program"])
    save(s, scholarship=world["scholarship"])
    program_deadline(world, days(5))
    program_deadline(world, days(40), code="de", intake="April 2028")
    verified(ScholarshipDeadline(scholarship_id=world["scholarship"].id, round_label="2027", deadline=days(5)))
    task(s, days(-1))
    return world


@pytest.mark.parametrize("name,pick,expected", [
    ("country", lambda w: w["it"]["country"].id, {"program", "scholarship"}),
    ("university", lambda w: w["de"]["uni"].id, {"program"}),
    ("program", lambda w: w["it"]["program"].id, {"program"}),
    ("scholarship", lambda w: w["scholarship"].id, {"scholarship"}),
    ("intake", lambda w: "April 2028", {"program"}),
    ("type", lambda w: "scholarship", {"scholarship"}),
    ("status", lambda w: "overdue", {"task"}),
])
def test_each_filter(mixed, name, pick, expected):
    rows = items(mixed)
    chosen = dl.read_filters({name: str(pick(mixed))}, dl.options(rows))
    assert chosen[name] == pick(mixed)
    assert {i.source for i in dl.apply_filters(rows, chosen)} == expected


def test_filters_combine_and_ignore_unknown_values(mixed):
    rows = items(mixed)
    choices = dl.options(rows)
    both = dl.read_filters({"country": str(mixed["it"]["country"].id), "status": "soon", "type": "program"}, choices)
    assert [i.source for i in dl.apply_filters(rows, both)] == ["program"]
    bad = dl.read_filters({"country": "999", "status": "<script>", "intake": "' OR 1=1", "program": "x"}, choices)
    assert not any(bad.values()) and dl.apply_filters(rows, bad) == rows


def test_counts_and_groups(mixed):
    rows = items(mixed)
    assert dl.counts(rows) == {"overdue": 1, "today": 0, "soon": 2, "upcoming": 1, "completed": 0, "passed": 0}
    assert [key for key, _, _ in dl.grouped(rows)] == ["overdue", "soon", "upcoming"]


def test_month_calendar_data(mixed):
    cal = dl.calendar_data(items(mixed), "month", date(2027, 1, 20), TODAY)
    assert cal["label"] == "January 2027" and all(len(week) == 7 for week in cal["weeks"])
    assert cal["weeks"][0][0]["date"] == date(2026, 12, 28) and not cal["weeks"][0][0]["in_period"]
    cells = {d["date"]: d for week in cal["weeks"] for d in week}
    assert cells[TODAY]["is_today"] and sum(d["is_today"] for d in cells.values()) == 1
    assert len(cells[days(5)]["items"]) == 2 and len(cells[days(-1)]["items"]) == 1
    assert len(cal["items"]) == 3                                     # the February date is not in this month
    assert (cal["previous"].month, cal["next"].month) == (12, 2)


def test_week_calendar_data(mixed):
    cal = dl.calendar_data(items(mixed), "week", days(5), TODAY)
    assert len(cal["weeks"]) == 1 and cal["first"].weekday() == 0 and cal["last"] - cal["first"] == timedelta(days=6)
    assert len(cal["items"]) == 2
    assert cal["next"] - cal["first"] == timedelta(days=7) and cal["first"] - cal["previous"] == timedelta(days=7)


def test_calendar_handles_year_ends_and_leap_years():
    assert dl.calendar_data([], "month", date(2027, 12, 31), TODAY)["next"] == date(2028, 1, 1)
    assert dl.calendar_data([], "month", date(2028, 2, 10), TODAY)["last"] == date(2028, 2, 29)


@pytest.mark.parametrize("text,expected", [
    ("2027-02-03", date(2027, 2, 3)), ("2027-02", date(2027, 2, 1)), ("2027-02-30", None), ("0001-01-01", None),
    ("9999-12-31", None), ("tomorrow", None), ("", None), (None, None)])
def test_calendar_date_input_is_validated(text, expected):
    assert dl.parse_day(text) == expected


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------
def run(today):
    return [title for _, title in reminders.send_reminders(today)]


def test_reminders_are_sent_once_at_each_interval(world):
    save(world["student"], program=world["it"]["program"])
    program_deadline(world, days(40))
    sent = {}
    for n in range(0, 43):
        for title in run(days(n)):
            sent[40 - n] = title
        assert run(days(n)) == []                                     # a second run on the same day
    assert sorted(sent, reverse=True) == [30, 14, 7, 3, 1, 0]
    assert sent[7] == "Application deadline in 7 days: Data Science Italy"
    assert sent[1] == "Application deadline tomorrow: Data Science Italy"
    assert Notification.query.filter_by(user_id=world["student"].id).count() == 6 == ReminderLog.query.count()
    assert Notification.query.filter_by(user_id=world["other"].id).count() == 0


def test_a_missed_run_is_caught_up_with_one_reminder(world):
    save(world["student"], program=world["it"]["program"])
    program_deadline(world, days(40))
    assert run(days(34)) == ["Application deadline in 6 days: Data Science Italy"]    # 30, 14 and 7 were missed
    assert run(days(35)) == [] and run(days(36)) == []
    assert run(days(37)) == ["Application deadline in 3 days: Data Science Italy"]


def test_reminder_body_names_the_source_check_and_link(world):
    save(world["student"], program=world["it"]["program"])
    d = program_deadline(world, days(7), timezone="Europe/Rome")
    run(TODAY)
    n = Notification.query.one()
    assert n.category == "deadline" and n.link == f"/student/deadlines/item/program/{d.id}"
    assert "17 Jan 2027 (Europe/Rome)" in n.body and "Last verified 01 Dec 2026" in n.body
    assert "Confirm the date on the official page" in n.body


def test_no_reminder_for_unverified_outdated_or_disabled_dates(world):
    save(world["student"], program=world["it"]["program"])
    db.session.add(ProgramDeadline(program_id=world["it"]["program"].id, intake="Demo", deadline=days(3)))
    for status in (DeadlineStatus.OUTDATED, DeadlineStatus.INACTIVE):
        program_deadline(world, days(3), record_status=status)
    assert run(TODAY) == []


def test_following_something_new_does_not_send_old_intervals(world):
    program_deadline(world, days(10))
    save(world["student"], program=world["it"]["program"], when=datetime(2027, 1, 10, 12))
    assert run(TODAY) == []                                           # "14 days before" was before it was saved
    assert run(days(3)) == ["Application deadline in 7 days: Data Science Italy"]


def test_a_changed_official_date_starts_its_reminders_again(world):
    save(world["student"], program=world["it"]["program"])
    d = program_deadline(world, days(3))
    assert len(run(TODAY)) == 1
    d.deadline = days(14)
    db.session.commit()
    assert run(TODAY) == ["Application deadline in 14 days: Data Science Italy"]


def test_students_choose_their_intervals(world):
    student = world["student"]
    student.student_profile.reminder_days = "7"
    task(student, days(14))
    db.session.commit()
    assert run(TODAY) == []
    assert run(days(7)) == ["Task due in 7 days: Order transcripts"]
    assert run(days(13)) == [] and run(days(14)) == []


def test_one_reminder_can_have_its_own_intervals_and_reminders_can_be_off(world):
    student = world["student"]
    student.student_profile.reminder_days = ""
    task(student, days(3), title="Quiet")
    task(student, days(3), title="Loud", reminder_days="3")
    assert run(TODAY) == ["Task due in 3 days: Loud"]
    assert run(days(10)) == ["Task overdue: Loud"]


def test_one_overdue_notice_per_task(world):
    task(world["student"], days(-1))
    assert run(TODAY) == ["Task overdue: Order transcripts"]
    assert run(days(1)) == [] and run(days(30)) == []


def test_finished_or_submitted_work_gets_no_reminder(world):
    done = task(world["student"], days(1))
    task_service.set_status(done, world["student"], TaskStatus.DONE)
    track(world["student"], world["it"]["program"], ApplicationStatus.SUBMITTED, target=days(1))
    program_deadline(world, days(1))
    db.session.commit()
    assert not [t for t in run(TODAY) if not t.startswith("Appointment")]


def test_target_date_reminder_keeps_its_wording_and_advice(world):
    track(world["student"], world["it"]["program"], target=days(7))
    assert run(TODAY) == ["Target date in 7 days: Data Science Italy"]
    assert Notification.query.one().body == "Check the official deadline on the program page as well."


def test_opening_the_page_and_the_daily_run_share_one_record(world):
    task(world["student"], days(1))
    assert reminders.deliver_for(world["student"], TODAY) == ["Task due tomorrow: Order transcripts"]
    assert reminders.deliver_for(world["student"], TODAY) == [] and run(TODAY) == []


def test_the_database_refuses_a_duplicate_reminder(world):
    def row():
        return ReminderLog(user_id=world["student"].id, item_key="task-1", due_date=TODAY, days_before=1, title="x")
    db.session.add(row())
    db.session.commit()
    db.session.add(row())
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_a_simultaneous_run_sends_nothing_twice(world, monkeypatch):
    """Another process sends the same reminder between this run's check and its commit."""
    t = task(world["student"], days(1))
    student_id, key, due = world["student"].id, f"task-{t.id}", t.due_date
    real = reminders._message

    def racing(item, today):
        with db.engine.begin() as other:
            other.execute(ReminderLog.__table__.insert().values(
                user_id=student_id, item_key=key, due_date=due, days_before=1, title="other process", sent_at=LONG_AGO))
        return real(item, today)
    if db.engine.url.database in (None, "", ":memory:"):
        # One shared in-memory connection: insert the competing row in the same transaction instead.
        def racing(item, today):  # noqa: F811
            db.session.execute(ReminderLog.__table__.insert().values(
                user_id=student_id, item_key=key, due_date=due, days_before=1, title="other process", sent_at=LONG_AGO))
            return real(item, today)
    monkeypatch.setattr(reminders, "_message", racing)
    assert run(TODAY) == []
    assert Notification.query.count() == 0


def test_deleting_a_task_clears_its_log_because_ids_are_reused(world):
    student = world["student"]
    first = task(student, days(1))
    first_id = first.id
    assert len(run(TODAY)) == 1
    task_service.delete(first, student)
    db.session.commit()
    assert ReminderLog.query.count() == 0
    again = task(student, days(1), title="New one")
    assert again.id == first_id and run(TODAY) == ["Task due tomorrow: New one"]


def test_inactive_accounts_get_no_reminders(world):
    task(world["student"], days(1))
    world["student"].is_active_account = False
    db.session.commit()
    assert run(TODAY) == []


def test_interval_text_is_parsed_strictly():
    assert reminders.parse_days(None) is None and reminders.parse_days("") == ()
    assert reminders.parse_days("7, 30,abc,999,-1") == (30, 7)
    assert reminders.format_days([1, 30]) == "30,1" and reminders.format_days([]) == ""


def test_planned_reminders_for_display(world):
    save(world["student"], program=world["it"]["program"])
    program_deadline(world, days(10))
    item, = items(world)
    assert reminders.schedule(item, reminders.DEFAULT_DAYS, TODAY) == [(days(3), 7), (days(7), 3), (days(9), 1),
                                                                      (days(10), 0)]


# ---------------------------------------------------------------------------
# Preparation timeline
# ---------------------------------------------------------------------------
def plan_for(world, record, source="program"):
    return timeline.build(world["student"], dl.find_item(world["student"], source, record.id, TODAY))


def test_timeline_dates_come_from_the_official_deadline(world):
    save(world["student"], program=world["it"]["program"])
    due = days(200)
    plan = plan_for(world, program_deadline(world, due))
    dates = {s.step.key: s.date for s in plan.suggestions}
    assert dates == {"documents": due - timedelta(days=90), "language": due - timedelta(days=75),
                     "scholarships": due - timedelta(days=70), "references": due - timedelta(days=60),
                     "form": due - timedelta(days=21), "submit": due - timedelta(days=7),
                     "visa": due + timedelta(days=30)}
    assert not plan.compressed and all(s.anchor == due for s in plan.suggestions)


@pytest.mark.parametrize("left", [0, 1, 2, 5, 20, 45, 89])
def test_a_short_timeline_stays_between_today_and_the_deadline_in_order(world, left):
    save(world["student"], program=world["it"]["program"])
    plan = plan_for(world, program_deadline(world, days(left)))
    before = [s for s in plan.suggestions if s.step.days > 0]
    assert plan.compressed and all(TODAY <= s.date <= days(left) for s in before)
    assert [s.date for s in before] == sorted(s.date for s in before)


def test_scholarship_timeline_leaves_out_steps_that_do_not_apply(world):
    save(world["student"], scholarship=world["scholarship"])
    d = verified(ScholarshipDeadline(scholarship_id=world["scholarship"].id, round_label="2027", deadline=days(120)))
    assert {s.step.key for s in plan_for(world, d, "scholarship").suggestions} == {"documents", "references", "form",
                                                                                   "submit"}


def test_no_timeline_without_a_current_verified_application_deadline(world):
    save(world["student"], program=world["it"]["program"])
    assert plan_for(world, program_deadline(world, days(-1))) is None
    assert plan_for(world, program_deadline(world, days(50), kind="intake")) is None
    assert plan_for(world, program_deadline(world, days(50), record_status=DeadlineStatus.OUTDATED)) is None
    demo = ProgramDeadline(program_id=world["it"]["program"].id, intake="Demo", deadline=days(50))
    db.session.add(demo)
    db.session.commit()
    assert dl.find_item(world["student"], "program", demo.id, TODAY) is None
    assert timeline.build(world["student"], None) is None


def test_steps_become_labelled_tasks_once(world):
    student = world["student"]
    save(student, program=world["it"]["program"])
    d = program_deadline(world, days(200))
    assert timeline.add_steps(student, plan_for(world, d), {"documents", "submit", "made-up"}) == 2
    db.session.commit()
    assert timeline.add_steps(student, plan_for(world, d), {"documents", "submit"}) == 0
    tasks = Task.query.filter_by(student_id=student.id).order_by(Task.due_date).all()
    assert [t.title for t in tasks] == ["Prepare academic documents: Data Science Italy",
                                        "Submit the application: Data Science Italy"]
    assert all(t.anchor_date == days(200) and t.program_id == world["it"]["program"].id for t in tasks)
    item = next(i for i in items(world) if i.source == "task")
    assert (item.nature, item.nature_label, item.category) == ("recommended", "Recommended date", "document")
    assert timeline.planned_keys(student) == {f"program-{d.id}"} and timeline.planned_keys(world["other"]) == set()


def test_a_changed_deadline_is_noticed_and_updates_unfinished_steps_only(world):
    student = world["student"]
    save(student, program=world["it"]["program"])
    d = program_deadline(world, days(200))
    timeline.add_steps(student, plan_for(world, d), {"documents", "form", "submit"})
    db.session.commit()
    by_key = {t.source_key.split(":")[2]: t for t in Task.query.all()}
    task_service.set_status(by_key["documents"], student, TaskStatus.DONE)
    task_service.update(by_key["form"], student, {"due_date": days(100)})          # the student's own choice
    d.deadline = days(220)
    db.session.commit()
    plan = plan_for(world, d)
    assert [s.step.key for s in plan.outdated] == ["submit"] and timeline.update_dates(student, plan) == 1
    db.session.commit()
    assert by_key["submit"].due_date == days(213) and by_key["submit"].anchor_date == days(220)
    assert by_key["form"].due_date == days(100) and by_key["form"].anchor_date is None
    assert by_key["documents"].due_date == days(110)
    assert plan_for(world, d).outdated == []


def test_next_deadline_never_invents_one(world):
    program = world["it"]["program"]
    today = date.today()
    assert timeline.next_deadline("program", program) is None
    db.session.add(ProgramDeadline(program_id=program.id, intake="Demo", deadline=today + timedelta(days=5)))
    program_deadline(world, today - timedelta(days=5))
    assert timeline.next_deadline("program", program) is None
    real = program_deadline(world, today + timedelta(days=50))
    assert timeline.next_deadline("program", program).id == real.id
