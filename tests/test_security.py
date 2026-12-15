"""Phase 7: security hardening, account settings and whole-site link and access checks."""
import re
from collections import defaultdict
from urllib.parse import urljoin, urlparse

import pytest

from app.extensions import db
from app.models import AuditLog, Role, User
from app.utils.passwords import problems
from seed import seed_activity, seed_catalog, seed_content, seed_messages, seed_users, seed_workspace
from tests.conftest import PASSWORD, login, make_user

NEW_PASSWORD = "Fresh-route-2027"


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------
def test_security_headers_on_every_response(client):
    response = client.get("/")
    h = response.headers
    assert h["X-Frame-Options"] == "DENY"
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in h["Permissions-Policy"]
    csp = h["Content-Security-Policy"]
    for directive in ("default-src 'self'", "object-src 'none'", "frame-ancestors 'none'", "form-action 'self'",
                      "base-uri 'self'"):
        assert directive in csp
    assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert "Strict-Transport-Security" not in h   # only when cookies are secure (production)


def test_csp_nonce_matches_inline_script_and_changes(client):
    first, second = client.get("/"), client.get("/")
    nonce = re.search(r'<script nonce="([^"]+)"', first.get_data(as_text=True)).group(1)
    assert f"'nonce-{nonce}'" in first.headers["Content-Security-Policy"]
    assert f"'nonce-{nonce}'" not in second.headers["Content-Security-Policy"]


def test_no_inline_scripts_without_nonce_or_event_handlers(app):
    from pathlib import Path
    root = Path(app.root_path) / "templates"
    for path in root.rglob("*.html"):
        text = path.read_text(encoding="utf-8")       # templates are UTF-8 (Windows defaults to cp1252)
        for tag in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", text):
            assert "nonce=" in tag, f"inline script without nonce in {path.name}"
        assert not re.search(r"\son(click|load|change|submit|error|mouseover)=", text), path.name


def test_hsts_in_secure_config(app, client):
    app.config["SESSION_COOKIE_SECURE"] = True
    assert "max-age=31536000" in client.get("/").headers["Strict-Transport-Security"]


def test_signed_in_pages_are_not_cached(client, app):
    make_user(Role.STUDENT, "cache@test.io")
    login(client, "cache@test.io")
    assert "no-store" in client.get("/student/dashboard").headers["Cache-Control"]


# ---------------------------------------------------------------------------
# Brute-force protection
# ---------------------------------------------------------------------------
def test_account_locks_after_five_failures_without_revealing_password(client, app):
    make_user(Role.STUDENT, "lock@test.io")
    make_user(Role.STUDENT, "other@test.io")
    for _ in range(5):
        assert client.post("/login", data={"email": "lock@test.io", "password": "wrong-pass-1"}).status_code == 200
    locked = client.post("/login", data={"email": "lock@test.io", "password": PASSWORD})
    assert locked.status_code == 429 and "Too many sign-in attempts" in locked.get_data(as_text=True)
    assert AuditLog.query.filter_by(action="auth.login_throttled").count() == 1
    assert AuditLog.query.filter_by(action="auth.login").count() == 0
    assert login(client, "other@test.io").status_code == 302   # other accounts unaffected


def test_unknown_emails_lock_the_same_way(client):
    for _ in range(5):
        client.post("/login", data={"email": "ghost@test.io", "password": "wrong-pass-1"})
    assert client.post("/login", data={"email": "ghost@test.io", "password": "x1x1x1x1"}).status_code == 429


def test_successful_login_resets_the_account_counter(client, app):
    make_user(Role.STUDENT, "reset@test.io")
    for _ in range(4):
        client.post("/login", data={"email": "reset@test.io", "password": "wrong-pass-1"})
    assert login(client, "reset@test.io").status_code == 302
    client.post("/logout")
    for _ in range(4):
        client.post("/login", data={"email": "reset@test.io", "password": "wrong-pass-1"})
    assert login(client, "reset@test.io").status_code == 302


