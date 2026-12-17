"""Public pages: homepage, destinations, guides, FAQs, experts, company and legal pages, search."""
import time

from flask import (Blueprint, flash, jsonify, redirect, render_template, request,
                   session, url_for)
from flask_login import current_user, login_required
from sqlalchemy import func, text
from sqlalchemy.orm import contains_eager, joinedload, selectinload

from app.extensions import db
from app.forms.public import ContactForm
from app.models import (FAQ, Article, BudgetPlan, ContactMessage, Country, CountryInfo, ExpertProfile, Program, Role, Scholarship,
                        ScholarshipStatus, University, User)
from app.navigation import dashboard_url_for
from app.roadmap import ROADMAP_STEPS
from app.services import budget, catalog, country_hub, exchange
from app.services import search as search_engine
from app.services.audit import log_action
from app.services.calculator import COST_FIELDS
from app.services.content import reading_minutes, render_article
from app.services.notification_service import notify
from app.utils import destinations as destination_helpers

bp = Blueprint("main", __name__)

GUIDES_PER_PAGE = 9
CONTACT_LIMIT = 3            # messages per visitor session...
CONTACT_WINDOW = 15 * 60     # ...within this many seconds


def _varied(programs, limit):
    """The first program of each field, then the remaining ones, so the homepage shows a range of subjects."""
    seen, first, rest = set(), [], []
    for program in programs:
        (rest if program.field in seen else first).append(program)
        seen.add(program.field)
    return (first + rest)[:limit]


@bp.route("/")
def index():
    program_counts = dict(db.session.query(University.country_id, func.count(Program.id))
                          .join(Program, Program.university_id == University.id)
                          .group_by(University.country_id).all())
    # Featured countries first, then the ones with the most programs listed.
    countries = sorted(Country.query.options(selectinload(Country.universities)).all(),
                       key=lambda c: (not c.is_featured, -program_counts.get(c.id, 0), c.name))
    region_tabs, destination_cards = destination_helpers.group_destinations(countries)
    university_query = University.query.options(joinedload(University.country), selectinload(University.programs))
    featured_universities = (university_query.filter_by(is_featured=True).order_by(University.name).limit(6).all()
                             or university_query.order_by(University.name).limit(6).all())
    program_query = Program.query.join(University).options(
        contains_eager(Program.university).joinedload(University.country)).order_by(Program.name)
    popular_programs = _varied(program_query.filter(University.is_featured.is_(True)).limit(120).all()
                               or program_query.limit(120).all(), 6)
    status_order = db.case({ScholarshipStatus.OPEN: 0, ScholarshipStatus.UPCOMING: 1}, value=Scholarship.status, else_=2)
    scholarships = Scholarship.query.order_by(status_order, Scholarship.name).limit(4).all()
    # Study fields with the most programs listed, for the "browse by subject" tiles.
    subjects = (db.session.query(Program.field, func.count(Program.id)).filter(Program.field.isnot(None), Program.field != "")
                .group_by(Program.field).order_by(func.count(Program.id).desc(), Program.field).limit(8).all())
    faqs = FAQ.query.filter_by(is_published=True).order_by(FAQ.sort_order, FAQ.id).limit(6).all()
    experts = _available_experts().limit(3).all()
    # The newest guide from each of three different categories, to show the range of topics.
    guides, seen_categories = [], set()
    for article in (Article.query.filter(Article.is_published.is_(True))
                    .order_by(Article.published_at.desc(), Article.id.desc()).limit(40)):
        if article.category not in seen_categories:
            guides.append(article)
            seen_categories.add(article.category)
        if len(guides) == 3:
            break
    counts = {
        "countries": Country.query.count(),
        "universities": University.query.count(),
        "programs": Program.query.count(),
        "scholarships": Scholarship.query.count(),
        "guides": Article.query.filter(Article.is_published.is_(True)).count(),
        "experts": _available_experts().count(),
    }
    has_demo = any(db.session.query(model.id).filter(model.is_demo.is_(True)).first() is not None
                   for model in (Country, University, Program, Scholarship))
    return render_template(
        "public/index.html", region_tabs=region_tabs, destination_cards=destination_cards,
        globe_stops=destination_helpers.globe_stops(countries), program_counts=program_counts,
        featured_universities=featured_universities, popular_programs=popular_programs, subjects=subjects,
        scholarships=scholarships, faqs=faqs, experts=experts, guides=guides, counts=counts, has_demo=has_demo,
        roadmap=ROADMAP_STEPS, cost_fields=COST_FIELDS, program_options=catalog.program_options(),
    )


