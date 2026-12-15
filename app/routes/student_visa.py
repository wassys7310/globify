"""Visa Center pages of the student workspace (same blueprint, so the student role is already required).

Every application, checklist line and practice answer is looked up together with its owner: somebody else's id gives a
404, exactly like an id that does not exist."""
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms.visa import (AnswerForm, DocumentForm, PersonalDocumentForm, SelectionForm, StartForm, TrackerForm)
from app.models import Country, DegreeLevel, Document, VisaCase, VisaNationality, VisaQuestion
from app.routes.student import _profile, bp
from app.services import arrival as arrival_service, catalog, preparation, visa as visa_service
from app.services.visa import VisaError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _own_case(case_id):
    return VisaCase.query.filter_by(id=case_id, student_id=current_user.id).first_or_404()


def _current_case(cases):
    """The application chosen with ?case=, else the first one. An unknown or foreign id is a 404."""
    wanted = request.args.get("case")
    if not wanted:
        return cases[0] if cases else None
    return next((c for c in cases if str(c.id) == wanted), None) or abort(404)


def _by_arg(model, name):
    value = request.args.get(name, "")
    return db.session.get(model, int(value)) if value.isascii() and value.isdigit() and len(value) < 10 else None


def _level():
    return catalog.pick(request.args.get("level"), DegreeLevel.ALL, "") or None


def _profile_level():
    level = _profile().preferred_degree
    return level if level in DegreeLevel.ALL else None


def _nationality_choices(current=None):
    rows = visa_service.nationalities()
    if current is not None and current not in rows:         # switched off later: the student's value stays
        rows = [current, *rows]
    return [("", "Choose your nationality")] + [(n.id, n.name) for n in rows]


def _country_choices():
    recorded, others = visa_service.destinations()
    groups = {"": [("", "Choose a destination")]}
    if recorded:
        groups["Visa information recorded"] = [(c.id, c.name) for c in recorded]
    groups["Official links only" if recorded else "All destinations"] = [(c.id, c.name) for c in others]
    return groups


def _category_choices(country, current=None):
    rows = visa_service.categories_for(country)
    if current is not None and current not in rows:
        rows = [*rows, current]
    return [("", "Not chosen yet")] + [(c.id, c.name) for c in rows]


def _save(message, category="success"):
    """Commit. False when the same thing was saved twice at the same moment (the database refuses the second one)."""
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("This was already saved. Check the current details below.", "warning")
        return False
    flash(message, category)
    return True


def _start_form():
    form = StartForm()
    form.country.choices = _country_choices()
    form.nationality.choices = _nationality_choices()
    posted = form.country.raw_data[0] if form.is_submitted() and form.country.raw_data else ""
    country = db.session.get(Country, int(posted)) if posted.isascii() and posted.isdigit() and len(posted) < 10 else None
    form.category.choices = _category_choices(country)
    return form


def _case_page(case):
    """(guide, checklist entries, progress) for one application."""
    guide = visa_service.case_guide(case)
    entries = visa_service.checklist(case, guide)
    return guide, entries, visa_service.progress(entries)


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------
@bp.route("/visa")
def visa():
    cases = visa_service.cases_of(current_user)
    case = _current_case(cases)
    form = _start_form()
    nationality = visa_service.profile_nationality(_profile())
    form.nationality.data = case.nationality_id if case else (nationality.id if nationality else None)
    form.level.data = _profile_level() or ""
    data = {}
    if case is not None:
        guide, entries, progress = _case_page(case)
        dates = visa_service.important_dates(current_user, case)
        upcoming, appointment = visa_service.next_dates(dates)
        data = dict(guide=guide, entries=entries, progress=progress, dates=dates, next_date=upcoming,
                    appointment=appointment, stages=visa_service.stage_states(case),
                    passport_note=visa_service.passport_note(entries, case),
                    questions=sum(len(rows) for _, rows in visa_service.questions(case.country)),
                    answered=len(visa_service.answers_of(current_user)),
                    path=preparation.path(case, preparation.matching_plan(arrival_service.plans_of(current_user), case),
                                          visa_entries=entries))
    return render_template("student/visa/index.html", cases=cases, case=case, form=form, tab="visa",
                           profile_nationality=nationality, profile_text=_profile().nationality, **data)


