"""Phase 6: administration - catalogue CRUD with verification rules, content, people, operations,
settings, analytics and the audit trail."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (FAQ, Application, Appointment, AppointmentStatus, Article, AuditLog, ContactMessage, Country,
                        Document, DocumentStatus, Notification, Program, Role, Scholarship, ShortlistItem, SiteSetting,
                        StudentProfile, University, User, utcnow)
from app.services import analytics
from app.services import settings as settings_service
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def admin(client, app):
    seed_catalog()
    seed_content()
    db.session.commit()
    make_user(Role.ADMIN, "root@test.io", "Ada Admin")
    login(client, "root@test.io")
    return client


def _country(**extra):
    return {"name": "Portugal", "iso_code": "pt", "region": "Southern Europe", "is_demo": "y", **extra}


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------
ADMIN_PAGES = ["/admin/dashboard", "/admin/users", "/admin/users/new", "/admin/students", "/admin/students?expert=none",
               "/admin/experts", "/admin/applications", "/admin/documents", "/admin/appointments", "/admin/notifications",
               "/admin/contact", "/admin/settings", "/admin/audit-logs"] + \
              [f"/admin/{k}{s}" for k in ("countries", "universities", "programs", "scholarships", "articles", "faqs")
               for s in ("", "/new", "?q=a")]


@pytest.mark.parametrize("url", ADMIN_PAGES)
def test_admin_pages_render(admin, url):
    assert admin.get(url).status_code == 200


@pytest.mark.parametrize("role", [Role.STUDENT, Role.EXPERT])
def test_non_admins_are_forbidden(client, app, role):
    make_user(role, f"x-{role}@test.io")
    login(client, f"x-{role}@test.io")
    for url in ("/admin/dashboard", "/admin/programs", "/admin/users?format=csv", "/admin/settings"):
        assert client.get(url).status_code == 403
    assert client.post("/admin/programs/1/delete").status_code == 403


@pytest.mark.parametrize("key,model", [("countries", Country), ("universities", University), ("programs", Program),
                                       ("scholarships", Scholarship), ("articles", Article), ("faqs", FAQ)])
def test_edit_pages_render(admin, key, model):
    assert admin.get(f"/admin/{key}/{model.query.first().id}/edit").status_code == 200
    assert admin.get(f"/admin/{key}/99999/edit").status_code == 404


# ---------------------------------------------------------------------------
# Catalogue CRUD and the verification rules
# ---------------------------------------------------------------------------
def test_create_country_with_audit_and_slug(admin):
    response = admin.post("/admin/countries/new", data=_country())
    country = Country.query.filter_by(name="Portugal").one()
    assert response.headers["Location"].endswith(f"/admin/countries/{country.id}/edit")
    assert country.slug == "portugal" and country.iso_code == "PT" and country.is_demo
    assert country.updated_by_id is not None
    assert AuditLog.query.filter_by(action="country.create", entity_id=country.id).count() == 1
    duplicate = admin.post("/admin/countries/new", data=_country(iso_code="PX"))
    assert duplicate.status_code == 400 and "Another country already uses this country name" in duplicate.get_data(as_text=True)
    assert Country.query.filter_by(name="Portugal").count() == 1


def test_duplicate_names_on_edit_and_program_slugs(admin):
    italy, germany = Country.query.filter_by(slug="italy").one(), Country.query.filter_by(slug="germany").one()
    response = admin.post(f"/admin/countries/{germany.id}/edit", data={"name": "Italy", "is_demo": "y"})
    assert response.status_code == 400 and db.session.get(Country, germany.id).name == "Germany"
    assert admin.post(f"/admin/countries/{italy.id}/edit", data={"name": "Italy", "is_demo": "y"}).status_code == 302
    # Programs may share a name (at different universities); slugs are made unique automatically.
    program = Program.query.first()
    other_uni = University.query.filter(University.id != program.university_id).first()
    admin.post("/admin/programs/new", data={"name": program.name, "university_id": other_uni.id,
                                            "degree_level": "Master", "field": "Computer Science", "is_demo": "y"})
    copies = Program.query.filter_by(name=program.name).all()
    assert len(copies) == 2 and len({p.slug for p in copies}) == 2


def test_update_writes_one_audit_row_per_field(admin):
    admin.post("/admin/countries/new", data=_country())
    country = Country.query.filter_by(name="Portugal").one()
    admin.post(f"/admin/countries/{country.id}/edit", data=_country(region="Iberia", languages="Portuguese"))
    rows = {r.field_name: (r.old_value, r.new_value) for r in
            AuditLog.query.filter_by(action="country.update", entity_id=country.id)}
    assert rows == {"region": ("Southern Europe", "Iberia"), "languages": (None, "Portuguese")}
    assert "Iberia" in admin.get(f"/admin/countries/{country.id}/edit").get_data(as_text=True)  # history panel


@pytest.mark.parametrize("extra,message", [
    ({"is_demo": ""}, "Add the official source URL"),
    ({"is_demo": "", "official_url": "https://www.dges.gov.pt"}, "Add the date you verified it"),
    ({"official_url": "javascript:alert(1)"}, "starting with https://"),
    ({"last_verified": (date.today() + timedelta(days=1)).isoformat()}, "cannot be in the future"),
    ({"degree_levels": "Master, Diploma"}, "Use only: Bachelor, Master, PhD"),
    ({"official_links": "Just a label"}, "Use Label|https://address"),
    ({"iso_code": "P1"}, "Use two letters"),
])
def test_country_validation(admin, extra, message):
    response = admin.post("/admin/countries/new", data={**_country(), **extra})
    assert response.status_code == 400 and message in response.get_data(as_text=True)
    assert Country.query.filter_by(name="Portugal").count() == 0


def test_verified_record_shows_verified_on_the_public_site(admin, client):
    admin.post("/admin/countries/new", data=_country(is_demo="", official_url="https://www.dges.gov.pt",
                                                     last_verified=date.today().isoformat()))
    country = Country.query.filter_by(name="Portugal").one()
    assert country.is_verified
    html = client.get(f"/destinations/{country.slug}").get_data(as_text=True)
    banner = html[html.index('class="verify-note'):][:400]
    assert "is-verified" in banner and f"Last verified {date.today():%d %b %Y}" in banner


def test_mark_verified_today(admin):
    program = Program.query.first()
    admin.post(f"/admin/programs/{program.id}/verify")
    program = db.session.get(Program, program.id)
    assert program.is_verified and program.last_verified == date.today()
    assert AuditLog.query.filter_by(action="program.update", entity_id=program.id, field_name="is_demo").count() == 1
    program.official_url = None
    program.last_verified, program.is_demo = None, True
    db.session.commit()
    admin.post(f"/admin/programs/{program.id}/verify")
    assert not db.session.get(Program, program.id).is_verified      # no source, no verification


def test_tuition_figure_needs_a_source(admin):
    program = Program.query.first()
    data = {"name": program.name, "university_id": program.university_id, "degree_level": "Master",
            "field": program.field, "annual_tuition_eur": "3900", "is_demo": "y", "official_url": ""}
    assert admin.post(f"/admin/programs/{program.id}/edit", data=data).status_code == 400
    data["official_url"] = "https://www.polimi.it/fees"
    assert admin.post(f"/admin/programs/{program.id}/edit", data=data).status_code == 302
    assert db.session.get(Program, program.id).annual_tuition_eur == 3900


def test_scholarship_status_needs_verification(admin):
    s = Scholarship.query.first()
    base = {"name": s.name, "country_id": "0", "university_id": "0", "is_demo": "y"}
    assert admin.post(f"/admin/scholarships/{s.id}/edit", data={**base, "status": "open"}).status_code == 400
    ok = {**base, "status": "open", "official_url": "https://example.org/call", "last_verified": date.today().isoformat()}
    assert admin.post(f"/admin/scholarships/{s.id}/edit", data=ok).status_code == 302
    s = db.session.get(Scholarship, s.id)
    assert s.status == "open" and s.country_id is None and s.university_id is None


def test_delete_is_blocked_by_dependents(admin):
    italy = Country.query.filter_by(slug="italy").one()
    response = admin.post(f"/admin/countries/{italy.id}/delete", follow_redirects=True)
    assert "can&#39;t be deleted" in response.get_data(as_text=True) or "can't be deleted" in response.get_data(as_text=True)
    assert db.session.get(Country, italy.id) is not None

    program = Program.query.first()
    student = make_user(Role.STUDENT, "s@test.io")
    db.session.add(Application(student_id=student.id, program_id=program.id))
    db.session.commit()
    admin.post(f"/admin/programs/{program.id}/delete")
    assert db.session.get(Program, program.id) is not None


def test_delete_removes_record_and_shortlist_entries(admin):
    program = Program.query.first()
    student = make_user(Role.STUDENT, "s@test.io")
    db.session.add(ShortlistItem(student_id=student.id, item_type="program", program_id=program.id))
    db.session.commit()
    admin.post(f"/admin/programs/{program.id}/delete")
    assert db.session.get(Program, program.id) is None
    assert ShortlistItem.query.count() == 0
    assert AuditLog.query.filter_by(action="program.delete").count() == 1


def test_list_filters(admin):
    html = admin.get("/admin/programs?level=PhD").get_data(as_text=True)
    assert "PhD Computer Science" in html and "MSc Machine Learning" not in html
    assert admin.get("/admin/programs?level=Wizard").status_code == 200     # unknown values ignored
    html = admin.get("/admin/countries?verification=verified").get_data(as_text=True)
    assert "No countries match" in html


# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------
def test_article_lifecycle(admin, client):
    admin.post("/admin/articles/new", data={"title": "Visa checklist", "category": "Visa Information",
                                            "body": "## Steps\nCheck the official site."})
    article = Article.query.filter_by(title="Visa checklist").one()
    assert not article.is_published and article.published_at is None and article.author_id is not None
    assert client.get(f"/guides/{article.slug}").status_code == 404          # drafts are hidden
    admin.post(f"/admin/articles/{article.id}/publish", data={"publish": "1"})
    article = db.session.get(Article, article.id)
    assert article.is_published and article.published_at is not None
    assert client.get(f"/guides/{article.slug}").status_code == 200
    admin.post(f"/admin/articles/{article.id}/publish", data={"publish": "0"})
    assert client.get(f"/guides/{article.slug}").status_code == 404
    assert admin.post("/admin/articles/new", data={"title": "x", "category": "Career", "body": ""}).status_code == 400


def test_article_html_is_escaped_on_the_site(admin, client):
    admin.post("/admin/articles/new", data={"title": "XSS", "category": "Career", "is_published": "y",
                                            "body": "<script>alert(1)</script>\n\n[click](javascript:alert(1))"})
    article = Article.query.filter_by(title="XSS").one()
    html = client.get(f"/guides/{article.slug}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html and 'href="javascript' not in html


def test_faq_publish_and_order(admin, client):
    admin.post("/admin/faqs/new", data={"question": "Top question?", "answer": "Yes.", "category": "General",
                                        "sort_order": "0", "is_published": "y"})
    faq = FAQ.query.filter_by(question="Top question?").one()
    html = client.get("/faqs").get_data(as_text=True)
    assert "Top question?" in html
    admin.post(f"/admin/faqs/{faq.id}/publish", data={"publish": "0"}, follow_redirects=True)  # consume the toast
    assert "Top question?" not in client.get("/faqs").get_data(as_text=True)


# ---------------------------------------------------------------------------
# People
# ---------------------------------------------------------------------------
def test_create_users_with_profiles(admin):
    admin.post("/admin/users/new", data={"full_name": "Eve Expert", "email": "EVE@test.io", "role": "expert",
                                         "password": "Temp-Pass-1"})
    eve = User.query.filter_by(email="eve@test.io").one()
    assert eve.role == Role.EXPERT and eve.expert_profile is not None and eve.expert_profile.is_available is False
    admin.post("/admin/users/new", data={"full_name": "Stu", "email": "stu@test.io", "role": "student",
                                         "password": "Temp-Pass-1"})
    assert User.query.filter_by(email="stu@test.io").one().student_profile is not None
    dup = admin.post("/admin/users/new", data={"full_name": "x", "email": "eve@test.io", "role": "student",
                                               "password": "Temp-Pass-1"})
    assert dup.status_code == 400
    weak = admin.post("/admin/users/new", data={"full_name": "x", "email": "w@test.io", "role": "student",
                                                "password": "password"})
    assert weak.status_code == 400


def test_deactivation_rules(admin, client):
    me = User.query.filter_by(email="root@test.io").one()
    response = admin.post(f"/admin/users/{me.id}", data={"full_name": me.full_name, "email": me.email})
    assert response.status_code == 400 and db.session.get(User, me.id).is_active_account
    other = make_user(Role.STUDENT, "gone@test.io")
    admin.post(f"/admin/users/{other.id}", data={"full_name": other.full_name, "email": other.email})
    assert not db.session.get(User, other.id).is_active_account
    admin.post("/logout")
    login(client, "gone@test.io")
    assert client.get("/student/dashboard").status_code in (302, 401)


def test_last_admin_cannot_be_deactivated(admin):
    second = make_user(Role.ADMIN, "second@test.io")
    second.is_active_account = False
    db.session.commit()
    # root is the only active admin; deactivating is refused even via another admin's session
    me = User.query.filter_by(email="root@test.io").one()
    assert admin.post(f"/admin/users/{me.id}", data={"full_name": me.full_name, "email": me.email}).status_code == 400


def test_password_reset(admin, client):
    user = make_user(Role.STUDENT, "forgot@test.io")
    admin.post(f"/admin/users/{user.id}/password", data={"password": "Brand-New-42"})
    assert db.session.get(User, user.id).check_password("Brand-New-42")
    assert Notification.query.filter_by(user_id=user.id).count() == 1
    assert AuditLog.query.filter_by(action="user.password_reset").count() == 1


def test_assign_and_reassign_expert(admin):
    student = make_user(Role.STUDENT, "s@test.io", "Sam Student")
    first = make_user(Role.EXPERT, "e1@test.io", "Eva One")
    second = make_user(Role.EXPERT, "e2@test.io", "Ed Two")
    admin.post(f"/admin/students/{student.id}/assign", data={"expert_id": first.id})
    assert StudentProfile.query.filter_by(user_id=student.id).one().assigned_expert_id == first.id
    assert Notification.query.filter_by(user_id=first.id).count() == 1
    assert Notification.query.filter_by(user_id=student.id).count() == 1
    admin.post(f"/admin/students/{student.id}/assign", data={"expert_id": second.id})
    assert StudentProfile.query.filter_by(user_id=student.id).one().assigned_expert_id == second.id
    assert Notification.query.filter_by(user_id=first.id).count() == 2      # told about the reassignment
    admin.post(f"/admin/students/{student.id}/assign", data={"expert_id": "0"})
    assert StudentProfile.query.filter_by(user_id=student.id).one().assigned_expert_id is None
    admin.post(f"/admin/students/{student.id}/assign", data={"expert_id": student.id})   # not an expert
    assert StudentProfile.query.filter_by(user_id=student.id).one().assigned_expert_id is None
    assert AuditLog.query.filter_by(field_name="assigned_expert_id").count() == 3


# ---------------------------------------------------------------------------
# Operations
# ---------------------------------------------------------------------------
def test_admin_document_review(admin):
    student = make_user(Role.STUDENT, "s@test.io")
    doc = Document(student_id=student.id, category="cv", title="CV", original_filename="cv.pdf",
                   stored_filename="x/y.pdf", size_bytes=1)
    db.session.add(doc)
    db.session.commit()
    admin.post(f"/admin/documents/{doc.id}/review", data={"status": "verified"})
    assert db.session.get(Document, doc.id).status == DocumentStatus.VERIFIED


def test_admin_cancels_appointment_and_notifies_both(admin):
    student = make_user(Role.STUDENT, "s@test.io")
    expert = make_user(Role.EXPERT, "e@test.io")
    appt = Appointment(student_id=student.id, expert_id=expert.id, consultation_type="CV Review", duration_minutes=30,
                       scheduled_at=utcnow() + timedelta(days=3), status=AppointmentStatus.ACCEPTED)
    db.session.add(appt)
    db.session.commit()
    admin.post(f"/admin/appointments/{appt.id}/cancel")
    assert db.session.get(Appointment, appt.id).status == AppointmentStatus.CANCELLED
    assert Notification.query.filter_by(user_id=student.id).count() == 1
    assert Notification.query.filter_by(user_id=expert.id).count() == 1


def test_csv_exports_are_safe(admin):
    student = make_user(Role.STUDENT, "s@test.io", "=HYPERLINK(\"http://evil\")")
    db.session.add(Application(student_id=student.id, program_id=Program.query.first().id))
    db.session.commit()
    response = admin.get("/admin/applications?format=csv")
    assert response.headers["Content-Type"].startswith("text/csv")
    assert "attachment" in response.headers["Content-Disposition"]
    body = response.get_data(as_text=True)
    assert "'=HYPERLINK" in body and ",=HYPERLINK" not in body
    assert AuditLog.query.filter_by(action="export.csv").count() == 1


# ---------------------------------------------------------------------------
# Communication, settings, audit log, analytics
# ---------------------------------------------------------------------------
def test_broadcast(admin):
    make_user(Role.STUDENT, "a@test.io")
    make_user(Role.STUDENT, "b@test.io")
    make_user(Role.EXPERT, "e@test.io")
    admin.post("/admin/notifications", data={"audience": "student", "title": "New scholarships", "link": "/scholarships/"})
    assert Notification.query.filter_by(title="New scholarships").count() == 2
    bad = admin.post("/admin/notifications", data={"audience": "all", "title": "x", "link": "https://evil.example"})
    assert bad.status_code == 400 and Notification.query.filter_by(title="x").count() == 0


def test_contact_message_status(admin):
    msg = ContactMessage(name="A", email="a@x.io", topic="General question", subject="Hi", message="Hello there, question")
    db.session.add(msg)
    db.session.commit()
    admin.post(f"/admin/contact/{msg.id}/status", data={"status": "resolved"})
    assert db.session.get(ContactMessage, msg.id).status == "resolved"


def test_settings_banner_registration_and_support_email(admin, client, app):
    admin.post("/admin/settings", data={"announcement": "Maintenance on Sunday", "announcement_tone": "warning",
                                        "support_email": "help@globify.example"}, follow_redirects=True)
    admin.post("/logout")
    anon = admin
    home = anon.get("/").get_data(as_text=True)
    assert "Maintenance on Sunday" in home and "site-banner-warning" in home
    assert anon.get("/register").status_code == 403           # registration_open unticked
    assert anon.post("/register", data={"email": "new@x.io"}).status_code == 403
    assert "help@globify.example" in anon.get("/contact").get_data(as_text=True)
    assert AuditLog.query.filter_by(action="settings.update").count() == 4
    login(admin, "root@test.io")
    admin.post("/admin/settings", data={"announcement": "", "announcement_tone": "info", "registration_open": "1"},
               follow_redirects=True)
    admin.post("/logout")
    assert anon.get("/register").status_code == 200
    assert "site-banner" not in anon.get("/").get_data(as_text=True)


def test_settings_validation_and_defaults(admin, app):
    with app.test_request_context():
        assert settings_service.get("registration_open") is True
    assert admin.post("/admin/settings", data={"support_email": "not an email", "announcement_tone": "info",
                                               "registration_open": "1"}).status_code == 400
    assert admin.post("/admin/settings", data={"announcement": "x" * 301, "announcement_tone": "info",
                                               "registration_open": "1"}).status_code == 400
    assert SiteSetting.query.count() == 0


def test_audit_log_filters_and_export(admin):
    admin.post("/admin/countries/new", data=_country())
    html = admin.get("/admin/audit-logs?entity=country").get_data(as_text=True)
    assert "country.create" in html and "auth.login" not in html
    assert admin.get("/admin/audit-logs?from=not-a-date").status_code == 200
    today = utcnow().date().isoformat()        # the audit log is a UTC view ("Times are UTC")
    assert "country.create" in admin.get(f"/admin/audit-logs?from={today}&to={today}").get_data(as_text=True)
    csv_body = admin.get("/admin/audit-logs?format=csv&entity=country").get_data(as_text=True)
    assert csv_body.startswith("when_utc,action") and "country.create" in csv_body


def test_analytics_are_real_counts(admin):
    stats = analytics.overview()
    assert stats["catalogue"]["Programs"] == {"total": Program.query.count(), "verified": 0}
    student = make_user(Role.STUDENT, "s@test.io")
    db.session.add(Application(student_id=student.id, program_id=Program.query.first().id))
    db.session.commit()
    assert dict(analytics.applications_by_status())["Draft"] == 1
    assert sum(n for _, n in analytics.registrations_by_week()) >= 1
    assert admin.get("/admin/dashboard").status_code == 200


def test_unique_names_are_case_insensitive(client, app):
    seed_catalog()
    make_user(Role.ADMIN, "names@test.io")
    login(client, "names@test.io")
    italy = Country.query.filter_by(slug="italy").one()
    response = client.post("/admin/countries/new", data={"name": "ITALY", "is_demo": "y"})
    assert response.status_code == 400 and "already uses this" in response.get_data(as_text=True)
    response = client.post("/admin/universities/new", data={"name": "politecnico di milano", "country_id": italy.id,
                                                             "is_demo": "y"})
    assert response.status_code == 400
    assert Country.query.filter(db.func.lower(Country.name) == "italy").count() == 1
    assert University.query.filter(db.func.lower(University.name) == "politecnico di milano").count() == 1
    # Renaming a record to its own name in different case is fine.
    response = client.post(f"/admin/countries/{italy.id}/edit", data={"name": "Italy ", "is_demo": "y"})
    assert response.status_code == 302
