"""Additional demo people and their activity (all users are created with is_demo=True).

Personas deliberately differ in field, grading scale, English test, budget, destinations, degree level
and profile completeness, so the Finder, dashboards and expert tools can be exercised realistically.
Programs are referenced by the same titles the catalogue builder generates (checked by a test).
"""
from datetime import date

from app.models import ApplicationStatus as S
from app.models import AppointmentStatus as A
from app.models import DocumentStatus as D

from .catalogue_builder import CONVENTIONS, title
from .universities_americas import UNIVERSITIES as _AM
from .universities_asia_pacific import UNIVERSITIES as _AP
from .universities_europe import UNIVERSITIES as _EU
from .universities_mea import UNIVERSITIES as _MEA

_COUNTRY_OF = {u["short"]: u["country"] for u in _EU + _AM + _AP + _MEA}


def prog(short, key, level="M"):
    """(program title, university short name) for a generated program."""
    country = _COUNTRY_OF[short]
    return (title(CONVENTIONS[country][7], level, key, country), short)


# Appended after the three original experts, so student "expert" indexes 3+ refer to these.
EXPERTS = [
    {"email": "expert4@example.com", "full_name": "Sarah Johnson",
     "profile": dict(title="Graduate Admissions Advisor", years_experience=11, languages="English",
                     specializations="Computer Science, Engineering, Graduate Applications",
                     countries="United States, Canada",
                     bio="Guides applicants through graduate admissions in the United States and Canada.")},
    {"email": "expert5@example.com", "full_name": "Wei Zhang",
     "profile": dict(title="Asia-Pacific Study Advisor", years_experience=8, languages="English, Mandarin",
                     specializations="Engineering, Scholarships, Japan and Korea applications",
                     countries="China, Japan, South Korea, Singapore, Hong Kong SAR",
                     bio="Advises students on programs and government scholarships across East and Southeast Asia.")},
    {"email": "expert6@example.com", "full_name": "Aisha Bello",
     "profile": dict(title="Scholarship Advisor", years_experience=7, languages="English, French, Hausa",
                     specializations="Scholarships, Public Health, Personal Statements",
                     countries="United Kingdom, France, South Africa, Ghana",
                     bio="Helps students find and apply for scholarships, with a focus on applicants from Africa.")},
    {"email": "expert7@example.com", "full_name": "Carlos Mendes",
     "profile": dict(title="Study Abroad Consultant", years_experience=10, languages="English, Spanish, Portuguese",
                     specializations="Business, Architecture, Southern Europe applications",
                     countries="Spain, Portugal, Italy, Mexico, Brazil",
                     bio="Supports students applying to Spain, Portugal and Italy, and Latin American applicants.")},
    {"email": "expert8@example.com", "full_name": "Anna Kowalska",
     "profile": dict(title="Admissions Advisor", years_experience=5, languages="English, Polish, German",
                     specializations="Computer Science, Cybersecurity, Central Europe",
                     countries="Poland, Czech Republic, Hungary, Estonia, Germany",
                     bio="Advises on English-taught programs in Central and Northern Europe.")},
    {"email": "expert9@example.com", "full_name": "Rahul Verma",
     "profile": dict(title="Senior Admissions Consultant", years_experience=12, languages="English, Hindi",
                     specializations="Engineering, Business, UK and Australia applications",
                     countries="United Kingdom, Australia, New Zealand, Ireland",
                     bio="Works with engineering and business applicants on UK and Australian programs.")},
    {"email": "expert10@example.com", "full_name": "Noor Al-Hassan",
     "profile": dict(title="Graduate Research Advisor", years_experience=6, languages="English, Arabic, French",
                     specializations="PhD Applications, Research Proposals, Chemistry",
                     countries="Saudi Arabia, United Arab Emirates, Qatar, France, Switzerland",
                     bio="Helps doctoral applicants shape research proposals and contact supervisors.")},
]

