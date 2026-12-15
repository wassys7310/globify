"""Student workspace. Every route here requires the student role (see restrict_blueprint)."""
from datetime import date, timedelta

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.forms.application import ApplicationCreateForm, ApplicationEditForm
from app.forms.budget import AwardForm
from app.forms.profile import TOTAL_STEPS, WIZARD_STEPS
from app.forms.workspace import (AppointmentCancelForm, AppointmentMoveForm, AppointmentRequestForm,
                                 DocumentRenameForm, DocumentReplaceForm, DocumentUploadForm, TaskForm)
from app.models import (BudgetPlan, ScholarshipAward, ScholarshipRequirement, ShortlistItem, Application, ApplicationStatus, Appointment, AppointmentStatus, Country, Document,
                        ExpertProfile, NotificationCategory, Program, Role, Scholarship, StudentProfile, Task,
                        TaskStatus, University, User, utcnow)
from app.roadmap import ROADMAP_STEPS
from app.routes import _messaging
from app.services import applications as app_service
from app.services import appointments as appt_service
from app.services import budget as budget_service, exchange
from app.services import documents as doc_service
from app.services import tasks as task_service
from app.services import catalog, compare as compare_service, roadmap as roadmap_service
from app.services import shortlist as shortlist_service
from app.services import program_hub, scholarship_hub
from app.services import deadlines as deadline_service, timeline as timeline_service
from app.services import requirements as req_service
from app.services import command_center
from app.services.audit import log_action
from app.services.notification_service import notify
from app.services.profile_wizard import build_form, save_form
from app.utils.choices import COUNTRY_SUGGESTIONS
from app.utils.decorators import restrict_blueprint
from app.utils.security import is_safe_redirect_url

bp = Blueprint("student", __name__)
restrict_blueprint(bp, Role.STUDENT)


def _profile():
    """Return the student's profile, creating an empty one if it is missing."""
    profile = current_user.student_profile
    if profile is None:
        profile = StudentProfile(user_id=current_user.id)
        db.session.add(profile)
        db.session.commit()
    return profile


def _profile_to_read():
    """The student's profile for read-only pages. A missing one is shown as empty and is not saved."""
    return current_user.student_profile or StudentProfile(user_id=current_user.id)


def _wants_json():
    return request.is_json or request.accept_mimetypes.best == "application/json"


def _back(default_endpoint, **kwargs):
    target = request.form.get("next") or request.args.get("next")
    return redirect(target if is_safe_redirect_url(target) else url_for(default_endpoint, **kwargs))


def _own_application(application_id):
    """404 (not 403) for other students' applications, so ids cannot be probed."""
    return Application.query.filter_by(id=application_id, student_id=current_user.id).first_or_404()


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def _scholarship_panel(profile):
    """Scholarship summary for the dashboard: a few bounded queries, never one per scholarship."""
    saved_ids = [sid for (sid,) in db.session.query(ShortlistItem.scholarship_id).filter(
        ShortlistItem.student_id == current_user.id, ShortlistItem.item_type == "scholarship")]
    saved = (Scholarship.query.filter(Scholarship.id.in_(saved_ids)).options(joinedload(Scholarship.country))
             .order_by(Scholarship.name).limit(4).all()) if saved_ids else []
    kinds = {k for (k,) in db.session.query(ScholarshipRequirement.kind).filter(
        ScholarshipRequirement.scholarship_id.in_(saved_ids)).distinct()} if saved_ids else set()
    needs = {"gpa": (profile.gpa is None, "Add your grades"),
             "english": (not profile.english_test, "Add your English test"),
             "nationality": (not (profile.nationality or profile.country), "Add your nationality"),
             "work": (profile.work_experience_years is None, "Add your work experience")}
    missing = [label for kind, (is_missing, label) in needs.items() if kind in kinds and is_missing]
    recent_ids = [i for i in session.get("recent_scholarships", []) if isinstance(i, int)][:5]
    found = {s.id: s for s in Scholarship.query.filter(Scholarship.id.in_(recent_ids))} if recent_ids else {}
    return {
        "saved": saved, "saved_count": len(saved_ids),
        "deadlines": scholarship_hub.upcoming_deadlines(saved_ids),
        "matches": scholarship_hub.potential_matches(profile, exclude_ids=saved_ids, limit=3),
        "missing": missing,
        "recent": [found[i] for i in recent_ids if i in found],
    }


