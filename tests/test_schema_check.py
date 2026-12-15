"""An existing database that was never migrated (the homepage error "no such column: scholarships.scholarship_type").

The tests run the real commands in subprocesses against a temporary SQLite file at the Program Intelligence revision
(before Scholarship Intelligence and Requirements & Eligibility), so they behave as on a Windows or macOS machine:
`flask check-db` lists everything that is missing, `python run.py` refuses to start instead of serving 500s,
`flask backup-db` copies the file, and `flask db upgrade` fixes the schema while keeping every row."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_migrations import PHASE_8_HEAD, PHASE_9_HEAD, PHASE_10_HEAD, PHASE_11_HEAD, PHASE_12_HEAD, ROOT, _columns, _flask, _sql

PHASE_6_HEAD = "626616a1d22b"          # Program Intelligence: what a database not migrated since then records
NOW = "2026-01-01 00:00:00"
MISSING_AT_PHASE_6 = [
    "table   scholarship_benefits", "table   scholarship_deadlines", "table   scholarship_requirements",
    "column  scholarships.scholarship_type", "column  scholarships.fully_funded", "column  scholarships.application_url",
    "column  scholarships.application_process", "column  scholarships.duration_info", "column  scholarships.intake_info",
    "column  admission_requirements.is_required", "column  admission_requirements.operator",
    "column  admission_requirements.required_level", "column  admission_requirements.min_section",
    "column  admission_requirements.document_category", "column  admission_requirements.exemptions",
    "column  admission_requirements.source_label", "column  student_profiles.english_section_min",
    "column  tasks.source_key",
]


def _python(db_path, *args, timeout=120):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path.as_posix()}", "FLASK_CONFIG": "development",
           "SECRET_KEY": "schema-check-test-secret-key-0123456789abcd", "PYTHONIOENCODING": "utf-8"}
    env.pop("SKIP_SCHEMA_CHECK", None)
    result = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=timeout)
    return result.returncode, result.stdout + result.stderr


@pytest.fixture
def old_db(tmp_path):
    """A database at the Program Intelligence revision with real rows in it."""
    path = tmp_path / "globify.db"
    code, out = _flask(path, "upgrade", PHASE_6_HEAD)
    assert code == 0, out
    _sql(path,
         f"INSERT INTO countries (id, name, slug, is_featured, is_demo, created_at, updated_at) "
         f"VALUES (1, 'Italy', 'italy', 1, 1, '{NOW}', '{NOW}')",
         f"INSERT INTO universities (id, country_id, name, slug, is_featured, is_demo, created_at, updated_at) "
         f"VALUES (1, 1, 'Politecnico di Milano', 'polimi', 1, 1, '{NOW}', '{NOW}')",
         f"INSERT INTO programs (id, university_id, name, slug, degree_level, field, is_demo, created_at, updated_at) "
         f"VALUES (1, 1, 'MSc Computer Science', 'msc-cs', 'Master', 'Computer Science', 1, '{NOW}', '{NOW}')",
         f"INSERT INTO scholarships (id, country_id, name, slug, status, is_demo, created_at, updated_at) "
         f"VALUES (1, 1, 'Existing Regional Grant', 'existing-regional-grant', 'open', 1, '{NOW}', '{NOW}')")
    return path


def test_check_db_lists_every_difference_without_changing_anything(old_db):
    before = old_db.read_bytes()
    code, out = _python(old_db, "-m", "flask", "--app", "run", "check-db")
    assert code == 1, out
    assert f"{PHASE_6_HEAD} (database) / {PHASE_12_HEAD} (this code)" in out
    assert "06490bb91143  scholarship intelligence" in out and f"{PHASE_8_HEAD}  requirements and eligibility" in out
    assert f"{PHASE_9_HEAD}  " in out and "table   budget_plans" in out
    assert f"{PHASE_10_HEAD}  deadline center" in out and "table   reminder_log" in out
    assert f"{PHASE_11_HEAD}  visa center" in out and "table   arrival_plans" in out
    for item in MISSING_AT_PHASE_6:
        assert item in out, item
    assert str(old_db.resolve()) in out                       # the exact file the app (and run.py) would use
    assert old_db.read_bytes() == before                     # read-only


def test_run_py_refuses_an_unmigrated_database_instead_of_serving_errors(old_db):
    code, out = _python(old_db, "run.py", timeout=60)
    assert code == 1, out
    assert "not up to date" in out and "flask db upgrade" in out and "Nothing was changed" in out
    assert "column  scholarships.scholarship_type" in out
    assert _sql(old_db, "SELECT version_num FROM alembic_version") == [(PHASE_6_HEAD,)]


def test_backup_then_upgrade_fixes_the_homepage_and_keeps_every_row(old_db):
    code, out = _python(old_db, "-m", "flask", "--app", "run", "backup-db")
    assert code == 0, out
    backups = list((old_db.parent / "backups").glob("globify-*.db"))
    assert len(backups) == 1 and _sql(backups[0], "SELECT name FROM scholarships") == [("Existing Regional Grant",)]

    code, out = _flask(old_db, "upgrade")
    assert code == 0, out
    code, out = _python(old_db, "-m", "flask", "--app", "run", "check-db")
    assert code == 0 and "The database schema matches the code." in out, out
    assert "scholarship_type" in _columns(old_db, "scholarships")
    # Existing rows are untouched, and the new optional fields are left empty rather than given invented values.
    assert _sql(old_db, "SELECT id, name, status, scholarship_type, fully_funded, application_url FROM scholarships") == [
        (1, "Existing Regional Grant", "open", None, None, None)]
    assert _sql(old_db, "SELECT name FROM countries UNION ALL SELECT name FROM universities "
                        "UNION ALL SELECT name FROM programs") == [
        ("Italy",), ("Politecnico di Milano",), ("MSc Computer Science",)]

    homepage = ("from app import create_app\n"
                "app = create_app()\n"
                "r = app.test_client().get('/')\n"
                "print('STATUS', r.status_code, 'Existing Regional Grant' in r.get_data(as_text=True))\n")
    code, out = _python(old_db, "-c", homepage)
    assert code == 0 and "STATUS 200 True" in out, out


def test_check_db_never_creates_a_missing_database_file(tmp_path):
    missing = tmp_path / "not-created.db"
    code, out = _python(missing, "-m", "flask", "--app", "run", "check-db")
    assert code == 1 and "does not exist yet" in out, out
    assert not missing.exists()
    code, out = _python(missing, "-m", "flask", "--app", "run", "backup-db")
    assert code != 0 and "no database file" in out.lower(), out


def test_the_development_database_path_is_shared_by_run_py_and_flask_commands():
    """run.py and `flask ...` build the same app from config.py, so they open the same file: the URL comes from
    DATABASE_URL (environment or .env) or else instance/globify.db next to config.py, whatever the current folder."""
    import config
    default = config._database_url() if not os.environ.get("DATABASE_URL") else None
    if default is not None:
        assert default.endswith(str(Path("instance") / "globify.db")) and str(ROOT) in default


def test_paths_with_spaces_work(tmp_path):
    """Windows user folders often contain spaces (C:\\Users\\First Last\\...)."""
    folder = tmp_path / "My Projects" / "study path"
    folder.mkdir(parents=True)
    path = folder / "globify.db"
    code, out = _flask(path, "upgrade", PHASE_6_HEAD)
    assert code == 0, out
    code, out = _python(path, "-m", "flask", "--app", "run", "backup-db")
    assert code == 0 and list((folder / "backups").glob("globify-*.db")), out
    code, out = _flask(path, "upgrade")
    assert code == 0, out
    code, out = _python(path, "-m", "flask", "--app", "run", "check-db")
    assert code == 0 and str(path.resolve()) in out, out
