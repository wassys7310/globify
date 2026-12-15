"""Administration area. Every route requires the admin role (see restrict_blueprint)."""
import csv
import io
from datetime import date, datetime, time, timedelta

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.admin_resources import NONE_ID, RESOURCES, hub_for, sorts_for
from app.extensions import db
from app.forms.admin import (BroadcastForm, ContactStatusForm, PasswordResetForm, UserCreateForm, UserEditForm)
from app.forms.expert import DocumentReviewForm, ExpertProfileForm
from app.models import (Application, ApplicationStatus, Appointment, AppointmentStatus, AuditLog, ContactMessage,
                        ContactStatus, Country, Document, DocumentStatus, ExpertProfile, NotificationCategory,
                        Program, Role, Scholarship, ShortlistItem, StudentNote, StudentProfile, Task, TaskStatus, University, User,
                        utcnow)
from app.services import admin_crud, analytics, catalog
from app.services import search as search_engine
from app.services import appointments as appt_service
from app.services import documents as doc_service
from app.services import settings as settings_service
from app.services.audit import apply_changes, log_action
from app.services.notification_service import notify
from app.utils.decorators import restrict_blueprint
from app.utils.security import is_safe_redirect_url

bp = Blueprint("admin", __name__)
restrict_blueprint(bp, Role.ADMIN)

PER_PAGE = 25


def _back(default_endpoint, **kwargs):
    target = request.form.get("next") or request.args.get("next")
    return redirect(target if is_safe_redirect_url(target) else url_for(default_endpoint, **kwargs))


def _page(query, per_page=PER_PAGE):
    return catalog.paginate(query, request.args, per_page=per_page)


def csv_response(filename, header, rows):
    """CSV download. Cells that start like a formula are prefixed so spreadsheets don't execute them."""
    def safe(value):
        text = "" if value is None else str(value)
        return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe(v) for v in row])
    log_action("export.csv", note=filename, user=current_user)
    db.session.commit()
    return Response(buffer.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}",
                             "Cache-Control": "private, no-store"})


# ---------------------------------------------------------------------------
# Dashboard and analytics
# ---------------------------------------------------------------------------
@bp.route("/dashboard")
def dashboard():
    return render_template(
        "admin/dashboard.html", kpis=analytics.kpis(), stats=analytics.overview(),
        by_status=analytics.applications_by_status(), by_country=analytics.applications_by_country(),
        docs=analytics.documents_by_status(), appts=analytics.appointments_by_status(),
        monthly=analytics.registrations_by_month(), load=analytics.expert_load(),
        by_status_stages=analytics.application_stages(),
        completeness=analytics.catalogue_completeness(), activity=analytics.recent_activity(10),
        recent_users=User.query.order_by(User.created_at.desc()).limit(5).all(),
        search=search_engine.insights())


@bp.route("/analytics")
def analytics_page():
    weekly = analytics.registrations_by_week()
    monthly = analytics.registrations_by_month()
    return render_template(
        "admin/analytics.html", weekly=weekly, monthly=monthly,
        signups_total=sum(n for _, n in monthly), by_status=analytics.applications_by_status(),
        by_country=analytics.applications_by_country(), preferred=analytics.preferred_destinations(),
        fields=analytics.preferred_study_areas(), app_fields=analytics.applications_by_field(),
        shortlists=analytics.shortlist_by_type(), scholarships=analytics.scholarship_activity(),
        completeness=analytics.catalogue_completeness(), workload=analytics.expert_workload(),
        docs=analytics.documents_by_status(), appts=analytics.appointments_by_status(), search=search_engine.insights())


# ---------------------------------------------------------------------------
# Hub pages: catalogue data, content, roles, reports
# ---------------------------------------------------------------------------
CATALOGUE_DATA = (
    ("Countries", ("country_info", "cost_figures")),
    ("Universities", ("university_info", "requirements", "university_deadlines")),
    ("Programs", ("program_info", "deadlines")),
    ("Scholarships", ("scholarship_benefits", "scholarship_deadlines", "scholarship_criteria")),
)


def _resource_cards(keys):
    cards = []
    for key in keys:
        r = RESOURCES.get(key)
        if r is None:
            continue
        total = r.model.query.count()
        verified = (r.model.query.filter(r.model.is_demo.is_(False), r.model.last_verified.isnot(None)).count()
                    if r.verifiable else None)
        cards.append({"r": r, "total": total, "verified": verified})
    return cards


@bp.route("/catalogue-data")
def catalogue_data():
    groups = [(title, _resource_cards(keys)) for title, keys in CATALOGUE_DATA]
    return render_template("admin/catalogue_data.html", groups=groups, completeness=analytics.catalogue_completeness())


@bp.route("/content")
def content():
    counts = dict(db.session.query(ContactMessage.status, db.func.count(ContactMessage.id))
                  .group_by(ContactMessage.status).all())
    return render_template("admin/content.html", cards=_resource_cards(("articles", "faqs")),
                           new_contact=counts.get(ContactStatus.NEW, 0), contact_total=sum(counts.values()),
                           broadcasts=AuditLog.query.filter_by(action="notification.broadcast").count())