@bp.route("/dashboard")
def dashboard():
    """The Student Command Center (Phase 13): every module's state for this student, and what to do next."""
    profile = _profile_to_read()
    # Read-only: reminders are sent by the scheduled `flask send-reminders` command, not by opening this page.
    center = command_center.build(current_user, profile)
    tasks = (Task.query.filter(Task.student_id == current_user.id, Task.status != TaskStatus.DONE)
             .order_by(Task.due_date.is_(None), Task.due_date).limit(5).all())
    appointments = (Appointment.query.filter(Appointment.student_id == current_user.id,
                                             Appointment.status.in_(AppointmentStatus.UPCOMING),
                                             Appointment.scheduled_at >= utcnow())
                    .order_by(Appointment.scheduled_at).limit(3).all())
    return render_template(
        "student/dashboard.html", c=center, profile=profile, today=center.facts.today, tasks=tasks,
        appointments=appointments, scholarships=_scholarship_panel(profile),
        center=deadline_service.dashboard_summary(current_user), requirements=center.facts.report,
        doc_coverage=center.facts.coverage, doc_attention=len(center.facts.rejected_docs),
    )


@bp.route("/next-steps")
def next_steps():
    """Every recommended step, with a filter by priority."""
    center = command_center.build(current_user, _profile_to_read())
    chosen = request.args.get("priority")
    chosen = chosen if chosen in command_center.PRIORITIES else None
    steps = [s for s in center.steps if chosen is None or s.priority == chosen]
    return render_template("student/next_steps.html", c=center, steps=steps, chosen=chosen,
                           priorities=command_center.PRIORITIES)


@bp.route("/journey")
def journey():
    """The study-abroad journey timeline and progress figures, each with its evidence."""
    center = command_center.build(current_user, _profile_to_read())
    return render_template("student/journey.html", c=center)


# ---------------------------------------------------------------------------
# Requirement checker (services/requirements.py): the student's own tracked and saved items only
# ---------------------------------------------------------------------------
@bp.route("/requirements")
def requirements():
    profile = _profile()
    return render_template("student/requirement_checker.html", profile=profile,
                           report=req_service.student_report(current_user.id, profile))


@bp.route("/requirements/tasks", methods=["POST"])
def requirement_tasks():
    """Turn checklist items into tasks through the existing task service. Only keys from this student's current
    checklist are accepted, and an item that already has a task (any status) is never added twice."""
    from sqlalchemy.exc import IntegrityError

    report = req_service.student_report(current_user.id, _profile())
    valid = [a.key for a in report.actions]
    keys = valid if request.form.get("all") == "1" else [k for k in request.form.getlist("key") if k in valid]
    if not keys:
        flash("That checklist item is not on your current checklist.", "warning")
        return redirect(url_for("student.requirements", _anchor="checklist-title"))
    try:
        created, skipped = req_service.add_tasks(current_user, report, keys)
        db.session.commit()
    except IntegrityError:          # the same item was added in another tab at the same moment
        db.session.rollback()
        created, skipped = 0, len(keys)
    if created:
        flash(f"Added {created} task{'' if created == 1 else 's'} to your task list."
              + (f" {skipped} {'was' if skipped == 1 else 'were'} already there." if skipped else ""), "success")
    else:
        flash("Already in your task list.", "info")
    return redirect(url_for("student.requirements", _anchor="checklist-title"))


# ---------------------------------------------------------------------------
# Budget planner: saved plans and scholarship awards (services/budget.py)
# ---------------------------------------------------------------------------
def _own_plan(plan_id):
    """404 for other students' plans, so ids cannot be probed."""
    return BudgetPlan.query.filter_by(id=plan_id, student_id=current_user.id).first_or_404()


def _own_award(award_id):
    return ScholarshipAward.query.filter_by(id=award_id, student_id=current_user.id).first_or_404()


def _budget_dashboard(plan_id=None):
    exchange.refresh_if_old()
    plan = _own_plan(plan_id) if plan_id else None
    plans = budget_service.plans_of(current_user.id)
    plan = plan or (plans[0] if plans else None)
    awards, rates = budget_service.awards_of(current_user.id), exchange.latest()
    result, possible = None, []
    if plan is not None:
        inp = budget_service.parse(budget_service.plan_args(plan))
        result = budget_service.calculate(inp, rates, awards)
        possible = budget_service.possible_scholarships(inp)
    return render_template("student/budget.html", plans=plans, plan=plan, r=result, awards=awards, rates=rates,
                           possible=possible, groups=budget_service.GROUPS)


@bp.route("/budget")
def budget():
    return _budget_dashboard()


@bp.route("/budget/<int:plan_id>")
def budget_plan(plan_id):
    return _budget_dashboard(plan_id)


