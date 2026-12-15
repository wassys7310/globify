from app.extensions import db


class SearchStat(db.Model):
    """Anonymous, aggregate search counts: one row per normalised query per day.

    Deliberately stores no user, session or IP address, and queries that look like
    personal data (an email address or a long number) are never recorded.
    """

    __tablename__ = "search_stats"
    # The search text lives in `term`: a column called `query` would shadow Model.query.
    __table_args__ = (db.UniqueConstraint("term", "day", name="uq_search_stats_term_day"),)

    id = db.Column(db.Integer, primary_key=True)
    term = db.Column(db.String(100), nullable=False)
    day = db.Column(db.Date, nullable=False, index=True)
    searches = db.Column(db.Integer, nullable=False, default=0)
    last_result_count = db.Column(db.Integer, nullable=False, default=0)
