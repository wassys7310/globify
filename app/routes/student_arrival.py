"""Arrival & Student Life pages of the student workspace (same blueprint, so the student role is already required).

Every plan, task, flight, accommodation option, link and contact is looked up together with its owner: somebody else's
id gives a 404, exactly like an id that does not exist."""
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms.arrival import ContactForm, FlightForm, LinkForm, NewTaskForm, PlanForm, StartForm, StayForm, TaskForm
from app.models import (ArrivalAirport, ArrivalChecklist, ArrivalContact, ArrivalFlight, ArrivalGuide, ArrivalLink,
                        ArrivalPlan, ArrivalStay, Country, University)
from app.models.arrival import GUIDE_TOPICS
from app.models.deadline import DeadlineStatus
from app.routes.student import _back, bp
from app.routes.student_visa import _by_arg, _save
from app.services import arrival as arrival_service, catalog, preparation
from app.services.arrival import ArrivalError

# Topics with the standard page. Airport, accommodation and emergency have pages of their own.
PLAIN_TOPICS = ("official", "transport", "connectivity", "banking", "health", "daily", "work", "community")
CHECKLISTS = {"before": (ArrivalChecklist.BEFORE,), "arrival": (ArrivalChecklist.ARRIVAL,),
              "setup": (ArrivalChecklist.SETUP, ArrivalChecklist.MONTH)}