# What each role can do. Mirrors the checks enforced on the server (restrict_blueprint, assigned_student_or_404,
# documents.can_access); it is documentation, not configuration.
PERMISSIONS = (
    ("Use the student workspace (profile, applications, documents, planners)", (True, False, False)),
    ("See and download a student's documents", ("Own only", "Assigned students", True)),
    ("Review documents (verify or request changes)", (False, "Assigned students", True)),
    ("Read a student's profile, applications and tasks", ("Own only", "Assigned students", True)),
    ("Write private notes about a student", (False, "Assigned students", "Read only")),
    ("Accept, decline and reschedule appointments", (False, "Own appointments", "Cancel any")),
    ("Assign students to experts", (False, False, True)),
    ("Edit universities, programs, scholarships and guides", (False, False, True)),
    ("Create accounts, reset passwords, deactivate accounts", (False, False, True)),
    ("Platform settings, announcements, audit log and exports", (False, False, True)),
)


@bp.route("/roles")
def roles():
    counts = {}
    for role, active, n in (db.session.query(User.role, User.is_active_account, db.func.count(User.id))
                            .group_by(User.role, User.is_active_account)):
        counts.setdefault(role, {"active": 0, "inactive": 0})["active" if active else "inactive"] += n
    return render_template("admin/roles.html", counts=counts, roles=ROLE_LABELS, permissions=PERMISSIONS,
                           changes=AuditLog.query.filter(AuditLog.entity_type == "user",
                                                         AuditLog.field_name == "is_active_account")
                           .order_by(AuditLog.created_at.desc()).limit(10).all())


REPORTS = (
    ("students", "Students", "Name, email, registration date, assigned expert, profile completion and application "
                             "count. No contact details beyond email, no documents.", "graduation"),
    ("applications", "Applications", "Every tracked application with program, university, status and dates.", "clipboard"),
    ("users", "All accounts", "Every account with role, status and last sign-in.", "users"),
    ("completeness", "Catalogue completeness", "Each university, program, scholarship and country with its "
                                               "completeness and what is missing.", "check-square"),
    ("audit", "Audit log", "Up to 10,000 most recent audit entries.", "activity"),
)


@bp.route("/reports")
def reports():
    exports = AuditLog.query.filter_by(action="export.csv").order_by(AuditLog.created_at.desc()).limit(10).all()
    return render_template("admin/reports.html", reports=REPORTS, exports=exports)


@bp.route("/reports/<key>.csv")
def report_download(key):
    if key == "applications":
        return redirect(url_for("admin.applications", format="csv"))
    if key == "users":
        return redirect(url_for("admin.users", format="csv"))
    if key == "audit":
        return redirect(url_for("admin.audit_logs", format="csv"))
    if key == "students":
        students = (User.query.filter_by(role=Role.STUDENT).join(StudentProfile, StudentProfile.user_id == User.id)
                    .order_by(User.created_at).all())
        counts = dict(db.session.query(Application.student_id, db.func.count(Application.id))
                      .group_by(Application.student_id).all())
        return csv_response("students.csv", ["id", "name", "email", "registered", "active", "assigned_expert",
                                             "profile_percent", "applications"],
                            [(u.id, u.full_name, u.email, f"{u.created_at:%Y-%m-%d}", u.is_active_account,
                              u.student_profile.assigned_expert.full_name if u.student_profile.assigned_expert else "",
                              u.student_profile.completion_percentage(), counts.get(u.id, 0)) for u in students])
    if key == "completeness":
        rows = []
        for label, model in (("country", Country), ("university", University), ("program", Program),
                             ("scholarship", Scholarship)):
            for obj in model.query.order_by(model.name):
                rows.append((label, obj.id, obj.name, analytics.completeness_percent(obj),
                             "yes" if obj.is_verified else "no", "; ".join(analytics.missing_fields(obj))))
        return csv_response("catalogue-completeness.csv", ["type", "id", "name", "completeness_percent", "verified",
                                                           "missing"], rows)
    abort(404)


# ---------------------------------------------------------------------------
# Catalogue and content (generic resource screens)
# ---------------------------------------------------------------------------
def _sort(resource, query):
    """Apply ?sort=key or ?sort=-key when the resource offers it. Returns (query, current sort value)."""
    options = sorts_for(resource)
    raw = request.args.get("sort", "")
    key = raw.lstrip("-")
    if key not in options:
        return resource.order_by(query), ""
    expression = options[key][2]()
    ordered = resource.order_by(query).order_by(None)
    return ordered.order_by(expression.desc() if raw.startswith("-") else expression.asc(),
                            resource.model.id), raw


def _catalogue_stats(resource):
    if not resource.completeness:
        return None
    model = resource.model
    expr = analytics.completeness_expression(model)
    total = model.query.count()
    return {"total": total,
            "verified": model.query.filter(model.is_demo.is_(False), model.last_verified.isnot(None)).count(),
            "complete": db.session.query(db.func.count(model.id)).filter(expr >= 100).scalar(),
            "average": int(round(db.session.query(db.func.avg(expr)).scalar() or 0)) if total else None}


