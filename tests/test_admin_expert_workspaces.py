"""Phase 4 (design): admin and expert workspaces - dashboard KPIs, analytics, grouped navigation, catalogue
sorting and completeness, student and expert management, roles, reports, document review pages and the
expert's student support view. Focus: real numbers, honest empty states, and server-side permissions."""
import re
from datetime import date, timedelta

import pytest
from markupsafe import Markup

from app.extensions import db
from app.models import (Application, ApplicationStatus, AuditLog, Country, Document, DocumentStatus, Message, Program,
                        ProgramDeadline, Role, Scholarship, ShortlistItem, StudentProfile, Task, University, User)
from app.navigation import SIDEBAR
from app.services import analytics
from app.services import documents as doc_service
from app.services import expert as scope
from seed import seed_catalog, seed_content
from tests.conftest import login, make_user


@pytest.fixture
def world(app):
    seed_catalog()
    seed_content()
    admin = make_user(Role.ADMIN, "root@test.io", "Ada Admin")
    elena = make_user(Role.EXPERT, "elena@test.io", "Elena Expert")
    jonas = make_user(Role.EXPERT, "jonas@test.io", "Jonas Expert")
    mine = make_user(Role.STUDENT, "mine@test.io", "Mina Mine")
    theirs = make_user(Role.STUDENT, "theirs@test.io", "Theo Theirs")
    StudentProfile.query.filter_by(user_id=mine.id).one().assigned_expert_id = elena.id
    StudentProfile.query.filter_by(user_id=theirs.id).one().assigned_expert_id = jonas.id
    db.session.commit()
    return {"admin": admin, "elena": elena, "jonas": jonas, "mine": mine, "theirs": theirs}


@pytest.fixture
def admin(client, world):
    login(client, "root@test.io")
    return client


@pytest.fixture
def expert(client, world):
    login(client, "elena@test.io")
    return client


def _doc(student, status=DocumentStatus.PENDING, mime="application/pdf", category="cv"):
    doc = Document(student_id=student.id, category=category, title=f"CV {student.full_name}",
                   original_filename="cv.pdf", stored_filename=f"{student.id}/p4-{student.id}-{category}.bin",
                   mime_type=mime, size_bytes=10, status=status)
    db.session.add(doc)
    db.session.commit()
    return doc


def _app(student, status=ApplicationStatus.PREPARING, deadline=None):
    used = {a.program_id for a in Application.query.filter_by(student_id=student.id)}
    program = Program.query.filter(Program.id.notin_(used)).order_by(Program.id).first()
    a = Application(student_id=student.id, program_id=program.id, status=status, personal_deadline=deadline)
    db.session.add(a)
    db.session.commit()
    return a


def _text(response):
    return response.get_data(as_text=True)


# ---------------------------------------------------------------------------
# Access: every new page is admin-only or expert-only, enforced by the server
# ---------------------------------------------------------------------------
NEW_ADMIN_PAGES = ["/admin/analytics", "/admin/catalogue-data", "/admin/content", "/admin/roles", "/admin/reports"]


@pytest.mark.parametrize("url", NEW_ADMIN_PAGES)
def test_new_admin_pages_render(admin, url):
    assert admin.get(url).status_code == 200


@pytest.mark.parametrize("role,email", [(Role.STUDENT, "mine@test.io"), (Role.EXPERT, "elena@test.io")])
def test_new_admin_pages_forbidden_to_other_roles(client, world, role, email):
    login(client, email)
    for url in NEW_ADMIN_PAGES + ["/admin/reports/students.csv", "/admin/reports/completeness.csv",
                                  f"/admin/documents/{_doc(world['mine']).id}"]:
        assert client.get(url).status_code == 403, url


def test_signed_out_visitors_are_sent_to_login(client, world):
    for url in NEW_ADMIN_PAGES + ["/expert/dashboard"]:
        response = client.get(url)
        assert response.status_code in (302, 401)
        if response.status_code == 302:
            assert "/login" in response.headers["Location"]