def test_ip_is_blocked_after_many_failures(client, app):
    app.config["LOGIN_MAX_FAILURES_PER_IP"] = 3
    make_user(Role.STUDENT, "victim@test.io")
    for i in range(3):
        client.post("/login", data={"email": f"spray{i}@test.io", "password": "wrong-pass-1"})
    assert login(client, "victim@test.io").status_code == 429


def test_registration_is_rate_limited_per_ip(client, app):
    app.config["REGISTRATIONS_PER_IP_PER_HOUR"] = 2
    for i in range(3):
        response = client.post("/register", data={
            "full_name": f"New Person{i}", "email": f"new{i}@test.io", "password": "Solid-pass-42",
            "confirm_password": "Solid-pass-42", "country": "Italy", "current_education": "Bachelor's (completed)",
            "field_of_study": "Physics", "graduation_year": "2024", "accept_terms": "y"})
        client.post("/logout")
    assert response.status_code == 429
    assert User.query.filter(User.email.like("new%@test.io")).count() == 2


# ---------------------------------------------------------------------------
# Password policy
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("password,ok", [
    ("short1", False), ("allletters", False), ("12345678", False), ("password123", False), ("Password123", False),
    ("mariarossi7", False), ("maria.r-9876", False), ("Tangerine-bridge-7", True), ("x" * 129 + "1", False),
])
def test_password_policy(password, ok):
    assert (problems(password, email="maria.r@test.io", name="Maria Rossi") is None) is ok


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
def test_password_change_signs_out_other_sessions_only(app):
    make_user(Role.STUDENT, "s@test.io", "Sam Student")
    here, elsewhere = app.test_client(), app.test_client()
    login(here, "s@test.io"); login(elsewhere, "s@test.io")
    response = here.post("/account/password", data={"current_password": PASSWORD, "new_password": NEW_PASSWORD,
                                                     "confirm_password": NEW_PASSWORD})
    assert response.status_code == 302
    assert here.get("/student/dashboard").status_code == 200
    assert elsewhere.get("/student/dashboard").status_code == 302
    assert login(app.test_client(), "s@test.io", NEW_PASSWORD).status_code == 302


def test_sign_out_everywhere(app):
    make_user(Role.EXPERT, "e@test.io")
    here, elsewhere = app.test_client(), app.test_client()
    login(here, "e@test.io"); login(elsewhere, "e@test.io")
    here.post("/account/sign-out-everywhere")
    assert here.get("/expert/dashboard").status_code == 200
    assert elsewhere.get("/expert/dashboard").status_code == 302
    here.post("/account/sign-out-everywhere", data={"include_this": "1"})
    assert here.get("/expert/dashboard").status_code == 302


def test_deactivation_ends_live_sessions(app):
    user = make_user(Role.STUDENT, "d@test.io")
    c = app.test_client(); login(c, "d@test.io")
    user.is_active_account = False
    db.session.commit()
    assert c.get("/student/dashboard").status_code == 302


def test_session_identity_is_bound_to_the_exact_account(app):
    """Stricter than before: bare or '<id>:<version>' identities (older formats) are rejected, because
    ids are reused after a database reset and would otherwise sign a browser in as someone else."""
    from app.models.user import load_user
    user = make_user(Role.STUDENT, "legacy@test.io")
    user.session_version = 0
    db.session.commit()
    assert load_user(user.get_id()) == user
    assert load_user(str(user.id)) is None                          # older format: sign in again
    assert load_user(f"{user.id}:0") is None                        # older format: sign in again
    assert load_user(f"{user.id}:7:{user.session_fingerprint()}") is None
    assert load_user(f"{user.id}:0:0000000000000000") is None       # same id, different account record
    assert load_user("abc") is None and load_user("9999:0:x") is None


