"""Arrival & Student Life records.

Reference information (entered by administrators, each record with its own official source and verification):

    ArrivalAirport         an airport students arrive at, with its official site
    ArrivalGuide           one statement about arriving or living in a destination, filed under a section of the guide
    ArrivalChecklistItem   a suggested task; general ones are Globify suggestions, destination ones have a source

A guide record always belongs to a destination. City, university, airport, nationality and visa category narrow it, and
a narrower record is shown only to students it fits. Deleting the university (or airport, ...) deletes such a record:
it must never turn into a statement about the whole country.

Student records (private to their owner; no expert or administrator page reads them):

    ArrivalPlan -> ArrivalFlight, ArrivalStay, ArrivalTask, ArrivalLink, ArrivalContact
"""
from datetime import time

from app.extensions import db
from .base import TimestampMixin, split_csv
from .budget import MONEY
from .deadline import DeadlineStatus
from .visa import VisaSourceMixin

# Publication state of a reference record. The stored values are those of the other sourced records.
PUBLICATION = {DeadlineStatus.ACTIVE: "Published", DeadlineStatus.OUTDATED: "Outdated",
               DeadlineStatus.INACTIVE: "Unpublished"}

# topic -> (heading, icon, {section -> heading}). A record stores "topic.section".
GUIDE_TOPICS = {
    "official": ("Registration and official steps", "clipboard", {
        "address": "Registering your address", "permit": "Residence permit or visa status",
        "university": "University registration", "number": "Tax or identity numbers", "other": "Other official steps"}),
    "airport": ("Airport arrival", "map-pin", {
        "immigration": "Immigration and border control", "baggage": "Baggage collection", "customs": "Customs",
        "wifi": "Airport Wi-Fi", "sim": "SIM cards at the airport", "transport": "Public transport from the airport",
        "taxi": "Taxis and transfers", "university": "University transport", "navigation": "Finding your way"}),
    "accommodation": ("Accommodation", "home", {
        "university": "University accommodation", "residence": "Student residences", "shared": "Shared apartments",
        "private": "Private rentals", "temporary": "Temporary accommodation", "agreement": "Rental agreements",
        "deposit": "Deposits", "scams": "Avoiding scams"}),
    "transport": ("Local transport", "compass", {
        "overview": "Public transport overview", "bus_train": "Buses and trains", "metro": "Metro and trams",
        "discount": "Student discounts", "card": "Tickets and transport cards", "airport_city": "Airport to city",
        "commute": "Getting to your university"}),
    "connectivity": ("SIM card and internet", "activity", {
        "sim": "Local SIM cards", "esim": "eSIM", "networks": "Mobile networks", "internet": "Home internet and Wi-Fi",
        "documents": "Registration documents"}),
    "banking": ("Banking and money", "wallet", {
        "account": "Opening a bank account", "identity": "Identity documents", "address": "Proof of address",
        "options": "Student accounts", "transfers": "International transfers", "cards": "Cards and payments",
        "conversion": "Currency conversion", "safety": "Banking safety", "fraud": "Fraud prevention"}),
    "health": ("Healthcare and wellbeing", "heart", {
        "insurance": "Health insurance", "university": "University healthcare", "doctor": "Finding and registering with a doctor",
        "services": "Local medical services", "pharmacy": "Pharmacies", "wellbeing": "Mental wellbeing",
        "procedure": "In a medical emergency"}),
    "daily": ("Daily life", "grid", {
        "groceries": "Groceries and meals", "weather": "Clothing and seasons", "household": "Household essentials",
        "laundry": "Laundry", "discounts": "Student discounts", "shopping": "Shopping", "etiquette": "Cultural etiquette",
        "services": "Local services"}),
    "work": ("Work and career", "briefcase", {
        "eligibility": "Work eligibility", "hours": "Working-hour limits", "documents": "Documents and tax",
        "careers": "University career services", "search": "Finding a job", "internships": "Internships",
        "resources": "Official employment resources"}),
    "community": ("Student community", "users", {
        "orientation": "Orientation", "clubs": "Clubs and societies", "international": "International student associations",
        "events": "Cultural events", "groups": "Local student groups", "networking": "Networking",
        "volunteering": "Volunteering"}),
    "emergency": ("Emergency", "alert", {
        "general": "All emergency services", "police": "Police", "ambulance": "Ambulance", "fire": "Fire service",
        "medical": "Medical help that is not an emergency", "university": "University emergency contact",
        "embassy": "Embassy or consulate", "accommodation": "Emergency accommodation", "passport": "Lost passport",
        "instructions": "What to do in an emergency"}),
}
GUIDE_SECTIONS = {f"{topic}.{key}": label for topic, (_, _, sections) in GUIDE_TOPICS.items()
                  for key, label in sections.items()}