def test_admin_cannot_use_expert_document_page(admin, world):
    assert admin.get(f"/expert/documents/{_doc(world['mine']).id}").status_code == 403


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
def test_admin_sidebar_groups(admin):
    titles = [title for title, _ in SIDEBAR[Role.ADMIN]]
    assert titles == ["Overview", "Students", "Catalogue", "Team", "Content", "System"]
    html = _text(admin.get("/admin/dashboard"))
    for label in ("Analytics", "Activity", "Student management", "Document reviews", "Catalogue data",
                  "Roles and permissions", "Content management", "Platform settings", "Reports"):
        assert f'<span class="sidebar-label">{label}</span>' in html


def test_sidebar_links_resolve_for_admin(admin):
    html = _text(admin.get("/admin/dashboard"))
    links = re.findall(r'class="sidebar-link[^"]*" href="([^"]+)"', html)
    assert len(links) >= 18
    for href in links:
        assert admin.get(href).status_code == 200, href


@pytest.mark.parametrize("url,label", [("/admin/country_info", "Catalogue data"), ("/admin/deadlines", "Catalogue data"),
                                       ("/admin/universities/1/edit", "Universities"), ("/admin/faqs", "Content management"),
                                       ("/admin/visa_categories", "Visa Center"), ("/admin/documents", "Document reviews")])
def test_nested_pages_highlight_their_group(admin, url, label):
    html = _text(admin.get(url))
    assert re.search(r'sidebar-link is-active"[^>]*aria-current="page"[^>]*>.*?' + re.escape(label), html, re.S)


def test_workspace_identity_class(admin, client):
    assert 'class="app-shell ws-admin"' in _text(admin.get("/admin/dashboard"))


# ---------------------------------------------------------------------------
# Dashboard and analytics: real counts, no invented numbers
# ---------------------------------------------------------------------------
def test_kpis_match_database(world):
    _app(world["mine"])
    _app(world["theirs"], ApplicationStatus.ACCEPTED)
    _doc(world["mine"])
    k = analytics.kpis()
    assert k["students"] == User.query.filter_by(role=Role.STUDENT, is_active_account=True).count() == 2
    assert k["experts"] == 2
    assert k["universities"] == University.query.count()
    assert k["programs"] == Program.query.count()
    assert k["scholarships"] == Scholarship.query.count()
    assert k["active_applications"] == 1      # the accepted one is closed
    assert k["pending_documents"] == 1


def test_dashboard_shows_live_counts(admin, world):
    _doc(world["mine"])
    html = _text(admin.get("/admin/dashboard"))
    assert "Welcome back, Ada" in html
    assert f'<span class="kpi-value">{University.query.count():,}</span>' in html
    assert "1</strong> document waiting for review" in html
    assert "Developed By Waseem Akram | Software Engineer" in html


def test_dashboard_empty_states_without_activity(admin):
    html = _text(admin.get("/admin/dashboard"))
    assert "No applications tracked yet." in html
    assert "Applications by stage" in html


def test_application_stages_sum_to_total(world):
    for status in (ApplicationStatus.DRAFT, ApplicationStatus.SUBMITTED, ApplicationStatus.ACCEPTED,
                   ApplicationStatus.WITHDRAWN):
        _app(world["mine"], status)
    stages = dict(analytics.application_stages())
    assert stages == {"Preparing": 1, "Submitted": 1, "Accepted": 1, "Closed": 1}


def test_registrations_by_month_counts_students_only(world):
    rows = analytics.registrations_by_month()
    assert len(rows) == 12
    assert rows[-1][1] == 2           # the two students created today, not the experts or admin


def test_analytics_empty_states(admin):
    html = _text(admin.get("/admin/analytics"))
    assert "No student has listed a preferred country yet." in html
    assert "No student has saved a scholarship yet." in html
    assert "No applications yet." in html


