import pytest

from app.models import Role
from tests.conftest import login

AREAS = {
    Role.STUDENT: ["/student/dashboard", "/student/profile"],
    Role.EXPERT: ["/expert/dashboard"],
    Role.ADMIN: ["/admin/dashboard", "/admin/audit-logs"],
}
ALL_PATHS = [(role, path) for role, paths in AREAS.items() for path in paths]


@pytest.mark.parametrize("owner,path", ALL_PATHS)
def test_anonymous_users_are_sent_to_login(client, owner, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


@pytest.mark.parametrize("owner,path", ALL_PATHS)
@pytest.mark.parametrize("visitor", Role.ALL)
def test_each_role_only_reaches_its_own_area(client, users, visitor, owner, path):
    login(client, users[visitor].email)
    expected = 200 if visitor == owner else 403
    assert client.get(path).status_code == expected


def test_role_dashboard_redirect(client, users):
    login(client, users[Role.EXPERT].email)
    assert client.get("/dashboard").headers["Location"].endswith("/expert/dashboard")


def test_sidebar_only_shows_registered_links(client, users):
    login(client, users[Role.STUDENT].email)
    html = client.get("/student/dashboard").get_data(as_text=True)
    assert 'href="/student/profile"' in html
    assert "/admin/" not in html