class ArrivalSourceMixin(VisaSourceMixin):
    @property
    def status_label(self):
        return PUBLICATION.get(self.record_status, self.record_status)


class ArrivalAirport(ArrivalSourceMixin, TimestampMixin, db.Model):
    __tablename__ = "arrival_airports"

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"), nullable=False, index=True)
    iata_code = db.Column(db.String(3), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    city = db.Column(db.String(80), nullable=False)
    serves = db.Column(db.String(300))                # other cities, comma-separated

    country = db.relationship("Country")

    @property
    def label(self):
        return f"{self.name} ({self.iata_code})"

    @property
    def city_list(self):
        return [self.city, *split_csv(self.serves)]


class ArrivalGuide(ArrivalSourceMixin, TimestampMixin, db.Model):
    """One statement from an official source. `phone` is shown in the emergency center only while verified."""
    __tablename__ = "arrival_guides"
    __table_args__ = (db.UniqueConstraint("country_id", "city", "university_id", "airport_id", "nationality_id",
                                          "visa_category_id", "section", "title", name="uq_arrival_guide"),
                      db.Index("ix_arrival_guide_section", "country_id", "section"))

    SCOPE = ("city", "university_id", "airport_id", "nationality_id", "visa_category_id")

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"), nullable=False)
    city = db.Column(db.String(80))
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="CASCADE"), index=True)
    airport_id = db.Column(db.Integer, db.ForeignKey("arrival_airports.id", ondelete="CASCADE"), index=True)
    nationality_id = db.Column(db.Integer, db.ForeignKey("visa_nationalities.id", ondelete="CASCADE"), index=True)
    visa_category_id = db.Column(db.Integer, db.ForeignKey("visa_categories.id", ondelete="CASCADE"), index=True)
    section = db.Column(db.String(40), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    detail = db.Column(db.Text)
    phone = db.Column(db.String(40))
    audience = db.Column(db.String(200))              # "Students from outside the EU", as the source states it
    sort_order = db.Column(db.Integer, nullable=False, default=100, server_default="100")

    country = db.relationship("Country")
    university = db.relationship("University")
    airport = db.relationship("ArrivalAirport")
    nationality = db.relationship("VisaNationality")
    visa_category = db.relationship("VisaCategory")

    @property
    def topic(self):
        return self.section.split(".")[0]

    @property
    def section_label(self):
        return GUIDE_SECTIONS.get(self.section, self.section)

    @property
    def applies_to(self):
        parts = [self.university.name if self.university else None, self.airport.label if self.airport else None,
                 self.city, f"{self.nationality.demonym} nationals" if self.nationality else None,
                 self.visa_category.name if self.visa_category else None, self.audience]
        where = self.country.name_in_sentence if self.country else "?"
        return ", ".join(p for p in parts if p) or f"Everywhere in {where}"

    @property
    def name(self):
        return f"{self.country.name if self.country else '?'}: {self.title}"


class ArrivalChecklist:
    BEFORE, ARRIVAL, SETUP, MONTH = "before", "arrival", "setup", "month"
    LISTS = {BEFORE: "Before you travel", ARRIVAL: "On arrival", SETUP: "Local setup", MONTH: "Settling in"}
    GROUPS = {"documents": "Documents", "travel": "Travel preparation", "personal": "Personal preparation"}
    # Pages a task can link to. Some also show what the student already recorded there (services/arrival.py).
    LINKS = {"": "No link", "visa": "Visa Center", "documents": "My documents", "stays": "Accommodation",
             "flights": "Flights and airport", "contacts": "Contacts and emergencies", "budget": "Budget planner",
             **{key: GUIDE_TOPICS[key][0] for key in ("official", "transport", "connectivity", "banking", "health",
                                                      "daily", "work", "community")}}


class ArrivalChecklistItem(ArrivalSourceMixin, TimestampMixin, db.Model):
    """A suggested task. Without a country it is a general suggestion of Globify and needs no source. With one it is
    shown for that destination only and has an official source like every other record."""
    __tablename__ = "arrival_checklist_items"
    __table_args__ = (db.UniqueConstraint("country_id", "checklist", "title", name="uq_arrival_checklist_item"),)

    id = db.Column(db.Integer, primary_key=True)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="CASCADE"), index=True)
    checklist = db.Column(db.String(10), nullable=False)
    group = db.Column("item_group", db.String(12))    # "before" list only
    title = db.Column(db.String(160), nullable=False)
    detail = db.Column(db.Text)
    day_offset = db.Column(db.Integer)                # days after arrival; negative = before. Empty = no date
    link_to = db.Column(db.String(20))
    sort_order = db.Column(db.Integer, nullable=False, default=100, server_default="100")

    country = db.relationship("Country")

    @property
    def list_label(self):
        return ArrivalChecklist.LISTS.get(self.checklist, self.checklist)

    @property
    def name(self):
        return self.title