STUDENTS = [
    {"email": "student6@example.com", "full_name": "Chen Wei", "expert": 3,
     "profile": dict(country="China", nationality="Chinese", city="Chengdu", phone="+86 138 5550 1234",
                     date_of_birth=date(2000, 11, 2), current_education="Bachelor's (completed)",
                     institution="Sichuan University", field_of_study="Computer Science", graduation_year=2023,
                     gpa=3.7, gpa_scale=4, english_test="TOEFL", english_score="105", work_experience_years=2,
                     work_experience_summary="Backend developer at a fintech start-up.", budget_currency="USD",
                     budget_annual=45000, preferred_countries="United States, Canada", preferred_degree="Master",
                     preferred_fields="Computer Science, Artificial Intelligence", preferred_intake="September / autumn",
                     career_goals="Machine learning engineering in industry.", wizard_step=9)},
    {"email": "student7@example.com", "full_name": "Amara Diallo", "expert": 5,
     "profile": dict(country="Senegal", nationality="Senegalese", city="Dakar", current_education="Bachelor's (completed)",
                     institution="Université Cheikh Anta Diop", field_of_study="Biology", graduation_year=2022,
                     gpa=15.2, gpa_scale=20, english_test="Planned", budget_currency="EUR", budget_annual=12000,
                     preferred_countries="France, Switzerland, Canada", preferred_degree="Master",
                     preferred_fields="Public Health", preferred_intake="September / autumn", wizard_step=8)},
    {"email": "student8@example.com", "full_name": "Lucía Fernández", "expert": 6,
     "profile": dict(country="Argentina", nationality="Argentine", city="Córdoba", phone="+54 351 555 0192",
                     current_education="Bachelor's (completed)", institution="Universidad Nacional de Córdoba",
                     field_of_study="Industrial Engineering", graduation_year=2021, gpa=85, gpa_scale=100,
                     english_test="Duolingo", english_score="125", work_experience_years=3,
                     work_experience_summary="Operations analyst at a logistics company.", budget_currency="EUR",
                     budget_annual=30000, preferred_countries="Spain, United Kingdom, Netherlands",
                     preferred_degree="Master", preferred_fields="Business Analytics, Data Science", wizard_step=9)},
    {"email": "student9@example.com", "full_name": "Kwame Asante", "expert": 8,
     "profile": dict(country="Ghana", nationality="Ghanaian", city="Kumasi", current_education="Bachelor's (completed)",
                     institution="Kwame Nkrumah University of Science and Technology",
                     field_of_study="Civil Engineering", graduation_year=2024, gpa=3.4, gpa_scale=4,
                     english_test="IELTS", english_score="6.5", budget_currency="GBP", budget_annual=12000,
                     preferred_countries="United Kingdom, Norway, Australia", preferred_degree="Master",
                     preferred_fields="Civil Engineering, Environmental Engineering", wizard_step=7)},
    {"email": "student10@example.com", "full_name": "Priya Nair", "expert": 1,
     "profile": dict(country="India", nationality="Indian", city="Kochi", phone="+91 98470 55501",
                     date_of_birth=date(1998, 3, 21), current_education="Bachelor's (completed)",
                     institution="Cochin University of Science and Technology", field_of_study="Statistics",
                     graduation_year=2020, gpa=82, gpa_scale=100, english_test="IELTS", english_score="7.5",
                     work_experience_years=2.5, work_experience_summary="Data analyst in healthcare analytics.",
                     budget_currency="EUR", budget_annual=18000, preferred_countries="Germany, Netherlands, Ireland",
                     preferred_degree="Master", preferred_fields="Data Science, Statistics",
                     preferred_intake="September / autumn", career_goals="Data science in public health.",
                     wizard_step=9)},
    {"email": "student11@example.com", "full_name": "Hana Kim", "expert": 4,
     "profile": dict(country="South Korea", nationality="Korean", city="Busan", current_education="Bachelor's (completed)",
                     institution="Pusan National University", field_of_study="Mechanical Engineering",
                     graduation_year=2024, gpa=3.9, gpa_scale=4, english_test="TOEFL", english_score="102",
                     budget_currency="USD", budget_annual=40000, preferred_countries="United States, Germany, Japan",
                     preferred_degree="Master", preferred_fields="Mechanical Engineering, Robotics", wizard_step=9)},
    {"email": "student12@example.com", "full_name": "Mateo García", "expert": 6,
     "profile": dict(country="Mexico", nationality="Mexican", current_education="Bachelor's (in progress)",
                     institution="Universidad Iberoamericana", field_of_study="Architecture", graduation_year=2026,
                     gpa=9.2, gpa_scale=10, preferred_countries="Spain, Italy, Portugal",
                     preferred_degree="Master", preferred_fields="Architecture", wizard_step=5)},
    {"email": "student13@example.com", "full_name": "Leila Haddad", "expert": 9,
     "profile": dict(country="Morocco", nationality="Moroccan", city="Rabat", current_education="Master's (completed)",
                     institution="Mohammed V University", field_of_study="Chemistry", graduation_year=2024,
                     gpa=16.1, gpa_scale=20, english_test="Cambridge", english_score="C1 Advanced",
                     preferred_countries="France, Switzerland, Saudi Arabia", preferred_degree="PhD",
                     preferred_fields="Chemistry", career_goals="Research in sustainable catalysis.", wizard_step=9)},
]