def test_admin_reset_forces_password_change_and_revokes_sessions(app):
    make_user(Role.ADMIN, "a@test.io")
    victim = make_user(Role.STUDENT, "v@test.io", "Vera Victim")
    admin, old = app.test_client(), app.test_client()
    login(admin, "a@test.io"); login(old, "v@test.io")
    admin.post(f"/admin/users/{victim.id}/password", data={"password": "Temp-grant-55"})
    assert old.get("/student/dashboard").status_code == 302          # old session ended

    c = app.test_client()
    assert login(c, "v@test.io", "Temp-grant-55").headers["Location"].endswith("/account/password")
    assert c.get("/student/dashboard").headers["Location"].endswith("/account/password")
    assert c.post("/student/tasks", data={"title": "x"}).status_code == 403
    assert c.get("/notifications/api/summary").status_code == 403
    c.post("/account/password", data={"current_password": "Temp-grant-55", "new_password": NEW_PASSWORD,
                                      "confirm_password": NEW_PASSWORD})
    assert c.get("/student/dashboard").status_code == 200
    assert db.session.get(User, victim.id).must_change_password is False


def test_admin_created_accounts_must_change_password(app):
    make_user(Role.ADMIN, "a2@test.io")
    admin = app.test_client(); login(admin, "a2@test.io")
    admin.post("/admin/users/new", data={"full_name": "Ex Pert", "email": "ex@test.io", "role": "expert",
                                         "password": "Temp-grant-66"})
    assert User.query.filter_by(email="ex@test.io").one().must_change_password is True
    assert admin.post("/admin/users/new", data={"full_name": "Weak One", "email": "weak@test.io", "role": "student",
                                                "password": "password123"}).status_code == 400


# ---------------------------------------------------------------------------
# Account settings
# ---------------------------------------------------------------------------
def test_account_settings_for_every_role(app):
    for role in (Role.STUDENT, Role.EXPERT, Role.ADMIN):
        make_user(role, f"{role}-acct@test.io")
        c = app.test_client(); login(c, f"{role}-acct@test.io")
        assert c.get("/account/").status_code == 200
        assert c.get("/account/password").status_code == 200
    assert app.test_client().get("/account/").status_code == 302


def test_student_settings_url_redirects(app):
    make_user(Role.STUDENT, "set@test.io")
    c = app.test_client(); login(c, "set@test.io")
    assert c.get("/student/settings").headers["Location"].endswith("/account/")


def test_change_name_and_email(app):
    make_user(Role.STUDENT, "me@test.io", "Old Name")
    make_user(Role.STUDENT, "taken@test.io")
    c = app.test_client(); login(c, "me@test.io")
    assert c.post("/account/", data={"full_name": "New Name", "email": "me@test.io"}).status_code == 302
    assert User.query.filter_by(email="me@test.io").one().full_name == "New Name"
    no_pw = c.post("/account/", data={"full_name": "New Name", "email": "moved@test.io"})
    assert no_pw.status_code == 400 and User.query.filter_by(email="moved@test.io").first() is None
    taken = c.post("/account/", data={"full_name": "New Name", "email": "TAKEN@test.io", "current_password": PASSWORD})
    assert taken.status_code == 400
    ok = c.post("/account/", data={"full_name": "New Name", "email": "Moved@Test.io", "current_password": PASSWORD})
    assert ok.status_code == 302 and User.query.filter_by(email="moved@test.io").one()


