from app.extensions import db
from .base import TimestampMixin, VerifiableMixin, group_official_links, parse_official_links, split_csv

# Official-link categories, in display order (the optional third part of an official_links line).
LINK_CATEGORIES = ("Education", "Immigration", "Government", "Scholarships", "Recognition", "Embassy/Consulate")
OTHER_LINKS = "Other official resources"


class Country(VerifiableMixin, TimestampMixin, db.Model):
    __tablename__ = "countries"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    slug = db.Column(db.String(80), unique=True, nullable=False, index=True)
    iso_code = db.Column(db.String(2))
    flag_emoji = db.Column(db.String(8))
    region = db.Column(db.String(40))
    description = db.Column(db.Text)
    popular_fields = db.Column(db.Text)  # comma-separated
    degree_levels = db.Column(db.String(120))  # comma-separated
    languages = db.Column(db.String(120))
    average_cost_info = db.Column(db.Text)
    application_info = db.Column(db.Text)
    scholarship_info = db.Column(db.Text)
    official_links = db.Column(db.Text)  # one "Label|https://...[|Category]" per line
    currency = db.Column(db.String(3))   # ISO 4217 code, e.g. EUR
    is_featured = db.Column(db.Boolean, nullable=False, default=False)

    universities = db.relationship("University", back_populates="country", order_by="University.name")
    scholarships = db.relationship("Scholarship", back_populates="country")
    info = db.relationship("CountryInfo", back_populates="country", cascade="all, delete-orphan",
                           order_by="CountryInfo.topic")

    # Country names normally written with "the" in running text ("study in the Netherlands").
    _WITH_ARTICLE = ("United Kingdom", "United States", "Netherlands", "United Arab Emirates", "Czech Republic",
                     "Philippines")

    @property
    def name_in_sentence(self):
        return f"the {self.name}" if self.name in self._WITH_ARTICLE else self.name

    @property
    def popular_field_list(self):
        return split_csv(self.popular_fields)

    @property
    def degree_level_list(self):
        return split_csv(self.degree_levels)

    def _parsed_links(self):
        return parse_official_links(self.official_links, LINK_CATEGORIES)

    @property
    def official_link_list(self):
        return [(label, url) for label, url, _ in self._parsed_links()]

    @property
    def official_link_groups(self):
        return group_official_links(self._parsed_links(), LINK_CATEGORIES, OTHER_LINKS)

    def links_in(self, *categories):
        return [(label, url) for label, url, category in self._parsed_links() if category in categories]

    @property
    def info_by_topic(self):
        return {item.topic: item for item in self.info}

    def __repr__(self):
        return f"<Country {self.name}>"


class CountryInfo(VerifiableMixin, TimestampMixin, db.Model):
    """One structured piece of country intelligence (e.g. visa, accommodation) with its own source and
    verification. Kept separate from Country so each fact is verified on its own, can be compared
    between countries later, and is never mixed into free-form text."""
    __tablename__ = "country_info"
    __table_args__ = (db.UniqueConstraint("country_id", "topic", name="uq_country_info_topic"),)

    # topic key -> heading. Order is the order used on the country page.
    TOPICS = {
        "education_system": "Education system",
        "tuition": "Tuition",
        "living_costs": "Living costs",
        "other_costs": "Other planning costs",
        "application": "Application process",
        "admission": "Admission and requirements",
        "recognition": "Qualification recognition",
        "deadlines": "Deadlines",
        "visa": "Visa and residence",
        "accommodation": "Accommodation",
        "healthcare": "Healthcare",
        "student_life": "Student life",
        "work": "Part-time work",
        "post_study": "After graduation",
    }

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"), nullable=False, index=True)
    topic = db.Column(db.String(30), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    source_label = db.Column(db.String(160))      # e.g. "Federal Foreign Office" (the URL is official_url)

    country = db.relationship("Country", back_populates="info")

    @property
    def topic_label(self):
        return self.TOPICS.get(self.topic, self.topic)

    @property
    def name(self):  # used by the admin list and audit notes
        return f"{self.country.name if self.country else '?'}: {self.topic_label}"

    def __repr__(self):
        return f"<CountryInfo {self.country_id} {self.topic}>"
