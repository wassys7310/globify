"""Study Abroad Finder: a short wizard and a shareable results page.

Criteria live in the URL so results can be shared. Grades, English scores and work experience
are personal: they are kept in this browser's session (or read from a student's saved profile)
and are never put in the URL. Nothing is written to a profile unless the student presses
"Save to my profile".
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user

from app.extensions import db
from app.forms.finder import FinderForm
from app.models import Application, Country
from app.services import catalog
from app.services import finder
from app.services import requirements as req_service
from app.services.audit import apply_changes
from app.services.search import ListPage, program_counts_by_country

bp = Blueprint("finder", __name__)


def _student_profile():
    if current_user.is_authenticated and current_user.is_student:
        return current_user.student_profile
    return None


def _prefill(form, profile, opts):
    """Pre-fill from the current search (URL + session) or, for students, their saved profile.
    Returns the set of wizard sections that came from the profile."""
    from_profile = set()
    args = request.args
    if args.get("start") == "blank":
        return from_profile                      # "Start with blank answers": nothing pre-filled
    use_profile = args.get("start") == "profile"  # "Use my profile": ignore this search, read the saved profile
    if not use_profile and any(k in args for k in ("field", "level", "degree", "country", "language", "intake",
                                                   "duration", "max_tuition", "budget", "living")):
        c = finder.read_criteria(args, opts)
        form.field.data, form.level.data, form.country.data = c.fields, c.level, c.countries
        form.language.data, form.intake.data = c.languages, c.intakes
        form.duration.data = str(c.max_duration) if c.max_duration else ""
        form.max_tuition.data, form.listed_tuition.data = c.max_tuition, c.tuition_listed_only
        form.budget.data, form.currency.data, form.living.data = c.budget, c.currency, c.living
        form.year.data = str(c.year) if c.year else ""
        form.scholarships.data = c.scholarships
    elif profile is not None:
        allowed_fields = set(opts["fields"])
        if profile.preferred_field_list:
            form.field.data = [f for f in profile.preferred_field_list if f in allowed_fields]
            if form.field.data:
                from_profile.add("field")
        if profile.preferred_degree in opts["levels"]:
            form.level.data = profile.preferred_degree
            from_profile.add("level")
        names = {c.name: c.slug for c in opts["countries"]}
        slugs = [names[n] for n in profile.preferred_country_list if n in names]
        if slugs:
            form.country.data = slugs
            from_profile.add("country")
        if profile.budget_annual is not None:
            form.budget.data, form.currency.data = profile.budget_annual, profile.budget_currency or "EUR"
            from_profile.add("budget")
    info = finder.personal_info(profile, None if use_profile else session.get(finder.SESSION_KEY))
    for name, (value, source) in info.items():
        target = getattr(form, name)
        if name == "gpa_scale" and value is not None:
            value = f"{value:g}"
        target.data = value
        if source == "profile":
            from_profile.add("academic" if name not in ("english_test", "english_score") else "english")
    return from_profile


@bp.route("/", methods=["GET", "POST"])
def index():
    opts = finder.options()
    form = FinderForm().fill_choices(opts)
    profile = _student_profile()
    from_profile = set()
    if request.method == "GET":
        from_profile = _prefill(form, profile, opts)
    elif form.validate_on_submit():
        session[finder.SESSION_KEY] = form.personal()
        return redirect(url_for("finder.results", **form.criteria_args()))
    status = 400 if request.method == "POST" else 200
    has_profile = profile is not None and any(getattr(profile, n) not in (None, "") for n in finder.PERSONAL_FIELDS
                                              + ("preferred_fields", "preferred_countries", "preferred_degree"))
    return render_template("finder/index.html", form=form, opts=opts, from_profile=from_profile,
                           has_search=finder.SESSION_KEY in session, has_profile=has_profile,
                           mode=request.args.get("start")), status


@bp.route("/results")
def results():
    opts = finder.options()
    c = finder.read_criteria(request.args, opts)
    sort = catalog.pick(request.args.get("sort"), finder.SORTS, "match")
    matches = finder.match_programs(c, sort)
    page = ListPage(matches, catalog.positive_int(request.args.get("page"), 1))
    universities = finder.universities_for(matches)
    countries = finder.countries_for(matches)
    scholarships = finder.scholarships_for(c, matches) if (c.scholarships and matches) else []
    relax = finder.relax_options(c) if not matches else []
    keep_only = finder.keep_only_options(c) if not matches and not relax else []
    related = finder.with_related(c, opts) if c.fields else None
    profile = _student_profile()
    personal = session.get(finder.SESSION_KEY)
    info = finder.personal_info(profile, personal)
    changes = finder.profile_changes(profile, c, personal) if profile is not None else {}
    tracked = set()
    if profile is not None:
        tracked = {pid for (pid,) in db.session.query(Application.program_id).filter_by(student_id=current_user.id)}
    # Structured requirements for the programs on this page only, compared with this search's own answers.
    requirement_data = finder.requirement_checks(
        [m.program for m in page.items], info, profile,
        req_service.documents_for(current_user.id) if profile is not None else None) if page.items else {}
    chosen_countries = Country.query.filter(Country.slug.in_(c.countries)).order_by(Country.name).all()
    return render_template(
        "finder/results.html", c=c, opts=opts, sort=sort, page=page, matches=matches, universities=universities,
        countries=countries, scholarships=scholarships, guides=finder.guides_for(c) if matches else [],
        relax=relax, keep_only=keep_only, related=related, info=info, changes=changes, field_labels=finder.FIELD_LABELS,
        notes=finder.data_notes(matches, {pid: d["status"] for pid, d in requirement_data.items()}),
        requirement_data=requirement_data, labels=finder.LABELS, tones=finder.LABEL_TONES, tracked=tracked,
        chosen_countries=chosen_countries, requirement_rows=finder.requirement_rows,
        program_counts=program_counts_by_country([co.id for co, _ in countries]),
        without=lambda key: url_for("finder.results", **finder.without(c, key)),
        only=lambda key: url_for("finder.results", **finder.only(c, key)),
        edit_url=url_for("finder.index", **c.to_args()), has_personal=personal is not None,
    )


@bp.route("/save", methods=["POST"])
def save():
    """Write this search to the student's profile. Only on explicit request; students only."""
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=url_for("finder.results", **request.form.to_dict(flat=False))))
    profile = _student_profile()
    if profile is None:
        abort(403)
    c = finder.read_criteria(request.form)
    changes = finder.profile_changes(profile, c, session.get(finder.SESSION_KEY))
    if changes:
        apply_changes(profile, {name: new for name, (_, new) in changes.items()}, entity_type="student_profile",
                      user=current_user)
        db.session.commit()
        flash(f"Saved {len(changes)} preference{'' if len(changes) == 1 else 's'} to your profile.", "success")
    else:
        flash("Your profile already matches this search.", "info")
    return redirect(url_for("finder.results", **c.to_args()))


@bp.route("/forget", methods=["POST"])
def forget():
    """Remove this search's personal answers (grades, scores) from the browser session."""
    session.pop(finder.SESSION_KEY, None)
    flash("Your personal answers for this search have been cleared.", "success")
    c = finder.read_criteria(request.form)
    return redirect(url_for("finder.results", **c.to_args()))