def test_analytics_with_data(admin, world):
    profile = world["mine"].student_profile
    profile.preferred_countries = "Germany, Netherlands"
    profile.preferred_fields = "Computer Science"
    world["theirs"].student_profile.preferred_countries = "germany"
    db.session.add(ShortlistItem(student_id=world["mine"].id, item_type="scholarship",
                                 scholarship_id=Scholarship.query.first().id))
    db.session.commit()
    assert analytics.preferred_destinations()[0] == ("Germany", 2)   # case-insensitive, first spelling kept
    html = _text(admin.get("/admin/analytics"))
    assert "Computer Science" in html
    assert Scholarship.query.first().name in html
    assert "1 student saved at least one" in html


def test_expert_workload_counts(world):
    _app(world["mine"])
    _doc(world["mine"])
    rows = {r["expert"].email: r for r in analytics.expert_workload()}
    assert rows["elena@test.io"]["students"] == 1
    assert rows["elena@test.io"]["open_applications"] == 1
    assert rows["elena@test.io"]["pending_documents"] == 1
    assert rows["jonas@test.io"]["pending_documents"] == 0


def test_activity_feed_is_readable(admin, world):
    admin.get("/admin/reports/students.csv")
    feed = analytics.recent_activity(5)
    assert feed and feed[0]["text"] == "exported a report"
    assert "exported a report" in _text(admin.get("/admin/dashboard"))


# ---------------------------------------------------------------------------
# Catalogue: completeness, sorting, filters, delete confirmation
# ---------------------------------------------------------------------------
def test_completeness_matches_python_and_sql(world):
    for model in (Country, University, Program, Scholarship):
        obj = model.query.first()
        sql = db.session.query(analytics.completeness_expression(model)).filter(model.id == obj.id).scalar()
        assert sql == analytics.completeness_percent(obj)


def test_completeness_rises_when_fields_are_filled(world):
    uni = University.query.first()
    before = analytics.completeness_percent(uni)
    uni.description = uni.description or "x"
    uni.tuition_info = "As listed on the official page."
    uni.english_requirement = "IELTS 6.5"
    db.session.commit()
    assert analytics.completeness_percent(uni) >= before
    assert "verification" in analytics.missing_fields(uni) or uni.is_verified


def test_catalogue_list_has_completeness_column_and_stats(admin):
    html = _text(admin.get("/admin/universities"))
    assert ">Completeness<" in html
    assert 'class="meter meter-' in html
    assert "Average completeness" in html


@pytest.mark.parametrize("key,model", [("universities", University), ("programs", Program),
                                       ("scholarships", Scholarship), ("countries", Country)])
def test_sorting_by_name_both_ways(admin, key, model):
    names = sorted(n for (n,) in db.session.query(model.name))

    def first_rows(url):
        html = _text(admin.get(url))
        return html, [str(Markup(n).unescape()) for n in re.findall(rf'/admin/{key}/\d+/edit">([^<]+)</a>', html)]
    asc_html, asc = first_rows(f"/admin/{key}?sort=name")
    desc_html, desc = first_rows(f"/admin/{key}?sort=-name")
    assert asc[0] == names[0] and desc[0] == names[-1]
    assert asc == sorted(asc) and desc == sorted(desc, reverse=True)
    assert 'aria-sort="ascending"' in asc_html and 'aria-sort="descending"' in desc_html


def test_sort_by_completeness_and_unknown_sort_is_ignored(admin):
    assert admin.get("/admin/programs?sort=completeness").status_code == 200
    assert admin.get("/admin/programs?sort=-completeness").status_code == 200
    assert admin.get("/admin/programs?sort=password_hash").status_code == 200
    assert admin.get("/admin/faqs?sort=-updated").status_code == 200


def test_completeness_filter(admin):
    total = Program.query.count()
    html = _text(admin.get("/admin/programs?completeness=complete"))
    expr = analytics.completeness_expression(Program)
    complete = db.session.query(db.func.count(Program.id)).filter(expr >= 100).scalar()
    assert f"{complete} program" in html
    incomplete = _text(admin.get("/admin/programs?completeness=incomplete"))
    assert f"{total - complete} program" in incomplete


