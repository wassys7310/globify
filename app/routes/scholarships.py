"""Public scholarship directory."""
from flask import Blueprint, render_template, request, session
from flask_login import current_user
from sqlalchemy.orm import joinedload

from app.models import Scholarship
from app.services import catalog, scholarship_hub
from app.services import requirements as req_service

RECENT_KEY = "recent_scholarships"

bp = Blueprint("scholarships", __name__)


@bp.route("/")
def index():
    filters = catalog.scholarship_filters(request.args)
    page = catalog.paginate(catalog.scholarship_query(filters).options(
        joinedload(Scholarship.country), joinedload(Scholarship.university)), request.args)
    options = catalog.scholarship_options()
    # Listed-criteria labels use ONLY the signed-in student's own profile and documents.
    profile = current_user.student_profile if current_user.is_authenticated and current_user.is_student else None
    matches = scholarship_hub.card_matches(page.items, profile, req_service.documents_for(current_user.id)) \
        if profile is not None and page.items else {}
    return render_template("scholarships/index.html", page=page, filters=filters, options=options, matches=matches,
                           view=catalog.view_mode(request.args), multi_country=catalog.MULTI_COUNTRY,
                           active_filters=catalog.active_count(filters), totals=catalog.catalogue_totals(),
                           chips=catalog.scholarship_filter_chips(filters, options),
                           facts=scholarship_hub.card_facts([s.id for s in page.items]))


@bp.route("/<int:scholarship_id>")
def detail(scholarship_id):
    """Scholarship Intelligence (see services/scholarship_hub.py)."""
    scholarship = (Scholarship.query.options(joinedload(Scholarship.country), joinedload(Scholarship.university),
                                             joinedload(Scholarship.program))
                   .filter_by(id=scholarship_id).first_or_404())
    # Matching uses ONLY the signed-in student's own profile.
    profile = current_user.student_profile if current_user.is_authenticated and current_user.is_student else None
    documents = req_service.documents_for(current_user.id) if profile is not None else None
    if profile is not None:
        # Recently viewed (kept in this browser's session, newest first, at most 5).
        recent = [i for i in session.get(RECENT_KEY, []) if i != scholarship.id]
        session[RECENT_KEY] = [scholarship.id] + recent[:4]
    related = catalog.related_scholarships(country=scholarship.country, university=scholarship.university, limit=4)
    related = [s for s in related if s.id != scholarship.id][:3]
    return render_template("scholarships/detail.html", scholarship=scholarship, related=related,
                           hub=scholarship_hub.summary(scholarship, profile, documents))
