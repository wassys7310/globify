import hashlib
import hmac

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager
from .base import TimestampMixin, split_csv


class Role:
    STUDENT = "student"
    EXPERT = "expert"
    ADMIN = "admin"
    ALL = (STUDENT, EXPERT, ADMIN)
    LABELS = {STUDENT: "Student", EXPERT: "Expert", ADMIN: "Administrator"}


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=Role.STUDENT, index=True)
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
    is_demo = db.Column(db.Boolean, nullable=False, default=False)
    last_login_at = db.Column(db.DateTime)
    # Bumped whenever the password changes or sessions are revoked; stored in every session, so
    # sessions (and remember-me cookies) created before the bump stop working.
    session_version = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    # Set when an administrator creates the account or resets its password.
    must_change_password = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    student_profile = db.relationship(
        "StudentProfile", back_populates="user", uselist=False,
        cascade="all, delete-orphan", foreign_keys="StudentProfile.user_id",
    )
    expert_profile = db.relationship(
        "ExpertProfile", back_populates="user", uselist=False, cascade="all, delete-orphan",
    )
    assigned_students = db.relationship(
        "StudentProfile", back_populates="assigned_expert", lazy="dynamic",
        foreign_keys="StudentProfile.assigned_expert_id",
    )
    applications = db.relationship(
        "Application", back_populates="student", lazy="dynamic", cascade="all, delete-orphan",
    )
    notifications = db.relationship(
        "Notification", back_populates="user", lazy="dynamic", cascade="all, delete-orphan",
    )
    shortlist_items = db.relationship(
        "ShortlistItem", back_populates="student", lazy="dynamic", cascade="all, delete-orphan",
    )

    # --- authentication -------------------------------------------------
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        self.session_version = (self.session_version or 0) + 1

    def session_fingerprint(self):
        """Identifies this exact account record, not just its numeric id.

        Ids are reused when a database is reset or reinstalled, so '<id>:<version>' alone let an old
        cookie sign a browser in as whichever account now has that id. The account's creation time
        differs between those records, so a stale cookie no longer matches anyone.
        """
        created = self.created_at.isoformat() if self.created_at else ""
        return hashlib.sha256(f"{self.id}|{created}".encode()).hexdigest()[:16]

    def get_id(self):
        """Flask-Login identity: '<id>:<session version>:<account fingerprint>'."""
        return f"{self.id}:{self.session_version or 0}:{self.session_fingerprint()}"

    def revoke_sessions(self):
        self.session_version = (self.session_version or 0) + 1

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def normalize_email(email):
        return (email or "").strip().lower()

    @property
    def is_active(self):  # used by Flask-Login to refuse deactivated accounts
        return self.is_active_account

    # --- roles ------------------------------------------------------------
    @property
    def is_student(self):
        return self.role == Role.STUDENT

    @property
    def is_expert(self):
        return self.role == Role.EXPERT

    @property
    def is_admin(self):
        return self.role == Role.ADMIN

    @property
    def role_label(self):
        return Role.LABELS.get(self.role, self.role.title())

    # --- display ----------------------------------------------------------
    @property
    def first_name(self):
        return self.full_name.split()[0] if self.full_name else ""

    @property
    def initials(self):
        parts = [p for p in (self.full_name or "").split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"


class ExpertProfile(TimestampMixin, db.Model):
    __tablename__ = "expert_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    title = db.Column(db.String(120))
    bio = db.Column(db.Text)
    specializations = db.Column(db.Text)  # comma-separated
    countries = db.Column(db.Text)  # comma-separated
    languages = db.Column(db.String(200))
    years_experience = db.Column(db.Integer)
    is_available = db.Column(db.Boolean, nullable=False, default=True)

    user = db.relationship("User", back_populates="expert_profile")

    @property
    def specialization_list(self):
        return split_csv(self.specializations)

    @property
    def country_list(self):
        return split_csv(self.countries)


@login_manager.user_loader
def load_user(user_id):
    """Resolve '<id>:<version>:<fingerprint>'. Anything else logs the session out: a stale version
    (password changed, sessions revoked), a different account record with the same id (database reset
    or reinstall), or an older identity format."""
    parts = str(user_id).split(":")
    if len(parts) != 3:
        return None
    try:
        user = db.session.get(User, int(parts[0]))
        version = int(parts[1])
    except (TypeError, ValueError):
        return None
    if user is None or (user.session_version or 0) != version:
        return None
    if not hmac.compare_digest(user.session_fingerprint(), parts[2]):
        return None
    return user
