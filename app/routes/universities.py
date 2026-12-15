"""Public university directory."""
from flask import Blueprint, render_template, request
from flask_login import current_user
from sqlalchemy.orm import joinedload

from app.models import University
from app.services import budget, catalog, university_hub
from app.services import requirements as req_service

bp = Blueprint("universities", __name__)


@bp.route("/")
def index():
    filters = catalog.university_filters(request.args)
    page = catalog.paginate(catalog.university_query(filters).options(joinedload(University.country)), request.args)
    options = catalog.university_options(filters["country"])
    return render_template("universities/index.html", page=page, filters=filters, options=options,
                           view=catalog.view_mode(request.args), active_filters=catalog.active_count(filters),
                           chips=catalog.university_filter_chips(filters, options),
                           facts=catalog.university_card_facts([u.id for u in page.items]),
                           totals=catalog.catalogue_totals())


@bp.route("/<int:university_id>")
def detail(university_id):
    """University Intelligence Hub (see services/university_hub.py for what is derived and what is stored)."""
    university = (University.query.options(joinedload(University.country))
                  .filter_by(id=university_id).first_or_404())
    # Requirement comparison uses ONLY the signed-in student's own profile; nobody else's data is loaded.
    profile = current_user.student_profile if current_user.is_authenticated and current_user.is_student else None
    documents = req_service.documents_for(current_user.id) if profile is not None else None
    return render_template("universities/detail.html", university=university,
                           hub=university_hub.summary(university, profile, documents),
                           cost_figures=budget.usable_figures(university=university))