# ---------------------------------------------------------------------------
# Destinations
# ---------------------------------------------------------------------------
@bp.route("/destinations")
def destinations():
    filters = catalog.destination_filters(request.args)
    regions = db.session.query(Country.region, func.count()).filter(Country.region.isnot(None), Country.region != "") \
        .group_by(Country.region).order_by(Country.region).all()
    program_counts = dict(db.session.query(University.country_id, func.count(Program.id))
                          .join(Program, Program.university_id == University.id)
                          .group_by(University.country_id).all())
    # The cards show each country's university count: load those in one query instead of one per card.
    countries = catalog.destination_query(filters).options(selectinload(Country.universities)).all()
    return render_template("public/destinations.html", countries=countries, regions=regions, filters=filters,
                           sorts=catalog.DESTINATION_SORTS, program_counts=program_counts,
                           totals=catalog.catalogue_totals())


@bp.route("/destinations/<slug>")
def country(slug):
    """Country Intelligence Hub (see services/country_hub.py for what is derived and what is stored)."""
    country = country_hub.country_or_404(slug)
    return render_template("public/country.html", country=country, hub=country_hub.summary(country),
                           topics=CountryInfo.TOPICS, cost_figures=budget.usable_figures(country=country))


# ---------------------------------------------------------------------------
# Guides (articles) and FAQs
# ---------------------------------------------------------------------------
@bp.route("/guides")
def guides():
    category = request.args.get("category", "")
    category = category if category in Article.CATEGORIES else ""
    q = catalog.clean_query(request.args.get("q"))
    query = Article.query.filter(Article.is_published.is_(True))
    if category:
        query = query.filter(Article.category == category)
    if q:
        query = query.filter(db.or_(catalog.ilike(Article.title, q), catalog.ilike(Article.summary, q)))
    page = catalog.paginate(query.order_by(Article.published_at.desc(), Article.id.desc()), request.args,
                            per_page=GUIDES_PER_PAGE)
    used = {c for (c,) in db.session.query(Article.category).filter(Article.is_published.is_(True)).distinct()}
    categories = [c for c in Article.CATEGORIES if c in used]
    return render_template("public/guides.html", page=page, categories=categories, category=category, q=q)


@bp.route("/guides/<slug>")
def guide(slug):
    article = Article.query.filter_by(slug=slug, is_published=True).first_or_404()
    body_html, headings = render_article(article.body)
    related = (Article.query.filter(Article.is_published.is_(True), Article.id != article.id,
                                    Article.category == article.category)
               .order_by(Article.published_at.desc()).limit(3).all())
    if len(related) < 3:
        related += (Article.query.filter(Article.is_published.is_(True), Article.id != article.id,
                                         Article.id.notin_([a.id for a in related] or [0]))
                    .order_by(Article.published_at.desc()).limit(3 - len(related)).all())
    minutes = article.reading_minutes or reading_minutes(article.body)
    return render_template("public/guide.html", article=article, body_html=body_html, headings=headings,
                           related=related, minutes=minutes)


@bp.route("/faqs")
def faqs():
    items = FAQ.query.filter_by(is_published=True).order_by(FAQ.sort_order, FAQ.id).all()
    groups = {}
    for item in items:
        groups.setdefault(item.category or "General", []).append(item)
    return render_template("public/faqs.html", groups=groups)


