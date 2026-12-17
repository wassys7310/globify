"""Navigation definitions for every role.

Items whose endpoint is not registered yet are hidden automatically, so menus
never contain broken links while modules are being added phase by phase.
"""
from dataclasses import dataclass, field

from flask import current_app, url_for

from app.models import Role


@dataclass(frozen=True)
class NavItem:
    label: str
    endpoint: str
    icon: str = "chevron-right"
    match: tuple = field(default_factory=tuple)  # extra endpoints that mark this item active
    prefixes: tuple = field(default_factory=tuple)  # endpoint prefixes that mark this item active

    def is_active(self, endpoint):
        endpoint = endpoint or ""
        return (endpoint == self.endpoint or endpoint in self.match
                or any(endpoint.startswith(p) for p in self.prefixes))


PUBLIC_NAV = (
    NavItem("Destinations", "main.destinations"),
    NavItem("Universities", "universities.index"),
    NavItem("Programs", "programs.index"),
    NavItem("Scholarships", "scholarships.index"),
    NavItem("Guides", "main.guides"),
    NavItem("Experts", "main.experts"),
)

# ---------------------------------------------------------------------------
# Public mega-menu
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MenuLink:
    """One entry in the public navigation. `url` is None for items marked as coming soon."""
    label: str
    description: str
    icon: str
    url: str = None
    active: bool = False
    soon: bool = False
    note: str = ""      # short tag next to the label, e.g. "Free account"
    section: str = ""   # heading the link is listed under inside its menu


@dataclass(frozen=True)
class MenuGroup:
    key: str
    label: str
    links: tuple
    active: bool = False
    icon: str = "chevron-right"
    hint: MenuLink = None   # a suggested next step shown at the foot of the menu

    @property
    def sections(self):
        """[(heading, [links])] in order; links without a heading come under ""."""
        out = []
        for item in self.links:
            if not out or out[-1][0] != item.section:
                out.append((item.section, []))
            out[-1][1].append(item)
        return out


def _guides_exist(category, q=None):
    """True if at least one published guide matches, so menu links never lead to an empty list."""
    from app.models import Article
    from app.services.catalog import ilike
    from app.extensions import db
    query = Article.query.filter(Article.is_published.is_(True), Article.category == category)
    if q:
        query = query.filter(db.or_(ilike(Article.title, q), ilike(Article.summary, q)))
    return db.session.query(query.exists()).scalar()


DEADLINE_ENDPOINTS = ("student.deadline_calendar", "student.deadline_item", "student.deadline_timelines",
                      "student.deadline_timeline", "student.deadline_reminders", "student.deadline_reminder_new",
                      "student.deadline_reminder_edit")

ARRIVAL_ENDPOINTS = ("student.arrival_plan", "student.arrival_checklist", "student.arrival_planner",
                     "student.arrival_travel", "student.arrival_flight_new", "student.arrival_flight_edit",
                     "student.arrival_accommodation", "student.arrival_stay_new", "student.arrival_stay_edit",
                     "student.arrival_guide")

VISA_ENDPOINTS = ("student.visa_requirements", "student.visa_case", "student.visa_documents", "student.visa_interview")