# Same shape as seed.ACTIVITY: shortlists, tracked applications (target dates relative to today) and roadmap.
ACTIVITY = {
    "student6@example.com": {
        "programs": [prog("CMU", "CS"), prog("CMU", "AI"), prog("Georgia Tech", "CS"), prog("Waterloo", "CS"),
                     prog("UIUC", "CS")],
        "universities": ["CMU", "Waterloo"],
        "scholarships": ["fulbright-foreign-student", "waterloo-imae"],
        "applications": [
            (prog("CMU", "CS"), S.UNDER_REVIEW, -20, 35),
            (prog("Georgia Tech", "CS"), S.INTERVIEW, -12, 40),
            (prog("Waterloo", "CS"), S.ACCEPTED, -30, 60),
            (prog("UIUC", "CS"), S.REJECTED, -25, 70),
        ],
        "roadmap": ["profile", "destinations", "shortlist", "requirements", "tests", "scholarships", "documents",
                    "apply", "decisions"],
    },
    "student7@example.com": {
        "programs": [prog("Bordeaux", "PH"), prog("UNIGE", "PH"), prog("McGill", "PH")],
        "universities": ["Bordeaux"],
        "scholarships": ["eiffel-excellence", "mastercard-foundation-scholars"],
        "applications": [
            (prog("Bordeaux", "PH"), S.PREPARING, 40, None),
            (prog("UNIGE", "PH"), S.DOCUMENTS_PENDING, 25, None),
        ],
        "roadmap": ["profile", "destinations", "shortlist", "scholarships"],
    },
    "student8@example.com": {
        "programs": [prog("IE", "BA"), prog("Warwick", "BA"), prog("HKUST", "BA")],
        "universities": ["IE", "Warwick"],
        "scholarships": ["oas-scholarships", "chevening"],
        "applications": [
            (prog("IE", "BA"), S.SUBMITTED, -8, 15),
            (prog("Warwick", "BA"), S.ACCEPTED, -40, 75),
        ],
        "roadmap": ["profile", "destinations", "shortlist", "requirements", "tests", "documents", "apply",
                    "decisions", "offer"],
    },
    "student9@example.com": {
        "programs": [prog("Bristol", "CIV"), prog("NTNU", "CIV"), prog("UNSW", "CIV")],
        "universities": [],
        "scholarships": ["commonwealth-shared", "chevening", "mastercard-foundation-scholars"],
        "applications": [
            (prog("Bristol", "CIV"), S.DRAFT, 50, None),
            (prog("NTNU", "CIV"), S.PREPARING, 30, None),
        ],
        "roadmap": ["profile", "destinations"],
    },
    "student10@example.com": {
        "programs": [prog("LMU", "DS"), prog("Utrecht", "DS"), prog("UCC", "DS")],
        "universities": ["LMU", "Utrecht"],
        "scholarships": ["daad-scholarships", "orange-tulip", "goi-ies"],
        "applications": [
            (prog("LMU", "DS"), S.READY_TO_SUBMIT, 6, None),
            (prog("Utrecht", "DS"), S.SUBMITTED, -3, 10),
            (prog("UCC", "DS"), S.DECISION_PENDING, -15, 30),
        ],
        "roadmap": ["profile", "destinations", "shortlist", "requirements", "tests", "scholarships", "documents",
                    "apply"],
    },
    "student11@example.com": {
        "programs": [prog("MIT", "ME"), prog("KIT", "ME"), prog("Tohoku", "ME")],
        "universities": ["KIT"],
        "scholarships": ["mext-scholarship", "daad-scholarships"],
        "applications": [
            (prog("MIT", "ME"), S.REJECTED, -45, 90),
            (prog("KIT", "ME"), S.ACCEPTED, -35, 80),
            (prog("Tohoku", "ME"), S.WITHDRAWN, -20, None),
        ],
        "roadmap": ["profile", "destinations", "shortlist", "requirements", "tests", "documents", "apply",
                    "decisions", "offer", "visa"],
    },
    "student12@example.com": {
        "programs": [prog("UPC", "ARCH"), prog("ULisboa", "ARCH")],
        "universities": [],
        "scholarships": [],
        "applications": [(prog("UPC", "ARCH"), S.DRAFT, 90, None)],
        "roadmap": ["destinations"],
    },
    "student13@example.com": {
        "programs": [prog("Unistra", "CHEM", "P"), prog("KAUST", "CHEM", "P")],
        "universities": ["KAUST"],
        "scholarships": ["kaust-fellowship", "msca-doctoral-networks"],
        "applications": [
            (prog("Unistra", "CHEM", "P"), S.INTERVIEW, -5, 25),
            (prog("KAUST", "CHEM", "P"), S.SUBMITTED, -10, 20),
        ],
        "roadmap": ["profile", "destinations", "shortlist", "requirements", "scholarships", "documents", "apply"],
    },
}

