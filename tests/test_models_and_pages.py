from app.extensions import db
from app.models import AuditLog, Role, StudentProfile
from app.services.audit import apply_changes
from tests.conftest import make_user


def test_password_is_hashed(app):
    user = make_user(Role.STUDENT, "hash@test.io")
    assert "Passw0rd" not in user.password_hash
    assert user.check_password("Passw0rd-test")
    assert not user.check_password("nope")


def test_profile_completion(app):
    profile = StudentProfile()
    assert profile.completion_percentage() == 0
    profile.phone, profile.country = "+1 555 0100", "Italy"
    profile.work_experience_years = 0  # zero is a valid answer
    assert profile.completion_percentage() == 18  # 3 of 17 fields
    assert profile.section_status()[4]["complete"] is True


def test_apply_changes_writes_one_audit_row_per_field(app):
    user = make_user(Role.ADMIN, "audit@test.io", "Old Name")
    changes = apply_changes(user, {"full_name": "New Name", "role": Role.ADMIN}, entity_type="user", user=user)
    db.session.commit()
    assert changes == {"full_name": ("Old Name", "New Name")}
    row = AuditLog.query.filter_by(action="user.update").one()
    assert (row.field_name, row.old_value, row.new_value) == ("full_name", "Old Name", "New Name")


def test_deleting_user_cascades_to_profile(app):
    user = make_user(Role.STUDENT, "cascade@test.io")
    db.session.delete(user)
    db.session.commit()
    assert StudentProfile.query.count() == 0


def test_public_pages_render(client):
    for path in ("/", "/login", "/register"):
        assert client.get(path).status_code == 200


def test_error_pages(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert b"Page not found" in response.data
    assert client.get("/api/missing", headers={"Accept": "application/json"}).is_json


def test_health(client):
    assert client.get("/health").get_json()["status"] == "ok"


def test_dashboards_render_with_data(client, users):
    from tests.conftest import login
    expert = users[Role.EXPERT]
    student = users[Role.STUDENT]
    student.student_profile.assigned_expert_id = expert.id
    db.session.commit()
    login(client, expert.email)
    html = client.get("/expert/dashboard").get_data(as_text=True)
    assert "Sam Student" in html