def _resource_list(resource):
    query = resource.model.query
    q = catalog.clean_query(request.args.get("q"))
    if q:
        query = resource.search(query, q)
    active = {}
    for f in resource.filters:
        value = request.args.get(f.name, "")
        if value and value in {str(v) for v, _ in f.choices()}:
            query = f.apply(query, value)
            active[f.name] = value
    query, sort = _sort(resource, query)
    page = _page(query)
    return render_template("admin/resource_list.html", r=resource, page=page, q=q, active=active, sort=sort,
                           sorts=sorts_for(resource), hub=hub_for(resource), stats=_catalogue_stats(resource))


def _prepare_form(resource, obj=None):
    form = resource.form(obj=obj) if request.method == "GET" and obj is not None else resource.form()
    if resource.setup_form:
        resource.setup_form(form)
    if request.method == "GET" and obj is not None and resource.to_form:
        resource.to_form(obj, form)
    return form


def _form_values(resource, form):
    if resource.to_data:
        return resource.to_data(form)
    return {k: v for k, v in form.data.items() if k != "csrf_token"}


def _unique_ok(resource, form, obj=None):
    """Unique text columns (e.g. country and university names) get a form error instead of a database error."""
    ok = True
    for column in resource.model.__table__.columns:
        if not column.unique or column.name == "slug" or column.name not in form:
            continue
        value = form[column.name].data
        attr = getattr(resource.model, column.name)
        # Case-insensitive for text, so "italy" can't sit next to "Italy".
        condition = db.func.lower(attr) == value.strip().lower() if isinstance(value, str) else attr == value
        query = resource.model.query.filter(condition)
        if obj is not None:
            query = query.filter(resource.model.id != obj.id)
        if value and query.first() is not None:
            form[column.name].errors = list(form[column.name].errors) + [
                f"Another {resource.singular} already uses this {form[column.name].label.text.lower()}."]
            ok = False
    return ok


def _checks_ok(resource, form, obj=None):
    unique = _unique_ok(resource, form, obj)
    return (resource.check(form, obj) if resource.check else True) and unique


def _resource_new(resource):
    form = _prepare_form(resource)
    if form.validate_on_submit() and _checks_ok(resource, form):
        obj = resource.model()
        if resource.key == "articles":
            obj.author_id = current_user.id
        values = _form_values(resource, form)
        admin_crud.save(obj, values, entity_type=resource.entity_type, actor=current_user,
                        slug_source=resource.slug_source)
        if resource.publishable and values.get("is_published"):
            admin_crud.set_published(obj, True, entity_type=resource.entity_type, actor=current_user)
        db.session.commit()
        flash(f"Created {resource.singular} '{_label(obj)}'.", "success")
        return redirect(url_for(resource.endpoint("edit"), item_id=obj.id))
    status = 400 if request.method == "POST" else 200
    return render_template("admin/resource_form.html", r=resource, form=form, obj=None, history=[],
                           hub=hub_for(resource)), status


def _resource_edit(resource, item_id):
    obj = db.get_or_404(resource.model, item_id)
    form = _prepare_form(resource, obj)
    if form.validate_on_submit() and _checks_ok(resource, form, obj):
        values = _form_values(resource, form)
        publish = values.pop("is_published", None) if resource.publishable else None
        changes = admin_crud.save(obj, values, entity_type=resource.entity_type, actor=current_user,
                                  slug_source=resource.slug_source)
        if publish is not None and publish != obj.is_published:
            changes.update(admin_crud.set_published(obj, publish, entity_type=resource.entity_type, actor=current_user))
        db.session.commit()
        flash(f"Saved {len(changes)} change{'' if len(changes) == 1 else 's'}." if changes else "No changes to save.",
              "success" if changes else "info")
        return redirect(url_for(resource.endpoint("edit"), item_id=obj.id))
    status = 400 if request.method == "POST" else 200
    return render_template("admin/resource_form.html", r=resource, form=form, obj=obj,
                           history=admin_crud.history(resource.entity_type, obj.id),
                           blockers=admin_crud.blockers(obj), hub=hub_for(resource),
                           completeness=((analytics.completeness_percent(obj), analytics.missing_fields(obj))
                                         if resource.completeness else None)), status


def _resource_delete(resource, item_id):
    obj = db.get_or_404(resource.model, item_id)
    label = _label(obj)
    try:
        admin_crud.delete(obj, entity_type=resource.entity_type, actor=current_user)
    except admin_crud.DeleteBlocked as exc:
        flash(str(exc), "danger")
        return redirect(url_for(resource.endpoint("edit"), item_id=item_id))
    db.session.commit()
    flash(f"Deleted {resource.singular} '{label}'.", "success")
    return redirect(url_for(resource.endpoint()))


def _resource_verify(resource, item_id):
    obj = db.get_or_404(resource.model, item_id)
    try:
        admin_crud.mark_verified(obj, entity_type=resource.entity_type, actor=current_user)
    except ValueError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
        flash(f"Marked '{_label(obj)}' as verified today.", "success")
    return _back(resource.endpoint("edit"), item_id=item_id)


def _resource_publish(resource, item_id):
    obj = db.get_or_404(resource.model, item_id)
    publish = request.form.get("publish") == "1"
    admin_crud.set_published(obj, publish, entity_type=resource.entity_type, actor=current_user)
    db.session.commit()
    flash(f"{'Published' if publish else 'Unpublished'} '{_label(obj)}'.", "success")
    return _back(resource.endpoint())