def _save_plan(plan):
    """Validate the planner form on the server and store it; with errors, reopen the planner showing them."""
    inp = budget_service.parse(request.form)
    name = request.form.get("name", "")
    if inp.errors or not inp.has_input:
        flash("Please fix the highlighted fields before saving." if inp.errors
              else "Choose a destination or enter some costs before saving a plan.", "danger")
        return redirect(url_for("main.cost_calculator", **{**budget_service.params(inp), "name": name[:120] or None,
                                                           "plan": plan.id}))
    budget_service.store(plan, inp, name)
    db.session.add(plan)
    db.session.commit()
    flash(f"Saved '{plan.name}'.", "success")
    return redirect(url_for("student.budget_plan", plan_id=plan.id))


@bp.route("/budget/save", methods=["POST"])
def budget_save():
    if BudgetPlan.query.filter_by(student_id=current_user.id).count() >= budget_service.MAX_PLANS:
        flash(f"You can keep up to {budget_service.MAX_PLANS} plans. Delete one you no longer need first.", "warning")
        return redirect(url_for("student.budget"))
    return _save_plan(BudgetPlan(student_id=current_user.id))


@bp.route("/budget/<int:plan_id>/update", methods=["POST"])
def budget_update(plan_id):
    return _save_plan(_own_plan(plan_id))


@bp.route("/budget/<int:plan_id>/edit")
def budget_edit(plan_id):
    """Plans are edited in the planner itself, opened with the saved values."""
    plan = _own_plan(plan_id)
    inp = budget_service.parse(budget_service.plan_args(plan))
    return redirect(url_for("main.cost_calculator", **budget_service.params(inp), plan=plan.id))


@bp.route("/budget/<int:plan_id>/delete", methods=["POST"])
def budget_delete(plan_id):
    plan = _own_plan(plan_id)
    db.session.delete(plan)
    db.session.commit()
    flash(f"Deleted '{plan.name}'.", "success")
    return redirect(url_for("student.budget"))


def _award_form(award):
    is_new = award.id is None
    form = (AwardForm() if is_new else AwardForm(obj=award)).set_choices()
    if form.validate_on_submit():
        form.apply_to(award)
        db.session.add(award)
        db.session.commit()
        flash(f"Saved '{award.title}'." + ("" if award.is_awarded else " It is not counted until you record the award."),
              "success")
        return redirect(url_for("student.budget", _anchor="awards-title"))
    if request.method == "GET":
        if is_new:
            listed = request.args.get("scholarship", type=int)
            form.scholarship_id.data = listed if listed in dict(form.scholarship_id.choices) else 0
        else:
            form.load(award)
    return render_template("student/award_form.html", form=form, award=award), 400 if form.errors else 200


@bp.route("/budget/awards/new", methods=["GET", "POST"])
def budget_award_new():
    return _award_form(ScholarshipAward(student_id=current_user.id))


@bp.route("/budget/awards/<int:award_id>/edit", methods=["GET", "POST"])
def budget_award_edit(award_id):
    return _award_form(_own_award(award_id))


@bp.route("/budget/awards/<int:award_id>/delete", methods=["POST"])
def budget_award_delete(award_id):
    award = _own_award(award_id)
    db.session.delete(award)
    db.session.commit()
    flash(f"Removed '{award.title}'.", "success")
    return redirect(url_for("student.budget", _anchor="awards-title"))


# ---------------------------------------------------------------------------
# Profile wizard
# ---------------------------------------------------------------------------
@bp.route("/profile")
def profile():
    profile = _profile()
    return render_template("student/profile.html", profile=profile, sections=profile.section_status(),
                           resume_step=min(profile.wizard_step or 1, TOTAL_STEPS))


@bp.route("/profile/step/<int:step>", methods=["GET", "POST"])
def profile_step(step):
    if step not in WIZARD_STEPS:
        abort(404)
    profile = _profile()
    before = profile.completion_percentage()
    form = build_form(step, profile, current_user, formdata=request.form if request.method == "POST" else None)

    if request.method == "POST" and form.validate():
        save_form(step, form, profile, current_user)
        after = profile.completion_percentage()
        if after == 100 and before < 100:
            notify(current_user.id, "Your profile is complete",
                   body="Your expert can now give more specific guidance.",
                   link=url_for("student.profile"), category=NotificationCategory.PROFILE)
        db.session.commit()
        action = request.form.get("action", "next")
        if action == "exit":
            flash("Your profile has been saved.", "success")
            return redirect(url_for("student.profile"))
        if action == "back" and step > 1:
            return redirect(url_for("student.profile_step", step=step - 1))
        if step < TOTAL_STEPS:
            return redirect(url_for("student.profile_step", step=step + 1))
        flash("Profile saved. Nice work." if after == 100 else f"Profile saved. It is {after}% complete.", "success")
        return redirect(url_for("student.profile"))

    status = 400 if request.method == "POST" else 200
    form_class, heading, description = WIZARD_STEPS[step]
    return render_template("student/profile_step.html", form=form, step=step, total=TOTAL_STEPS,
                           heading=heading, description=description, sections=profile.section_status(),
                           profile=profile, country_suggestions=COUNTRY_SUGGESTIONS), status


