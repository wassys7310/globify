"""Direct messages between a student and their expert.

Who can talk to whom:
* a student and the expert currently assigned to them;
* a student and an expert they already have a conversation with (so history is kept
  readable after a re-assignment, and either side can still reply);
* nobody else.
"""
from sqlalchemy import and_, func, or_

from app.extensions import db
from app.models import Message, Notification, NotificationCategory, Role, User
from app.services.notification_service import notify

MAX_LENGTH = 4000


class MessageError(ValueError):
    pass


def _pair(a_id, b_id):
    return or_(and_(Message.sender_id == a_id, Message.recipient_id == b_id),
               and_(Message.sender_id == b_id, Message.recipient_id == a_id))


def has_history(a_id, b_id):
    return db.session.query(Message.id).filter(_pair(a_id, b_id)).first() is not None


def can_message(user, other):
    if other is None or other.id == user.id or not other.is_active_account or not user.is_active_account:
        return False
    roles = {user.role, other.role}
    if roles != {Role.STUDENT, Role.EXPERT}:
        return False
    student, expert = (user, other) if user.role == Role.STUDENT else (other, user)
    profile = student.student_profile
    if profile is not None and profile.assigned_expert_id == expert.id:
        return True
    return has_history(user.id, other.id)


def send(sender, recipient, body):
    body = (body or "").strip()
    if not body:
        raise MessageError("Write a message first.")
    if len(body) > MAX_LENGTH:
        raise MessageError(f"Messages can be up to {MAX_LENGTH:,} characters.")
    if not can_message(sender, recipient):
        raise MessageError("You can't message this person.")
    message = Message(sender_id=sender.id, recipient_id=recipient.id, body=body)
    db.session.add(message)
    db.session.flush()
    _notify_once(sender, recipient)
    return message


def _notify_once(sender, recipient):
    """One unread 'new message' notification per conversation, not one per message."""
    title = f"New message from {sender.full_name}"
    exists = Notification.query.filter_by(user_id=recipient.id, title=title, is_read=False).first()
    if exists is None:
        link = "/student/messages" if recipient.role == Role.STUDENT else "/expert/messages"
        notify(recipient.id, title, link=f"{link}?with={sender.id}", category=NotificationCategory.MESSAGE)


def thread(user_id, other_id, after_id=None, limit=200):
    query = Message.query.filter(_pair(user_id, other_id))
    if after_id:
        query = query.filter(Message.id > after_id)
    rows = query.order_by(Message.id.desc()).limit(limit).all()
    return list(reversed(rows))


def mark_read(user_id, other_id):
    changed = (Message.query.filter_by(sender_id=other_id, recipient_id=user_id, is_read=False)
               .update({"is_read": True}, synchronize_session=False))
    if changed:
        other = db.session.get(User, other_id)
        if other is not None:
            (Notification.query.filter_by(user_id=user_id, title=f"New message from {other.full_name}", is_read=False)
             .update({"is_read": True}, synchronize_session=False))
    return changed


def unread_total(user_id):
    return Message.query.filter_by(recipient_id=user_id, is_read=False).count()


def conversations(user):
    """[{partner, last, unread}] newest first, including an empty entry for the assigned expert."""
    partner_col = db.case((Message.sender_id == user.id, Message.recipient_id), else_=Message.sender_id)
    latest = (db.session.query(partner_col.label("partner_id"), func.max(Message.id).label("last_id"))
              .filter(or_(Message.sender_id == user.id, Message.recipient_id == user.id))
              .group_by(partner_col).subquery())
    rows = (db.session.query(Message, User)
            .join(latest, Message.id == latest.c.last_id)
            .join(User, User.id == latest.c.partner_id)
            .order_by(Message.id.desc()).all())
    unread = dict(db.session.query(Message.sender_id, func.count(Message.id))
                  .filter_by(recipient_id=user.id, is_read=False).group_by(Message.sender_id).all())
    result = [{"partner": partner, "last": message, "unread": unread.get(partner.id, 0)} for message, partner in rows]

    if user.role == Role.STUDENT:
        expert = user.student_profile.assigned_expert if user.student_profile else None
        if expert is not None and all(c["partner"].id != expert.id for c in result):
            result.insert(0, {"partner": expert, "last": None, "unread": 0})
    return result
