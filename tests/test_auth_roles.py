"""Role-based sign-in paths on the single existing authentication system, role-aware navigation,
logout, and stale-session protection."""
import pytest

from app.extensions import db
from app.models import AuditLog, Role, User
from tests.conftest import PASSWORD, make_user


@pytest.fixture
def people(app):
    return {
        "student": make_user(Role.STUDENT, "stu@test.io", "Sam Student"),
        "expert": make_user(Role.EXPERT, "exp@test.io", "Eva Expert"),
        "admin": make_user(Role.ADMIN, "adm@test.io", "Ada Admin"),
    }


def _sign_in(client, email, role, password=PASSWORD, **params):
    return client.post("/login", query_string=params, data={"email": email, "password": password, "role": role})


def _header(html):
    return html[html.find("<header"):html.find("</header>")]


# 1-2. Logged-out navigation -----------------------------------------------------------------
def test_logged_out_header_shows_log_in_and_sign_up_only(client, app):
    header = _header(client.get("/").get_data(as_text=True))
    assert 'href="/login"' in header and ">Sign in<" in header and ">Get started<" in header
    assert "Sign out" not in header and "Dashboard" not in header


def test_login_page_offers_three_sign_in_options(client, app):
    html = client.get("/login").get_data(as_text=True)
    for value, label in (("student", "Student"), ("expert", "Expert"), ("admin", "Admin")):
        assert f'name="role" value="{value}"' in html and label in html
    assert "<legend" in html and 'aria-describedby="role-expert-desc"' in html
    assert 'value="expert" checked' in client.get("/login?as=expert").get_data(as_text=True)


# 3-5, 7-9. Each role signs in through its own option and lands on its own workspace ----------------
@pytest.mark.parametrize("role,endpoint,label", [
    ("student", "/student/dashboard", "Dashboard"),
    ("expert", "/expert/dashboard", "Expert Workspace"),
    ("admin", "/admin/dashboard", "Admin"),
])
def test_each_role_signs_in_and_sees_its_navigation(app, people, role, endpoint, label):
    c = app.test_client()
    response = _sign_in(c, people[role].email, role)
    assert response.status_code == 302 and response.headers["Location"].endswith(endpoint)
    assert c.get(endpoint).status_code == 200
    header = _header(c.get("/").get_data(as_text=True))
    assert f">{label}</a>" in header and "Sign out" in header and ">Sign in<" not in header


def test_public_menus_follow_the_role(app, people):
    def menus(client):
        header = _header(client.get("/").get_data(as_text=True))
        found = {key for key in ("resources", "about") if f'id="menu-{key}"' in header}
        return found | ({"explore"} if 'class="menu-direct' in header else set())

    visitor = menus(app.test_client())            # menus are content-driven, so compare with a visitor's
    assert {"explore", "resources", "about"} <= visitor
    seen = {}
    for role in ("student", "expert", "admin"):
        c = app.test_client()
        _sign_in(c, people[role].email, role)
        seen[role] = menus(c)
    assert seen["student"] == visitor
    assert seen["expert"] == visitor
    assert seen["admin"] == set()


# 10-11 and the other mismatches: the chosen option never grants anything ------------------------
@pytest.mark.parametrize("real,chosen", [
    ("student", "admin"), ("expert", "admin"), ("student", "expert"),
    ("expert", "student"), ("admin", "student"), ("admin", "expert"),
])
def test_wrong_sign_in_option_is_refused(app, people, real, chosen):
    c = app.test_client()
    response = _sign_in(c, people[real].email, chosen)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    label = {"student": "Student", "expert": "Expert", "admin": "Admin"}[chosen]
    assert f"t sign in as {label}." in html and "Choose the sign-in option that matches your account" in html
    assert f"is a{'n' if real[0] in 'aeiou' else ''} {real}" not in html          # the actual role isn't revealed
    for page in ("/student/dashboard", "/expert/dashboard", "/admin/dashboard"):
        assert c.get(page).status_code == 302                                      # no session was created
    assert AuditLog.query.filter_by(action="auth.login_wrong_context", entity_id=people[real].id).count() == 1


def test_forged_role_values_are_rejected(app, people):
    c = app.test_client()
    response = _sign_in(c, people["student"].email, "superuser")
    assert response.status_code == 200 and "Choose Student, Expert or Admin" in response.get_data(as_text=True)
    assert c.get("/student/dashboard").status_code == 302


# 12-14. Role guards on the routes themselves ---------------------------------------------------
@pytest.mark.parametrize("role", ["student", "expert"])
def test_non_admins_cannot_open_admin_pages(app, people, role):
    c = app.test_client()
    _sign_in(c, people[role].email, role)
    for url in ("/admin/dashboard", "/admin/users", "/admin/programs", "/admin/settings"):
        assert c.get(url).status_code == 403, url
    assert c.post("/admin/users/new", data={}).status_code in (400, 403)


