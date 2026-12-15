from app.models import AuditLog, Notification, Role, User
from tests.conftest import login, make_user

VALID_REGISTRATION = {
    "full_name": "New Student", "email": "New.Student@Test.io", "password": "Secure123pass",
    "confirm_password": "Secure123pass", "country": "India", "phone": "+91 98765 43210",
    "current_education": "Bachelor's (completed)", "field_of_study": "Computer Science",
    "graduation_year": "2024", "accept_terms": "y",
}


def test_register_creates_student_with_profile_and_redirects(client, app):
    response = client.post("/register", data=VALID_REGISTRATION)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/student/profile")

    user = User.query.filter_by(email="new.student@test.io").one()  # email normalised
    assert user.role == Role.STUDENT
    assert user.student_profile.field_of_study == "Computer Science"
    assert user.password_hash != "Secure123pass"
    assert user.check_password("Secure123pass")
    assert Notification.query.filter_by(user_id=user.id).count() == 1
    assert AuditLog.query.filter_by(action="auth.register", entity_id=user.id).count() == 1


def test_register_rejects_duplicate_email(client, users):
    data = dict(VALID_REGISTRATION, email="student@test.io")
    response = client.post("/register", data=data)
    assert response.status_code == 400
    assert b"already exists" in response.data


def test_register_rejects_mismatched_and_weak_passwords(client, app):
    response = client.post("/register", data=dict(VALID_REGISTRATION, confirm_password="Different123"))
    assert b"Passwords do not match" in response.data
    response = client.post("/register", data=dict(VALID_REGISTRATION, password="onlyletters", confirm_password="onlyletters"))
    assert b"one letter and one number" in response.data
    assert User.query.count() == 0


def test_register_cannot_choose_role(client, app):
    client.post("/register", data=dict(VALID_REGISTRATION, role="admin"))
    assert User.query.one().role == Role.STUDENT


def test_login_redirects_each_role_to_its_dashboard(client, users):
    for role, path in ((Role.STUDENT, "/student/dashboard"), (Role.EXPERT, "/expert/dashboard"), (Role.ADMIN, "/admin/dashboard")):
        response = login(client, users[role].email)
        assert response.headers["Location"].endswith(path)
        client.post("/logout")


def test_login_is_case_insensitive_on_email(client, users):
    assert login(client, "STUDENT@test.io").status_code == 302


def test_login_with_wrong_password_fails_and_is_audited(client, users):
    response = login(client, "student@test.io", "wrong-password1")
    assert response.status_code == 200
    assert b"email or password is incorrect" in response.data
    assert AuditLog.query.filter_by(action="auth.login_failed").count() == 1


def test_unknown_email_gets_same_message(client, users):
    response = login(client, "nobody@test.io")
    assert b"email or password is incorrect" in response.data


def test_inactive_user_cannot_log_in(client, app):
    make_user(Role.STUDENT, "inactive@test.io", active=False)
    response = login(client, "inactive@test.io")
    assert b"deactivated" in response.data
    assert client.get("/student/dashboard").status_code == 302


def test_successful_login_records_audit_and_last_login(client, users):
    login(client, "admin@test.io")
    assert AuditLog.query.filter_by(action="auth.login").count() == 1
    assert users[Role.ADMIN].last_login_at is not None


def test_next_parameter_is_honoured_only_for_local_urls(client, users):
    response = login(client, "student@test.io", next="/student/profile")
    assert response.headers["Location"].endswith("/student/profile")
    client.post("/logout")
    for evil in ("https://evil.example/phish", "//evil.example", "/\\evil.example"):
        response = login(client, "student@test.io", next=evil)
        assert "evil" not in response.headers["Location"]
        client.post("/logout")


def test_logout_requires_post(client, users):
    login(client, "student@test.io")
    assert client.get("/logout").status_code == 405
    client.post("/logout")
    assert client.get("/student/dashboard").status_code == 302


def test_authenticated_user_visiting_login_is_redirected(client, users):
    login(client, "expert@test.io")
    assert client.get("/login").headers["Location"].endswith("/expert/dashboard")


def test_csrf_is_enforced_when_enabled(users):
    from app import create_app
    from app.extensions import db

    app = create_app("testing")
    app.config["WTF_CSRF_ENABLED"] = True
    with app.app_context():
        db.create_all()
        response = app.test_client().post("/login", data={"email": "x@test.io", "password": "whatever1"})
        assert response.status_code == 400
        db.drop_all()


def test_sign_out_still_works_with_an_expired_form_token(app, client, users):
    """A page left open for hours (or a session renewed from "keep me signed in") has a stale CSRF
    token; pressing Sign out must still sign the user out instead of showing an error."""
    login(client, "student@test.io")
    app.config["WTF_CSRF_ENABLED"] = True
    # A forged cross-site post is still refused ...
    assert client.post("/logout", data={"csrf_token": "x"}, headers={"Origin": "https://evil.example"}).status_code == 400
    assert client.get("/student/dashboard").status_code == 200
    # ... but our own Sign out button (same origin) signs out even with an expired token.
    response = client.post("/logout", data={"csrf_token": "stale-token"}, headers={"Origin": "http://localhost"})
    assert response.status_code == 302 and response.headers["Location"].endswith("/")
    app.config["WTF_CSRF_ENABLED"] = False
    assert client.get("/student/dashboard").status_code == 302


def test_sign_out_from_an_old_tab_when_already_signed_out(client, users):
    login(client, "student@test.io")
    client.post("/logout")
    response = client.post("/logout")
    assert response.status_code == 302 and response.headers["Location"].endswith("/")


def test_header_shows_sign_in_when_signed_out_and_sign_out_when_signed_in(client, users):
    def header():
        html = client.get("/").get_data(as_text=True)
        return html[html.find('<div class="navbar-actions">'):html.find("</header>")]
    assert ">Sign in<" in header() and "Sign out" not in header()
    login(client, "student@test.io")
    assert "Sign out" in header() and ">Sign in<" not in header()
    client.post("/logout")
    assert ">Sign in<" in header() and "Sign out" not in header()


def test_sign_out_with_keep_me_signed_in_really_signs_out(client, users):
    """Signing out must also delete the "keep me signed in" cookie, or the next page signs the user back in."""
    client.post("/login", data={"email": "student@test.io", "password": "Passw0rd-test", "remember": "y"})
    assert client.get_cookie("remember_token") is not None
    response = client.post("/logout")
    assert "remember_token=;" in " ".join(response.headers.getlist("Set-Cookie"))
    assert client.get_cookie("remember_token") is None
    html = client.get("/").get_data(as_text=True)
    assert ">Sign in<" in html and "Sign out" not in html
    assert client.get("/student/dashboard").status_code == 302
