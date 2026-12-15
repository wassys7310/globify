"""Notification inbox shared by every signed-in role."""
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Notification, NotificationCategory
from app.services import catalog
from app.services.notification_service import unread_count
from app.utils.security import is_safe_redirect_url

bp = Blueprint("notifications", __name__)

PER_PAGE = 20
SHOW = {"all": "All", "unread": "Unread"}
CATEGORY_LABELS = {
    NotificationCategory.DEADLINE: "Deadlines", NotificationCategory.DOCUMENT: "Documents",
    NotificationCategory.APPLICATION: "Applications", NotificationCategory.APPOINTMENT: "Appointments",
    NotificationCategory.SCHOLARSHIP: "Scholarships", NotificationCategory.MESSAGE: "Messages",
    NotificationCategory.PROFILE: "Profile", NotificationCategory.SYSTEM: "General",
}


@bp.before_request
@login_required
def _require_login():
    return None


def _own(notification_id):
    return Notification.query.filter_by(id=notification_id, user_id=current_user.id).first_or_404()


@bp.route("/")
def index():
    show = catalog.pick(request.args.get("show"), SHOW, "all")
    category = catalog.pick(request.args.get("category"), CATEGORY_LABELS, "")
    query = Notification.query.filter_by(user_id=current_user.id)
    if show == "unread":
        query = query.filter_by(is_read=False)
    if category:
        query = query.filter_by(category=category)
    page = catalog.paginate(query.order_by(Notification.created_at.desc(), Notification.id.desc()), request.args,
                            per_page=PER_PAGE)
    used = {c for (c,) in db.session.query(Notification.category).filter_by(user_id=current_user.id).distinct()}
    return render_template("notifications/index.html", page=page, show=show, shows=SHOW, category=category,
                           categories={k: v for k, v in CATEGORY_LABELS.items() if k in used},
                           unread=unread_count(current_user.id))


@bp.route("/<int:notification_id>/open")
def open(notification_id):  # noqa: A001 - route name mirrors the action
    n = _own(notification_id)
    if not n.is_read:
        n.is_read = True
        db.session.commit()
    target = n.link if n.link and is_safe_redirect_url(n.link) else url_for("notifications.index")
    return redirect(target)


@bp.route("/<int:notification_id>/read", methods=["POST"])
def mark_read(notification_id):
    n = _own(notification_id)
    n.is_read = request.form.get("unread") != "1" if not request.is_json else not (request.get_json() or {}).get("unread")
    db.session.commit()
    if request.is_json or request.accept_mimetypes.best == "application/json":
        return jsonify(id=n.id, is_read=n.is_read, unread=unread_count(current_user.id))
    return redirect(request.referrer if is_safe_redirect_url(request.referrer) else url_for("notifications.index"))


@bp.route("/read-all", methods=["POST"])
def mark_all_read():
    changed = (Notification.query.filter_by(user_id=current_user.id, is_read=False)
               .update({"is_read": True}, synchronize_session=False))
    db.session.commit()
    if request.is_json or request.accept_mimetypes.best == "application/json":
        return jsonify(updated=changed, unread=0)
    flash("All notifications marked as read." if changed else "You're all caught up.", "success")
    return redirect(url_for("notifications.index"))


@bp.route("/<int:notification_id>/delete", methods=["POST"])
def delete(notification_id):
    db.session.delete(_own(notification_id))
    db.session.commit()
    return redirect(request.referrer if is_safe_redirect_url(request.referrer) else url_for("notifications.index"))


@bp.route("/api/summary")
def summary():
    """Unread count and the latest five, for the topbar bell (polled by notifications.js)."""
    latest = (Notification.query.filter_by(user_id=current_user.id)
              .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(5).all())
    return jsonify(unread=unread_count(current_user.id), items=[{
        "id": n.id, "title": n.title, "body": n.body or "", "is_read": n.is_read, "icon": n.icon_name,
        "created_at": n.created_at.isoformat() + "Z", "url": url_for("notifications.open", notification_id=n.id),
    } for n in latest])