# (category, title, filename, status, review note, lines of text in the sample PDF)
SAMPLE_DOCS = {
    "student6@example.com": [
        ("cv", "CV - Chen Wei", "cv-chen-wei.pdf", D.VERIFIED, None, ["Computer Science graduate", "Backend developer"]),
        ("english_test", "TOEFL score report", "toefl-report.pdf", D.VERIFIED, None, ["Score shown for demonstration"]),
        ("sop", "Statement of purpose - CMU", "sop-cmu.pdf", D.VERIFIED, None, ["Final version"]),
    ],
    "student7@example.com": [
        ("transcript", "Bachelor transcript", "transcript-diallo.pdf", D.PENDING, None, ["Biology, Université Cheikh Anta Diop"]),
    ],
    "student8@example.com": [
        ("cv", "CV - Lucía Fernández", "cv-fernandez.pdf", D.VERIFIED, None, ["Operations analyst"]),
        ("sop", "Statement of purpose - IE", "sop-ie.pdf", D.REJECTED,
         "Clear goals. Please connect your logistics experience to the analytics curriculum more explicitly.",
         ["Draft 2"]),
    ],
    "student10@example.com": [
        ("cv", "CV - Priya Nair", "cv-nair.pdf", D.VERIFIED, None, ["Data analyst, healthcare"]),
        ("lor", "Recommendation letter - manager", "lor-manager.pdf", D.PENDING, None, ["Letter shown for demonstration"]),
        ("english_test", "IELTS score report", "ielts-nair.pdf", D.VERIFIED, None, ["Band shown for demonstration"]),
    ],
    "student11@example.com": [
        ("financial", "Proof of funds", "funds-kim.pdf", D.VERIFIED, None, ["Bank letter shown for demonstration"]),
    ],
    "student13@example.com": [
        ("other", "Research proposal", "proposal-haddad.pdf", D.PENDING, None, ["Sustainable catalysis"]),
    ],
}

