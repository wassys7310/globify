"""Message inbox views shared by the student and expert blueprints."""
from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms.expert import MessageForm
from app.models import User
from app.services import catalog
from app.services import messages as msg_service


def _message_json(m):
    return {"id": m.id, "body": m.body, "mine": m.sender_id == current_user.id,
            "created_at": m.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"), "is_read": m.is_read}


def inbox(endpoint):
    """GET: conversation list and the open thread. POST: send a message. `endpoint` is 'student.messages' etc."""
    conversations = msg_service.conversations(current_user)
    partner_id = catalog.positive_int(request.values.get("with"))
    if partner_id is None and conversations and not request.args.get("list"):
        partner_id = conversations[0]["partner"].id
    partner = db.session.get(User, partner_id) if partner_id else None
    if partner is not None and not msg_service.can_message(current_user, partner):
        abort(404)

    form = MessageForm()
    if request.method == "POST":
        if partner is None:
            abort(404)
        if form.validate_on_submit():
            try:
                message = msg_service.send(current_user, partner, form.body.data)
            except msg_service.MessageError as exc:
                if request.is_json or request.accept_mimetypes.best == "application/json":
                    return jsonify(error=str(exc)), 400
                flash(str(exc), "danger")
            else:
                db.session.commit()
                if request.accept_mimetypes.best == "application/json":
                    return jsonify(message=_message_json(message))
                return redirect(url_for(endpoint, **{"with": partner.id}) + "#composer")
        elif request.accept_mimetypes.best == "application/json":
            return jsonify(error=next(iter(form.errors.values()))[0]), 400

    thread = []
    if partner is not None:
        thread = msg_service.thread(current_user.id, partner.id)
        if msg_service.mark_read(current_user.id, partner.id):
            db.session.commit()
            conversations = msg_service.conversations(current_user)
    status = 400 if request.method == "POST" else 200
    return render_template("messages/inbox.html", conversations=conversations, partner=partner, thread=thread,
                           form=form, endpoint=endpoint), status


def poll(endpoint):
    """JSON: messages newer than ?after= in the thread with ?with=, marking incoming ones read."""
    partner = db.session.get(User, catalog.positive_int(request.args.get("with")) or 0)
    if partner is None or not msg_service.can_message(current_user, partner):
        abort(404)
    after = catalog.positive_int(request.args.get("after"))
    rows = msg_service.thread(current_user.id, partner.id, after_id=after)
    if msg_service.mark_read(current_user.id, partner.id):
        db.session.commit()
    return jsonify(messages=[_message_json(m) for m in rows], unread_total=msg_service.unread_total(current_user.id))