# ---------------------------------------------------------------------------------------------
# Student records
# ---------------------------------------------------------------------------------------------
class ArrivalPlan(TimestampMixin, db.Model):
    """A student's move to one destination. At most one per destination."""
    __tablename__ = "arrival_plans"
    __table_args__ = (db.UniqueConstraint("student_id", "country_id", name="uq_arrival_plan"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="RESTRICT"), nullable=False, index=True)
    university_id = db.Column(db.Integer, db.ForeignKey("universities.id", ondelete="SET NULL"), index=True)
    airport_id = db.Column(db.Integer, db.ForeignKey("arrival_airports.id", ondelete="SET NULL"), index=True)
    city = db.Column(db.String(80))
    arrival_date = db.Column(db.Date)                 # replaced by the last flight's arrival when one is recorded
    arrival_time = db.Column(db.Time)                 # local time at the destination
    notes = db.Column(db.Text)

    student = db.relationship("User")
    country = db.relationship("Country")
    university = db.relationship("University")
    airport = db.relationship("ArrivalAirport")
    flights = db.relationship("ArrivalFlight", back_populates="plan", cascade="all, delete-orphan",
                              order_by="ArrivalFlight.departs_on, ArrivalFlight.departs_at, ArrivalFlight.id")
    stays = db.relationship("ArrivalStay", back_populates="plan", cascade="all, delete-orphan",
                            order_by="ArrivalStay.id")
    tasks = db.relationship("ArrivalTask", back_populates="plan", cascade="all, delete-orphan",
                            order_by="ArrivalTask.id")
    links = db.relationship("ArrivalLink", back_populates="plan", cascade="all, delete-orphan",
                            order_by="ArrivalLink.id")
    contacts = db.relationship("ArrivalContact", back_populates="plan", cascade="all, delete-orphan",
                               order_by="ArrivalContact.id")

    @property
    def last_flight(self):
        landed = [f for f in self.flights if f.arrives_on]
        return max(landed, key=lambda f: (f.arrives_on, f.arrives_at or time.min, f.id or 0)) if landed else None

    @property
    def expected_on(self):
        """The day the student expects to arrive: the last recorded flight, else the date they entered."""
        flight = self.last_flight
        return flight.arrives_on if flight else self.arrival_date

    @property
    def expected_at(self):
        flight = self.last_flight
        return flight.arrives_at if flight else self.arrival_time

    @property
    def place(self):
        return f"{self.city}, {self.country.name}" if self.city else self.country.name