# ---------------------------------------------------------------------------
# Roadmap
# ---------------------------------------------------------------------------
@bp.route("/roadmap")
def roadmap():
    done = roadmap_service.completed_keys(current_user.id)
    return render_template("student/roadmap.html", steps=ROADMAP_STEPS, done=done,
                           hints=roadmap_service.suggestions(current_user),
                           percent=roadmap_service.progress(current_user.id))


@bp.route("/roadmap/<key>", methods=["POST"])
def roadmap_step(key):
    complete = request.form.get("complete") == "1" if not request.is_json else bool(request.get_json().get("complete"))
    try:
        roadmap_service.set_step(current_user, key, complete)
    except ValueError:
        abort(404)
    db.session.commit()
    percent = roadmap_service.progress(current_user.id)
    if _wants_json():
        return jsonify(key=key, complete=complete, percent=percent)
    return redirect(url_for("student.roadmap") + f"#step-{key}")


# ---------------------------------------------------------------------------
# Discover (catalogue search inside the workspace)
# ---------------------------------------------------------------------------
def _has_preferences(profile):
    return bool(profile.preferred_country_list or profile.preferred_degree or profile.preferred_field_list)


def _preference_programs(profile, query=None):
    query = query if query is not None else Program.query.join(University).join(Country)
    if profile.preferred_country_list:
        query = query.filter(Country.name.in_(profile.preferred_country_list))
    if profile.preferred_degree:
        query = query.filter(Program.degree_level == profile.preferred_degree)
    if profile.preferred_field_list:
        query = query.filter(Program.field.in_(profile.preferred_field_list))
    return query.order_by(Program.name)


def _discover(kind):
    profile = _profile()
    mine = request.args.get("mine") == "1" and _has_preferences(profile)
    if kind == "university":
        filters = catalog.university_filters(request.args)
        query = catalog.university_query(filters).options(joinedload(University.country))
        if mine and profile.preferred_country_list:
            query = query.filter(Country.name.in_(profile.preferred_country_list))
        options = catalog.university_options(filters["country"])
    elif kind == "program":
        filters = catalog.program_filters(request.args)
        query = catalog.program_query(filters)
        if mine:
            query = _preference_programs(profile, query)
        options = catalog.program_options(filters["country"])
    else:
        filters = catalog.scholarship_filters(request.args)
        query = catalog.scholarship_query(filters)
        if mine:
            if profile.preferred_country_list:
                query = query.filter(or_(Country.name.in_(profile.preferred_country_list),
                                         Scholarship.country_id.is_(None)))
            if profile.preferred_degree:
                query = query.filter(catalog.contains_item(Scholarship.degree_levels, profile.preferred_degree))
        options = catalog.scholarship_options()
        query = query.options(joinedload(Scholarship.country), joinedload(Scholarship.university))
    page = catalog.paginate(query, request.args)
    matches = facts = {}
    if kind == "scholarship" and page.items:
        # Listed-criteria labels (never a probability), from the student's own profile and documents.
        matches = scholarship_hub.card_matches(page.items, profile, req_service.documents_for(current_user.id))
        facts = scholarship_hub.card_facts([s.id for s in page.items])
    elif page.items:
        batch = catalog.university_card_facts if kind == "university" else catalog.program_card_facts
        facts = batch([item.id for item in page.items])
    active = catalog.active_count(filters) + (1 if mine else 0)
    return render_template("student/discover.html", kind=kind, page=page, filters=filters, options=options,
                           view=catalog.view_mode(request.args), active_filters=active, mine=mine,
                           has_preferences=_has_preferences(profile), profile=profile,
                           multi_country=catalog.MULTI_COUNTRY, matches=matches, facts=facts,
                           endpoint={"university": "student.universities", "program": "student.programs",
                                     "scholarship": "student.scholarships"}[kind])


@bp.route("/universities")
def universities():
    return _discover("university")


@bp.route("/programs")
def programs():
    return _discover("program")


@bp.route("/scholarships")
def scholarships():
    return _discover("scholarship")


# ---------------------------------------------------------------------------
# Shortlist
# ---------------------------------------------------------------------------
SHORTLIST_TABS = {"program": "Programs", "university": "Universities", "scholarship": "Scholarships"}