def test_list_delete_button_asks_for_confirmation(admin):
    html = _text(admin.get("/admin/faqs"))
    assert 'data-confirm="Delete' in html and 'data-confirm-label="Delete"' in html


def test_catalogue_crud_still_works_with_sorting(admin):
    response = admin.post("/admin/countries/new", data={"name": "Portugal", "iso_code": "pt",
                                                         "region": "Southern Europe", "is_demo": "y"})
    assert response.status_code == 302
    country = Country.query.filter_by(name="Portugal").one()
    assert "Portugal" in _text(admin.get("/admin/countries?sort=-updated"))
    edit = _text(admin.get(f"/admin/countries/{country.id}/edit"))
    assert "Still missing:" in edit
    assert admin.post(f"/admin/countries/{country.id}/delete").status_code == 302
    assert Country.query.filter_by(name="Portugal").first() is None


def test_catalogue_data_hub_counts(admin):
    html = _text(admin.get("/admin/catalogue-data"))
    for title in ("Country information", "Admission requirements", "Program deadlines", "Scholarship funding"):
        assert title.lower() in html.lower()


def test_detail_resource_breadcrumb_points_to_hub(admin):
    html = _text(admin.get("/admin/country_info"))
    assert 'href="/admin/catalogue-data">Catalogue data</a>' in html


# ---------------------------------------------------------------------------
# Students and experts
# ---------------------------------------------------------------------------
def test_student_filters_and_sorting(admin, world):
    _app(world["mine"])
    _doc(world["theirs"])
    world["theirs"].is_active_account = False
    db.session.commit()
    assert "Mina Mine" in _text(admin.get("/admin/students?apps=with"))
    assert "Mina Mine" not in _text(admin.get("/admin/students?apps=without"))
    assert "Theo Theirs" in _text(admin.get("/admin/students?docs=pending"))
    assert "Mina Mine" not in _text(admin.get("/admin/students?docs=pending"))
    assert "Theo Theirs" in _text(admin.get("/admin/students?state=inactive"))
    assert "Theo Theirs" not in _text(admin.get("/admin/students?state=active"))
    html = _text(admin.get("/admin/students?sort=-name"))
    assert html.index("Theo Theirs") < html.index("Mina Mine")
    assert admin.get("/admin/students?sort=bogus").status_code == 200
    assert admin.get("/admin/students?sort=-applications").status_code == 200


def test_student_list_does_not_expose_sensitive_fields(admin, world):
    profile = world["mine"].student_profile
    profile.phone = "+49 555 0100"
    profile.date_of_birth = date(2001, 2, 3)
    db.session.commit()
    html = _text(admin.get("/admin/students"))
    assert "+49 555 0100" not in html and "2001" not in html


def test_admin_student_detail_sections(admin, world):
    _doc(world["mine"], DocumentStatus.REJECTED)
    html = _text(admin.get(f"/admin/students/{world['mine'].id}"))
    for text in ("Registration", "Academic profile and goals", "Shortlist", "Core documents missing", "Needs changes"):
        assert text in html


def test_expert_management_cards_and_filters(admin, world):
    p = world["elena"].expert_profile
    p.specializations = "Germany, Scholarships"
    p.is_available = True
    world["jonas"].expert_profile.is_available = False
    db.session.commit()
    html = _text(admin.get("/admin/experts"))
    assert "Elena Expert" in html and "Jonas Expert" in html and "Scholarships" in html
    filtered = _text(admin.get("/admin/experts?q=scholarships"))
    assert "Elena Expert" in filtered and "Jonas Expert" not in filtered
    paused = _text(admin.get("/admin/experts?availability=paused"))
    assert "Jonas Expert" in paused and "Elena Expert" not in paused
    assert "Workload" in _text(admin.get(f"/admin/experts/{world['elena'].id}"))


