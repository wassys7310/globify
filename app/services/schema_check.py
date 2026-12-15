"""Compare the database the app is configured to use with the code's migrations and models. Read-only.

Used by `flask check-db`, `flask backup-db` and by run.py before the development server starts, so a database
that has not been migrated is reported in plain words instead of surfacing as "no such column" 500 errors.
Nothing here changes the schema: applying migrations is always an explicit `flask db upgrade`.
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from flask import current_app
from sqlalchemy import inspect, text

from app.extensions import db


@dataclass
class SchemaReport:
    url: str                      # with any password hidden
    sqlite_path: Path = None      # the database file, for SQLite
    exists: bool = True
    revision: str = None          # recorded in alembic_version
    head: str = None              # newest migration in this code
    pending: list = field(default_factory=list)          # [(revision, message)] still to apply, oldest first
    missing_tables: list = field(default_factory=list)
    missing_columns: list = field(default_factory=list)  # ["table.column"]
    unknown_revision: bool = False
    unmanaged: bool = False       # tables exist but no alembic_version: created without migrations

    @property
    def up_to_date(self):
        return (self.exists and not self.pending and not self.missing_tables and not self.missing_columns
                and not self.unknown_revision and not self.unmanaged and self.revision == self.head)

    def lines(self):
        out = [f"Database:  {self.url}"]
        if self.sqlite_path is not None:
            size = f"{self.sqlite_path.stat().st_size / 1_048_576:.1f} MB" if self.exists else "does not exist yet"
            out.append(f"File:      {self.sqlite_path} ({size})")
        out.append(f"Revision:  {self.revision or 'none recorded'} (database) / {self.head} (this code)")
        if not self.exists:
            out.append("The database file does not exist yet. Create it with: python seed.py  (or flask db upgrade)")
            return out
        if self.unknown_revision:
            out.append("The recorded revision is not in this code's migrations: the database was migrated by a "
                       "different copy of the project. Use that copy, or the matching release of the code.")
        if self.unmanaged:
            out.append("Tables exist but no migration revision is recorded (the schema was created without "
                       "migrations). Do not run 'flask db upgrade' on it directly; see README, 'Database and "
                       "migrations'.")
        if self.pending:
            out.append(f"Migrations not applied yet ({len(self.pending)}):")
            out.extend(f"  {rev}  {message}" for rev, message in self.pending)
        if self.missing_tables or self.missing_columns:
            out.append("Missing compared with the models:")
            out.extend(f"  table   {name}" for name in self.missing_tables)
            out.extend(f"  column  {name}" for name in self.missing_columns)
        if self.up_to_date:
            out.append("The database schema matches the code.")
        elif self.pending and not (self.unknown_revision or self.unmanaged):
            out.append("Next: back up the database (flask backup-db), then apply the migrations: flask db upgrade")
        return out


def _script():
    cfg = AlembicConfig()
    directory = current_app.extensions["migrate"].directory
    cfg.set_main_option("script_location", str(directory))
    return ScriptDirectory.from_config(cfg)


def report():
    """A SchemaReport for the database of the current app (call inside an app context)."""
    engine = db.engine
    url = engine.url
    result = SchemaReport(url=url.render_as_string(hide_password=True))
    script = _script()
    result.head = script.get_current_head()
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        result.sqlite_path = Path(url.database).resolve()
        result.exists = result.sqlite_path.is_file()
        if not result.exists:                       # never create an empty file just by looking
            result.pending = [(s.revision, s.doc) for s in reversed(list(script.walk_revisions()))]
            return result

    inspector = inspect(engine)
    live = set(inspector.get_table_names())
    if "alembic_version" in live:
        with engine.connect() as conn:
            result.revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    elif live - {"alembic_version"}:
        result.unmanaged = True

    known = {s.revision for s in script.walk_revisions()}
    if result.revision and result.revision not in known:
        result.unknown_revision = True
    elif not result.unmanaged:
        upto = result.revision                       # None: nothing applied yet
        result.pending = [(s.revision, s.doc) for s in reversed(list(script.iterate_revisions(result.head, upto)))]

    for table in db.metadata.sorted_tables:
        if table.name not in live:
            result.missing_tables.append(table.name)
            continue
        have = {c["name"] for c in inspector.get_columns(table.name)}
        result.missing_columns.extend(f"{table.name}.{c.name}" for c in table.columns if c.name not in have)
    return result


def backup_sqlite(path, folder=None):
    """Copy a SQLite database with SQLite's own backup API (safe while the app has it open). Returns the copy."""
    import sqlite3

    path = Path(path)
    folder = Path(folder) if folder else path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{path.stem}-{datetime.now():%Y%m%d-%H%M%S}{path.suffix or '.db'}"
    if not path.is_file():
        raise FileNotFoundError(path)
    source = sqlite3.connect(str(path))          # a plain path (not a URI): works with Windows drive letters and spaces
    try:
        copy = sqlite3.connect(target)
        try:
            source.backup(copy)
        finally:
            copy.close()
    finally:
        source.close()
    return target
