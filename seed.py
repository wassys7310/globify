"""Populate the development database with clearly-marked demo data.

Usage:
    python seed.py            # apply migrations, add demo data that is missing
    python seed.py --reset    # drop everything, rebuild schema, reseed

Every seeded account uses an @example.com address and is flagged is_demo=True.
Refuses to run against the production configuration.

Seeds demo accounts and profiles, the public catalogue (12 countries, 32
universities, 46 programs, 22 scholarships), FAQs and guide articles. Catalogue
records have no verification date, so the site labels them as demo data.
"""
import argparse
import os
import sys
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

from flask import current_app
from flask_migrate import upgrade
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import (FAQ, Application, ApplicationStatus, Appointment, AppointmentStatus, Article, Country,
                        Document, DocumentStatus, ExpertProfile, Message, NotificationCategory, Program,
                        RoadmapProgress, Role, Scholarship, ScholarshipStatus, ShortlistItem, StudentNote,
                        StudentProfile, Task, University, User, utcnow)
from app.services.audit import log_action
from app.services.content import reading_minutes
from app.services.notification_service import notify
from app.utils.text import slugify
from app.services.cost_data import load_cost_figures
from app.services.arrival_data import load_arrival_data
from app.services.visa_data import load_visa_data
from seed_data import catalogue, country_facts, programs, scholarships, universities
from seed_data.sample_files import sample_pdf

DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD") or "Demo-Pass-2026"

ADMIN = {"email": "admin@example.com", "full_name": "Priya Raman"}

EXPERTS = [
    {
        "email": "expert@example.com", "full_name": "Elena Rossi",
        "profile": dict(title="Senior Study Abroad Advisor", years_experience=9, languages="English, Italian",
                        specializations="Engineering, Computer Science, Scholarships", countries="Italy, Germany, Austria",
                        bio="Advises engineering and computer science applicants on European master's programs."),
    },
    {
        "email": "expert2@example.com", "full_name": "Jonas Weber",
        "profile": dict(title="Admissions Advisor", years_experience=6, languages="English, German",
                        specializations="Data Science, Business Analytics, Applications", countries="Germany, Netherlands, Sweden, Finland",
                        bio="Focuses on application strategy for data and analytics programs in northern Europe."),
    },
    {
        "email": "expert3@example.com", "full_name": "Claire Martin",
        "profile": dict(title="Study Abroad Consultant", years_experience=7, languages="English, French",
                        specializations="Management, Finance, SOP Review", countries="France, United Kingdom, Ireland, Canada",
                        bio="Helps students shape statements of purpose and CVs for business and management programs."),
    },
]