# ---------------------------------------------------------------------------
# Experts, tools and company pages
# ---------------------------------------------------------------------------
def _available_experts():
    return (User.query.join(ExpertProfile, ExpertProfile.user_id == User.id)
            .filter(User.role == Role.EXPERT, User.is_active_account.is_(True), ExpertProfile.is_available.is_(True))
            .order_by(User.full_name))


@bp.route("/experts")
def experts():
    return render_template("public/experts.html", experts=_available_experts().all())


@bp.route("/cost-calculator")
def cost_calculator():
    """The Cost & Budget Planner. Everything is recalculated on the server from the query string; with partial=1
    only the results are returned, for live updates while the visitor types."""
    exchange.refresh_if_old()
    student = current_user if current_user.is_authenticated and current_user.is_student else None
    plan = None
    if student and request.args.get("plan", "").isdecimal():
        plan = BudgetPlan.query.filter_by(id=int(request.args["plan"][:9]), student_id=student.id).first_or_404()
    inp = budget.parse(request.args)
    result = budget.calculate(inp, exchange.latest(), budget.awards_of(student.id) if student else ())
    context = {"inp": inp, "r": result, "plan": plan, "possible": budget.possible_scholarships(inp)}
    if request.args.get("partial") == "1":
        return render_template("partials/_budget_results.html", **context)
    return render_template(
        "public/cost_calculator.html", fields=COST_FIELDS, currencies=budget.currencies(),
        countries=Country.query.order_by(Country.name).all(), universities=budget.university_options(inp.country),
        programs=budget.program_options(inp.university), accommodation=budget.ACCOMMODATION,
        budget_periods=budget.BUDGET_PERIODS, max_duration=budget.MAX_DURATION, plain=budget.plain,
        plan_name=(request.args.get("name") or (plan.name if plan else ""))[:120], **context)


@bp.route("/cost-calculator/options")
def cost_options():
    """Universities of a country, or programs of a university, for the planner's dependent menus."""
    inp = budget.parse({"country": request.args.get("country"), "university": request.args.get("university")})
    return jsonify(
        currency=inp.country.currency if inp.country else None,
        universities=[{"id": i, "label": label} for i, label in budget.university_options(inp.country)],
        programs=[{"id": i, "label": label, "months": months}
                  for i, label, months in budget.program_options(inp.university)])


@bp.route("/cost-calculator/compare")
def cost_compare():
    exchange.refresh_if_old()
    rates = exchange.latest()
    results, errors = budget.compare(request.args, rates)
    shared = budget.parse({k: request.args.get(k) for k in ("duration", "budget", "budget_currency", "budget_period")})
    errors = {**shared.errors, **errors}
    return render_template(
        "public/cost_compare.html", results=results, errors=errors, shared=shared, rates=rates,
        countries=Country.query.order_by(Country.name).all(), currencies=budget.currencies(),
        budget_periods=budget.BUDGET_PERIODS, max_countries=budget.MAX_COUNTRIES,
        compare_fields=budget.COMPARE_FIELDS, max_duration=budget.MAX_DURATION, groups=budget.GROUPS,
        plain=budget.plain)


@bp.route("/application-checklist")
def checklist():
    return render_template("public/checklist.html")


@bp.route("/about")
def about():
    return render_template("public/about.html", roadmap=ROADMAP_STEPS)


def _contact_allowed():
    now = time.time()
    recent = [t for t in session.get("contact_times", []) if now - t < CONTACT_WINDOW]
    session["contact_times"] = recent
    return len(recent) < CONTACT_LIMIT