# (title, due in days or None, priority, status, set by expert?, application program name or None)
SAMPLE_TASKS = {
    "student6@example.com": [
        ("Prepare for the Georgia Tech interview", 2, "high", "in_progress", True, prog("Georgia Tech", "CS")[0]),
        ("Accept or decline the Waterloo offer", 10, "high", "todo", False, prog("Waterloo", "CS")[0]),
        ("Ask for final transcripts", -5, "medium", "done", False, None),
    ],
    "student7@example.com": [
        ("Book an English test date", 7, "high", "todo", True, None),
        ("Request certified transcript translation", 14, "medium", "todo", False, prog("UNIGE", "PH")[0]),
    ],
    "student8@example.com": [
        ("Revise IE statement of purpose", 3, "high", "in_progress", True, prog("IE", "BA")[0]),
        ("Pay Warwick deposit", -2, "high", "done", False, prog("Warwick", "BA")[0]),
    ],
    "student9@example.com": [
        ("Finish the profile budget section", 5, "medium", "todo", True, None),
        ("Shortlist two more programs", 12, "low", "todo", False, None),
    ],
    "student10@example.com": [
        ("Submit the LMU application", 6, "high", "todo", False, prog("LMU", "DS")[0]),
        ("Chase the second recommendation letter", 3, "high", "in_progress", True, None),
    ],
    "student11@example.com": [
        ("Book a visa appointment", 12, "high", "todo", True, None),
        ("Find accommodation in Karlsruhe", 30, "medium", "todo", False, None),
    ],
    "student13@example.com": [
        ("Email potential supervisors", 4, "high", "in_progress", True, None),
        ("Prepare the Strasbourg interview presentation", 3, "high", "todo", False, prog("Unistra", "CHEM", "P")[0]),
    ],
}

# (type, days from now, hour UTC, minutes, status, student note, expert note)
SAMPLE_APPOINTMENTS = {
    "student6@example.com": [
        ("Application Review", 4, 15, 45, A.ACCEPTED, "Mock interview for Georgia Tech.", None),
        ("University Guidance", -21, 16, 30, A.COMPLETED, None, "Compared offers; Waterloo looks like the best fit so far."),
    ],
    "student7@example.com": [("University Guidance", 6, 10, 30, A.REQUESTED, "France or Canada for public health?", None)],
    "student8@example.com": [("SOP Review", 2, 13, 30, A.ACCEPTED, "Second draft for IE.", None)],
    "student10@example.com": [
        ("Application Review", 5, 9, 45, A.ACCEPTED, "Final check before submitting to LMU.", None),
        ("CV Review", -10, 9, 30, A.COMPLETED, None, "CV is concise; add quantified results for the analytics role."),
    ],
    "student11@example.com": [("General Guidance", 8, 11, 30, A.REQUESTED, "Visa and accommodation planning.", None)],
    "student13@example.com": [("Profile Review", 3, 8, 30, A.ACCEPTED, "Review my research proposal.", None)],
}

# student email -> [(from_student?, hours ago, text)]
SAMPLE_MESSAGES = {
    "student6@example.com": [
        (True, 50, "Hi Sarah, Georgia Tech invited me to an interview. Could we do a mock interview?"),
        (False, 30, "Congratulations! I've accepted your appointment request. Bring two project examples to discuss."),
        (True, 4, "Thank you, I'll prepare them."),
    ],
    "student8@example.com": [
        (False, 20, "Lucía, I've left feedback on your IE statement. The structure works; tighten the link to analytics."),
        (True, 2, "Thanks Carlos, I'll send a new version tomorrow."),
    ],
    "student10@example.com": [
        (True, 40, "Hi Jonas, my second referee hasn't replied yet. Should I ask someone else?"),
        (False, 36, "Give them a gentle reminder with the deadline. If there's no answer in three days, ask your team lead."),
    ],
    "student13@example.com": [
        (True, 26, "Hello Noor, I've uploaded my research proposal draft."),
        (False, 1, "Thanks Leila. I'll review it before our session."),
    ],
}

SAMPLE_NOTES = {
    "student6@example.com": ["Strong technical profile and interview-ready. Weighing Waterloo's offer against pending results."],
    "student7@example.com": ["Needs an English test plan before the Geneva documents deadline."],
    "student8@example.com": ["Warwick offer accepted; IE still pending. Good quantitative background."],
    "student10@example.com": ["Well-organised applicant. Main risk is the late second recommendation letter."],
    "student13@example.com": ["Clear research direction. Encourage early contact with potential supervisors."],
}