# Demo personas with deliberately different levels of profile completion.
STUDENTS = [
    {
        "email": "student@example.com", "full_name": "Arjun Mehta", "expert": 0,
        "profile": dict(country="India", nationality="Indian", city="Pune", phone="+91 98765 43210",
                        date_of_birth=date(2001, 5, 14), current_education="Bachelor's (completed)",
                        institution="Savitribai Phule Pune University", field_of_study="Computer Engineering",
                        graduation_year=2023, gpa=8.1, gpa_scale=10, english_test="IELTS", english_score="7.0",
                        work_experience_years=1.5, work_experience_summary="Software engineer intern, then junior developer.",
                        budget_currency="EUR", budget_annual=15000, preferred_countries="Italy, Germany, Netherlands",
                        preferred_degree="Master", preferred_fields="Computer Science, Artificial Intelligence",
                        preferred_intake="September / autumn", wizard_step=9),
    },
    {
        "email": "student2@example.com", "full_name": "Fatima Okafor", "expert": 1,
        "profile": dict(country="Nigeria", nationality="Nigerian", phone="+234 803 555 0142",
                        current_education="Bachelor's (completed)", institution="University of Lagos",
                        field_of_study="Electrical Engineering", graduation_year=2022, gpa=4.2, gpa_scale=5,
                        english_test="TOEFL", english_score="98", preferred_countries="Germany, Sweden",
                        preferred_degree="Master", preferred_fields="Embedded Systems, Electrical Engineering", wizard_step=6),
    },
    {
        "email": "student3@example.com", "full_name": "Lucas Almeida", "expert": 0,
        "profile": dict(country="Brazil", nationality="Brazilian", current_education="Bachelor's (in progress)",
                        institution="Universidade de São Paulo", field_of_study="Mechanical Engineering",
                        graduation_year=2026, gpa=7.6, gpa_scale=10, preferred_countries="Italy, France", wizard_step=4),
    },
    {
        "email": "student4@example.com", "full_name": "Mai Nguyen", "expert": 2,
        "profile": dict(country="Vietnam", nationality="Vietnamese", phone="+84 90 555 0187",
                        current_education="Bachelor's (completed)", institution="Foreign Trade University",
                        field_of_study="Business Administration", graduation_year=2024, gpa=3.5, gpa_scale=4,
                        english_test="IELTS", english_score="7.5", work_experience_years=1,
                        budget_currency="EUR", budget_annual=20000, preferred_countries="France, Ireland",
                        preferred_degree="Master", preferred_fields="Finance, Business Analytics", wizard_step=8),
    },
    {
        "email": "student5@example.com", "full_name": "Omar Siddiqui", "expert": None,
        "profile": dict(country="Pakistan", current_education="Bachelor's (in progress)",
                        field_of_study="Software Engineering", graduation_year=2026, wizard_step=1),
    },
]


def prepare_schema(reset):
    if reset:
        db.drop_all()
        db.session.execute(text("DROP TABLE IF EXISTS alembic_version"))
        db.session.commit()
        _clear_uploads()
    upgrade()


def _clear_uploads():
    """--reset removes stored files too, so no orphaned uploads are left behind."""
    root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*"), reverse=True):
        if path.name == ".gitkeep":
            continue
        if path.is_file():
            path.unlink()
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()


def _data(name=None):
    """The configured demo dataset ("full" for development, "core" for tests); see seed_data/catalogue.py."""
    return catalogue.dataset(name or current_app.config.get("SEED_DATASET", "full"))


def _merged(base, attribute, data):
    """Combine a sample-data dict/list in this file with the extended one from seed_data.demo_people."""
    extra = getattr(data["people"], attribute) if data["people"] else ({} if isinstance(base, dict) else [])
    return {**base, **extra} if isinstance(base, dict) else base + extra


def get_or_create_user(email, full_name, role):
    user = User.query.filter_by(email=email).first()
    if user:
        return user, False
    user = User(email=email, full_name=full_name, role=role, is_demo=True)
    user.set_password(DEMO_PASSWORD)
    db.session.add(user)
    db.session.flush()
    return user, True


def seed_users(dataset=None):
    data = _data(dataset)
    created = 0
    admin, new = get_or_create_user(ADMIN["email"], ADMIN["full_name"], Role.ADMIN)
    created += new

    experts = []
    for person in _merged(EXPERTS, "EXPERTS", data):
        expert, new = get_or_create_user(person["email"], person["full_name"], Role.EXPERT)
        if new:
            expert.expert_profile = ExpertProfile(**person["profile"])
            created += 1
        experts.append(expert)

    for person in _merged(STUDENTS, "STUDENTS", data):
        student, new = get_or_create_user(person["email"], person["full_name"], Role.STUDENT)
        if not new:
            continue
        profile = StudentProfile(**person["profile"])
        if person["expert"] is not None:
            profile.assigned_expert_id = experts[person["expert"]].id
        student.student_profile = profile
        notify(student.id, "Welcome to Globify",
               body="Start by completing your profile so your expert can guide you.",
               link="/student/profile", category=NotificationCategory.PROFILE)
        if profile.completion_percentage() < 100:
            notify(student.id, "Your profile is incomplete",
                   body=f"Your profile is {profile.completion_percentage()}% complete.",
                   link="/student/profile", category=NotificationCategory.PROFILE)
        created += 1

    return created