@bp.route("/contact", methods=["GET", "POST"])
def contact():
    form = ContactForm()
    if request.method == "GET" and current_user.is_authenticated:
        form.name.data = form.name.data or current_user.full_name
        form.email.data = form.email.data or current_user.email
        if request.args.get("topic") in ContactMessage.TOPICS:
            form.topic.data = request.args["topic"]
        form.subject.data = form.subject.data or request.args.get("subject", "")[:160]
    elif request.method == "GET":
        if request.args.get("topic") in ContactMessage.TOPICS:
            form.topic.data = request.args["topic"]
        form.subject.data = request.args.get("subject", "")[:160]

    if form.validate_on_submit():
        if form.website.data:  # honeypot filled in: behave as if it worked, store nothing
            flash("Thanks, your message has been sent.", "success")
            return redirect(url_for("main.contact"))
        if not _contact_allowed():
            flash("You have sent several messages recently. Please wait a few minutes before trying again.", "warning")
            return render_template("public/contact.html", form=form), 429
        msg = ContactMessage(
            name=form.name.data.strip(), email=User.normalize_email(form.email.data), topic=form.topic.data,
            subject=form.subject.data.strip(), message=form.message.data.strip(),
            user_id=current_user.id if current_user.is_authenticated else None,
            ip_address=(request.remote_addr or "")[:45],
        )
        db.session.add(msg)
        db.session.flush()
        for admin in User.query.filter_by(role=Role.ADMIN, is_active_account=True):
            notify(admin.id, f"New contact message: {msg.subject}", body=f"{msg.topic} from {msg.name}")
        log_action("contact.create", "contact_message", msg.id, note=msg.topic)
        db.session.commit()
        session["contact_times"] = session.get("contact_times", []) + [time.time()]
        flash("Thanks, your message has been sent. We usually reply within two working days.", "success")
        return redirect(url_for("main.contact"))
    status = 400 if request.method == "POST" else 200
    return render_template("public/contact.html", form=form), status


LEGAL_PAGES = {
    "privacy": "Privacy policy",
    "terms": "Terms of use",
    "cookies": "Cookie policy",
}


@bp.route("/privacy")
def privacy():
    return render_template("public/legal.html", page="privacy", title=LEGAL_PAGES["privacy"])


@bp.route("/terms")
def terms():
    return render_template("public/legal.html", page="terms", title=LEGAL_PAGES["terms"])


@bp.route("/cookies")
def cookies():
    return render_template("public/legal.html", page="cookies", title=LEGAL_PAGES["cookies"])


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
SUGGESTED_SEARCHES = ("Computer Science", "Artificial Intelligence", "Engineering", "Business", "Data Science",
                      "Italy", "Germany", "Scholarships")


TYPE_SPECIFIC_FILTERS = ("field", "language", "duration", "intake", "area", "funding", "status", "region", "category")


def _search_url(**changes):
    """This search's URL with some parameters changed; None removes one. Always resets the page."""
    args = request.args.to_dict()
    args.pop("page", None)
    for key, value in changes.items():
        if value in (None, ""):
            args.pop(key, None)
        else:
            args[key] = value
    return url_for("main.search", **args)