@bp.route("/shortlist")
def shortlist():
    tab = catalog.pick(request.args.get("tab"), SHORTLIST_TABS, "program")
    items = shortlist_service.items(current_user.id, tab)
    applied = {pid for (pid,) in db.session.query(Application.program_id).filter_by(student_id=current_user.id)}
    return render_template("student/shortlist.html", tab=tab, tabs=SHORTLIST_TABS, items=items,
                           counts=shortlist_service.counts(current_user.id), applied=applied,
                           max_compare=compare_service.MAX_COMPARE)


@bp.route("/shortlist/toggle", methods=["POST"])
def shortlist_toggle():
    payload = request.get_json(silent=True) or request.form
    kind = payload.get("type")
    item_id = catalog.positive_int(payload.get("id"))
    try:
        if item_id is None:
            raise LookupError("Item not found")
        saved, target = shortlist_service.toggle(current_user, kind, item_id)
    except LookupError:
        if _wants_json():
            return jsonify(error="Item not found"), 404
        abort(404)
    except ValueError as exc:
        if _wants_json():
            return jsonify(error=str(exc)), 400
        flash(str(exc), "warning")
        return _back("student.shortlist")
    db.session.commit()
    name = getattr(target, "name", "Item")
    message = f"Saved {name} to your shortlist." if saved else f"Removed {name} from your shortlist."
    upcoming = timeline_service.next_deadline(kind, target) if saved else None
    if upcoming:
        message += f" Next verified deadline: {upcoming.deadline:%d %b %Y}. Plan for it in the Deadline Center."
    if _wants_json():
        return jsonify(saved=saved, message=message, count=current_user.shortlist_items.count())
    flash(message, "success")
    return _back("student.shortlist", tab=kind)


# ---------------------------------------------------------------------------
# Compare
# ---------------------------------------------------------------------------
@bp.route("/compare")
def compare():
    kind = catalog.pick(request.args.get("type"), compare_service.KINDS, "program")
    ids, truncated = compare_service.parse_ids(request.args.getlist("ids"))
    if truncated:
        flash(f"You can compare up to {compare_service.MAX_COMPARE} at a time. Showing the first "
              f"{compare_service.MAX_COMPARE}.", "warning")
    items = compare_service.load(kind, ids)
    profile = _profile()
    fits = {item.id: compare_service.preference_fit(item, profile) for item in items}
    # Structured facts (verified deadlines, listed requirements, scholarships) in three queries, not per program.
    facts = {}
    if items and kind == "program":
        facts = program_hub.compare_facts(items)
    elif items and kind == "scholarship":
        facts = scholarship_hub.compare_facts(items)
    saved = [s.target for s in shortlist_service.items(current_user.id, kind)]
    addable = [s for s in saved if s.id not in ids]
    return render_template("student/compare.html", kind=kind, items=items, ids=ids, fits=fits, addable=addable, facts=facts,
                           max_compare=compare_service.MAX_COMPARE)


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
APP_FILTERS = {"open": "In progress", "closed": "Closed", "all": "All"}


@bp.route("/applications")
def applications():
    view = catalog.pick(request.args.get("show"), APP_FILTERS, "open")
    query = Application.query.filter_by(student_id=current_user.id).join(Program)
    if view == "open":
        query = query.filter(Application.status.notin_(ApplicationStatus.CLOSED))
    elif view == "closed":
        query = query.filter(Application.status.in_(ApplicationStatus.CLOSED))
    apps = query.order_by(Application.personal_deadline.is_(None), Application.personal_deadline,
                          Application.updated_at.desc()).all()
    all_apps = Application.query.filter_by(student_id=current_user.id).all()
    summary = {
        "open": sum(1 for a in all_apps if a.is_open),
        "submitted": sum(1 for a in all_apps if a.status in app_service.SUBMITTED_OR_LATER),
        "accepted": sum(1 for a in all_apps if a.status == ApplicationStatus.ACCEPTED),
        "closed": sum(1 for a in all_apps if not a.is_open),
    }
    applied = {a.program_id for a in all_apps}
    candidates = [s.target for s in shortlist_service.items(current_user.id, "program") if s.program_id not in applied]
    return render_template("student/applications.html", apps=apps, pipeline=app_service.pipeline(all_apps),
                           cards=command_center.application_cards(current_user, _profile_to_read()) if apps else {}, view=view, filters=APP_FILTERS,
                           summary=summary, total=len(all_apps), candidates=candidates,
                           form=ApplicationCreateForm(), today=date.today())