def seed_catalog(dataset=None):
    """Countries, universities, programs and scholarships. Returns a dict of created counts.
    Idempotent: records that already exist (by slug or name) are left untouched."""
    data_set = _data(dataset)
    created = {"countries": 0, "universities": 0, "programs": 0, "scholarships": 0}

    country_by_slug = {}
    for data in data_set["countries"]:
        raw_links = data.get("official_links")
        data = {**data, "official_links": country_facts.categorised(raw_links),
                "currency": country_facts.CURRENCY.get(data["slug"])}
        country = Country.query.filter_by(slug=data["slug"]).first()
        if country is not None:
            # Backfill structured facts added later, without touching anything an administrator changed.
            if country.currency is None and data["currency"]:
                country.currency = data["currency"]
            if raw_links and country.official_links == raw_links:
                country.official_links = data["official_links"]
        if country is None:
            links = (data.get("official_links") or "").strip()
            primary_link = links.splitlines()[0].split("|")[1].strip() if links else None
            country = Country(is_demo=True, official_url=primary_link, **data)
            db.session.add(country)
            created["countries"] += 1
        country_by_slug[country.slug] = country
    db.session.flush()

    uni_by_short = {}
    for (c_slug, name, short, city, website, areas, levels, featured, description) in data_set["universities"]:
        uni = University.query.filter_by(name=name).first()
        if uni is None:
            uni = University(
                country=country_by_slug[c_slug], name=name, slug=slugify(name), short_name=short, city=city,
                website_url=website, official_url=website, study_areas=areas, degree_levels=levels,
                is_featured=featured, description=description, tuition_info=universities.TUITION_INFO,
                application_requirements=universities.REQUIREMENTS, english_requirement=universities.ENGLISH,
                deadline_info=universities.DEADLINES, is_demo=True,
            )
            db.session.add(uni)
            created["universities"] += 1
        uni_by_short[short] = uni
    db.session.flush()

    for row in data_set["programs"]:
        short, name, level, field, months, language, intake, description, *rest = row
        # Curated core programs carry generic requirement text; generated ones record none (not verified).
        requirements = rest[0] if rest else programs.REQUIREMENTS.get(level)
        uni = uni_by_short[short]
        slug = slugify(f"{name} {uni.short_name or uni.name}")
        if Program.query.filter_by(slug=slug).first():
            continue
        db.session.add(Program(
            university=uni, name=name, slug=slug, degree_level=level, field=field, duration_months=months,
            language=language, intake=intake, description=description, tuition_info=programs.TUITION_INFO,
            requirements=requirements, deadline_info=programs.DEADLINES,
            official_url=uni.website_url, is_demo=True,
        ))
        created["programs"] += 1

    for data in data_set["scholarships"]:
        data = dict(data)
        if Scholarship.query.filter_by(slug=data["slug"]).first():
            continue
        c_slug = data.pop("country")
        u_short = data.pop("university", None)
        db.session.add(Scholarship(
            country=country_by_slug.get(c_slug) if c_slug else None,
            university=uni_by_short.get(u_short) if u_short else None,
            required_documents=data.pop("required_documents", scholarships._DOCS),
            deadline_info=data.pop("deadline_info", "Not verified. Deadlines change every cycle; check the official call."),
            status=ScholarshipStatus.CHECK_OFFICIAL, is_demo=True, **data,
        ))
        created["scholarships"] += 1
    db.session.flush()
    return created


def seed_content(author=None, dataset=None):
    """FAQs and published guide articles. Returns a dict of created counts."""
    data_set = _data(dataset)
    created = {"faqs": 0, "articles": 0}
    for order, (category, question, answer) in enumerate(data_set["faqs"], start=1):
        if FAQ.query.filter_by(question=question).first():
            continue
        db.session.add(FAQ(category=category, question=question, answer=answer, sort_order=order * 10))
        created["faqs"] += 1

    now = utcnow()
    for index, data in enumerate(data_set["articles"]):
        slug = slugify(data["title"])
        if Article.query.filter_by(slug=slug).first():
            continue
        published = now - timedelta(days=3 * index + 1)
        db.session.add(Article(
            slug=slug, reading_minutes=reading_minutes(data["body"]), is_published=True,
            published_at=published, created_at=published, updated_at=published,
            author_id=author.id if author else None, **data,
        ))
        created["articles"] += 1
    db.session.flush()
    return created


