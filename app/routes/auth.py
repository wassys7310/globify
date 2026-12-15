"""Sign in, registration and sign out for all roles."""
from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.forms.auth import LOGIN_CONTEXTS, LoginForm, RegistrationForm
from app.models import NotificationCategory, Role, StudentProfile, User, utcnow
from app.navigation import dashboard_url_for
from app.services import security
from app.services.audit import log_action
from app.services.notification_service import notify
from app.utils.choices import COUNTRY_SUGGESTIONS
from app.utils.security import is_safe_redirect_url

bp = Blueprint("auth", __name__)

# Compared against when an email is unknown so response time does not reveal which accounts exist.
_DUMMY_HASH = generate_password_hash("timing-equaliser")


def _demo_accounts():
    """Development only: the main demo account(s) for each role (admin@, expert@, expert2@, student@...)."""
    if not current_app.config.get("SHOW_DEMO_ACCOUNTS"):
        return []
    accounts = []
    for role, count in ((Role.STUDENT, 2), (Role.EXPERT, 2), (Role.ADMIN, 1)):
        rows = User.query.filter_by(is_demo=True, role=role).all()
        accounts += sorted(rows, key=lambda u: (len(u.email), u.email))[:count]
    return accounts


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(dashboard_url_for(current_user))

    form = LoginForm()
    if request.method == "GET" and request.args.get("as") in LOGIN_CONTEXTS:
        form.role.data = request.args["as"]      # /login?as=expert opens the Expert option
    if form.validate_on_submit():
        email = User.normalize_email(form.email.data)
        if security.login_blocked(email):
            # Don't check the password at all while locked: the response must not reveal whether it was right.
            log_action("auth.login_throttled", note=email[:255])
            db.session.commit()
            current_app.logger.warning("Sign-in throttled (too many failures) from %s", request.remote_addr)
            flash("Too many sign-in attempts. Please wait 15 minutes and try again.", "danger")
            return render_template("auth/login.html", form=form, demo_accounts=_demo_accounts(),
                                   contexts=LOGIN_CONTEXTS), 429
        user = User.query.filter_by(email=email).first()

        if user is None:
            User(password_hash=_DUMMY_HASH).check_password(form.password.data)
            valid = False
        else:
            valid = user.check_password(form.password.data)

        if not valid:
            log_action("auth.login_failed", "user", user.id if user else None, note=email[:255])
            db.session.commit()
            flash("The email or password is incorrect.", "danger")
        elif not user.is_active_account:
            log_action("auth.login_blocked", "user", user.id, user=user, note="Inactive account")
            db.session.commit()
            flash("This account is deactivated. Contact support to restore access.", "danger")
        elif form.role.data and form.role.data != user.role:
            # The chosen option never grants anything: permissions come from the stored role. A mismatch is
            # refused (no session is created) and audited, without revealing the account's actual role.
            log_action("auth.login_wrong_context", "user", user.id, user=user,
                       note=f"Chose {form.role.data}")
            db.session.commit()
            flash(f"This account can't sign in as {LOGIN_CONTEXTS[form.role.data][0]}. "
                  "Choose the sign-in option that matches your account.", "danger")
        else:
            next_url = request.args.get("next")
            session.clear()  # fresh session on privilege change
            session.permanent = True  # expires after PERMANENT_SESSION_LIFETIME without activity
            login_user(user, remember=form.remember.data)
            user.last_login_at = utcnow()
            log_action("auth.login", "user", user.id, user=user)
            db.session.commit()
            if user.must_change_password:
                flash("Please choose a new password before you continue.", "warning")
                return redirect(url_for("account.password"))
            flash(f"Welcome back, {user.first_name}.", "success")
            if next_url and is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(dashboard_url_for(user))

    return render_template("auth/login.html", form=form, demo_accounts=_demo_accounts(), contexts=LOGIN_CONTEXTS)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(dashboard_url_for(current_user))

    from app.services.settings import get as get_setting
    if not get_setting("registration_open"):
        return render_template("auth/register_closed.html"), 403

    form = RegistrationForm()
    if request.method == "POST" and security.registration_blocked():
        flash("Too many accounts have been created from your network recently. Please try again later.", "danger")
        return render_template("auth/register.html", form=form, countries=COUNTRY_SUGGESTIONS), 429
    if form.validate_on_submit():
        user = User(
            email=User.normalize_email(form.email.data),
            full_name=form.full_name.data.strip(),
            role=Role.STUDENT,
        )
        user.set_password(form.password.data)
        user.student_profile = StudentProfile(
            country=form.country.data.strip(),
            phone=(form.phone.data or "").strip() or None,
            current_education=form.current_education.data,
            field_of_study=form.field_of_study.data.strip(),
            graduation_year=form.graduation_year.data,
        )
        db.session.add(user)
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            form.email.errors.append("An account with this email already exists. Try signing in.")
            return render_template("auth/register.html", form=form, countries=COUNTRY_SUGGESTIONS), 400

        log_action("auth.register", "user", user.id, user=user)
        notify(user.id, "Complete your profile",
               body="A complete profile helps you and your expert plan the right options.",
               link=url_for("student.profile"), category=NotificationCategory.PROFILE)
        db.session.commit()

        session.clear()
        session.permanent = True
        login_user(user)
        flash("Your account is ready. Next, complete your profile.", "success")
        return redirect(url_for("student.profile"))

    status = 400 if request.method == "POST" else 200
    return render_template("auth/register.html", form=form, countries=COUNTRY_SUGGESTIONS), status


@bp.route("/logout", methods=["POST"])
def logout():
    return sign_out()


def sign_out():
    """End the session and return to the homepage.

    Also used when the logout form's CSRF token has expired (a page left open for hours, or a
    session renewed from the "keep me signed in" cookie): signing out must always work, otherwise
    the user is stuck on an error page and still signed in. Signing out an already signed-out
    browser (an old tab) just returns to the homepage.
    """
    if current_user.is_authenticated:
        log_action("auth.logout", "user", current_user.id)
        db.session.commit()
    # Clear the session first: logout_user() then leaves its "_remember = clear" marker in the new
    # session, which makes Flask-Login delete the "keep me signed in" cookie. In the other order
    # the marker is wiped, the cookie survives and the next page signs the user straight back in.
    session.clear()
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))