@pytest.mark.parametrize("data,message", [
    ({"current_password": "wrong-1234", "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
     "your current password"),
    ({"current_password": PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": "different-9"},
     "Passwords do not match"),
    ({"current_password": PASSWORD, "new_password": "password123", "confirm_password": "password123"}, "too common"),
    ({"current_password": PASSWORD, "new_password": PASSWORD, "confirm_password": PASSWORD}, "different from your current"),
])
def test_change_password_validation(app, data, message):
    make_user(Role.STUDENT, "pw@test.io", "Pat Words")
    c = app.test_client(); login(c, "pw@test.io")
    response = c.post("/account/password", data=data)
    assert response.status_code == 400 and message in response.get_data(as_text=True)


# ---------------------------------------------------------------------------
# Whole-site checks: access control and links
# ---------------------------------------------------------------------------
def _simple_get_rules(app, prefixes):
    for rule in app.url_map.iter_rules():
        if "GET" in rule.methods and not rule.arguments and rule.rule.startswith(prefixes):
            yield rule.rule


def test_every_private_page_requires_login(app):
    c = app.test_client()
    for url in _simple_get_rules(app, ("/student/", "/expert/", "/admin/", "/account/", "/notifications/")):
        response = c.get(url)
        assert response.status_code == 302 and "/login" in response.headers["Location"], url


def test_every_post_endpoint_requires_csrf(app):
    app.config["WTF_CSRF_ENABLED"] = True
    make_user(Role.ADMIN, "csrf@test.io")
    c = app.test_client()
    page = c.get("/login").get_data(as_text=True)
    token = re.search(r'name="csrf-token" content="([^"]+)"', page).group(1)
    c.post("/login", data={"email": "csrf@test.io", "password": PASSWORD, "csrf_token": token})
    for rule in app.url_map.iter_rules():
        if "POST" in rule.methods and not rule.arguments and rule.endpoint != "static":
            assert c.post(rule.rule, data={}).status_code in (400, 403), rule.rule


@pytest.mark.parametrize("role,allowed", [(Role.STUDENT, "/student"), (Role.EXPERT, "/expert"), (Role.ADMIN, "/admin")])
def test_role_areas_are_exclusive(app, role, allowed):
    make_user(role, f"only-{role}@test.io")
    c = app.test_client(); login(c, f"only-{role}@test.io")
    for url in _simple_get_rules(app, ("/student/", "/expert/", "/admin/")):
        status = c.get(url).status_code
        if url.startswith(allowed + "/"):
            # Message polling needs ?with=<person>; without it the correct answer is 404.
            assert status in ((200, 302, 404) if url.endswith("/messages/poll") else (200, 302)), (url, status)
        elif url not in ("/student/notifications", "/student/settings"):
            assert status == 403, (url, status)


@pytest.fixture
def full_demo(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    seed_users()
    seed_catalog()
    seed_content()
    seed_activity()
    seed_workspace()
    seed_messages()
    db.session.commit()


SKIP = re.compile(r"(/logout|format=csv|/download$|/view$|/notifications/\d+/open|^mailto:|^#)")


def _crawl(client, start, limit_per_pattern=2):
    seen, counts, queue, problems_found = set(), defaultdict(int), list(start), []
    while queue:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        pattern = re.sub(r"/\d+", "/<id>", urlparse(url).path)
        counts[pattern] += 1
        if counts[pattern] > limit_per_pattern:
            continue
        response = client.get(url)
        if response.status_code >= 400:
            problems_found.append((url, response.status_code))
            continue
        if response.status_code in (301, 302) or "text/html" not in response.content_type:
            continue
        for href in re.findall(r'href="([^"]+)"', response.get_data(as_text=True)):
            href = href.replace("&amp;", "&")
            if SKIP.search(href) or href.startswith(("http://", "https://", "//")) or href.startswith("/static/"):
                continue
            target = urljoin(url, href)
            if target not in seen:
                queue.append(target)
    return seen, problems_found


@pytest.mark.parametrize("email,start", [
    (None, ["/"]),
    ("student@example.com", ["/student/dashboard"]),
    ("expert@example.com", ["/expert/dashboard"]),
    ("admin@example.com", ["/admin/dashboard"]),
])
def test_no_broken_internal_links(app, full_demo, email, start):
    client = app.test_client()
    if email:
        assert login(client, email, "Demo-Pass-2026").status_code == 302
    visited, broken = _crawl(client, start)
    assert len(visited) > 40
    assert broken == [], broken


def test_create_admin_cli_enforces_password_policy(app):
    runner = app.test_cli_runner()
    weak = runner.invoke(args=["create-admin", "--email", "boss@test.io", "--name", "Big Boss", "--password", "password2026"])
    assert weak.exit_code != 0 and "too common" in weak.output
    ok = runner.invoke(args=["create-admin", "--email", "boss@test.io", "--name", "Big Boss",
                             "--password", "Velvet-harbour-81"])
    assert ok.exit_code == 0, ok.output
    assert User.query.filter_by(email="boss@test.io", role=Role.ADMIN).one()