# ---------------------------------------------------------------------------
# Requirements by nationality, destination, category and level
# ---------------------------------------------------------------------------
@bp.route("/visa/requirements")
def visa_requirements():
    cases = visa_service.cases_of(current_user)
    case = _current_case(cases)
    country, nationality, category, level = None, None, None, _level()
    if "country" in request.args:
        country, nationality = _by_arg(Country, "country"), _by_arg(VisaNationality, "nationality")
        if nationality is not None and not nationality.is_active:
            nationality = None
        category = _by_arg(visa_service.VisaCategory, "category")
        if category is not None and (country is None or category.country_id != country.id):
            category = None                      # left over from the previous destination
    elif case is not None:
        country, nationality, category, level = case.country, case.nationality, case.category, case.study_level
    else:
        nationality, level = visa_service.profile_nationality(_profile()), _profile_level()
    guide = visa_service.guide(country, nationality, category, level, current_user) if country else None
    recorded, others = visa_service.destinations()
    return render_template(
        "student/visa/requirements.html", cases=cases, case=case, tab="visa_requirements", guide=guide,
        country=country, nationality=nationality, level=level, recorded=recorded, others=others,
        nationalities=visa_service.nationalities(), levels=DegreeLevel.ALL, form=StartForm(formdata=None),
        tracked=visa_service.open_case(current_user, country.id) if country else None)


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
@bp.route("/visa/cases", methods=["POST"])
def visa_case_new():
    form = _start_form()
    if not form.validate_on_submit():
        flash(next((errors[0] for errors in form.errors.values() if errors), "Check the form."), "danger")
        return redirect(url_for("student.visa"))
    country = db.session.get(Country, form.country.data)
    existing = visa_service.open_case(current_user, country.id)
    if existing:
        flash(f"You already track a visa application for {country.name}.", "info")
        return redirect(url_for("student.visa", case=existing.id))
    category = db.session.get(visa_service.VisaCategory, form.category.data) if form.category.data else None
    try:
        case = visa_service.create_case(current_user, country, db.session.get(VisaNationality, form.nationality.data),
                                        category, form.level.data or None)
    except (VisaError, IntegrityError) as exc:
        db.session.rollback()
        flash(str(exc) if isinstance(exc, VisaError) else f"You already track a visa application for {country.name}.",
              "warning")
        return redirect(url_for("student.visa"))
    case_id = case.id
    _save(f"You are now tracking your visa application for {country.name}.")
    return redirect(url_for("student.visa", case=case_id))


def _tracker_page(case, form, selection, status=200):
    return render_template("student/visa/case.html", cases=visa_service.cases_of(current_user), case=case, form=form,
                           selection=selection, stages=visa_service.stage_states(case), tab="visa_case"), status


def _selection_form(case, **kwargs):
    form = SelectionForm(**kwargs)
    form.nationality.choices = _nationality_choices(case.nationality)
    form.category.choices = _category_choices(case.country, case.category)
    return form


def _selection_of(case):
    return {"nationality": case.nationality_id, "category": case.category_id, "level": case.study_level or ""}


@bp.route("/visa/cases/<int:case_id>", methods=["GET", "POST"])
def visa_case(case_id):
    case = _own_case(case_id)
    form = TrackerForm(obj=case)
    selection = _selection_form(case, formdata=None, data=_selection_of(case))
    if request.method == "GET":
        return _tracker_page(case, form, selection)
    if form.validate_on_submit():
        try:
            changes = visa_service.update_case(case, form.values())
        except VisaError as exc:
            db.session.rollback()
            form.status.errors = [str(exc)]
        else:
            _save("Application updated." if changes else "Nothing changed.", "success" if changes else "info")
            return redirect(url_for("student.visa_case", case_id=case_id))
    return _tracker_page(case, form, selection, 400)


@bp.route("/visa/cases/<int:case_id>/details", methods=["POST"])
def visa_case_details(case_id):
    case = _own_case(case_id)
    form = _selection_form(case)
    if form.validate_on_submit():
        category = db.session.get(visa_service.VisaCategory, form.category.data) if form.category.data else None
        try:
            visa_service.change_selection(case, db.session.get(VisaNationality, form.nationality.data), category,
                                          form.level.data or None)
        except VisaError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        else:
            _save("Details updated. The requirements now match them.")
    else:
        flash(next((errors[0] for errors in form.errors.values() if errors), "Check the form."), "danger")
    return redirect(url_for("student.visa_case", case_id=case_id, _anchor="details"))


@bp.route("/visa/cases/<int:case_id>/delete", methods=["POST"])
def visa_case_delete(case_id):
    case = _own_case(case_id)
    name = case.country.name
    visa_service.delete_case(case, current_user)
    db.session.commit()
    flash(f"Deleted your visa application for {name}. Your uploaded documents were not touched.", "success")
    return redirect(url_for("student.visa"))


# ---------------------------------------------------------------------------
# Document checklist
# ---------------------------------------------------------------------------
def _own_files():
    return Document.query.filter_by(student_id=current_user.id).order_by(Document.title).all()