# Sample student activity. Target dates are each student's own planning dates, relative
# to today, not official deadlines.
ACTIVITY = {
    "student@example.com": {
        "programs": [("MSc Computer Science and Engineering", "PoliMi"), ("MSc Embedded Systems", "TU Delft"),
                     ("MSc Machine Learning", "KTH"), ("MSc Informatics", "TUM")],
        "universities": ["PoliMi", "TU Delft"],
        "scholarships": ["dsu-regional-grants", "invest-your-talent-in-italy", "nl-scholarship"],
        "applications": [
            (("MSc Computer Science and Engineering", "PoliMi"), ApplicationStatus.DOCUMENTS_PENDING, 21, None),
            (("MSc Embedded Systems", "TU Delft"), ApplicationStatus.READY_TO_SUBMIT, 9, None),
            (("MSc Machine Learning", "KTH"), ApplicationStatus.SUBMITTED, -5, 12),
        ],
        "roadmap": ["profile", "destinations", "shortlist", "requirements", "tests", "scholarships"],
    },
    "student2@example.com": {
        "programs": [("MSc Embedded Electronic System Design", "Chalmers"), ("MSc Electrical Power Engineering", "RWTH")],
        "universities": ["Chalmers"],
        "scholarships": ["si-global-professionals", "daad-scholarships"],
        "applications": [
            (("MSc Embedded Electronic System Design", "Chalmers"), ApplicationStatus.PREPARING, 45, None),
        ],
        "roadmap": ["destinations", "shortlist"],
    },
    "student3@example.com": {
        "programs": [("MSc Automotive Engineering", "PoliTo")],
        "universities": [],
        "scholarships": [],
        "applications": [(("MSc Automotive Engineering", "PoliTo"), ApplicationStatus.DRAFT, 60, None)],
        "roadmap": ["destinations"],
    },
}


def seed_activity(dataset=None):
    """Shortlists, tracked applications and roadmap ticks for demo students. Idempotent."""
    data_set = _data(dataset)
    created = {"shortlist": 0, "applications": 0, "roadmap": 0}
    today = date.today()

    def program(name, short):
        return (Program.query.join(University)
                .filter(Program.name == name, University.short_name == short).first())

    for email, plan in _merged(ACTIVITY, "ACTIVITY", data_set).items():
        student = User.query.filter_by(email=email).first()
        if student is None:
            continue
        targets = ([("program", program(*key)) for key in plan["programs"]]
                   + [("university", University.query.filter_by(short_name=s).first()) for s in plan["universities"]]
                   + [("scholarship", Scholarship.query.filter_by(slug=s).first()) for s in plan["scholarships"]])
        for kind, target in targets:
            if target is None or ShortlistItem.query.filter_by(
                    student_id=student.id, item_type=kind, **{f"{kind}_id": target.id}).first():
                continue
            db.session.add(ShortlistItem(student_id=student.id, item_type=kind, **{f"{kind}_id": target.id}))
            created["shortlist"] += 1

        for key, status, target_in_days, submitted_days_ago in plan["applications"]:
            prog = program(*key)
            if prog is None or Application.query.filter_by(student_id=student.id, program_id=prog.id).first():
                continue
            app_row = Application(
                student_id=student.id, program_id=prog.id, status=status,
                personal_deadline=today + timedelta(days=target_in_days),
                submitted_on=today - timedelta(days=submitted_days_ago) if submitted_days_ago else None,
            )
            db.session.add(app_row)
            db.session.flush()
            log_action("application.create", "application", app_row.id, note=prog.name, user=student)
            if status != ApplicationStatus.DRAFT:
                log_action("application.update", "application", app_row.id, field_name="status",
                           old_value=ApplicationStatus.DRAFT, new_value=status, user=student)
            created["applications"] += 1

        for key in plan["roadmap"]:
            if not RoadmapProgress.query.filter_by(student_id=student.id, step_key=key).first():
                db.session.add(RoadmapProgress(student_id=student.id, step_key=key))
                created["roadmap"] += 1
    db.session.flush()
    return created