def _label(obj):
    return getattr(obj, "name", None) or getattr(obj, "title", None) or getattr(obj, "question", None) or f"#{obj.id}"


def _register_resource(resource):
    base = f"/{resource.key}"
    views = [
        ("", "", ["GET"], lambda r=resource: _resource_list(r)),
        ("/new", "new", ["GET", "POST"], lambda r=resource: _resource_new(r)),
        ("/<int:item_id>/edit", "edit", ["GET", "POST"], lambda item_id, r=resource: _resource_edit(r, item_id)),
        ("/<int:item_id>/delete", "delete", ["POST"], lambda item_id, r=resource: _resource_delete(r, item_id)),
    ]
    if resource.verifiable:
        views.append(("/<int:item_id>/verify", "verify", ["POST"], lambda item_id, r=resource: _resource_verify(r, item_id)))
    if resource.publishable:
        views.append(("/<int:item_id>/publish", "publish", ["POST"],
                      lambda item_id, r=resource: _resource_publish(r, item_id)))
    for path, action, methods, view in views:
        name = resource.key + ("_" + action if action else "")
        bp.add_url_rule(base + path, endpoint=name, view_func=view, methods=methods)


for _resource in RESOURCES.values():
    _register_resource(_resource)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
ROLE_LABELS = {Role.STUDENT: "Students", Role.EXPERT: "Experts", Role.ADMIN: "Administrators"}


def _active_admins():
    return User.query.filter_by(role=Role.ADMIN, is_active_account=True).count()


@bp.route("/users")
def users():
    query = User.query
    q = catalog.clean_query(request.args.get("q"))
    role = catalog.pick(request.args.get("role"), ROLE_LABELS, "")
    state = catalog.pick(request.args.get("state"), {"active": 1, "inactive": 1}, "")
    if q:
        query = query.filter(db.or_(catalog.ilike(User.full_name, q), catalog.ilike(User.email, q)))
    if role:
        query = query.filter(User.role == role)
    if state:
        query = query.filter(User.is_active_account.is_(state == "active"))
    if request.args.get("format") == "csv":
        rows = query.order_by(User.created_at).all()
        return csv_response("users.csv", ["id", "name", "email", "role", "active", "demo", "created", "last_login"],
                            [(u.id, u.full_name, u.email, u.role, u.is_active_account, u.is_demo,
                              f"{u.created_at:%Y-%m-%d}", f"{u.last_login_at:%Y-%m-%d %H:%M}" if u.last_login_at else "")
                             for u in rows])
    page = _page(query.order_by(User.created_at.desc()))
    return render_template("admin/users.html", page=page, q=q, role=role, state=state, roles=ROLE_LABELS)


@bp.route("/users/new", methods=["GET", "POST"])
def user_new():
    form = UserCreateForm()
    if form.validate_on_submit():
        email = User.normalize_email(form.email.data)
        if User.query.filter_by(email=email).first():
            form.email.errors.append("An account with this email already exists.")
        else:
            user = User(email=email, full_name=form.full_name.data, role=form.role.data, must_change_password=True)
            user.set_password(form.password.data)
            if user.role == Role.STUDENT:
                user.student_profile = StudentProfile()
            elif user.role == Role.EXPERT:
                user.expert_profile = ExpertProfile(title="Study abroad advisor", is_available=False)
            db.session.add(user)
            db.session.flush()
            log_action("user.create", "user", user.id, note=f"{user.role}: {user.email}", user=current_user)
            notify(user.id, f"Welcome to Globify, {user.first_name}",
                   body="An administrator created your account. Please change your password after signing in.")
            db.session.commit()
            flash(f"Created {user.role} account for {user.email}. Share the temporary password securely.", "success")
            return redirect(url_for("admin.user_edit", user_id=user.id))
    return render_template("admin/user_new.html", form=form), 400 if request.method == "POST" else 200


@bp.route("/users/<int:user_id>", methods=["GET", "POST"])
def user_edit(user_id):
    user = db.get_or_404(User, user_id)
    form = UserEditForm(obj=user)
    if form.validate_on_submit():
        email = User.normalize_email(form.email.data)
        clash = User.query.filter(User.email == email, User.id != user.id).first()
        deactivating = user.is_active_account and not form.is_active_account.data
        if clash:
            form.email.errors.append("Another account already uses this email.")
        elif deactivating and user.id == current_user.id:
            form.is_active_account.errors.append("You can't deactivate your own account.")
        elif deactivating and user.role == Role.ADMIN and _active_admins() <= 1:
            form.is_active_account.errors.append("Keep at least one active administrator.")
        else:
            changes = apply_changes(user, {"full_name": form.full_name.data, "email": email,
                                           "is_active_account": form.is_active_account.data},
                                    entity_type="user", user=current_user)
            db.session.commit()
            flash("Account updated." if changes else "No changes to save.", "success" if changes else "info")
            return redirect(url_for("admin.user_edit", user_id=user.id))
    history = (AuditLog.query.filter(db.or_(db.and_(AuditLog.entity_type == "user", AuditLog.entity_id == user.id),
                                            AuditLog.user_id == user.id))
               .order_by(AuditLog.created_at.desc()).limit(25).all())
    return render_template("admin/user_edit.html", user=user, form=form, reset_form=PasswordResetForm(),
                           history=history), 400 if request.method == "POST" else 200


