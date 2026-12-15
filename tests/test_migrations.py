"""Migrations: the Alembic chain builds the same schema as the models, and upgrading a database from the previous
release keeps its rows. Runs the real `flask db` commands in a subprocess against a temporary SQLite file, so it
behaves the same on Windows, macOS and Linux and never touches the development database.

If these tests fail with "New upgrade operations detected", the models and the migration files on disk are from
different releases (for example, an archive extracted over an older copy without replacing existing files)."""
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PHASE_7_HEAD = "06490bb91143"      # before Requirements & Eligibility
PHASE_8_HEAD = "01ec050e5b0b"      # before the Cost & Budget Planner
PHASE_9_HEAD = "ae2535b17230"      # before the Deadline Center
PHASE_10_HEAD = "b2a8f73d3d7f"     # before the Visa Center
PHASE_11_HEAD = "45fb18b4c5fd"     # before Arrival & Student Life
PHASE_12_HEAD = "a113d49eb133"


def _flask(db_path, *args):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path.as_posix()}", "FLASK_CONFIG": "development",
           "SECRET_KEY": "migration-test-secret-key-0123456789abcdef",     # no instance secret file is written
           "PYTHONIOENCODING": "utf-8"}                                     # same output decoding on Windows
    result = subprocess.run([sys.executable, "-m", "flask", "--app", "run", "db", *args], cwd=ROOT, env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    return result.returncode, result.stdout + result.stderr


@pytest.fixture
def db_file(tmp_path):
    return tmp_path / "migration-check.db"


def _sql(db_path, *statements):
    """Run statements and return the last one's rows. The connection is closed, so Windows can reuse the file."""
    with closing(sqlite3.connect(db_path)) as con:
        rows = []
        for statement in statements:
            rows = con.execute(statement).fetchall()
        con.commit()
        return rows


def _columns(db_path, table):
    return {row[1]: row for row in _sql(db_path, f"PRAGMA table_info({table})")}


def test_fresh_database_matches_the_models(db_file):
    code, out = _flask(db_file, "upgrade")
    assert code == 0, out
    code, out = _flask(db_file, "check")
    assert code == 0 and "No new upgrade operations detected" in out, (
        "The models and the migration files are from different releases (was the archive extracted over an older "
        "copy without replacing existing files?).\n" + out)
    code, out = _flask(db_file, "current")
    assert PHASE_12_HEAD in out and "(head)" in out, out
    for table in ("admission_requirements", "scholarship_requirements"):
        cols = _columns(db_file, table)
        for name in ("is_required", "operator", "required_level", "min_section", "document_category", "exemptions",
                     "source_label"):
            assert name in cols, (table, name)
    assert "english_section_min" in _columns(db_file, "student_profiles")
    assert "source_key" in _columns(db_file, "tasks")


def test_upgrading_a_previous_release_keeps_existing_rows(db_file):
    code, out = _flask(db_file, "upgrade", PHASE_7_HEAD)
    assert code == 0, out
    _sql(db_file,
         "INSERT INTO countries (id, name, slug, is_featured, is_demo, created_at, updated_at) "
         "VALUES (1, 'Testland', 'testland', 0, 1, '2026-01-01', '2026-01-01')",
         "INSERT INTO universities (id, country_id, name, slug, is_featured, is_demo, created_at, updated_at) "
         "VALUES (1, 1, 'Test University', 'test-university', 0, 1, '2026-01-01', '2026-01-01')",
         "INSERT INTO admission_requirements (university_id, kind, min_value, scale, is_demo, created_at, updated_at) "
         "VALUES (1, 'gpa', 3.0, 4, 1, '2026-01-01', '2026-01-01')")
    code, out = _flask(db_file, "upgrade")
    assert code == 0, out
    rows = _sql(db_file, "SELECT kind, min_value, scale, is_required, operator, min_section, source_label "
                         "FROM admission_requirements")
    assert rows == [("gpa", 3.0, 4.0, 1, ">=", None, None)]      # kept, with the new defaults
    code, out = _flask(db_file, "downgrade", PHASE_7_HEAD)       # the migration is reversible
    assert code == 0, out
    assert "source_label" not in _columns(db_file, "admission_requirements")
    code, out = _flask(db_file, "upgrade")
    assert code == 0, out


def test_budget_planner_migration_only_adds_tables(db_file):
    code, out = _flask(db_file, "upgrade", PHASE_8_HEAD)
    assert code == 0, out
    _sql(db_file,
         "INSERT INTO countries (id, name, slug, is_featured, is_demo, created_at, updated_at) "
         "VALUES (1, 'Testland', 'testland', 0, 1, '2026-01-01', '2026-01-01')")
    tables = "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name != 'alembic_version' ORDER BY name"
    before = _sql(db_file, tables)
    code, out = _flask(db_file, "upgrade", PHASE_9_HEAD)
    assert code == 0, out
    after = _sql(db_file, tables)
    assert set(before) <= set(after)                  # no existing table was altered
    assert {name for name, _ in after} - {name for name, _ in before} == {
        "budget_plans", "cost_figures", "exchange_rates", "scholarship_awards"}
    assert _sql(db_file, "SELECT slug FROM countries") == [("testland",)]
    code, out = _flask(db_file, "downgrade", PHASE_8_HEAD)
    assert code == 0, out
    assert _sql(db_file, tables) == before


def test_deadline_center_migration_keeps_existing_rows(db_file):
    code, out = _flask(db_file, "upgrade", PHASE_9_HEAD)
    assert code == 0, out
    now = "'2026-01-01', '2026-01-01'"
    _sql(db_file,
         f"INSERT INTO countries (id, name, slug, is_featured, is_demo, created_at, updated_at) "
         f"VALUES (1, 'Testland', 'testland', 0, 1, {now})",
         f"INSERT INTO universities (id, country_id, name, slug, is_featured, is_demo, created_at, updated_at) "
         f"VALUES (1, 1, 'Test University', 'test-university', 0, 1, {now})",
         f"INSERT INTO programs (id, university_id, name, slug, degree_level, field, is_demo, created_at, updated_at) "
         f"VALUES (1, 1, 'MSc Test', 'msc-test', 'Master', 'Testing', 1, {now})",
         f"INSERT INTO program_deadlines (id, program_id, intake, deadline, official_url, last_verified, is_demo, "
         f"created_at, updated_at) VALUES (5, 1, 'Autumn', '2027-03-01', 'https://x.test', '2026-01-01', 0, {now})",
         f"INSERT INTO users (id, email, password_hash, full_name, role, is_active_account, is_demo, created_at, "
         f"updated_at) VALUES (1, 's@test.io', 'x', 'Sam', 'student', 1, 0, {now})",
         f"INSERT INTO tasks (id, student_id, title, due_date, status, priority, source_key, created_at, updated_at) "
         f"VALUES (7, 1, 'Old task', '2027-02-01', 'todo', 'high', 'req:doc:cv', {now})")
    tables = "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    before = _sql(db_file, tables)
    code, out = _flask(db_file, "upgrade", PHASE_10_HEAD)
    assert code == 0, out
    assert {n for (n,) in _sql(db_file, tables)} - {n for (n,) in before} == {"university_deadlines", "reminder_log"}
    assert _sql(db_file, "SELECT id, intake, deadline, kind, record_status, title, timezone FROM program_deadlines") == [
        (5, "Autumn", "2027-03-01", "application", "active", None, None)]
    old_task = ("SELECT id, title, due_date, status, priority, source_key FROM tasks",
                [(7, "Old task", "2027-02-01", "todo", "high", "req:doc:cv")])
    assert _sql(db_file, old_task[0]) == old_task[1]
    assert _sql(db_file, "PRAGMA foreign_key_check") == []
    code, out = _flask(db_file, "downgrade", PHASE_9_HEAD)
    assert code == 0, out
    assert _sql(db_file, tables) == before and _sql(db_file, old_task[0]) == old_task[1]
    assert "record_status" not in _columns(db_file, "program_deadlines")


def test_visa_center_migration_keeps_existing_rows_and_can_be_reversed(db_file):
    code, out = _flask(db_file, "upgrade", PHASE_10_HEAD)
    assert code == 0, out
    before = set(_sql(db_file, "SELECT name FROM sqlite_master WHERE type = 'table'"))
    _sql(db_file, "INSERT INTO countries (id, name, slug, is_featured, is_demo, created_at, updated_at) "
                  "VALUES (1, 'Testland', 'testland', 0, 1, '2026-01-01', '2026-01-01')")
    code, out = _flask(db_file, "upgrade", PHASE_11_HEAD)
    assert code == 0, out
    added = {name for (name,) in set(_sql(db_file, "SELECT name FROM sqlite_master WHERE type = 'table'")) - before}
    assert len(added) == 11 and all(name.startswith("visa_") for name in added)
    assert _sql(db_file, "SELECT name FROM countries") == [("Testland",)]
    code, out = _flask(db_file, "downgrade", PHASE_10_HEAD)
    assert code == 0, out
    assert set(_sql(db_file, "SELECT name FROM sqlite_master WHERE type = 'table'")) == before
    assert _sql(db_file, "SELECT name FROM countries") == [("Testland",)]


def test_arrival_migration_only_adds_tables_and_can_be_reversed(db_file):
    code, out = _flask(db_file, "upgrade", PHASE_11_HEAD)
    assert code == 0, out
    now = "'2026-01-01', '2026-01-01'"
    _sql(db_file,
         f"INSERT INTO countries (id, name, slug, is_featured, is_demo, created_at, updated_at) "
         f"VALUES (1, 'Testland', 'testland', 0, 1, {now})",
         f"INSERT INTO users (id, email, password_hash, full_name, role, is_active_account, is_demo, created_at, "
         f"updated_at) VALUES (1, 's@test.io', 'x', 'Sam', 'student', 1, 0, {now})")
    tables = "SELECT name, sql FROM sqlite_master WHERE type = 'table' ORDER BY name"
    before = _sql(db_file, tables)
    code, out = _flask(db_file, "upgrade", PHASE_12_HEAD)
    assert code == 0, out
    after = _sql(db_file, tables)
    assert set(before) <= set(after)                  # no existing table was altered
    assert {name for name, _ in after} - {name for name, _ in before} == {f"arrival_{name}" for name in (
        "airports", "checklist_items", "contacts", "flights", "guides", "links", "plans", "stays", "tasks")}
    _sql(db_file, f"INSERT INTO arrival_plans (student_id, country_id, created_at, updated_at) VALUES (1, 1, {now})")
    with pytest.raises(sqlite3.IntegrityError):       # one plan per student and destination
        _sql(db_file, f"INSERT INTO arrival_plans (student_id, country_id, created_at, updated_at) VALUES (1, 1, {now})")
    assert _sql(db_file, "PRAGMA foreign_key_check") == []
    code, out = _flask(db_file, "downgrade", PHASE_11_HEAD)
    assert code == 0, out
    assert _sql(db_file, tables) == before
    assert _sql(db_file, "SELECT name FROM countries") == [("Testland",)]
