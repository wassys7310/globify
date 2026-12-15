"""Public program directory."""
from flask import Blueprint, render_template, request
from flask_login import current_user

from sqlalchemy.orm import joinedload

from app.models import Application, Program, University
from app.services import budget, catalog, exchange, program_hub
from app.services import requirements as req_service

bp = Blueprint("programs", __name__)


@bp.route("/")
def index():
    filters = catalog.program_filters(request.args)
    page = catalog.paginate(catalog.program_query(filters), request.args)
    options = catalog.program_options(filters["country"])
    ids = [p.id for p in page.items]
    return render_template("programs/index.html", page=page, filters=filters, options=options,
                           view=catalog.view_mode(request.args),
                           active_filters=catalog.active_count(filters), facts=catalog.program_card_facts(ids),
                           chips=catalog.program_filter_chips(filters, options),
                           scholarship_program_ids=catalog.programs_with_scholarships(ids),
                           totals=catalog.catalogue_totals())


@bp.route("/<int:program_id>")
def detail(program_id):
    """Program Intelligence (see services/program_hub.py for what is derived and what is stored)."""
    program = (Program.query.options(joinedload(Program.university).joinedload(University.country))
               .filter_by(id=program_id).first_or_404())
    # Requirement comparison and preference checks use ONLY the signed-in student's own profile.
    profile = current_user.student_profile if current_user.is_authenticated and current_user.is_student else None
    tracked = documents = submitted = None
    if profile is not None:
        tracked = Application.query.filter_by(student_id=current_user.id, program_id=program.id).first()
        documents = req_service.documents_for(current_user.id)
        submitted = tracked.id if tracked and tracked.status in req_service.SUBMITTED_STATUSES else None
    return render_template("programs/detail.html", program=program, university=program.university,
                           hub=program_hub.summary(program, profile, documents, submitted), tracked=tracked,
                           cost_figures=budget.usable_figures(program=program),
                           estimate=budget.calculate(budget.parse({"program": program.id}), exchange.latest()))