SAMPLE_DOCS = {
    "student@example.com": [
        ("cv", "CV - Arjun Mehta", "cv-arjun-mehta.pdf", DocumentStatus.VERIFIED, None,
         ["Computer Engineering graduate", "Projects: embedded Linux, computer vision"]),
        ("transcript", "Bachelor transcript", "bachelor-transcript.pdf", DocumentStatus.VERIFIED, None,
         ["Savitribai Phule Pune University", "Overall grade shown for demonstration"]),
        ("sop", "Statement of purpose - PoliMi draft", "sop-polimi-draft.pdf", DocumentStatus.REJECTED,
         "Good structure. Please make the second paragraph specific to the PoliMi curriculum and cut it to one page.",
         ["Draft 1", "Motivation, background, goals"]),
        ("english_test", "IELTS score report", "ielts-report.pdf", DocumentStatus.PENDING, None,
         ["Overall band shown for demonstration"]),
    ],
    "student2@example.com": [
        ("cv", "CV - Fatima Okafor", "cv-fatima-okafor.pdf", DocumentStatus.PENDING, None, ["Electrical Engineering"]),
    ],
}

SAMPLE_TASKS = {
    # (title, due in days or None, priority, status, set by expert?, application program name or None)
    "student@example.com": [
        ("Shorten the PoliMi statement of purpose to one page", 3, "high", "in_progress", True,
         "MSc Computer Science and Engineering"),
        ("Request second recommendation letter", 6, "high", "todo", False, "MSc Computer Science and Engineering"),
        ("Check TU Delft document upload requirements", 2, "medium", "todo", False, "MSc Embedded Systems"),
        ("Prepare questions for the application review session", 5, "low", "todo", False, None),
        ("Book IELTS test date", -10, "medium", "done", False, None),
        ("Upload bachelor transcript", -7, "medium", "done", True, None),
    ],
    "student2@example.com": [
        ("Finish profile budget and goals", 4, "medium", "todo", True, None),
        ("Draft CV in European format", 10, "medium", "todo", False, None),
    ],
}

SAMPLE_APPOINTMENTS = {
    # (type, days from now, hour UTC, minutes, status, student note, expert note)
    "student@example.com": [
        ("Application Review", 3, 10, 45, AppointmentStatus.ACCEPTED,
         "Review my PoliMi and TU Delft applications before I submit.", None),
        ("SOP Review", 9, 14, 30, AppointmentStatus.REQUESTED, "Second draft of my statement of purpose.", None),
        ("Profile Review", -14, 11, 30, AppointmentStatus.COMPLETED, None,
         "Profile is strong. Focus next on a specific SOP per program and a second referee."),
    ],
    "student2@example.com": [
        ("University Guidance", 5, 9, 30, AppointmentStatus.REQUESTED, "Germany or Sweden for embedded systems?", None),
    ],
}


