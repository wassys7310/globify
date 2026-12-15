"""Serving uploaded documents to the people allowed to see them.

Anyone else gets a 404, so document ids cannot be probed. Responses are private
(no caching), cannot be sniffed as another type, and inline previews are sandboxed.
"""
from flask import Blueprint, abort, send_file
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Document
from app.services import documents as doc_service

bp = Blueprint("files", __name__)


def _load(document_id):
    doc = db.session.get(Document, document_id)
    if doc is None or not doc_service.can_access(current_user, doc):
        abort(404)
    try:
        path = doc_service.path_for(doc)
    except FileNotFoundError:
        abort(404)
    if not path.is_file():
        abort(404)
    return doc, path


def _harden(response, inline):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    if inline:
        response.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src 'self'; object-src 'self'"
    return response


@bp.route("/documents/<int:document_id>/download")
@login_required
def download(document_id):
    doc, path = _load(document_id)
    response = send_file(path, mimetype=doc.mime_type or "application/octet-stream", as_attachment=True,
                         download_name=doc.original_filename, max_age=0)
    return _harden(response, inline=False)


@bp.route("/documents/<int:document_id>/view")
@login_required
def view(document_id):
    doc, path = _load(document_id)
    inline = doc.mime_type in doc_service.PREVIEWABLE_MIME
    response = send_file(path, mimetype=doc.mime_type or "application/octet-stream", as_attachment=not inline,
                         download_name=doc.original_filename, max_age=0)
    return _harden(response, inline=inline)