def public_menu():
    """Grouped public navigation, built per request from what actually exists.

    * Route links appear only when the route is registered.
    * Guide topics appear only when published guides match them.
    * Account-only tools appear for visitors and students (experts and admins can't use them).
    * Planned features are listed as "Soon" and are not links.
    """
    from flask import request
    from flask_login import current_user

    # Cached on the request (not on `g`, which can outlive a request when an app context is reused),
    # because the menu depends on who is signed in.
    cached = getattr(request, "_public_menu", None)
    if cached is not None:
        return cached
    endpoint = request.endpoint
    args = request.args
    views = current_app.view_functions
    can_use_student_tools = not current_user.is_authenticated or current_user.is_student

    def link(label, description, icon, target, active_endpoints=(), note="", section="", **params):
        if target not in views:
            return None
        active = endpoint == target or endpoint in active_endpoints
        if target == "main.guides" and endpoint == target and args.get("category"):
            active = False  # a guide topic is the current page, not the general guides list
        if params and endpoint == target:
            active = all(args.get(k) == str(v) for k, v in params.items())
        return MenuLink(label, description, icon, url_for(target, **params), active, note=note, section=section)

    def student_tool(label, description, icon, target, active_endpoints=(), section=""):
        """A tool that needs a student account. Experts and admins don't see it."""
        if not can_use_student_tools:
            return None
        note = "" if current_user.is_authenticated else "Free account"
        return link(label, description, icon, target, active_endpoints, note=note, section=section)

    def guide(label, description, icon, category, q=None):
        if "main.guides" not in views or not _guides_exist(category, q):
            return None
        params = {"category": category, **({"q": q} if q else {})}
        active = endpoint == "main.guides" and args.get("category") == category and (args.get("q") or None) == q
        return MenuLink(label, description, icon, url_for("main.guides", **params), active, section="Guides")

    # Top-level links: what students come for. Rendered as plain links on desktop (inline group).
    raw = (
        ("explore", "Explore", "globe", (
            link("Universities", "Browse by country and study area", "university", "universities.index",
                 ("universities.detail",)),
            link("Countries", "Compare study destinations", "globe", "main.destinations", ("main.country",)),
            link("Programs", "Search degree programs", "book", "programs.index", ("programs.detail",)),
            link("Scholarships", "Find funding and official calls", "award", "scholarships.index",
                 ("scholarships.detail",)),
        ), link("Not sure where to start?", "Answer a few questions and see what fits", "compass", "finder.index")),
        ("resources", "Resources", "layers", (
            link("Study Abroad Finder", "Options that match your preferences", "compass", "finder.index",
                 ("finder.results",), section="Plan"),
            student_tool("Roadmap", "Your plan in 12 steps", "route", "student.roadmap", section="Plan"),
            link("Cost & budget planner", "Full-degree costs, funding and affordability", "calculator",
                 "main.cost_calculator", section="Plan"),
            link("Compare country costs", "One budget in up to four countries", "columns", "main.cost_compare",
                 section="Plan"),
            student_tool("Requirement checker", "Your profile against listed requirements", "file-check",
                         "student.requirements", section="Plan"),
            student_tool("Deadline Center", "Deadlines, reminders and a timeline", "calendar",
                         "student.deadlines", DEADLINE_ENDPOINTS, section="Plan"),
            link("Application checklist", "What most applications ask for", "check-square", "main.checklist",
                 section="Prepare"),
            student_tool("Visa Center", "Requirements, documents, interview practice", "stamp",
                         "student.visa", VISA_ENDPOINTS, section="Prepare"),
            student_tool("Arrival and student life", "Checklists, housing, your first 30 days", "luggage",
                         "student.arrival", (*ARRIVAL_ENDPOINTS, "student.arrival_emergency"), section="Prepare"),
            link("All guides", "Practical articles for every stage", "newspaper", "main.guides", ("main.guide",),
                 section="Guides"),
            guide("Documents", "CVs, transcripts and statements", "file", "Documents"),
            guide("Visa", "How student visas generally work", "shield", "Visa Information"),
            guide("Accommodation", "Finding housing safely", "home", "Student Life", "accommodation"),
            guide("Student life", "Settling in and daily life", "users", "Student Life"),
            guide("Arrival", "Your first weeks abroad", "map-pin", "Student Life", "arrival"),
        ), None),
        ("about", "About", "info", (
            link("About Globify", "What we do and how the data works", "info", "main.about"),
            link("Experts", "Advisors who can review your plan", "users", "main.experts"),
            link("FAQs", "Quick answers", "help", "main.faqs"),
            link("Contact", "Send us a message", "mail", "main.contact"),
        ), None),
    )
    groups = []
    for key, label, icon, links, hint in raw:
        present = tuple(item for item in links if item is not None)
        if any(not item.soon for item in present):
            groups.append(MenuGroup(key, label, present, any(item.active for item in present), icon, hint))
    # Experts and admins work in their own workspaces: they see only the public menus they use.
    if current_user.is_authenticated and current_user.role in PUBLIC_MENUS_BY_ROLE:
        allowed = PUBLIC_MENUS_BY_ROLE[current_user.role]
        groups = [group for group in groups if group.key in allowed]
    request._public_menu = groups
    return groups