@bp.route("/users/<int:user_id>/password", methods=["POST"])
def user_password(user_id):
    user = db.get_or_404(User, user_id)
    form = PasswordResetForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)   # also signs the user out everywhere
        user.must_change_password = True
        log_action("user.password_reset", "user", user.id, user=current_user)
        notify(user.id, "Your password was reset by an administrator",
               body="Sign in with the temporary password you were given, then change it.")
        db.session.commit()
        flash(f"Password reset for {user.email}. Share the temporary password securely.", "success")
    else:
        flash(form.password.errors[0] if form.password.errors else "Could not reset the password.", "danger")
    return redirect(url_for("admin.user_edit", user_id=user.id))


# ---------------------------------------------------------------------------
# Students and experts
# ---------------------------------------------------------------------------
def _experts():
    return User.query.filter_by(role=Role.EXPERT, is_active_account=True).order_by(User.full_name).all()


STUDENT_SORTS = {"name": "Name (A to Z)", "-name": "Name (Z to A)", "-registered": "Newest first",
                 "registered": "Oldest first", "-last_login": "Recently signed in", "-applications": "Most applications"}


@bp.route("/students")
def students():
    query = User.query.filter_by(role=Role.STUDENT).join(StudentProfile, StudentProfile.user_id == User.id)
    q = catalog.clean_query(request.args.get("q"))
    expert_id = request.args.get("expert", "")
    state = catalog.pick(request.args.get("state"), {"active": 1, "inactive": 1}, "")
    has_apps = catalog.pick(request.args.get("apps"), {"with": 1, "without": 1}, "")
    docs = catalog.pick(request.args.get("docs"), {"pending": 1, "rejected": 1}, "")
    sort = catalog.pick(request.args.get("sort"), STUDENT_SORTS, "name")
    if q:
        query = query.filter(db.or_(catalog.ilike(User.full_name, q), catalog.ilike(User.email, q)))
    if expert_id == "none":
        query = query.filter(StudentProfile.assigned_expert_id.is_(None))
    elif expert_id.isdigit():
        query = query.filter(StudentProfile.assigned_expert_id == int(expert_id))
    if state:
        query = query.filter(User.is_active_account.is_(state == "active"))
    app_exists = db.exists().where(Application.student_id == User.id)
    if has_apps:
        query = query.filter(app_exists if has_apps == "with" else ~app_exists)
    if docs:
        status = DocumentStatus.PENDING if docs == "pending" else DocumentStatus.REJECTED
        query = query.filter(db.exists().where(Document.student_id == User.id, Document.status == status))
    app_count = (db.select(db.func.count(Application.id)).where(Application.student_id == User.id)
                 .correlate(User).scalar_subquery())
    order = {"name": (User.full_name,), "-name": (User.full_name.desc(),), "-registered": (User.created_at.desc(),),
             "registered": (User.created_at,), "-last_login": (User.last_login_at.is_(None), User.last_login_at.desc()),
             "-applications": (app_count.desc(), User.full_name)}[sort]
    page = _page(query.order_by(*order, User.id))
    ids = [s.id for s in page.items]
    app_counts, open_counts, doc_counts, saved = {}, {}, {}, {}
    if ids:
        for sid, status, n in (db.session.query(Application.student_id, Application.status, db.func.count(Application.id))
                               .filter(Application.student_id.in_(ids)).group_by(Application.student_id, Application.status)):
            app_counts[sid] = app_counts.get(sid, 0) + n
            if status not in ApplicationStatus.CLOSED:
                open_counts[sid] = open_counts.get(sid, 0) + n
        for sid, status, n in (db.session.query(Document.student_id, Document.status, db.func.count(Document.id))
                               .filter(Document.student_id.in_(ids)).group_by(Document.student_id, Document.status)):
            doc_counts.setdefault(sid, {})[status] = n
        saved = dict(db.session.query(ShortlistItem.student_id, db.func.count(ShortlistItem.id))
                     .filter(ShortlistItem.student_id.in_(ids)).group_by(ShortlistItem.student_id).all())
    base = User.query.filter_by(role=Role.STUDENT)
    summary = {
        "total": base.count(),
        "active": base.filter(User.is_active_account.is_(True)).count(),
        "unassigned": base.join(StudentProfile, StudentProfile.user_id == User.id)
                          .filter(StudentProfile.assigned_expert_id.is_(None), User.is_active_account.is_(True)).count(),
        "pending_docs": (db.session.query(db.func.count(db.func.distinct(Document.student_id)))
                         .filter(Document.status == DocumentStatus.PENDING).scalar() or 0),
    }
    return render_template("admin/students.html", page=page, q=q, expert_id=expert_id, experts=_experts(),
                           state=state, has_apps=has_apps, docs=docs, sort=sort, sorts=STUDENT_SORTS,
                           app_counts=app_counts, open_counts=open_counts, doc_counts=doc_counts, saved=saved,
                           summary=summary)