LIST_TABS = {"before": "Before you travel", "arrival": "On arrival", "setup": "Local setup"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _own_plan(plan_id):
    return ArrivalPlan.query.filter_by(id=plan_id, student_id=current_user.id).first_or_404()


def _own_row(rows, row_id):
    return next((row for row in rows if row.id == row_id), None) or abort(404)


def _entry_or_404(plan, key):
    return arrival_service.entry_of(plan, key) or abort(404)


def _first_error(form):
    return next((errors[0] for errors in form.errors.values() if errors), "Check the form.")


def _refused(exc):
    db.session.rollback()
    flash(str(exc), "warning")


def _common(plan, tab):
    return {"plan": plan, "plans": arrival_service.plans_of(current_user), "tab": tab, "topics": GUIDE_TOPICS,
            "plain_topics": PLAIN_TOPICS}


def _list_progress(entries):
    return [(key, label, arrival_service.progress(entries, *CHECKLISTS[key])) for key, label in LIST_TABS.items()]


# ---------------------------------------------------------------------------
# Dashboard and plan
# ---------------------------------------------------------------------------
def _start_form():
    form = StartForm()
    countries = Country.query.order_by(Country.name).all()
    form.country.choices = [("", "Choose a destination")] + [(c.id, c.name) for c in countries]
    return form


@bp.route("/arrival")
def arrival():
    plans = arrival_service.plans_of(current_user)
    wanted = request.args.get("plan")
    if wanted:
        plan = next((p for p in plans if str(p.id) == wanted), None) or abort(404)
    else:
        plan = plans[0] if plans else None
    if plan is None or request.args.get("new"):
        return render_template("student/arrival/start.html", plans=plans, form=_start_form(),
                               suggestions=arrival_service.suggestions(current_user))
    case = arrival_service.visa_case_of(current_user, plan.country_id)
    entries = arrival_service.entries_of(plan, case)
    return render_template(
        "student/arrival/index.html", **_common(plan, "arrival"), case=case, lists=_list_progress(entries),
        path=preparation.path(case, plan, arrival_entries=entries),
        overall=arrival_service.progress(entries), upcoming=arrival_service.upcoming(entries),
        planner=arrival_service.planner(entries), days=arrival_service.days_until(plan),
        accommodation=arrival_service.accommodation_status(plan), warnings=arrival_service.warnings(plan, case),
        money=arrival_service.money_for(plan.country, current_user),
        numbers=arrival_service.emergency_numbers(
            arrival_service.topic_page("emergency", arrival_service.context_of(plan))))


@bp.route("/arrival/plans", methods=["POST"])
def arrival_plan_new():
    form = _start_form()
    if not form.validate_on_submit():
        flash(_first_error(form), "danger")
        return redirect(url_for("student.arrival", new=1))
    country = db.session.get(Country, form.country.data)
    existing = ArrivalPlan.query.filter_by(student_id=current_user.id, country_id=country.id).first()
    if existing:
        flash(f"You already have an arrival plan for {country.name_in_sentence}.", "info")
        return redirect(url_for("student.arrival", plan=existing.id))
    raw = request.form.get("university", "")             # sent by the suggestions on the start page
    university = db.session.get(University, int(raw)) if raw.isascii() and raw.isdigit() and len(raw) < 10 else None
    try:
        plan = arrival_service.create_plan(current_user, country, university, form.arrival_date.data)
    except (ArrivalError, IntegrityError) as exc:
        _refused(exc if isinstance(exc, ArrivalError) else "You already have an arrival plan for this destination.")
        return redirect(url_for("student.arrival"))
    plan_id = plan.id
    _save(f"Arrival plan for {country.name_in_sentence} created. Add your university, city and airport.")
    return redirect(url_for("student.arrival_plan", plan_id=plan_id))


def _plan_form(plan, values):
    form = PlanForm(data=values)
    universities = University.query.filter_by(country_id=plan.country_id).order_by(University.name).all()
    airports = arrival_service.airports_of(plan.country)
    if plan.airport is not None and plan.airport not in airports:      # unpublished later: the student's choice stays
        airports.append(plan.airport)
    form.university.choices = [("", "Not chosen yet")] + [(u.id, f"{u.name}, {u.city}") for u in universities]
    form.airport.choices = [("", "Not chosen yet")] + [(a.id, f"{a.label}, {a.city}") for a in airports]
    return form, sorted({u.city for u in universities if u.city}), airports


@bp.route("/arrival/<int:plan_id>/details", methods=["GET", "POST"])
def arrival_plan(plan_id):
    plan = _own_plan(plan_id)
    form, cities, airports = _plan_form(plan, {
        "university": plan.university_id, "airport": plan.airport_id, "city": plan.city, "notes": plan.notes,
        "arrival_date": plan.arrival_date, "arrival_time": plan.arrival_time})
    if form.validate_on_submit():
        university = db.session.get(University, form.university.data) if form.university.data else None
        airport = db.session.get(ArrivalAirport, form.airport.data) if form.airport.data else None
        arrival_service.update_plan(plan, university, airport, form.city.data, form.arrival_date.data,
                                    form.arrival_time.data, form.notes.data)
        _save("Arrival plan updated.")
        return redirect(url_for("student.arrival", plan=plan_id))
    return render_template("student/arrival/plan.html", **_common(plan, "arrival_plan"), form=form, cities=cities,
                           airports=airports), 400 if request.method == "POST" else 200


@bp.route("/arrival/<int:plan_id>/delete", methods=["POST"])
def arrival_plan_delete(plan_id):
    plan = _own_plan(plan_id)
    name = plan.country.name_in_sentence
    arrival_service.delete_plan(plan, current_user)
    _save(f"Deleted your arrival plan for {name}.")
    return redirect(url_for("student.arrival"))


# ---------------------------------------------------------------------------
# Checklists and the first 30 days
# ---------------------------------------------------------------------------
@bp.route("/arrival/<int:plan_id>/checklist")
def arrival_checklist(plan_id):
    plan = _own_plan(plan_id)
    show = request.args.get("show", "before")
    show = "setup" if show == ArrivalChecklist.MONTH else catalog.pick(show, CHECKLISTS, "before")
    entries = arrival_service.entries_of(plan)
    rows = [e for e in entries if e.checklist in CHECKLISTS[show]]
    if show == "before":
        groups = [(label, [e for e in rows if (e.group or "personal") == key])
                  for key, label in ArrivalChecklist.GROUPS.items()]
    else:
        groups = [(ArrivalChecklist.LISTS[key], [e for e in rows if e.checklist == key]) for key in CHECKLISTS[show]]
    return render_template(
        "student/arrival/checklist.html", **_common(plan, "arrival_checklist"), show=show,
        lists=_list_progress(entries), overall=arrival_service.progress(entries), progress=arrival_service.progress(rows),
        groups=[(label, [e for e in part if not e.is_hidden]) for label, part in groups],
        hidden=[e for e in rows if e.is_hidden], periods=arrival_service.PERIODS,
        form=NewTaskForm(formdata=None, data={"checklist": CHECKLISTS[show][0]}))


@bp.route("/arrival/<int:plan_id>/first-30-days")
def arrival_planner(plan_id):
    plan = _own_plan(plan_id)
    rows = [e for e in arrival_service.entries_of(plan) if e.checklist in arrival_service.PLANNER_LISTS]
    return render_template(
        "student/arrival/planner.html", **_common(plan, "arrival_planner"), periods=arrival_service.PERIODS,
        planner=arrival_service.planner(rows), progress=arrival_service.progress(rows),
        hidden=[e for e in rows if e.is_hidden],
        form=NewTaskForm(formdata=None, data={"checklist": ArrivalChecklist.MONTH}))


def _after_task(plan, checklist, anchor=None):
    """Back to the planner when the form came from there, else to the checklist of the task."""
    if request.form.get("from") == "planner":
        return redirect(url_for("student.arrival_planner", plan_id=plan.id, _anchor=anchor))
    if request.form.get("next"):
        return _back("student.arrival")
    return redirect(url_for("student.arrival_checklist", plan_id=plan.id, show=checklist, _anchor=anchor))


@bp.route("/arrival/<int:plan_id>/tasks/<key>/status", methods=["POST"])
def arrival_task_status(plan_id, key):
    """Tick a task, take a tick back, hide a suggestion or bring it back."""
    plan = _own_plan(plan_id)
    entry = _entry_or_404(plan, key)
    title, checklist = entry.title, entry.checklist
    action = request.form.get("action")
    if action not in ("done", "open", "hide", "show"):
        abort(400)
    try:
        if action in ("done", "open"):
            arrival_service.set_done(entry, action == "done")
        else:
            arrival_service.set_hidden(entry, action == "hide")
    except ArrivalError as exc:
        _refused(exc)
    else:
        _save({"done": f"Done: {title}", "open": f"Open again: {title}",
               "hide": f"Removed from your list: {title}. You can bring it back at the end of the page.",
               "show": f"Back on your list: {title}"}[action])
    return _after_task(plan, checklist, key)


@bp.route("/arrival/<int:plan_id>/tasks/<key>/edit", methods=["POST"])
def arrival_task_edit(plan_id, key):
    plan = _own_plan(plan_id)
    entry = _entry_or_404(plan, key)
    title, checklist = entry.title, entry.checklist
    form = TaskForm()
    if form.validate_on_submit():
        try:
            arrival_service.edit_task(entry, form.notes.data, form.due_date.data, form.period.data)
        except ArrivalError as exc:
            _refused(exc)
        else:
            _save(f"Saved: {title}")
    else:
        flash(_first_error(form), "danger")
    return _after_task(plan, checklist, key)


@bp.route("/arrival/<int:plan_id>/tasks/<key>/delete", methods=["POST"])
def arrival_task_delete(plan_id, key):
    plan = _own_plan(plan_id)
    entry = _entry_or_404(plan, key)
    if not entry.is_personal:                    # suggestions are hidden, never deleted
        abort(400)
    title, checklist = entry.title, entry.checklist
    plan.tasks.remove(entry.row)
    _save(f"Deleted: {title}")
    return _after_task(plan, checklist)


@bp.route("/arrival/<int:plan_id>/tasks", methods=["POST"])
def arrival_task_add(plan_id):
    plan = _own_plan(plan_id)
    form = NewTaskForm()
    if form.validate_on_submit():
        try:
            arrival_service.add_task(plan, form.title.data, form.checklist.data, form.group.data, form.due_date.data,
                                     form.notes.data, form.period.data)
        except ArrivalError as exc:
            _refused(exc)
        else:
            _save("Task added.")
    else:
        flash(_first_error(form), "danger")
    return _after_task(plan, request.form.get("checklist"))


# ---------------------------------------------------------------------------
# Flights and the airport guide
# ---------------------------------------------------------------------------
@bp.route("/arrival/<int:plan_id>/travel")
def arrival_travel(plan_id):
    plan = _own_plan(plan_id)
    context = arrival_service.context_of(plan)
    return render_template(
        "student/arrival/travel.html", **_common(plan, "arrival_travel"), context=context,
        topic=arrival_service.topic_page("airport", context), form=LinkForm(formdata=None),
        to_city=arrival_service.topic_page("transport", context).section("airport_city"),
        airports=arrival_service.airports_of(plan.country))


def _edit_row(plan, row, form, rows, limit, what, template, endpoint, tab):
    """Create or change a flight or an accommodation option with one form."""
    plan_id, is_new = plan.id, row.id is None
    if form.validate_on_submit():
        try:
            if is_new:
                arrival_service.add_row(rows, limit, what, row)
            for name, value in form.values().items():
                setattr(row, name, value)
        except ArrivalError as exc:
            _refused(exc)
        else:
            _save("Saved." if is_new else "Changes saved.")
        return redirect(url_for(endpoint, plan_id=plan_id))
    return render_template(template, **_common(plan, tab), form=form, row=None if is_new else row), \
        400 if request.method == "POST" else 200


def _flight_page(plan, row, form):
    return _edit_row(plan, row, form, plan.flights, arrival_service.MAX_FLIGHTS, "flights",
                     "student/arrival/flight.html", "student.arrival_travel", "arrival_travel")


@bp.route("/arrival/<int:plan_id>/flights/new", methods=["GET", "POST"])
def arrival_flight_new(plan_id):
    plan = _own_plan(plan_id)
    last = plan.flights[-1] if plan.flights else None
    return _flight_page(plan, ArrivalFlight(), FlightForm(data={
        "status": ArrivalFlight.PLANNED, "from_airport": last.to_airport if last else None,
        "to_airport": plan.airport.label if plan.airport and not last else None}))


@bp.route("/arrival/<int:plan_id>/flights/<int:row_id>", methods=["GET", "POST"])
def arrival_flight_edit(plan_id, row_id):
    plan = _own_plan(plan_id)
    row = _own_row(plan.flights, row_id)
    return _flight_page(plan, row, FlightForm(obj=row))


# ---------------------------------------------------------------------------
# Accommodation
# ---------------------------------------------------------------------------
@bp.route("/arrival/<int:plan_id>/accommodation")
def arrival_accommodation(plan_id):
    plan = _own_plan(plan_id)
    context = arrival_service.context_of(plan)
    money = arrival_service.money_for(plan.country, current_user)
    return render_template(
        "student/arrival/accommodation.html", **_common(plan, "arrival_accommodation"), context=context, money=money,
        topic=arrival_service.topic_page("accommodation", context), form=LinkForm(formdata=None),
        status=arrival_service.accommodation_status(plan),
        shares={s.id: arrival_service.share_of_budget(s, money) for s in plan.stays})


def _stay_page(plan, row, form):
    return _edit_row(plan, row, form, plan.stays, arrival_service.MAX_STAYS, "accommodation options",
                     "student/arrival/stay.html", "student.arrival_accommodation", "arrival_accommodation")


@bp.route("/arrival/<int:plan_id>/accommodation/new", methods=["GET", "POST"])
def arrival_stay_new(plan_id):
    plan = _own_plan(plan_id)
    return _stay_page(plan, ArrivalStay(), StayForm(data={
        "kind": "university", "status": ArrivalStay.RESEARCHING, "move_in": plan.expected_on,
        "currency": plan.country.currency, "period": "month"}))


@bp.route("/arrival/<int:plan_id>/accommodation/<int:row_id>", methods=["GET", "POST"])
def arrival_stay_edit(plan_id, row_id):
    plan = _own_plan(plan_id)
    row = _own_row(plan.stays, row_id)
    return _stay_page(plan, row, StayForm(data={**{name: getattr(row, name) for name in StayForm.FIELDS},
                                                "checks": row.check_list}))


# ---------------------------------------------------------------------------
# Living guide: official steps, transport, SIM, banking, health, daily life, work, community
# ---------------------------------------------------------------------------
@bp.route("/arrival/<int:plan_id>/guide/<key>")
def arrival_guide(plan_id, key):
    plan = _own_plan(plan_id)
    if key not in PLAIN_TOPICS:
        abort(404)
    context = arrival_service.context_of(plan)
    return render_template(
        "student/arrival/guide.html", **_common(plan, "arrival_guide"), context=context, form=LinkForm(formdata=None),
        topic=arrival_service.topic_page(key, context),
        money=arrival_service.money_for(plan.country, current_user) if key in ("banking", "daily") else None)


# ---------------------------------------------------------------------------
# Emergency center: also works without a plan
# ---------------------------------------------------------------------------
@bp.route("/arrival/emergency")
def arrival_emergency():
    plans = arrival_service.plans_of(current_user)
    wanted = request.args.get("plan")
    if wanted:
        plan = next((p for p in plans if str(p.id) == wanted), None) or abort(404)
        country = plan.country
    elif "country" in request.args:
        country = _by_arg(Country, "country")
        plan = next((p for p in plans if country is not None and p.country_id == country.id), None)
    else:
        plan = plans[0] if plans else None
        country = plan.country if plan else None
    topic = None
    if country is not None:
        topic = arrival_service.topic_page("emergency", arrival_service.context_of(plan) if plan
                                           else arrival_service.context_for(current_user, country))
    recorded = {cid for (cid,) in db.session.query(ArrivalGuide.country_id).filter(
        ArrivalGuide.section.startswith("emergency."), ArrivalGuide.record_status == DeadlineStatus.ACTIVE).distinct()}
    countries = Country.query.order_by(Country.name).all()
    return render_template(
        "student/arrival/emergency.html", **_common(plan, "arrival_emergency"), topic=topic, country=country,
        recorded=[c for c in countries if c.id in recorded], others=[c for c in countries if c.id not in recorded],
        numbers=arrival_service.emergency_numbers(topic) if topic else [], form=ContactForm(formdata=None))


# ---------------------------------------------------------------------------
# Saved links and contacts
# ---------------------------------------------------------------------------
def _topic_url(plan, key, anchor=None):
    endpoint = {"airport": "student.arrival_travel", "accommodation": "student.arrival_accommodation"}.get(key)
    if endpoint:
        return url_for(endpoint, plan_id=plan.id, _anchor=anchor)
    return url_for("student.arrival_guide", plan_id=plan.id, key=key, _anchor=anchor)


@bp.route("/arrival/<int:plan_id>/links/<key>", methods=["POST"])
def arrival_link_add(plan_id, key):
    plan = _own_plan(plan_id)
    if key not in (*PLAIN_TOPICS, "airport", "accommodation"):
        abort(404)
    form = LinkForm()
    if not form.validate_on_submit():
        flash(_first_error(form), "danger")
    elif any(link.topic == key and link.url == form.url.data for link in plan.links):
        flash("You already saved this link here.", "info")
    else:
        try:
            arrival_service.add_row(plan.links, arrival_service.MAX_LINKS, "links", ArrivalLink(
                topic=key, title=form.title.data, url=form.url.data, notes=form.notes.data or None))
        except ArrivalError as exc:
            _refused(exc)
        else:
            _save("Link saved.")
    return redirect(_topic_url(plan, key, "saved"))


@bp.route("/arrival/<int:plan_id>/contacts", methods=["POST"])
def arrival_contact_add(plan_id):
    plan = _own_plan(plan_id)
    form = ContactForm()
    if not form.validate_on_submit():
        flash(_first_error(form), "danger")
    else:
        try:
            arrival_service.add_row(plan.contacts, arrival_service.MAX_CONTACTS, "contacts", ArrivalContact(
                name=form.name.data, kind=form.kind.data, phone=form.phone.data or None, email=form.email.data or None,
                notes=form.notes.data or None))
        except ArrivalError as exc:
            _refused(exc)
        else:
            _save("Contact saved.")
    return redirect(url_for("student.arrival_emergency", plan=plan.id, _anchor="contacts"))


@bp.route("/arrival/<int:plan_id>/<any(flights, stays, links, contacts):kind>/<int:row_id>/delete", methods=["POST"])
def arrival_row_delete(plan_id, kind, row_id):
    plan = _own_plan(plan_id)
    rows = getattr(plan, kind)
    row = _own_row(rows, row_id)
    if kind == "flights":
        target = url_for("student.arrival_travel", plan_id=plan.id)
    elif kind == "stays":
        target = url_for("student.arrival_accommodation", plan_id=plan.id)
    elif kind == "links":
        target = _topic_url(plan, row.topic, "saved")
    else:
        target = url_for("student.arrival_emergency", plan=plan.id, _anchor="contacts")
    rows.remove(row)
    _save("Deleted.")
    return redirect(target)
