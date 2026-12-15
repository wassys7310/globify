from app.extensions import db
from .base import TimestampMixin


class Article(TimestampMixin, db.Model):
    __tablename__ = "articles"

    CATEGORIES = ("Country Guides", "Application Guides", "Scholarships", "Visa Information",
                  "Student Life", "Career", "English Tests", "Finance", "Documents")

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(220), unique=True, nullable=False, index=True)
    category = db.Column(db.String(40), nullable=False, index=True)
    summary = db.Column(db.String(400))
    body = db.Column(db.Text, nullable=False)
    reading_minutes = db.Column(db.Integer)
    is_published = db.Column(db.Boolean, nullable=False, default=False, index=True)
    published_at = db.Column(db.DateTime)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    author = db.relationship("User")


class FAQ(TimestampMixin, db.Model):
    __tablename__ = "faqs"

    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.String(300), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(40))
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_published = db.Column(db.Boolean, nullable=False, default=True)