@bp.route("/applications/new", methods=["POST"])
def application_create():
    form = ApplicationCreateForm()
    if not form.validate_on_submit():
        flash(next(iter(form.errors.values()))[0], "danger")
        return _back("student.applications")
    program = db.get_or_404(Program, form.program_id.data)
    existing = Application.query.filter_by(student_id=current_user.id, program_id=program.id).first()
    if existing:
        flash("You are already tracking this application.", "info")
        return redirect(url_for("student.application_detail", application_id=existing.id))
    app = app_service.create(current_user, program, personal_deadline=form.personal_deadline.data,
                             notes=(form.notes.data or "").strip() or None)
    db.session.commit()
    flash(f"Now tracking {program.name}.", "success")
    return redirect(url_for("student.application_detail", application_id=app.id))


@bp.route("/applications/<int:application_id>", methods=["GET", "POST"])
def application_detail(application_id):
    app = _own_application(application_id)
    form = ApplicationEditForm(obj=app)
    if form.validate_on_submit():
        data = {
            "status": form.status.data, "personal_deadline": form.personal_deadline.data,
            "submitted_on": form.submitted_on.data, "decided_on": form.decided_on.data,
            "notes": (form.notes.data or "").strip() or None,
        }
        changes = app_service.update(app, current_user, data)
        db.session.commit()
        flash("Application updated." if changes else "No changes to save.", "success" if changes else "info")
        return redirect(url_for("student.application_detail", application_id=app.id))
    status = 400 if request.method == "POST" else 200
    return render_template("student/application_detail.html", app=app, form=form,
                           stages=app_service.stage_states(app), outcomes=app_service.OUTCOMES,
                           history=app_service.history(app), days_left=app_service.days_left(app),
                           status_labels=ApplicationStatus.LABELS, today=date.today(),
                           row=command_center.application_cards(current_user, _profile_to_read()).get(app.id)), status


@bp.route("/applications/<int:application_id>/delete", methods=["POST"])
def application_delete(application_id):
    app = _own_application(application_id)
    name = app.program.name
    log_action("application.delete", "application", app.id, note=name, user=current_user)
    db.session.delete(app)
    db.session.commit()
    flash(f"Stopped tracking {name}.", "success")
    return redirect(url_for("student.applications"))


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
def _own_document(document_id):
    return Document.query.filter_by(id=document_id, student_id=current_user.id).first_or_404()


def _application_choices(empty_label):
    apps = (Application.query.filter_by(student_id=current_user.id).join(Program)
            .order_by(Program.name).all())
    return [("", empty_label)] + [(str(a.id), f"{a.program.name} - {a.program.university.name}") for a in apps]


def _own_application_id(raw):
    """Turn a submitted application id into an int, only if it belongs to this student."""
    app_id = catalog.positive_int(raw)
    if app_id and Application.query.filter_by(id=app_id, student_id=current_user.id).first():
        return app_id
    return None


DOC_FILTERS = {"all": "All", "pending_review": "Pending review", "rejected": "Needs changes", "verified": "Verified"}


@bp.route("/documents", methods=["GET", "POST"])
def documents():
    form = DocumentUploadForm()
    form.application_id.choices = _application_choices("Not linked to an application")
    if request.method == "GET":
        if request.args.get("category") in Document.CATEGORY_LABELS:
            form.category.data = request.args["category"]
        form.application_id.data = request.args.get("application", "")
    if form.validate_on_submit():
        try:
            doc = doc_service.upload(current_user, request.files.get("file"), title=form.title.data,
                                     category=form.category.data,
                                     application_id=_own_application_id(form.application_id.data))
        except doc_service.UploadError as exc:
            form.file.errors = [str(exc)]
        else:
            db.session.commit()
            flash(f"Uploaded {doc.title}. Your expert can now review it.", "success")
            return redirect(url_for("student.documents"))
    show = catalog.pick(request.args.get("show"), DOC_FILTERS, "all")
    query = Document.query.filter_by(student_id=current_user.id)
    if show != "all":
        query = query.filter_by(status=show)
    docs = query.order_by(Document.uploaded_at.desc()).all()
    grouped = {}
    for d in docs:
        grouped.setdefault(d.category, []).append(d)
    order = [c for c, _ in Document.CATEGORIES if c in grouped]
    counts = dict(db.session.query(Document.status, db.func.count(Document.id))
                  .filter_by(student_id=current_user.id).group_by(Document.status).all())
    status = 400 if request.method == "POST" else 200
    return render_template("student/documents.html", form=form, grouped=grouped, order=order, show=show,
                           filters=DOC_FILTERS, counts=counts, total=sum(counts.values()),
                           checklist=doc_service.checklist(current_user.id),
                           expiry=doc_service.expiry_dates(current_user.id), today=deadline_service.local_today(),
                           used=doc_service.storage_used(current_user.id),
                           quota=current_app.config["STUDENT_STORAGE_QUOTA_MB"] * 1024 * 1024,
                           max_mb=current_app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024),
                           rename_form=DocumentRenameForm(), replace_form=DocumentReplaceForm()), status