class ArrivalFlight(TimestampMixin, db.Model):
    """One leg the student booked or plans. Booking codes are deliberately not stored: with a name they open a booking."""
    __tablename__ = "arrival_flights"

    PLANNED, BOOKED = "planned", "booked"
    STATUSES = {PLANNED: "Planned", BOOKED: "Booked"}

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("arrival_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(db.String(10), nullable=False, default=PLANNED)
    airline = db.Column(db.String(80))
    flight_number = db.Column(db.String(10))
    from_airport = db.Column(db.String(120), nullable=False)
    to_airport = db.Column(db.String(120), nullable=False)
    departs_on = db.Column(db.Date)
    departs_at = db.Column(db.Time)                   # local times, as printed on the ticket
    arrives_on = db.Column(db.Date)
    arrives_at = db.Column(db.Time)
    baggage = db.Column(db.String(200))
    url = db.Column(db.String(500))                   # the airline's page
    notes = db.Column(db.Text)

    plan = db.relationship("ArrivalPlan", back_populates="flights")

    @property
    def status_label(self):
        return self.STATUSES.get(self.status, self.status)

    @property
    def title(self):
        return f"{self.from_airport} to {self.to_airport}"


class ArrivalStay(TimestampMixin, db.Model):
    """An accommodation option the student found themself. Globify lists no properties and no prices."""
    __tablename__ = "arrival_stays"
    __table_args__ = (db.CheckConstraint("cost IS NULL OR cost >= 0", name="ck_arrival_stay_cost"),
                      db.CheckConstraint("deposit IS NULL OR deposit >= 0", name="ck_arrival_stay_deposit"),
                      db.CheckConstraint("distance_km IS NULL OR distance_km >= 0", name="ck_arrival_stay_distance"))

    KINDS = {"university": "University accommodation", "residence": "Student residence", "shared": "Shared apartment",
             "private": "Private rental", "temporary": "Temporary stay"}
    RESEARCHING, CONTACTED, APPLIED, OFFERED, CONFIRMED, CLOSED = ("researching", "contacted", "applied", "offered",
                                                                   "confirmed", "closed")
    STATUSES = {RESEARCHING: "Researching", CONTACTED: "Contacted", APPLIED: "Applied", OFFERED: "Offer received",
                CONFIRMED: "Confirmed", CLOSED: "Not available"}
    TONES = {RESEARCHING: "neutral", CONTACTED: "info", APPLIED: "info", OFFERED: "warning", CONFIRMED: "success",
             CLOSED: "neutral"}
    PERIODS = {"month": "per month", "week": "per week", "night": "per night", "total": "in total"}
    MONTHS = {"month": 1, "week": 52 / 12}            # only these can be compared per month
    CHECKS = {"viewed": "I saw the place, in person or on a live video call",
              "landlord": "I checked who the landlord or provider is",
              "agreement": "I read the rental agreement before signing",
              "deposit": "I know the deposit and how I get it back",
              "payment": "I was not asked to pay before signing",
              "registration": "I can register my address there, if my destination requires it"}

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("arrival_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(12), nullable=False)
    status = db.Column(db.String(12), nullable=False, default=RESEARCHING)
    name = db.Column(db.String(160), nullable=False)
    address = db.Column(db.String(200))
    url = db.Column(db.String(500))
    cost = db.Column(MONEY)
    currency = db.Column(db.String(3))
    period = db.Column(db.String(10))
    deposit = db.Column(MONEY)
    distance_km = db.Column(db.Numeric(6, 1))
    transport = db.Column(db.String(200))
    move_in = db.Column(db.Date)
    move_out = db.Column(db.Date)
    checks = db.Column(db.String(120))                # comma-separated keys of CHECKS the student ticked
    notes = db.Column(db.Text)

    plan = db.relationship("ArrivalPlan", back_populates="stays")

    @property
    def kind_label(self):
        return self.KINDS.get(self.kind, self.kind)

    @property
    def status_label(self):
        return self.STATUSES.get(self.status, self.status)

    @property
    def tone(self):
        return self.TONES.get(self.status, "neutral")

    @property
    def period_label(self):
        return self.PERIODS.get(self.period, "")

    @property
    def monthly_cost(self):
        factor = self.MONTHS.get(self.period)
        return float(self.cost) * factor if self.cost is not None and factor else None

    @property
    def check_list(self):
        return [key for key in split_csv(self.checks) if key in self.CHECKS]

    @property
    def open_checks(self):
        return [label for key, label in self.CHECKS.items() if key not in self.check_list]


class ArrivalTask(TimestampMixin, db.Model):
    """The student's own state of a suggested task, or a task they added. Suggested tasks have no row until used."""
    __tablename__ = "arrival_tasks"
    __table_args__ = (db.UniqueConstraint("plan_id", "item_id", name="uq_arrival_task"),)

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("arrival_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey("arrival_checklist_items.id", ondelete="SET NULL"), index=True)
    checklist = db.Column(db.String(10), nullable=False)
    group = db.Column("item_group", db.String(12))
    title = db.Column(db.String(160), nullable=False)      # kept if the suggestion is removed later
    day_offset = db.Column(db.Integer)                # the student's own place in the planner
    due_date = db.Column(db.Date)                     # the student's own date; replaces the suggested one
    is_done = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    done_at = db.Column(db.DateTime)
    is_hidden = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    notes = db.Column(db.Text)

    plan = db.relationship("ArrivalPlan", back_populates="tasks")
    item = db.relationship("ArrivalChecklistItem")


class ArrivalLink(TimestampMixin, db.Model):
    """A page the student saved for themself, e.g. a student society or a timetable."""
    __tablename__ = "arrival_links"
    __table_args__ = (db.UniqueConstraint("plan_id", "topic", "url", name="uq_arrival_link"),)

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("arrival_plans.id", ondelete="CASCADE"), nullable=False)
    topic = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    url = db.Column(db.String(500), nullable=False)
    notes = db.Column(db.String(500))

    plan = db.relationship("ArrivalPlan", back_populates="links")


class ArrivalContact(TimestampMixin, db.Model):
    __tablename__ = "arrival_contacts"

    KINDS = {"family": "Family or friend", "university": "University", "accommodation": "Accommodation",
             "embassy": "Embassy or consulate", "insurance": "Insurance", "other": "Other"}

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("arrival_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(15), nullable=False, default="other")
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(40))
    email = db.Column(db.String(160))
    notes = db.Column(db.String(500))

    plan = db.relationship("ArrivalPlan", back_populates="contacts")

    @property
    def kind_label(self):
        return self.KINDS.get(self.kind, self.kind)
