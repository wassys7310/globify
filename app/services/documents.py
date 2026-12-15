"""Secure storage for student documents.

* The file type is decided by the file's content (magic bytes), never by its name or the
  browser-supplied MIME type, and it must also match the file extension.
* Files are stored outside ``static/`` as ``<student_id>/<random>.<ext>``; the original name
  is kept only for display and as the download name.
* Access is limited to the owner, the student's assigned expert and administrators.
"""
import os
import uuid
import zipfile
from pathlib import Path

from flask import current_app
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import Document, DocumentStatus, NotificationCategory, Role, VisaCase, VisaCaseDocument, utcnow
from app.services.audit import log_action
from app.services.notification_service import notify

# kind -> (extensions, mime type, inline preview allowed)
FILE_TYPES = {
    "pdf": ({"pdf"}, "application/pdf", True),
    "png": ({"png"}, "image/png", True),
    "jpeg": ({"jpg", "jpeg"}, "image/jpeg", True),
    "docx": ({"docx"}, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", False),
    "doc": ({"doc"}, "application/msword", False),
}
PREVIEWABLE_MIME = {mime for _, mime, inline in FILE_TYPES.values() if inline}
CORE_CATEGORIES = ("passport", "transcript", "degree_certificate", "cv", "sop", "lor", "english_test", "financial")


class UploadError(ValueError):
    """A user-facing reason why an upload was refused."""


def sniff(head, stream):
    """Identify the file kind from its first bytes. Returns a FILE_TYPES key or None."""
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "doc"
    if head.startswith(b"PK\x03\x04"):
        try:
            stream.seek(0)
            with zipfile.ZipFile(stream) as archive:
                if "word/document.xml" in archive.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return None
    return None


def _extension(filename):
    return filename.rsplit(".", 1)[1].lower() if "." in filename else ""


def _root():
    root = Path(current_app.config["UPLOAD_FOLDER"])
    root.mkdir(parents=True, exist_ok=True)
    return root


def path_for(document):
    root = _root().resolve()
    path = (root / document.stored_filename).resolve()
    if root not in path.parents:  # defence in depth: never leave the upload folder
        raise FileNotFoundError(document.stored_filename)
    return path


def storage_used(student_id):
    return db.session.query(db.func.coalesce(db.func.sum(Document.size_bytes), 0)).filter_by(
        student_id=student_id).scalar()


def _inspect(file_storage):
    """Validate an uploaded file. Returns (kind, size, display_name)."""
    if file_storage is None or not file_storage.filename:
        raise UploadError("Choose a file to upload.")
    display_name = secure_filename(file_storage.filename) or "document"
    ext = _extension(file_storage.filename)
    allowed = current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]
    if ext not in allowed:
        raise UploadError("Upload a PDF, JPG, PNG, DOC or DOCX file.")
    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    if size == 0:
        raise UploadError("That file is empty.")
    if size > current_app.config["MAX_CONTENT_LENGTH"]:
        raise UploadError(f"Files can be up to {current_app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)} MB.")
    kind = sniff(stream.read(8), stream)
    stream.seek(0)
    if kind is None or ext not in FILE_TYPES[kind][0]:
        raise UploadError("The file's contents do not match its type. Upload a genuine PDF, image or Word file.")
    return kind, size, display_name


def _check_quota(student_id, extra_bytes, replacing=None):
    cfg = current_app.config
    count = Document.query.filter_by(student_id=student_id).count()
    if replacing is None and count >= cfg["MAX_DOCUMENTS_PER_STUDENT"]:
        raise UploadError(f"You can keep up to {cfg['MAX_DOCUMENTS_PER_STUDENT']} documents. Delete one first.")
    used = storage_used(student_id) - (replacing.size_bytes if replacing else 0)
    if used + extra_bytes > cfg["STUDENT_STORAGE_QUOTA_MB"] * 1024 * 1024:
        raise UploadError(f"This upload would exceed your {cfg['STUDENT_STORAGE_QUOTA_MB']} MB storage limit.")