@bp.route("/documents/<int:document_id>/rename", methods=["POST"])
def document_rename(document_id):
    doc = _own_document(document_id)
    form = DocumentRenameForm()
    if form.validate_on_submit():
        doc_service.rename(doc, current_user, form.title.data)
        db.session.commit()
        flash("Document renamed.", "success")
    else:
        flash(form.title.errors[0] if form.title.errors else "Could not rename the document.", "danger")
    return redirect(url_for("student.documents") + f"#doc-{doc.id}")


@bp.route("/documents/<int:document_id>/replace", methods=["POST"])
def document_replace(document_id):
    doc = _own_document(document_id)
    form = DocumentReplaceForm()
    if not form.validate_on_submit():
        abort(400)
    try:
        old = doc_service.replace(doc, current_user, request.files.get("file"))
    except doc_service.UploadError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
        doc_service.remove_stored(old)
        flash(f"New version of {doc.title} uploaded. It will be reviewed again.", "success")
    return redirect(url_for("student.documents") + f"#doc-{doc.id}")


@bp.route("/documents/<int:document_id>/delete", methods=["POST"])
def document_delete(document_id):
    doc = _own_document(document_id)
    title = doc.title
    stored = doc_service.delete(doc, current_user)
    db.session.commit()
    doc_service.remove_stored(stored)
    flash(f"Deleted {title}.", "success")
    return redirect(url_for("student.documents"))


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
TASK_FILTERS = {"open": "To do", "done": "Done", "all": "All"}


def _own_task(task_id):
    return Task.query.filter_by(id=task_id, student_id=current_user.id).first_or_404()


@bp.route("/tasks", methods=["GET", "POST"])
def tasks():
    form = TaskForm()
    form.application_id.choices = _application_choices("Not linked")
    if request.method == "GET":
        form.application_id.data = request.args.get("application", "")
    if form.validate_on_submit():
        task_service.create(current_user.id, current_user, title=form.title.data, description=form.description.data,
                            due_date=form.due_date.data, priority=form.priority.data,
                            application_id=_own_application_id(form.application_id.data))
        db.session.commit()
        flash("Task added.", "success")
        return redirect(url_for("student.tasks"))
    show = catalog.pick(request.args.get("show"), TASK_FILTERS, "open")
    query = Task.query.filter_by(student_id=current_user.id)
    if show == "open":
        query = query.filter(Task.status != TaskStatus.DONE)
    elif show == "done":
        query = query.filter(Task.status == TaskStatus.DONE)
    items = query.order_by(Task.due_date.is_(None), Task.due_date, Task.created_at.desc()).all()
    all_tasks = Task.query.filter_by(student_id=current_user.id).all()
    summary = {"open": sum(1 for t in all_tasks if not t.is_done), "overdue": sum(1 for t in all_tasks if t.is_overdue),
               "done": sum(1 for t in all_tasks if t.is_done)}
    status = 400 if request.method == "POST" else 200
    return render_template("student/tasks.html", form=form, items=items, show=show, filters=TASK_FILTERS,
                           summary=summary, statuses=TaskStatus.LABELS, today=date.today()), status


@bp.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
def task_edit(task_id):
    task = _own_task(task_id)
    if not task_service.can_edit(task, current_user):
        flash("This task was set by your expert. You can update its status only.", "info")
        return redirect(url_for("student.tasks"))
    form = TaskForm(obj=task)
    form.application_id.choices = _application_choices("Not linked")
    if request.method == "GET":
        form.application_id.data = str(task.application_id or "")
    if form.validate_on_submit():
        task_service.update(task, current_user, {
            "title": form.title.data, "description": form.description.data or None, "due_date": form.due_date.data,
            "priority": form.priority.data, "application_id": _own_application_id(form.application_id.data)})
        db.session.commit()
        flash("Task updated.", "success")
        return redirect(url_for("student.tasks"))
    return render_template("student/task_edit.html", form=form, task=task), 400 if request.method == "POST" else 200


@bp.route("/tasks/<int:task_id>/status", methods=["POST"])
def task_status(task_id):
    task = _own_task(task_id)
    payload = request.get_json(silent=True) or request.form
    try:
        task_service.set_status(task, current_user, payload.get("status", ""))
    except task_service.TaskError as exc:
        if _wants_json():
            return jsonify(error=str(exc)), 400
        flash(str(exc), "danger")
        return _back("student.tasks")
    db.session.commit()
    if _wants_json():
        return jsonify(id=task.id, status=task.status, label=task.status_label, done=task.is_done)
    return _back("student.tasks")