def test_admin_keeps_admin_access(app, people):
    c = app.test_client()
    _sign_in(c, people["admin"].email, "admin")
    for url in ("/admin/dashboard", "/admin/users", "/admin/programs", "/admin/audit-logs"):
        assert c.get(url).status_code == 200, url


# 6. Logout ---------------------------------------------------------------------------------
def test_sign_out_returns_to_a_logged_out_header(app, people):
    c = app.test_client()
    _sign_in(c, people["student"].email, "student")
    response = c.post("/logout")
    assert response.status_code == 302
    header = _header(c.get(response.headers["Location"]).get_data(as_text=True))
    assert ">Sign in<" in header and "Sign out" not in header and "Dashboard" not in header
    assert c.get("/student/dashboard").status_code == 302


def test_mobile_menu_has_sign_out_when_signed_in(app, people):
    c = app.test_client()
    _sign_in(c, people["expert"].email, "expert")
    html = c.get("/").get_data(as_text=True)
    mobile = html[html.find('id="mobile-nav"'):html.find("</nav>", html.find('id="mobile-nav"'))]
    assert "Sign out" in mobile and "Expert Workspace" in mobile


# 15. Invalid credentials fail safely, whatever option is chosen ------------------------------------
@pytest.mark.parametrize("email,password", [("stu@test.io", "wrong-password"), ("nobody@test.io", PASSWORD)])
def test_invalid_credentials_fail_with_one_generic_message(app, people, email, password):
    c = app.test_client()
    html = _sign_in(c, email, "admin", password=password).get_data(as_text=True)
    assert "The email or password is incorrect." in html and "t sign in as" not in html
    assert c.get("/admin/dashboard").status_code == 302


# 16-18. Security mechanisms still apply to the new paths ----------------------------------------
def test_csrf_is_required(app, people):
    app.config["WTF_CSRF_ENABLED"] = True
    c = app.test_client()
    assert _sign_in(c, "stu@test.io", "student").status_code == 400        # the app's existing CSRF response
    assert c.get("/student/dashboard").status_code == 302


def test_passwords_stay_hashed(app, people):
    user = db.session.get(User, people["student"].id)
    assert user.password_hash != PASSWORD and PASSWORD not in user.password_hash
    assert user.password_hash.split(":")[0] in ("scrypt", "pbkdf2")


def test_throttling_still_applies_with_a_sign_in_option(app, people):
    c = app.test_client()
    for _ in range(12):
        _sign_in(c, "stu@test.io", "student", password="wrong-password")
    response = _sign_in(c, "stu@test.io", "student")                          # right password, but locked
    assert response.status_code == 429 and c.get("/student/dashboard").status_code == 302


def test_next_is_preserved_but_never_redirects_off_site(app, people):
    c = app.test_client()
    ok = _sign_in(c, "stu@test.io", "student", next="/student/applications")
    assert ok.headers["Location"].endswith("/student/applications")
    c2 = app.test_client()
    evil = _sign_in(c2, "stu@test.io", "student", next="https://evil.example/steal")
    assert evil.headers["Location"].endswith("/student/dashboard")


# Root cause: a session cookie must identify one exact account, not just an id ------------------
def test_stale_cookie_for_a_reused_id_is_not_accepted(app, people):
    student = people["student"]
    c = app.test_client()
    with c.session_transaction() as s:
        s["_user_id"] = f"{student.id}:{student.session_version}"          # the old identity format
    assert ">Sign in<" in _header(c.get("/").get_data(as_text=True))
    with c.session_transaction() as s:
        s["_user_id"] = f"{student.id}:{student.session_version}:0123456789abcdef"   # another record's cookie
    assert ">Sign in<" in _header(c.get("/").get_data(as_text=True))
    assert c.get("/student/dashboard").status_code == 302


def test_deleting_and_recreating_an_account_invalidates_old_sessions(app):
    old = make_user(Role.STUDENT, "reuse@test.io", "Old Account")
    c = app.test_client()
    _sign_in(c, "reuse@test.io", "student")
    assert c.get("/student/dashboard").status_code == 200

    db.session.delete(old)
    db.session.commit()
    make_user(Role.EXPERT, "someone-else@test.io", "New Account")           # SQLite may reuse the id
    assert c.get("/expert/dashboard").status_code == 302                   # never signed in as the new account
    assert c.get("/student/dashboard").status_code == 302


# 20-25. Existing areas still work -----------------------------------------------------------
@pytest.mark.parametrize("url", ["/", "/finder/", "/finder/results?field=Physics", "/destinations", "/search?q=engineering"])
def test_public_areas_still_work(client, url):
    assert client.get(url).status_code == 200


def test_a_sign_in_without_an_option_keeps_the_previous_behaviour(app, people):
    """Regression: an omitted role must not default to "student" (that locked out experts and admins)."""
    for role, dashboard in (("expert", "/expert/dashboard"), ("admin", "/admin/dashboard")):
        c = app.test_client()
        response = c.post("/login", data={"email": people[role].email, "password": PASSWORD})
        assert response.headers["Location"].endswith(dashboard)
