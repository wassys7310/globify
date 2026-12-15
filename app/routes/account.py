"""Account settings for every signed-in user: name, email, password and active sessions."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms.account import AccountDetailsForm, ChangePasswordForm
from app.models import User
from app.services.audit import apply_changes, log_action
from app.services.notification_service import notify

bp = Blueprint("account", __name__)


@bp.before_request
@login_required
def _require_login():
    return None


def _stay_signed_in(user):
    """After bumping the session version, re-issue this browser's session so only the others end."""
    remember = session.get("_remember") == "set" or bool(request.cookies.get("remember_token"))
    login_user(user, remember=remember, fresh=True)


@bp.route("/", methods=["GET", "POST"])
def settings():
    details = AccountDetailsForm(obj=current_user)
    if details.validate_on_submit():
        email = User.normalize_email(details.email.data)
        email_changed = email != current_user.email
        if email_changed and not current_user.check_password(details.current_password.data or ""):
            details.current_password.errors.append("Enter your current password to change your email.")
        elif email_changed and User.query.filter(User.email == email, User.id != current_user.id).first():
            details.email.errors.append("Another account already uses this email.")
        else:
            old_email = current_user.email
            changes = apply_changes(current_user, {"full_name": details.full_name.data, "email": email},
                                    entity_type="user", user=current_user)
            if email_changed:
                notify(current_user.id, "Your sign-in email was changed",
                       body=f"From {old_email} to {email}. If this wasn't you, contact support now.")
            db.session.commit()
            flash("Account details saved." if changes else "No changes to save.", "success" if changes else "info")
            return redirect(url_for("account.settings"))
    status = 400 if request.method == "POST" else 200
    return render_template("account/settings.html", details=details, password_form=ChangePasswordForm(user=current_user)), status


@bp.route("/password", methods=["GET", "POST"])
def password():
    form = ChangePasswordForm(user=current_user)
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            form.current_password.errors.append("That isn't your current password.")
            log_action("auth.password_change_failed", "user", current_user.id, user=current_user)
            db.session.commit()
        else:
            user = current_user._get_current_object()
            user.set_password(form.new_password.data)   # also ends every other session
            user.must_change_password = False
            log_action("auth.password_changed", "user", user.id, user=user)
            notify(user.id, "Your password was changed",
                   body="Other devices have been signed out. If this wasn't you, contact support now.")
            db.session.commit()
            _stay_signed_in(user)
            flash("Password changed. You've been signed out on other devices.", "success")
            return redirect(url_for("account.settings"))
    forced = current_user.must_change_password
    return render_template("account/password.html", form=form, forced=forced), 400 if request.method == "POST" else 200


@bp.route("/sign-out-everywhere", methods=["POST"])
def sign_out_everywhere():
    user = current_user._get_current_object()
    user.revoke_sessions()
    log_action("auth.sessions_revoked", "user", user.id, user=user)
    db.session.commit()
    if request.form.get("include_this") == "1":
        logout_user()
        session.clear()
        flash("You've been signed out on all devices.", "success")
        return redirect(url_for("auth.login"))
    _stay_signed_in(user)
    flash("Signed out on all other devices.", "success")
    return redirect(url_for("account.settings"))