def _write(file_storage, student_id, kind):
    ext = sorted(FILE_TYPES[kind][0])[-1] if kind != "jpeg" else "jpg"
    stored = f"{student_id}/{uuid.uuid4().hex}.{ext}"
    target = _root() / stored
    target.parent.mkdir(parents=True, exist_ok=True)
    file_storage.stream.seek(0)
    file_storage.save(target)
    return stored


def _remove_file(stored_filename):
    try:
        path = (_root() / stored_filename).resolve()
        if _root().resolve() in path.parents:
            path.unlink(missing_ok=True)
    except OSError:
        current_app.logger.warning("Could not delete stored file %s", stored_filename)


def _notify_expert(student, title, body, link=None):
    profile = student.student_profile
    if profile and profile.assigned_expert_id:
        notify(profile.assigned_expert_id, title, body=body, link=link, category=NotificationCategory.DOCUMENT)


def upload(student, file_storage, *, title, category, application_id=None):
    kind, size, display_name = _inspect(file_storage)
    _check_quota(student.id, size)
    stored = _write(file_storage, student.id, kind)
    doc = Document(student_id=student.id, application_id=application_id, category=category,
                   title=title.strip()[:160], original_filename=display_name[:255], stored_filename=stored,
                   mime_type=FILE_TYPES[kind][1], size_bytes=size, status=DocumentStatus.PENDING)
    db.session.add(doc)
    db.session.flush()
    log_action("document.upload", "document", doc.id, note=f"{doc.category_label}: {doc.title}", user=student)
    _notify_expert(student, f"{student.full_name} uploaded a document", f"{doc.category_label}: {doc.title}")
    return doc


def replace(document, student, file_storage):
    """Upload a new version; the review starts again."""
    kind, size, display_name = _inspect(file_storage)
    _check_quota(student.id, size, replacing=document)
    old_stored = document.stored_filename
    document.stored_filename = _write(file_storage, student.id, kind)
    document.original_filename, document.mime_type, document.size_bytes = display_name[:255], FILE_TYPES[kind][1], size
    document.status, document.review_note = DocumentStatus.PENDING, None
    document.reviewed_by_id, document.reviewed_at, document.uploaded_at = None, None, utcnow()
    log_action("document.replace", "document", document.id, note=document.title, user=student)
    _notify_expert(student, f"{student.full_name} uploaded a new version", document.title)
    return old_stored  # removed by the caller after commit


def rename(document, student, title):
    old = document.title
    document.title = title.strip()[:160]
    if old != document.title:
        log_action("document.update", "document", document.id, field_name="title", old_value=old,
                   new_value=document.title, user=student)


def delete(document, actor):
    stored = document.stored_filename
    log_action("document.delete", "document", document.id, note=document.title, user=actor)
    db.session.delete(document)
    return stored  # removed by the caller after commit


def remove_stored(stored_filename):
    """Call after the database commit so a failed transaction never loses a file."""
    if stored_filename:
        _remove_file(stored_filename)


def review(document, reviewer, status, note=None):
    """Expert or admin decision. A note is required when changes are requested."""
    if status not in (DocumentStatus.VERIFIED, DocumentStatus.REJECTED, DocumentStatus.PENDING):
        raise ValueError("Unknown review status")
    note = (note or "").strip() or None
    if status == DocumentStatus.REJECTED and not note:
        raise ValueError("Explain what needs to change so the student can fix it.")
    old = document.status
    document.status, document.review_note = status, note
    document.reviewed_by_id, document.reviewed_at = reviewer.id, utcnow()
    log_action("document.review", "document", document.id, field_name="status", old_value=old, new_value=status,
               note=note, user=reviewer)
    if status != DocumentStatus.PENDING:
        notify(document.student_id, f"Document {'verified' if status == DocumentStatus.VERIFIED else 'needs changes'}: "
                                    f"{document.title}", body=note, link="/student/documents",
               category=NotificationCategory.DOCUMENT)