@bp.route("/tasks/<int:task_id>/delete", methods=["POST"])
def task_delete(task_id):
    task = _own_task(task_id)
    try:
        task_service.delete(task, current_user)
    except task_service.TaskError as exc:
        flash(str(exc), "danger")
        return _back("student.tasks")
    db.session.commit()
    flash("Task deleted.", "success")
    return _back("student.tasks")


# ---------------------------------------------------------------------------
# Appointments
# ---------------------------------------------------------------------------
def _available_experts():
    return (User.query.join(ExpertProfile, ExpertProfile.user_id == User.id)
            .filter(User.role == Role.EXPERT, User.is_active_account.is_(True), ExpertProfile.is_available.is_(True))
            .order_by(User.full_name).all())


def _own_appointment(appointment_id):
    return Appointment.query.filter_by(id=appointment_id, student_id=current_user.id).first_or_404()


def _when_from(form):
    return appt_service.to_utc(form.day.data, form.time.data, form.timezone.data), int(form.duration.data)


@bp.route("/appointments", methods=["GET", "POST"])
def appointments():
    profile = _profile()
    experts = _available_experts()
    form = AppointmentRequestForm()
    if request.method == "GET":
        form.expert_id.data = profile.assigned_expert_id or (experts[0].id if len(experts) == 1 else None)
        if request.args.get("type") in Appointment.TYPES:
            form.consultation_type.data = request.args["type"]
    if form.validate_on_submit():
        expert = db.session.get(User, form.expert_id.data)
        try:
            start, duration = _when_from(form)
            appt_service.request(current_user, expert, consultation_type=form.consultation_type.data,
                                 start=start, duration=duration, notes=form.notes.data)
        except appt_service.AppointmentError as exc:
            form.day.errors = list(form.day.errors) + [str(exc)]
        else:
            db.session.commit()
            flash("Request sent. You'll be notified when the expert confirms.", "success")
            return redirect(url_for("student.appointments"))
    now = utcnow()
    mine = Appointment.query.filter_by(student_id=current_user.id)
    upcoming = (mine.filter(Appointment.status.in_(AppointmentStatus.UPCOMING), Appointment.scheduled_at >= now)
                .order_by(Appointment.scheduled_at).all())
    past = (mine.filter(or_(Appointment.status.notin_(AppointmentStatus.UPCOMING), Appointment.scheduled_at < now))
            .order_by(Appointment.scheduled_at.desc()).limit(20).all())
    status = 400 if request.method == "POST" else 200
    return render_template("student/appointments.html", form=form, experts=experts, upcoming=upcoming, past=past,
                           profile=profile, move_form=AppointmentMoveForm(), cancel_form=AppointmentCancelForm(),
                           can_modify=appt_service.student_can_modify, min_day=(date.today() + timedelta(days=1)),
                           max_day=date.today() + appt_service.MAX_AHEAD), status


@bp.route("/appointments/<int:appointment_id>/move", methods=["POST"])
def appointment_move(appointment_id):
    appt = _own_appointment(appointment_id)
    form = AppointmentMoveForm()
    if not form.validate_on_submit():
        flash("Choose a new date and start time.", "danger")
        return redirect(url_for("student.appointments") + f"#appt-{appt.id}")
    try:
        start, duration = _when_from(form)
        appt_service.propose_new_time(appt, current_user, start, duration)
    except appt_service.AppointmentError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
        flash("New time requested. Your expert will confirm it.", "success")
    return redirect(url_for("student.appointments") + f"#appt-{appt.id}")


@bp.route("/appointments/<int:appointment_id>/cancel", methods=["POST"])
def appointment_cancel(appointment_id):
    appt = _own_appointment(appointment_id)
    form = AppointmentCancelForm()
    form.validate_on_submit()
    try:
        appt_service.cancel(appt, current_user, form.reason.data)
    except appt_service.AppointmentError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
        flash("Appointment cancelled.", "success")
    return redirect(url_for("student.appointments"))


@bp.route("/messages", methods=["GET", "POST"])
def messages():
    return _messaging.inbox("student.messages")


@bp.route("/messages/poll")
def messages_poll():
    return _messaging.poll("student.messages")


@bp.route("/settings")
def settings():
    """The documented /student/settings URL; account settings are shared by every role."""
    return redirect(url_for("account.settings"))


@bp.route("/notifications")
def notifications():
    """Kept for the documented /student/notifications URL; the inbox is shared by every role."""
    return redirect(url_for("notifications.index", **request.args))