@bp.route("/search")
def search():
    """Unified search. All state lives in the URL (q, type, filters, sort, page), so it can be shared."""
    q = catalog.clean_query(request.args.get("q"))
    kind = catalog.pick(request.args.get("type"), ("all",) + search_engine.TYPES, "all")
    sort = catalog.pick(request.args.get("sort"), search_engine.SORTS, "relevance")
    filters = search_engine.read_filters(request.args, kind)
    parsed = search_engine.parse(q)
    has_query = len(q) >= search_engine.MIN_QUERY and bool(parsed.terms or parsed.type_hints)
    too_short = bool(q) and len(q) < search_engine.MIN_QUERY
    ctx = dict(q=q, kind=kind, sort=sort, filters=filters, parsed=parsed, has_query=has_query, too_short=too_short,
               types=search_engine.TYPES, labels=search_engine.LABELS, plurals=search_engine.PLURALS,
               icons=search_engine.ICONS, sorts=search_engine.SORTS, filter_options=search_engine.filter_options(kind),
               suggested=SUGGESTED_SEARCHES, url_for_hit=search_engine.url_for_hit,
               detail_for_hit=search_engine.detail_for_hit, words=search_engine.highlight_terms(parsed),
               hint=" and ".join(search_engine.PLURALS[t].lower() for t in parsed.type_hints))

    if not has_query and not filters and kind == "all":
        # Discovery page: real destinations and catalogue counts, suggested searches (not "popular").
        countries = Country.query.order_by(Country.is_featured.desc(), Country.name).limit(8).all()
        return render_template("public/search.html", discovery=True, countries=countries,
                               program_counts=search_engine.program_counts_by_country([c.id for c in countries]),
                               counts={t: n for t, n in (
                                   ("program", Program.query.count()), ("university", University.query.count()),
                                   ("scholarship", Scholarship.query.count()), ("country", Country.query.count()),
                                   ("guide", Article.query.filter(Article.is_published.is_(True)).count()))},
                               **ctx)

    query_text = q if has_query else ""
    # Tab counts use the query plus the filters every tab shares (country, degree). When a type tab has
    # no type-specific filter, its own results come from the same run instead of a second search.
    shared = {k: v for k, v in filters.items() if k in search_engine.SHARED_FILTERS}
    parsed, all_results = search_engine.run(query_text, kind="all", filters=shared, sort=sort)
    if kind == "all" or filters == shared:
        results = all_results if kind == "all" else {kind: all_results[kind]}
    else:
        parsed, results = search_engine.run(query_text, kind=kind, filters=filters, sort=sort)
    tab_counts = {k: r.count for k, r in all_results.items()}
    total = sum(tab_counts.values())
    page = None
    if kind != "all":
        page = search_engine.ListPage(results[kind].hits, catalog.positive_int(request.args.get("page"), 1))
    country_ids = [h.record.id for r in results.values() for h in (r.hits + r.related) if h.kind == "country"]
    # Tabs keep the query and shared filters; type-specific filters and sort reset when switching.
    reset = {name: None for name in TYPE_SPECIFIC_FILTERS}
    tab_urls = {"all": _search_url(type=None, sort=None, **reset)}
    tab_urls.update({t: _search_url(type=t, sort=None, **reset) for t in search_engine.TYPES})
    labels_by_filter = {spec.name: (spec.label, dict(choices)) for spec, choices in ctx["filter_options"]}
    chips = [(labels_by_filter[name][0], labels_by_filter[name][1].get(value, value), _search_url(**{name: None}))
             for name, value in filters.items() if name in labels_by_filter]
    see_all = {t: _search_url(type=t) for t in search_engine.TYPES}
    if has_query and not request.args.get("page") and kind == "all" and not filters:
        search_engine.record(parsed, total)
    return render_template("public/search.html", discovery=False, results=results, tab_counts=tab_counts,
                           total=total, page=page, preview=search_engine.ALL_TAB_PREVIEW,
                           related=any(r.related for r in results.values()), tab_urls=tab_urls, chips=chips,
                           see_all=see_all, clear_filters_url=url_for("main.search", q=q or None,
                                                                      type=None if kind == "all" else kind),
                           all_types_url=_search_url(type=None, **reset),
                           program_counts=search_engine.program_counts_by_country(country_ids), **ctx)


@bp.route("/api/search/suggest")
def search_suggest():
    """Live suggestions for search boxes: best matches across types (minimum two characters)."""
    q = catalog.clean_query(request.args.get("q"))
    hits = search_engine.suggest(q)
    return jsonify(query=q, results=[{
        "type": h.kind, "type_label": search_engine.LABELS[h.kind], "label": h.name,
        "detail": search_engine.detail_for_hit(h), "url": search_engine.url_for_hit(h),
    } for h in hits])


# ---------------------------------------------------------------------------
# Utility endpoints
# ---------------------------------------------------------------------------
@bp.route("/dashboard")
@login_required
def dashboard():
    """Role-neutral entry point: sends each user to their own dashboard."""
    return redirect(dashboard_url_for(current_user))


@bp.route("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok", database="ok")
    except Exception:  # noqa: BLE001 - health checks must never raise
        return jsonify(status="degraded", database="unavailable"), 503


@bp.route("/home")
def home_alias():
    return redirect(url_for("main.index"), code=301)