def seed_workspace(dataset=None):
    """Documents (with real sample files), tasks, appointments and notifications. Idempotent."""
    data_set = _data(dataset)
    created = {"documents": 0, "tasks": 0, "appointments": 0}
    upload_root = Path(current_app.config["UPLOAD_FOLDER"])
    now = utcnow().replace(minute=0, second=0, microsecond=0)
    today = date.today()

    for email, docs in _merged(SAMPLE_DOCS, "SAMPLE_DOCS", data_set).items():
        student = User.query.filter_by(email=email).first()
        if student is None:
            continue
        expert = student.student_profile.assigned_expert if student.student_profile else None
        for category, title, filename, status, note, lines in docs:
            if Document.query.filter_by(student_id=student.id, title=title).first():
                continue
            data = sample_pdf(title, lines)
            stored = f"{student.id}/{uuid.uuid4().hex}.pdf"
            (upload_root / stored).parent.mkdir(parents=True, exist_ok=True)
            (upload_root / stored).write_bytes(data)
            reviewed = status != DocumentStatus.PENDING and expert is not None
            db.session.add(Document(
                student_id=student.id, category=category, title=title, original_filename=filename,
                stored_filename=stored, mime_type="application/pdf", size_bytes=len(data), status=status,
                review_note=note, reviewed_by_id=expert.id if reviewed else None,
                reviewed_at=now - timedelta(days=1) if reviewed else None, uploaded_at=now - timedelta(days=4),
            ))
            created["documents"] += 1
            if email != "student@example.com" and status == DocumentStatus.REJECTED:
                notify(student.id, f"Document needs changes: {title}", body=note, link="/student/documents",
                       category=NotificationCategory.DOCUMENT)
            elif email != "student@example.com" and status == DocumentStatus.VERIFIED:
                notify(student.id, f"Document verified: {title}", link="/student/documents",
                       category=NotificationCategory.DOCUMENT)

    for email, tasks in _merged(SAMPLE_TASKS, "SAMPLE_TASKS", data_set).items():
        student = User.query.filter_by(email=email).first()
        if student is None:
            continue
        expert = student.student_profile.assigned_expert if student.student_profile else None
        for title, due, priority, status, by_expert, program_name in tasks:
            if Task.query.filter_by(student_id=student.id, title=title).first():
                continue
            application = None
            if program_name:
                application = (Application.query.join(Program)
                               .filter(Application.student_id == student.id, Program.name == program_name).first())
            db.session.add(Task(
                student_id=student.id, created_by_id=(expert.id if by_expert and expert else student.id),
                application_id=application.id if application else None, title=title,
                due_date=today + timedelta(days=due) if due is not None else None, priority=priority, status=status,
                completed_at=now - timedelta(days=2) if status == "done" else None,
            ))
            created["tasks"] += 1

    for email, appts in _merged(SAMPLE_APPOINTMENTS, "SAMPLE_APPOINTMENTS", data_set).items():
        student = User.query.filter_by(email=email).first()
        expert = student.student_profile.assigned_expert if student and student.student_profile else None
        if student is None or expert is None:
            continue
        for kind, days, hour, minutes, status, s_note, e_note in appts:
            if Appointment.query.filter_by(student_id=student.id, consultation_type=kind).first():
                continue
            when = datetime.combine(today + timedelta(days=days), time(hour, 0))
            db.session.add(Appointment(student_id=student.id, expert_id=expert.id, consultation_type=kind,
                                       scheduled_at=when, duration_minutes=minutes, status=status,
                                       student_notes=s_note, expert_notes=e_note))
            created["appointments"] += 1
            if status == AppointmentStatus.ACCEPTED:
                notify(student.id, f"Appointment confirmed with {expert.full_name}", body=f"{kind} · {when:%a %d %b, %H:%M} UTC",
                       link="/student/appointments", category=NotificationCategory.APPOINTMENT)

    if created["documents"]:
        arjun = User.query.filter_by(email="student@example.com").first()
        if arjun:
            notify(arjun.id, "Document needs changes: Statement of purpose - PoliMi draft",
                   body="Make the second paragraph specific to the PoliMi curriculum.",
                   link="/student/documents", category=NotificationCategory.DOCUMENT)
            notify(arjun.id, "Document verified: CV - Arjun Mehta", link="/student/documents",
                   category=NotificationCategory.DOCUMENT)
    db.session.flush()
    return created


SAMPLE_MESSAGES = {
    # student email -> [(from_student?, hours ago, text)]
    "student@example.com": [
        (True, 70, "Hi Elena, I uploaded my first SOP draft for PoliMi. Could you take a look when you have time?"),
        (False, 50, "Thanks Arjun, I've left feedback on the document. The structure is good; the second paragraph needs "
                    "to be specific to PoliMi's curriculum. I've also added a task for it."),
        (True, 48, "Got it, I'll rework it this week. Should I mention the embedded systems track explicitly?"),
        (False, 26, "Yes, name the courses you're interested in and link them to your thesis project. Keep it to one page."),
        (True, 3, "Thanks! I also booked an application review for Sunday."),
    ],
    "student2@example.com": [
        (False, 30, "Welcome Fatima! Once your budget and goals are in your profile, we can compare Germany and Sweden properly."),
        (True, 6, "Thank you, I'll finish those sections today."),
    ],
}

