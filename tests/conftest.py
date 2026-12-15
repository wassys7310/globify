import pytest

from app import create_app
from app.extensions import db
from app.models import ExpertProfile, Role, StudentProfile, User

PASSWORD = "Passw0rd-test"


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(role, email, name="Test User", active=True):
    user = User(email=email, full_name=name, role=role, is_active_account=active)
    user.set_password(PASSWORD)
    if role == Role.STUDENT:
        user.student_profile = StudentProfile(country="India")
    if role == Role.EXPERT:
        user.expert_profile = ExpertProfile(title="Advisor")
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture
def users(app):
    return {
        Role.STUDENT: make_user(Role.STUDENT, "student@test.io", "Sam Student"),
        Role.EXPERT: make_user(Role.EXPERT, "expert@test.io", "Eva Expert"),
        Role.ADMIN: make_user(Role.ADMIN, "admin@test.io", "Ada Admin"),
    }


def login(client, email, password=PASSWORD, **params):
    return client.post("/login", query_string=params, data={"email": email, "password": password})