def _entry_or_404(case, key):
    entries = visa_service.checklist(case, visa_service.case_guide(case))
    return next((e for e in entries if e.key == key), None) or abort(404)


def _back_to_documents(case_id, anchor=None):
    return redirect(url_for("student.visa_documents", case_id=case_id, _anchor=anchor))


@bp.route("/visa/cases/<int:case_id>/documents")
def visa_documents(case_id):
    case = _own_case(case_id)
    guide, entries, progress = _case_page(case)
    return render_template("student/visa/documents.html", cases=visa_service.cases_of(current_user), case=case,
                           guide=guide, entries=entries, progress=progress, files=_own_files(), tab="visa_documents",
                           form=PersonalDocumentForm(formdata=None), statuses=visa_service.VisaCaseDocument.STATUSES,
                           passport_note=visa_service.passport_note(entries, case))


@bp.route("/visa/cases/<int:case_id>/documents/<key>", methods=["POST"])
def visa_document_save(case_id, key):
    case = _own_case(case_id)
    entry = _entry_or_404(case, key)
    form = DocumentForm()
    form.document_id.choices = [("", "No file linked")] + [(d.id, d.title) for d in _own_files()]
    if not form.validate_on_submit():
        flash(next((errors[0] for errors in form.errors.values() if errors), "Check the form."), "danger")
        return _back_to_documents(case_id, key)
    # The quick buttons send only a status: everything else keeps its value.
    data = {"status": form.status.data}
    for name in ("expires_on", "document_id", "notes"):
        data[name] = form[name].data if name in request.form else (getattr(entry.row, name) if entry.row else None)
    try:
        visa_service.save_document(case, entry, data)
    except VisaError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    else:
        _save(f"{entry.title}: {entry.status_label.lower()}.")
    return _back_to_documents(case_id, key)


@bp.route("/visa/cases/<int:case_id>/documents/add", methods=["POST"])
def visa_document_add(case_id):
    case = _own_case(case_id)
    form = PersonalDocumentForm()
    if form.validate_on_submit():
        try:
            visa_service.add_document(case, form.title.data, form.document_type.data, form.expires_on.data)
        except VisaError as exc:
            db.session.rollback()
            flash(str(exc), "warning")
        else:
            _save("Document added to your checklist.")
    else:
        flash(next((errors[0] for errors in form.errors.values() if errors), "Check the form."), "danger")
    return _back_to_documents(case_id)


@bp.route("/visa/cases/<int:case_id>/documents/common", methods=["POST"])
def visa_documents_common(case_id):
    case = _own_case(case_id)
    added = visa_service.add_common_documents(case, visa_service.case_guide(case))
    _save(f"Added {added} common document{'' if added == 1 else 's'}. Check which ones your authority asks for." if added
          else "Your checklist already has every common document.", "success" if added else "info")
    return _back_to_documents(case_id)


@bp.route("/visa/cases/<int:case_id>/documents/<key>/delete", methods=["POST"])
def visa_document_delete(case_id, key):
    case = _own_case(case_id)
    entry = _entry_or_404(case, key)
    if entry.rule is not None:                   # a recorded requirement cannot be removed, only left as missing
        abort(400)
    title = entry.title
    visa_service.record_event(case, "document", f"Removed {title}")
    case.documents.remove(entry.row)
    _save(f"Removed {title} from your checklist. An uploaded file stays in your documents.")
    return _back_to_documents(case_id)


# ---------------------------------------------------------------------------
# Interview preparation
# ---------------------------------------------------------------------------
@bp.route("/visa/interview")
def visa_interview():
    cases = visa_service.cases_of(current_user)
    case = _current_case(cases)
    country = case.country if case else _by_arg(Country, "country")
    topics = visa_service.questions(country)
    answers = visa_service.answers_of(current_user)
    shown = [q for _, rows in topics for q in rows]
    return render_template(
        "student/visa/interview.html", cases=cases, case=case, country=country, topics=topics, answers=answers,
        tab="visa_interview", total=len(shown), answered=sum(q.id in answers for q in shown),
        guide=visa_service.case_guide(case) if case else None)


@bp.route("/visa/interview/<int:question_id>", methods=["POST"])
def visa_answer(question_id):
    question = VisaQuestion.query.filter_by(id=question_id, is_published=True).first_or_404()
    form = AnswerForm()
    if form.validate_on_submit():
        saved = visa_service.save_answer(current_user, question, form.answer.data)
        _save("Practice answer saved." if saved else "Practice answer cleared.")
    else:
        flash("Keep your answer under 5,000 characters.", "danger")
    case = _current_case(visa_service.cases_of(current_user))
    return redirect(url_for("student.visa_interview", case=case.id if case and request.args.get("case") else None,
                            _anchor=f"question-{question_id}"))