def test_roles_page_counts_and_matrix(admin, world):
    html = _text(admin.get("/admin/roles"))
    assert "What each role can do" in html
    assert "Assigned students" in html
    assert re.search(r'role-card-count">2<', html)   # two students, two experts


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
def test_reports_downloads_are_logged_and_safe(admin, world):
    world["mine"].full_name = "=HYPERLINK(\"x\")"
    db.session.commit()
    response = admin.get("/admin/reports/students.csv")
    assert response.status_code == 200 and response.mimetype == "text/csv"
    body = response.get_data(as_text=True)
    assert "'=HYPERLINK" in body
    assert "phone" not in body.splitlines()[0]
    assert AuditLog.query.filter_by(action="export.csv", note="students.csv").count() == 1
    completeness = admin.get("/admin/reports/completeness.csv").get_data(as_text=True)
    assert completeness.splitlines()[0] == "type,id,name,completeness_percent,verified,missing"
    assert admin.get("/admin/reports/applications.csv").status_code == 302
    assert admin.get("/admin/reports/passwords.csv").status_code == 404


# ---------------------------------------------------------------------------
# Document review pages
# ---------------------------------------------------------------------------
def test_expert_document_page_for_assigned_student(expert, world):
    doc = _doc(world["mine"])
    html = _text(expert.get(f"/expert/documents/{doc.id}"))
    assert "Review history" in html and "Approve as verified" in html and "Request changes" in html
    assert "Open the PDF" in html     # PDFs open in a new tab, never framed
    assert "<iframe" not in html


def test_expert_cannot_open_other_experts_document(expert, world):
    doc = _doc(world["theirs"])
    assert expert.get(f"/expert/documents/{doc.id}").status_code == 404
    assert expert.get("/expert/documents/999999").status_code == 404


def test_image_documents_preview_inline_through_protected_url(expert, world):
    doc = _doc(world["mine"], mime="image/png")
    html = _text(expert.get(f"/expert/documents/{doc.id}"))
    assert f'<img src="/documents/{doc.id}/view"' in html
    assert "/uploads/" not in html and "/static/" + str(world["mine"].id) not in html


def test_review_from_detail_page_records_history(expert, world):
    doc = _doc(world["mine"])
    response = expert.post(f"/expert/documents/{doc.id}/review",
                           data={"status": "rejected", "note": "Scan is cut off", "next": f"/expert/documents/{doc.id}"})
    assert response.status_code == 302 and response.headers["Location"].endswith(f"/expert/documents/{doc.id}")
    db.session.refresh(doc)
    assert doc.status == DocumentStatus.REJECTED
    html = _text(expert.get(f"/expert/documents/{doc.id}"))
    assert "Changes requested" in html and "Scan is cut off" in html
    # a rejection without feedback is refused
    expert.post(f"/expert/documents/{doc.id}/review", data={"status": "rejected", "note": ""})
    db.session.refresh(doc)
    assert doc.review_note == "Scan is cut off"


def test_next_pending_stays_within_assignments(world):
    mine_doc = _doc(world["mine"])
    _doc(world["theirs"])
    other_mine = _doc(world["mine"], category="transcript")
    ids = scope.assigned_ids(world["elena"])
    assert doc_service.next_pending(mine_doc, ids).id == other_mine.id
    assert doc_service.next_pending(other_mine, ids).id == mine_doc.id
    assert doc_service.next_pending(mine_doc, []) is None