SAMPLE_NOTES = {
    "student@example.com": [
        "Strong technical profile. Main risk is a generic SOP; push for program-specific content.",
        "Second referee still missing. Suggested his thesis supervisor.",
    ],
    "student2@example.com": ["Undecided between Germany and Sweden. Discuss costs and language in the first session."],
}


def seed_messages(dataset=None):
    """Conversations and private expert notes for demo students. Idempotent."""
    data_set = _data(dataset)
    created = {"messages": 0, "notes": 0}
    now = utcnow()
    for email, lines in _merged(SAMPLE_MESSAGES, "SAMPLE_MESSAGES", data_set).items():
        student = User.query.filter_by(email=email).first()
        expert = student.student_profile.assigned_expert if student and student.student_profile else None
        if expert is None or Message.query.filter(
                ((Message.sender_id == student.id) & (Message.recipient_id == expert.id))
                | ((Message.sender_id == expert.id) & (Message.recipient_id == student.id))).first():
            continue
        last_index = len(lines) - 1
        for index, (from_student, hours_ago, body) in enumerate(lines):
            sender, recipient = (student, expert) if from_student else (expert, student)
            # Everything is read except the latest message, so each side has something new to see.
            db.session.add(Message(sender_id=sender.id, recipient_id=recipient.id, body=body,
                                   created_at=now - timedelta(hours=hours_ago), is_read=index != last_index))
            created["messages"] += 1
            if index == last_index:
                link = "/student/messages" if recipient.role == Role.STUDENT else "/expert/messages"
                notify(recipient.id, f"New message from {sender.full_name}", link=f"{link}?with={sender.id}",
                       category=NotificationCategory.MESSAGE)
    for email, notes in _merged(SAMPLE_NOTES, "SAMPLE_NOTES", data_set).items():
        student = User.query.filter_by(email=email).first()
        expert = student.student_profile.assigned_expert if student and student.student_profile else None
        if expert is None:
            continue
        for days_ago, body in enumerate(notes, start=1):
            if StudentNote.query.filter_by(student_id=student.id, body=body).first():
                continue
            db.session.add(StudentNote(student_id=student.id, expert_id=expert.id, body=body,
                                       created_at=now - timedelta(days=days_ago * 3)))
            created["notes"] += 1
    db.session.flush()
    return created


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop all tables and reseed from scratch")
    args = parser.parse_args()

    app = create_app()
    if app.config.get("CONFIG_NAME") == "production":
        sys.exit("Refusing to seed demo data with the production configuration.")

    with app.app_context():
        prepare_schema(args.reset)
        created = seed_users()
        catalog = seed_catalog()
        admin = User.query.filter_by(email=ADMIN["email"]).first()
        extra = seed_content(author=admin)
        extra["cost figures"], _ = load_cost_figures()
        extra["visa records"] = load_visa_data()["records"]
        extra["arrival records"] = sum(load_arrival_data().values())
        activity = seed_activity()
        activity.update(seed_workspace())
        activity.update(seed_messages())
        summary = ", ".join(f"{n} {k}" for k, n in {**catalog, **extra}.items())
        summary += ", " + ", ".join(f"{n} {k} records" for k, n in activity.items())
        log_action("seed.run", note=f"Demo seed created {created} accounts, {summary}")
        db.session.commit()

    print(f"Seed complete. {created} demo account(s) created.")
    print(f"Catalogue and content added: {summary}.")
    print(f"Demo password for all accounts: {DEMO_PASSWORD}")
    print("  admin@example.com | expert@example.com | student@example.com")


if __name__ == "__main__":
    main()