@bp.route("/students/<int:student_id>")
def student_detail(student_id):
    student = User.query.filter_by(id=student_id, role=Role.STUDENT).first_or_404()
    return render_template(
        "admin/student_detail.html", student=student, profile=student.student_profile, experts=_experts(),
        apps=student.applications.order_by(Application.updated_at.desc()).all(),
        docs=Document.query.filter_by(student_id=student.id).order_by(Document.uploaded_at.desc()).all(),
        appts=Appointment.query.filter_by(student_id=student.id).order_by(Appointment.scheduled_at.desc()).all(),
        notes=StudentNote.query.filter_by(student_id=student.id).order_by(StudentNote.created_at.desc()).all(),
        checklist=doc_service.checklist(student.id),
        shortlist=student.shortlist_items.order_by(ShortlistItem.created_at.desc()).all(),
        open_tasks=Task.query.filter(Task.student_id == student.id, Task.status != TaskStatus.DONE).count())


@bp.route("/students/<int:student_id>/assign", methods=["POST"])
def assign_expert(student_id):
    student = User.query.filter_by(id=student_id, role=Role.STUDENT).first_or_404()
    profile = student.student_profile or StudentProfile(user_id=student.id)
    db.session.add(profile)
    raw = request.form.get("expert_id", "")
    expert = None
    if raw and raw != str(NONE_ID):
        expert = User.query.filter_by(id=catalog.positive_int(raw) or 0, role=Role.EXPERT, is_active_account=True).first()
        if expert is None:
            flash("Choose an active expert.", "danger")
            return _back("admin.students")
    old = profile.assigned_expert
    if (old.id if old else None) == (expert.id if expert else None):
        flash("No change.", "info")
        return _back("admin.students")
    apply_changes(profile, {"assigned_expert_id": expert.id if expert else None}, entity_type="student_profile",
                  user=current_user)
    if expert:
        notify(student.id, f"{expert.full_name} is now your study abroad expert",
               body="You can message them and book appointments from your dashboard.", link="/student/messages",
               category=NotificationCategory.PROFILE)
        notify(expert.id, f"New student assigned: {student.full_name}", link=f"/expert/students/{student.id}",
               category=NotificationCategory.PROFILE)
    if old and old.id != (expert.id if expert else None):
        notify(old.id, f"{student.full_name} has been reassigned", body="You no longer have access to this student.")
    db.session.commit()
    flash(f"{student.full_name} is now assigned to {expert.full_name}." if expert else
          f"{student.full_name} no longer has an assigned expert.", "success")
    return _back("admin.students")


@bp.route("/experts")
def experts():
    q = catalog.clean_query(request.args.get("q")).lower()
    availability = catalog.pick(request.args.get("availability"), {"open": 1, "paused": 1}, "")
    state = catalog.pick(request.args.get("state"), {"active": 1, "inactive": 1}, "")
    rows = []
    for row in analytics.expert_workload():
        e, p = row["expert"], row["expert"].expert_profile
        haystack = " ".join([e.full_name, e.email, (p.specializations or "") if p else "", (p.countries or "") if p else "",
                             (p.languages or "") if p else ""]).lower()
        if q and q not in haystack:
            continue
        if availability and bool(p and p.is_available) != (availability == "open"):
            continue
        if state and e.is_active_account != (state == "active"):
            continue
        rows.append(row)
    unassigned = (StudentProfile.query.join(User, User.id == StudentProfile.user_id)
                  .filter(StudentProfile.assigned_expert_id.is_(None), User.is_active_account.is_(True)).count())
    return render_template("admin/experts.html", rows=rows, q=request.args.get("q", ""), availability=availability,
                           state=state, unassigned=unassigned, total=User.query.filter_by(role=Role.EXPERT).count())


@bp.route("/experts/<int:user_id>", methods=["GET", "POST"])
def expert_edit(user_id):
    expert = User.query.filter_by(id=user_id, role=Role.EXPERT).first_or_404()
    profile = expert.expert_profile or ExpertProfile(user_id=expert.id)
    db.session.add(profile)
    form = ExpertProfileForm(obj=profile)
    if form.validate_on_submit():
        clean = lambda v: ", ".join(p.strip() for p in (v or "").split(",") if p.strip()) or None  # noqa: E731
        changes = apply_changes(profile, {
            "title": form.title.data, "bio": form.bio.data or None, "specializations": clean(form.specializations.data),
            "countries": clean(form.countries.data), "languages": form.languages.data or None,
            "years_experience": form.years_experience.data, "is_available": form.is_available.data,
        }, entity_type="expert_profile", user=current_user)
        db.session.commit()
        flash("Expert profile saved." if changes else "No changes to save.", "success" if changes else "info")
        return redirect(url_for("admin.expert_edit", user_id=expert.id))
    students = (User.query.join(StudentProfile, StudentProfile.user_id == User.id)
                .filter(StudentProfile.assigned_expert_id == expert.id).order_by(User.full_name).all())
    workload = next((w for w in analytics.expert_workload() if w["expert"].id == expert.id), None)
    return render_template("admin/expert_edit.html", expert=expert, form=form, students=students, workload=workload), \
        400 if request.method == "POST" else 200