def can_access(user, document):
    if not user.is_authenticated or not user.is_active_account:
        return False
    if user.role == Role.ADMIN or document.student_id == user.id:
        return True
    profile = document.student.student_profile
    return user.role == Role.EXPERT and profile is not None and profile.assigned_expert_id == user.id


# States of a core document type on the documents page: key -> (label, badge tone)
CHECKLIST_STATES = {"missing": ("Missing", "neutral"), "rejected": ("Needs changes", "danger"),
                    "pending_review": ("Pending review", "warning"), "verified": ("Verified", "success")}


def checklist(student_id):
    """[{key, label, state, state_label, tone, count}] for each core document type. One verified file is enough for
    "Verified"; "Needs changes" is shown while nothing newer is waiting for review."""
    rows = db.session.query(Document.category, Document.status).filter_by(student_id=student_id).all()
    out = []
    for key in CORE_CATEGORIES:
        statuses = [s for c, s in rows if c == key]
        state = next((s for s in (DocumentStatus.VERIFIED, DocumentStatus.PENDING, DocumentStatus.REJECTED)
                      if s in statuses), "missing")
        label, tone = CHECKLIST_STATES[state]
        out.append({"key": key, "label": Document.CATEGORY_LABELS[key], "state": state, "state_label": label,
                    "tone": tone, "count": len(statuses)})
    return out


def expiry_dates(student_id):
    """{document id: (date, visa application id)}. Documents have no expiry date of their own: the student records it on
    the visa checklist line the file is linked to. The earliest date counts when a file is linked twice."""
    rows = (db.session.query(VisaCaseDocument.document_id, VisaCaseDocument.expires_on, VisaCaseDocument.case_id)
            .join(VisaCase).filter(VisaCase.student_id == student_id, VisaCaseDocument.document_id.isnot(None),
                                   VisaCaseDocument.expires_on.isnot(None)).all())
    out = {}
    for document_id, day, case_id in rows:
        if document_id not in out or day < out[document_id][0]:
            out[document_id] = (day, case_id)
    return out


def coverage(student_id):
    """Which core categories have at least one document, and which are verified."""
    rows = db.session.query(Document.category, Document.status).filter_by(student_id=student_id).all()
    uploaded = {c for c, _ in rows}
    verified = {c for c, s in rows if s == DocumentStatus.VERIFIED}
    return [(c, Document.CATEGORY_LABELS[c], c in uploaded, c in verified) for c in CORE_CATEGORIES]


# ---------------------------------------------------------------------------
# Review page helpers
# ---------------------------------------------------------------------------
REVIEW_HISTORY_ACTIONS = ("document.upload", "document.replace", "document.review", "document.update")


def history(document):
    """Upload, replacement, rename and review entries for one document, newest first."""
    from app.models import AuditLog
    return (AuditLog.query.filter(AuditLog.entity_type == "document", AuditLog.entity_id == document.id,
                                  AuditLog.action.in_(REVIEW_HISTORY_ACTIONS))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).all())


def preview_kind(document):
    """"image" (shown on the page), "pdf" (opens in the browser's viewer in a new tab) or None (download only).
    Files are never embedded in a frame: their responses forbid framing and run sandboxed."""
    mime = document.mime_type or ""
    if mime in PREVIEWABLE_MIME and mime.startswith("image/"):
        return "image"
    if mime == "application/pdf":
        return "pdf"
    return None


def next_pending(document, student_ids):
    """The oldest other document waiting for review, within `student_ids` (None means every student)."""
    query = Document.query.filter(Document.status == DocumentStatus.PENDING, Document.id != document.id)
    if student_ids is not None:
        if not student_ids:
            return None
        query = query.filter(Document.student_id.in_(student_ids))
    return query.order_by(Document.uploaded_at, Document.id).first()
