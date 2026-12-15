"""The visual theme layer: developer credit on every layout, self-hosted fonts, theme assets."""
import pytest

from app.models import Role
from tests.conftest import login

CREDIT = "Developed By Waseem Akram | Software Engineer"


def test_credit_on_public_pages(client):
    for path in ("/about", "/faqs", "/contact", "/universities/"):
        html = client.get(path).get_data(as_text=True)
        assert html.count(CREDIT) == 1, path


def test_credit_on_auth_and_error_pages(client):
    assert CREDIT in client.get("/login").get_data(as_text=True)
    assert CREDIT in client.get("/register").get_data(as_text=True)
    response = client.get("/this-page-does-not-exist")
    assert response.status_code == 404 and CREDIT in response.get_data(as_text=True)


@pytest.mark.parametrize("role,path", [
    (Role.STUDENT, "/student/dashboard"),
    (Role.EXPERT, "/expert/dashboard"),
    (Role.ADMIN, "/admin/dashboard"),
])
def test_credit_in_every_workspace(client, users, role, path):
    login(client, users[role].email)
    response = client.get(path)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert html.count(CREDIT) == 1
    assert "data-theme-toggle" in html


def test_fonts_are_self_hosted_and_csp_has_no_third_party(client):
    response = client.get("/")
    html = response.get_data(as_text=True)
    assert "fonts.googleapis.com" not in html and "fonts.gstatic.com" not in html
    csp = response.headers["Content-Security-Policy"]
    assert "font-src 'self'" in csp and "googleapis" not in csp
    assert "css/theme.css" in html and "js/ui.js" in html


def test_theme_assets_are_served(client):
    for path in ("/static/css/theme.css", "/static/js/ui.js", "/static/images/favicon.svg",
                 "/static/fonts/inter-latin-wght-normal.woff2",
                 "/static/fonts/plus-jakarta-sans-latin-wght-normal.woff2"):
        response = client.get(path)
        assert response.status_code == 200, path
        response.close()


def test_theme_toggle_on_public_navbar(client):
    html = client.get("/").get_data(as_text=True)
    assert html.count("data-theme-toggle") == 1
    assert 'aria-label="Switch to dark mode"' in html
