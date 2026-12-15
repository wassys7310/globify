"""Creating and reading in-app notifications."""
from app.extensions import db
from app.models import Notification, NotificationCategory


def notify(user_id, title, *, body=None, link=None, category=NotificationCategory.SYSTEM):
    if link and not link.startswith("/"):
        raise ValueError("Notification links must be internal paths")
    notification = Notification(user_id=user_id, title=title, body=body, link=link, category=category)
    db.session.add(notification)
    return notification


def unread_count(user_id):
    return Notification.query.filter_by(user_id=user_id, is_read=False).count()


def recent(user_id, limit=5):
    return (Notification.query.filter_by(user_id=user_id)
            .order_by(Notification.created_at.desc()).limit(limit).all())