# ---------------------------------------------------------------------------
# Operations: applications, documents, appointments
# ---------------------------------------------------------------------------
@bp.route("/applications")
def applications():
    query = Application.query.join(Program).join(University).join(User, User.id == Application.student_id)
    status = catalog.pick(request.args.get("status"), ApplicationStatus.LABELS, "")
    q = catalog.clean_query(request.args.get("q"))
    if status:
        query = query.filter(Application.status == status)
    if q:
        query = query.filter(db.or_(catalog.ilike(User.full_name, q), catalog.ilike(Program.name, q),
                                    catalog.ilike(University.name, q)))
    query = query.order_by(Application.updated_at.desc())
    if request.args.get("format") == "csv":
        return csv_response("applications.csv",
                            ["id", "student", "email", "program", "university", "country", "status", "target_date",
                             "submitted_on", "decided_on", "updated"],
                            [(a.id, a.student.full_name, a.student.email, a.program.name, a.program.university.name,
                              a.program.university.country.name, a.status_label, a.personal_deadline, a.submitted_on,
                              a.decided_on, f"{a.updated_at:%Y-%m-%d}") for a in query.all()])
    counts = dict(db.session.query(Application.status, db.func.count(Application.id)).group_by(Application.status).all())
    return render_template("admin/applications.html", page=_page(query), status=status, q=q,
                           statuses=ApplicationStatus.LABELS, counts=counts, today=date.today())


@bp.route("/documents")
def documents():
    query = Document.query.join(User, User.id == Document.student_id)
    status = catalog.pick(request.args.get("status"), DocumentStatus.LABELS, "")
    category = catalog.pick(request.args.get("category"), Document.CATEGORY_LABELS, "")
    q = catalog.clean_query(request.args.get("q"))
    if status:
        query = query.filter(Document.status == status)
    if category:
        query = query.filter(Document.category == category)
    if q:
        query = query.filter(db.or_(catalog.ilike(User.full_name, q), catalog.ilike(Document.title, q)))
    page = _page(query.order_by(Document.uploaded_at.desc()))
    return render_template("admin/documents.html", page=page, status=status, category=category, q=q,
                           statuses=DocumentStatus.LABELS, categories=Document.CATEGORY_LABELS,
                           review_form=DocumentReviewForm())


@bp.route("/documents/<int:document_id>")
def document_detail(document_id):
    doc = db.get_or_404(Document, document_id)
    return render_template("admin/document_detail.html", doc=doc, student=doc.student,
                           profile=doc.student.student_profile, history=doc_service.history(doc),
                           next_doc=doc_service.next_pending(doc, None), review_form=DocumentReviewForm(),
                           preview=doc_service.preview_kind(doc))


@bp.route("/documents/<int:document_id>/review", methods=["POST"])
def document_review(document_id):
    doc = db.get_or_404(Document, document_id)
    form = DocumentReviewForm()
    if form.validate_on_submit():
        try:
            doc_service.review(doc, current_user, form.status.data, form.note.data)
        except ValueError as exc:
            flash(str(exc), "danger")
        else:
            db.session.commit()
            flash(f"{doc.title}: {doc.status_label.lower()}.", "success")
    return _back("admin.documents")


@bp.route("/appointments")
def appointments():
    query = Appointment.query
    status = catalog.pick(request.args.get("status"), AppointmentStatus.LABELS, "")
    when = catalog.pick(request.args.get("when"), {"upcoming": 1, "past": 1}, "")
    if status:
        query = query.filter(Appointment.status == status)
    if when == "upcoming":
        query = query.filter(Appointment.scheduled_at >= utcnow()).order_by(Appointment.scheduled_at)
    else:
        if when == "past":
            query = query.filter(Appointment.scheduled_at < utcnow())
        query = query.order_by(Appointment.scheduled_at.desc())
    return render_template("admin/appointments.html", page=_page(query), status=status, when=when,
                           statuses=AppointmentStatus.LABELS, can_cancel=appt_service.student_can_modify)


@bp.route("/appointments/<int:appointment_id>/cancel", methods=["POST"])
def appointment_cancel(appointment_id):
    appt = db.get_or_404(Appointment, appointment_id)
    try:
        appt_service.cancel(appt, current_user, request.form.get("reason"))
        # cancel() tells the student (the admin is not the student); the expert needs telling too.
        notify(appt.expert_id, "Appointment cancelled by an administrator",
               body=f"{appt.consultation_type} with {appt.student.full_name}", link="/expert/appointments",
               category=NotificationCategory.APPOINTMENT)
    except appt_service.AppointmentError as exc:
        flash(str(exc), "danger")
    else:
        db.session.commit()
        flash("Appointment cancelled. Both people have been notified.", "success")
    return _back("admin.appointments")