def test_admin_document_page(admin, world):
    doc = _doc(world["theirs"], mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    html = _text(admin.get(f"/admin/documents/{doc.id}"))
    assert "can't be previewed" in html and "Jonas Expert" in html
    assert admin.get("/admin/documents/999999").status_code == 404


# ---------------------------------------------------------------------------
# Expert workspace
# ---------------------------------------------------------------------------
def test_expert_dashboard_sections(expert, world):
    _app(world["mine"], deadline=date.today() + timedelta(days=5))
    html = _text(expert.get("/expert/dashboard"))
    for text in ("Good to see you, Elena", "Upcoming consultations", "Important deadlines", "Pending tasks",
                 "Application progress", "Recent student activity", "Your queue"):
        assert text in html
    assert "in 5 days" in html


def test_expert_dashboard_never_shows_other_students(expert, world):
    _app(world["theirs"], deadline=date.today() + timedelta(days=3))
    _doc(world["theirs"])
    db.session.add(Task(student_id=world["theirs"].id, title="Secret task for Theo", created_by_id=world["jonas"].id))
    db.session.add(AuditLog(user_id=world["theirs"].id, action="document.upload", entity_type="document", entity_id=1,
                            note="Theo private upload"))
    db.session.commit()
    html = _text(expert.get("/expert/dashboard"))
    assert "Theo Theirs" not in html and "Secret task for Theo" not in html and "Theo private upload" not in html


def test_important_deadlines_skip_unverified_official_dates(world):
    a = _app(world["mine"])
    db.session.add(ProgramDeadline(program_id=a.program_id, intake="Autumn", deadline=date.today() + timedelta(days=10),
                                   is_demo=True))
    db.session.commit()
    assert scope.important_deadlines([world["mine"].id]) == []
    deadline = ProgramDeadline.query.one()
    deadline.is_demo, deadline.last_verified, deadline.official_url = False, date.today(), "https://example.edu"
    db.session.commit()
    rows = scope.important_deadlines([world["mine"].id])
    assert len(rows) == 1 and rows[0]["verified"]


@pytest.mark.parametrize("tab", ["shortlist", "deadlines", "messages"])
def test_new_student_detail_tabs(expert, world, tab):
    response = expert.get(f"/expert/students/{world['mine'].id}?tab={tab}")
    assert response.status_code == 200


def test_new_tabs_are_scoped(expert, world):
    for tab in ("shortlist", "deadlines", "messages"):
        assert expert.get(f"/expert/students/{world['theirs'].id}?tab={tab}").status_code == 404


def test_messages_tab_shows_only_this_conversation(expert, world):
    db.session.add_all([Message(sender_id=world["mine"].id, recipient_id=world["elena"].id, body="Hello Elena"),
                        Message(sender_id=world["mine"].id, recipient_id=world["jonas"].id, body="Hi Jonas, private")])
    db.session.commit()
    html = _text(expert.get(f"/expert/students/{world['mine'].id}?tab=messages"))
    assert "Hello Elena" in html and "Hi Jonas, private" not in html


def test_documents_tab_lists_missing_core_documents(expert, world):
    _doc(world["mine"], DocumentStatus.VERIFIED)
    html = _text(expert.get(f"/expert/students/{world['mine'].id}?tab=documents"))
    assert "Core documents" in html and "Missing:" in html and "Passport" in html


def test_overview_summary_strip(expert, world):
    html = _text(expert.get(f"/expert/students/{world['mine'].id}"))
    assert "Core documents missing" in html and "Next deadline" in html


# ---------------------------------------------------------------------------
# Themes and responsive layout: styles exist for both themes and every breakpoint
# ---------------------------------------------------------------------------
def test_workspace_styles_cover_dark_theme_and_breakpoints(app):
    css = open(app.static_folder + "/css/admin.css", encoding="utf-8").read()
    assert 'html[data-theme="dark"] {' in css and "--chart-1" in css
    for width in ("1024px", "768px", "480px"):
        assert f"max-width: {width}" in css
    assert "#" not in css.split(".ws-hero {")[1].split("}")[0].replace("#e8eefc", "")  # hero uses tokens


def test_charts_have_text_alternatives(admin, world):
    _app(world["mine"])
    html = _text(admin.get("/admin/dashboard"))
    assert 'role="img" aria-label="Applications by stage: Preparing 1"' in html
    assert 'class="donut-legend"' in html


def test_catalogue_data_hub_counts_partly_verified_records(admin, monkeypatch):
    """A list with some verified and some unverified records shows how many are left (it used to fail with a 500)."""
    from app.admin_resources import RESOURCES
    from app.routes import admin as admin_routes
    monkeypatch.setattr(admin_routes, "_resource_cards",
                        lambda keys: [{"r": RESOURCES["country_info"], "total": 3, "verified": 1}])
    response = admin.get("/admin/catalogue-data")
    assert response.status_code == 200
    assert "2 unverified" in _text(response)