SIDEBAR = {
    Role.STUDENT: (
        ("My journey", (
            NavItem("Overview", "student.dashboard", "dashboard"),
            NavItem("My next steps", "student.next_steps", "list"),
            NavItem("My journey", "student.journey", "route"),
            NavItem("Roadmap", "student.roadmap", "map"),
            NavItem("My applications", "student.applications", "clipboard", ("student.application_detail",)),
            NavItem("My shortlist", "student.shortlist", "bookmark"),
            NavItem("Compare", "student.compare", "columns"),
        )),
        ("Discover", (
            NavItem("Universities", "student.universities", "university"),
            NavItem("Programs", "student.programs", "book"),
            NavItem("Scholarships", "student.scholarships", "award"),
        )),
        ("Preparation", (
            NavItem("Documents", "student.documents", "folder"),
            NavItem("Deadlines", "student.deadlines", "clock", DEADLINE_ENDPOINTS),
            NavItem("Tasks", "student.tasks", "check-square", ("student.task_edit",)),
            NavItem("Requirement checker", "student.requirements", "file-check"),
            NavItem("Budget planner", "student.budget", "wallet",
                    ("student.budget_plan", "student.budget_award_new", "student.budget_award_edit")),
            NavItem("Visa Center", "student.visa", "stamp", VISA_ENDPOINTS),
            NavItem("Arrival planner", "student.arrival", "luggage", ARRIVAL_ENDPOINTS),
            NavItem("Emergency center", "student.arrival_emergency", "alert"),
        )),
        ("Account", (
            NavItem("Messages", "student.messages", "message"),
            NavItem("Appointments", "student.appointments", "calendar"),
            NavItem("Notifications", "notifications.index", "bell"),
            NavItem("My profile", "student.profile", "user", ("student.profile_step",)),
            NavItem("Settings", "account.settings", "settings", ("account.password", "student.settings")),
        )),
    ),
    Role.EXPERT: (
        ("Overview", (NavItem("Dashboard", "expert.dashboard", "dashboard"),)),
        ("Students", (
            NavItem("Students", "expert.students", "users", ("expert.student_detail",)),
            NavItem("Applications", "expert.applications", "clipboard"),
            NavItem("Document reviews", "expert.reviews", "folder"),
            NavItem("Notes", "expert.notes", "notes"),
        )),
        ("Schedule", (
            NavItem("Appointments", "expert.appointments", "calendar"),
            NavItem("Tasks", "expert.tasks", "check-square"),
        )),
        ("Inbox", (NavItem("Messages", "expert.messages", "message"),
                   NavItem("Notifications", "notifications.index", "bell"))),
        ("Account", (NavItem("Profile", "expert.profile", "user"),
                     NavItem("Account settings", "account.settings", "settings", ("account.password",)))),
    ),
    Role.ADMIN: (
        ("Overview", (
            NavItem("Dashboard", "admin.dashboard", "dashboard"),
            NavItem("Analytics", "admin.analytics_page", "chart"),
            NavItem("Activity", "admin.audit_logs", "activity"),
        )),
        ("Students", (
            NavItem("Student management", "admin.students", "graduation", ("admin.student_detail",)),
            NavItem("Applications", "admin.applications", "clipboard"),
            NavItem("Document reviews", "admin.documents", "folder", ("admin.document_detail",)),
            NavItem("Appointments", "admin.appointments", "calendar"),
        )),
        ("Catalogue", (
            NavItem("Universities", "admin.universities", "university", prefixes=("admin.universities_",)),
            NavItem("Countries", "admin.countries", "globe", prefixes=("admin.countries_",)),
            NavItem("Programs", "admin.programs", "book", prefixes=("admin.programs_",)),
            NavItem("Scholarships", "admin.scholarships", "award", prefixes=("admin.scholarships_",)),
            NavItem("Catalogue data", "admin.catalogue_data", "layers", ("admin.deadline_center",), prefixes=(
                "admin.country_info", "admin.university_info", "admin.requirements", "admin.university_deadlines",
                "admin.deadlines", "admin.program_info", "admin.cost_figures", "admin.scholarship_benefits",
                "admin.scholarship_deadlines", "admin.scholarship_criteria")),
        )),
        ("Team", (
            NavItem("Experts", "admin.experts", "user", ("admin.expert_edit",)),
            NavItem("Accounts", "admin.users", "users", ("admin.user_new", "admin.user_edit")),
            NavItem("Roles and permissions", "admin.roles", "shield"),
        )),
        ("Content", (
            NavItem("Content management", "admin.content", "newspaper", ("admin.notifications", "admin.contact_messages"),
                    prefixes=("admin.articles", "admin.faqs")),
            NavItem("Visa Center", "admin.visa_center", "stamp", prefixes=("admin.visa_",)),
            NavItem("Arrival and student life", "admin.arrival_center", "luggage", prefixes=("admin.arrival_",)),
        )),
        ("System", (
            NavItem("Platform settings", "admin.settings", "settings"),
            NavItem("Reports", "admin.reports", "download", ("admin.report_download",)),
            NavItem("My account", "account.settings", "user", ("account.password",)),
        )),
    ),
}

DASHBOARD_ENDPOINTS = {
    Role.STUDENT: "student.dashboard",
    Role.EXPERT: "expert.dashboard",
    Role.ADMIN: "admin.dashboard",
}


def visible(items):
    registered = current_app.view_functions
    return [item for item in items if item.endpoint in registered]


def sidebar_for(role):
    sections = []
    for title, items in SIDEBAR.get(role, ()):
        shown = visible(items)
        if shown:
            sections.append((title, shown))
    return sections


# Public menus shown to signed-in experts and admins (students and visitors see every menu).
PUBLIC_MENUS_BY_ROLE = {
    Role.EXPERT: ("explore", "resources", "about"),
    Role.ADMIN: (),
}

# Label of the "go to my workspace" button in the public header, by the account's stored role.
DASHBOARD_LABELS = {
    Role.STUDENT: "Dashboard",
    Role.EXPERT: "Expert Workspace",
    Role.ADMIN: "Admin",
}


def dashboard_label_for(user):
    return DASHBOARD_LABELS.get(user.role, "Dashboard")


def dashboard_url_for(user):
    return url_for(DASHBOARD_ENDPOINTS.get(user.role, "main.index"))