# ---------------------------------------------------------------------------
# Communication: announcements and contact messages
# ---------------------------------------------------------------------------
@bp.route("/notifications", methods=["GET", "POST"])
def notifications():
    form = BroadcastForm()
    if form.validate_on_submit():
        query = User.query.filter_by(is_active_account=True)
        if form.audience.data != "all":
            query = query.filter_by(role=form.audience.data)
        recipients = query.all()
        for user in recipients:
            notify(user.id, form.title.data, body=form.body.data or None, link=form.link.data or None,
                   category=NotificationCategory.SYSTEM)
        log_action("notification.broadcast", note=f"{form.audience.data}: {form.title.data}"[:255], user=current_user)
        db.session.commit()
        flash(f"Sent to {len(recipients)} {'person' if len(recipients) == 1 else 'people'}.", "success")
        return redirect(url_for("admin.notifications"))
    sent = (AuditLog.query.filter_by(action="notification.broadcast").order_by(AuditLog.created_at.desc())
            .limit(20).all())
    audience_counts = {"all": User.query.filter_by(is_active_account=True).count(),
                       **{r: User.query.filter_by(role=r, is_active_account=True).count()
                          for r in (Role.STUDENT, Role.EXPERT, Role.ADMIN)}}
    return render_template("admin/notifications.html", form=form, sent=sent, audience_counts=audience_counts), \
        400 if request.method == "POST" else 200


@bp.route("/contact")
def contact_messages():
    status = catalog.pick(request.args.get("status"), ContactStatus.LABELS, "")
    query = ContactMessage.query
    if status:
        query = query.filter_by(status=status)
    page = _page(query.order_by(ContactMessage.created_at.desc()))
    counts = dict(db.session.query(ContactMessage.status, db.func.count(ContactMessage.id))
                  .group_by(ContactMessage.status).all())
    return render_template("admin/contact.html", page=page, status=status, statuses=ContactStatus.LABELS,
                           counts=counts, tones=ContactStatus.TONES)


@bp.route("/contact/<int:message_id>/status", methods=["POST"])
def contact_status(message_id):
    msg = db.get_or_404(ContactMessage, message_id)
    form = ContactStatusForm()
    if form.validate_on_submit():
        apply_changes(msg, {"status": form.status.data}, entity_type="contact_message", user=current_user)
        db.session.commit()
        flash("Status updated.", "success")
    return _back("admin.contact_messages")


# ---------------------------------------------------------------------------
# Settings and audit log
# ---------------------------------------------------------------------------
@bp.route("/settings", methods=["GET", "POST"])
def settings():
    values = settings_service.all_settings()
    errors = {}
    if request.method == "POST":
        submitted = {}
        for s in settings_service.SETTINGS:
            if s.kind == "bool":
                submitted[s.key] = request.form.get(s.key) == "1"
            else:
                submitted[s.key] = (request.form.get(s.key) or "").strip()
        if len(submitted["announcement"]) > 300:
            errors["announcement"] = "Keep the announcement under 300 characters."
        if submitted["announcement_tone"] not in ("info", "warning"):
            errors["announcement_tone"] = "Choose a banner style."
        email = submitted["support_email"]
        if email and ("@" not in email or " " in email or len(email) > 255):
            errors["support_email"] = "Enter a valid email address."
        if not errors:
            changed = settings_service.update(submitted, current_user)
            db.session.commit()
            flash(f"Saved {len(changed)} setting{'' if len(changed) == 1 else 's'}." if changed else "No changes to save.",
                  "success" if changed else "info")
            return redirect(url_for("admin.settings"))
        values = {**values, **submitted}
    history = (AuditLog.query.filter_by(action="settings.update").order_by(AuditLog.created_at.desc()).limit(15).all())
    return render_template("admin/settings.html", settings=settings_service.SETTINGS, values=values, errors=errors,
                           history=history), 400 if errors else 200


@bp.route("/audit-logs")
def audit_logs():
    query = AuditLog.query
    action = catalog.clean_query(request.args.get("action"))
    entity = catalog.clean_query(request.args.get("entity"))
    who = catalog.clean_query(request.args.get("user"))
    start = request.args.get("from", "")
    end = request.args.get("to", "")
    if action:
        query = query.filter(catalog.ilike(AuditLog.action, action))
    if entity:
        query = query.filter(AuditLog.entity_type == entity)
    if who:
        query = query.outerjoin(User, User.id == AuditLog.user_id).filter(
            db.or_(catalog.ilike(User.full_name, who), catalog.ilike(User.email, who)))
    try:
        if start:
            query = query.filter(AuditLog.created_at >= datetime.combine(date.fromisoformat(start), time.min))
        if end:
            query = query.filter(AuditLog.created_at < datetime.combine(date.fromisoformat(end) + timedelta(days=1),
                                                                       time.min))
    except ValueError:
        flash("Dates must be in YYYY-MM-DD format.", "warning")
    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if request.args.get("format") == "csv":
        return csv_response("audit-log.csv",
                            ["when_utc", "action", "user", "entity", "entity_id", "field", "old", "new", "note", "ip"],
                            [(f"{l.created_at:%Y-%m-%d %H:%M:%S}", l.action, l.user.email if l.user else "",
                              l.entity_type, l.entity_id, l.field_name, l.old_value, l.new_value, l.note, l.ip_address)
                             for l in query.limit(10000).all()])
    entities = [e for (e,) in db.session.query(AuditLog.entity_type).filter(AuditLog.entity_type.isnot(None))
                .distinct().order_by(AuditLog.entity_type)]
    return render_template("admin/audit_logs.html", logs=_page(query, per_page=50), action=action, entity=entity,
                           who=who, start=start, end=end, entities=entities)
