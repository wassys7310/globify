"""Visa Center: what is recorded for a nationality and destination, and the student's own application.

Rules that keep the information honest
* Requirements are shown only when an administrator has recorded the student's nationality for that visa category
  (VisaRoute). Otherwise the page says that nothing is recorded and links to the official sources.
* A rule for one nationality is never shown to another. Rules without a nationality are what the source states for
  every applicant in the category, and are labelled so.
* Every record keeps its trust state (verified, review due, awaiting verification, outdated). The text of an outdated
  record is not shown.
* The official minimum for financial proof and estimated living expenses are separate values from separate records.
* Nothing here predicts a decision. Progress counts the student's own ticks.
"""
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (Country, DegreeLevel, Document, VisaCase, VisaCaseDocument, VisaCaseEvent, VisaCategory,
                        VisaDocumentRule, VisaFinancialRule, VisaNationality, VisaPracticeAnswer, VisaQuestion,
                        VisaRoute, VisaRule, VisaStatus)
from app.models.deadline import DeadlineStatus
from app.models.visa import DOCUMENT_TYPE_LABELS, VISA_DOCUMENT_TYPES
from app.services import budget as budget_service, deadlines as deadline_service, exchange
from app.services.audit import log_action

OFFICIAL_LINK_CATEGORIES = ("Immigration", "Embassy/Consulate", "Government")
MAX_PERSONAL_DOCUMENTS = 30
PASSPORT_WARNING_DAYS = 365


class VisaError(ValueError):
    """A user-facing reason why a change was refused."""


# ---------------------------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------------------------
def nationalities():
    return VisaNationality.query.filter_by(is_active=True).order_by(VisaNationality.demonym).all()


def match_nationality(text):
    """The nationality a student wrote in their profile ("Nepali", "nepalese", "Nepal"), or None."""
    wanted = (text or "").strip().lower()
    return next((n for n in nationalities() if wanted in n.spellings), None) if wanted else None


def profile_nationality(profile):
    """From the profile's nationality only. The country of residence is not a nationality, so it is never used."""
    return match_nationality(profile.nationality) if profile else None


def categories_for(country):
    if country is None:
        return []
    return (VisaCategory.query.filter(VisaCategory.country_id == country.id,
                                      VisaCategory.record_status != DeadlineStatus.INACTIVE)
            .order_by(VisaCategory.name).all())


def destinations():
    """(countries with recorded visa information, other countries), each by name."""
    recorded = {cid for (cid,) in db.session.query(VisaCategory.country_id).filter(
        VisaCategory.record_status != DeadlineStatus.INACTIVE).distinct()}
    countries = Country.query.order_by(Country.name).all()
    return [c for c in countries if c.id in recorded], [c for c in countries if c.id not in recorded]


def allows_level(category, level):
    return not level or not category.level_list or level in category.level_list


def default_category(country, nationality, level=None):
    """The only fitting category, preferring those recorded for the nationality. None when there is a real choice."""
    options = [c for c in categories_for(country) if allows_level(c, level)]
    if nationality:
        routed = [c for c in options if any(r.nationality_id == nationality.id for r in c.routes)]
        options = routed or options
    return options[0] if len(options) == 1 else None


# ---------------------------------------------------------------------------------------------
# The guide for one selection
# ---------------------------------------------------------------------------------------------
@dataclass
class Finance:
    rule: object = None               # VisaFinancialRule
    minimum: object = None            # the record holding the official minimum: the rule or a planner CostFigure
    amount: float = None
    currency: str = None
    period_label: str = ""
    note: str = None
    from_planner: bool = False
    estimate: float = None            # estimated living expenses per month: never the official minimum
    estimate_currency: str = None
    estimate_source: str = None
    estimate_url: str = None
    estimate_verified: bool = None    # None = the student's own figures
    awards: list = field(default_factory=list)


@dataclass
class Guide:
    country: object
    nationality: object = None
    category: object = None
    level: str = None
    categories: list = field(default_factory=list)
    route: object = None
    sections: dict = field(default_factory=dict)        # section key -> [VisaRule]
    documents: list = field(default_factory=list)       # [VisaDocumentRule]
    finance: Finance = None
    links: list = field(default_factory=list)           # [(label, url)]

    @property
    def state(self):
        if self.nationality is None:
            return "no_nationality"
        if self.nationality.iso_code == self.country.iso_code:
            return "own_country"
        if not self.categories:
            return "no_categories"
        if self.category is None:
            return "choose_category"
        if self.route is None:
            return "no_route"
        if self.route.is_outdated:
            return "route_outdated"
        return "not_needed" if self.route.visa_needed == VisaRoute.NOT_REQUIRED else "ready"

    @property
    def is_ready(self):
        return self.state == "ready"

    @property
    def records(self):
        rows = [r for rules in self.sections.values() for r in rules] + list(self.documents)
        if self.finance and self.finance.rule:
            rows.append(self.finance.rule)
        return ([self.route] if self.route else []) + rows

    @property
    def trust_counts(self):
        counts = {"verified": 0, "review": 0, "unverified": 0, "outdated": 0}
        for record in self.records:
            counts[record.trust] += 1
        return counts

    def section(self, key):
        return self.sections.get(key, [])


def _applying(model, category, nationality, level):
    query = model.query.filter(model.category_id == category.id, model.record_status != DeadlineStatus.INACTIVE,
                               or_(model.nationality_id.is_(None), model.nationality_id == nationality.id))
    if level:
        query = query.filter(or_(model.study_level.is_(None), model.study_level == level))
    return query.options(joinedload(model.nationality), joinedload(model.category)).order_by(
        model.sort_order, model.id).all()


def _most_specific(rows, level):
    """The rows for this nationality if there are any, then those for this level. An outdated specific record still
    replaces the general one: the general rule is known not to be the one that applies."""
    own = [r for r in rows if r.nationality_id is not None]
    rows = own or rows
    exact = [r for r in rows if r.study_level is not None] if level else []
    return exact or rows


def _planner_figure(country, category):
    return next((f for f in budget_service.usable_figures(country=country) if f.category == category), None)


def _estimate(finance, country, student):
    """Estimated living expenses from the planner: the student's own plan first, then a listed living-cost figure."""
    if student is not None:
        for plan in budget_service.plans_of(student.id):
            if plan.country_id != country.id:
                continue
            result = budget_service.calculate(budget_service.parse(budget_service.plan_args(plan)), exchange.latest())
            living = [line for line in result.known_lines if line.group == "living" and line.period == "monthly"]
            if living and not result.uses_minimum:
                finance.estimate = sum(line.amount for line in living)
                finance.estimate_currency = result.currency
                finance.estimate_source = f"Your budget plan '{plan.name}'"
                return
    figure = _planner_figure(country, "living_total")
    if figure is not None and figure.period in ("month", "year"):
        finance.estimate = figure.amount / (12 if figure.period == "year" else 1)
        finance.estimate_currency = figure.currency
        finance.estimate_source, finance.estimate_url = figure.source_label or "Official source", figure.official_url
        finance.estimate_verified = figure.is_verified


def living_estimate(country, student=None):
    """Only the estimated living expenses, for pages outside the Visa Center."""
    finance = Finance()
    _estimate(finance, country, student)
    return finance


def _finance(country, category, nationality, level, student):
    rows = _most_specific(_applying(VisaFinancialRule, category, nationality, level), level)
    finance = Finance(rule=rows[0] if rows else None)
    if finance.rule is not None and finance.rule.minimum_amount is not None:
        rule = finance.rule
        finance.minimum, finance.amount, finance.currency = rule, rule.minimum_amount, rule.currency
        finance.period_label, finance.note = rule.period_label, rule.amount_note
    else:
        figure = _planner_figure(country, "proof_of_funds")
        if figure is not None:
            finance.minimum, finance.amount, finance.currency = figure, figure.amount, figure.currency
            finance.period_label, finance.note, finance.from_planner = figure.period_label, figure.note, True
    _estimate(finance, country, student)
    if student is not None:
        finance.awards = [a for a in budget_service.awards_of(student.id) if a.country_id in (None, country.id)
                          and (a.university is None or a.university.country_id == country.id)
                          and (a.program is None or a.program.university.country_id == country.id)]
    return finance


def guide(country, nationality=None, category=None, level=None, student=None):
    """Everything recorded for one selection. `student` adds their own budget estimate and awards."""
    result = Guide(country, nationality, None, level, categories_for(country))
    if category is not None and category.id in {c.id for c in result.categories}:
        result.category = category
    elif category is None:
        result.category = default_category(country, nationality, level)
    result.links = list(country.links_in(*OFFICIAL_LINK_CATEGORIES))
    if result.category is not None:
        if nationality is not None:
            result.route = VisaRoute.query.filter(
                VisaRoute.category_id == result.category.id, VisaRoute.nationality_id == nationality.id,
                VisaRoute.record_status != DeadlineStatus.INACTIVE).first()
        for record, label in ((result.route, None), (result.category, None)):
            if record is not None and record.official_url:
                result.links.append((record.source_label or "Official visa page", record.official_url))
    if result.is_ready:
        for rule in _applying(VisaRule, result.category, nationality, level):
            result.sections.setdefault(rule.section, []).append(rule)
        for key in VisaRule.SINGLE:
            if key in result.sections:
                result.sections[key] = _most_specific(result.sections[key], level)
        result.links += [(r.title, r.official_url) for r in result.section("link") if r.official_url
                         and not r.is_outdated]
        by_type = {}
        for rule in _applying(VisaDocumentRule, result.category, nationality, level):
            by_type.setdefault(rule.document_type, []).append(rule)
        chosen = [r for kind, rows in by_type.items()
                  for r in (rows if kind == "other" else _most_specific(rows, level))]
        result.documents = sorted(chosen, key=lambda r: (r.sort_order, r.id))
        result.finance = _finance(country, result.category, nationality, level, student)
    seen, unique = set(), []
    for label, url in result.links:
        if url.rstrip("/") not in seen:
            seen.add(url.rstrip("/"))
            unique.append((label, url))
    result.links = unique
    return result


def case_guide(case):
    return guide(case.country, case.nationality, case.category, case.study_level, case.student)


# ---------------------------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------------------------
def cases_of(student):
    """Open applications first, then the most recently changed."""
    rows = VisaCase.query.filter_by(student_id=student.id).options(
        joinedload(VisaCase.country), joinedload(VisaCase.nationality), joinedload(VisaCase.category)).all()
    return sorted(rows, key=lambda c: (c.is_open, c.updated_at, c.id), reverse=True)


def open_case(student, country_id, exclude_id=None):
    query = VisaCase.query.filter(VisaCase.student_id == student.id, VisaCase.country_id == country_id,
                                  VisaCase.status.notin_(VisaStatus.CLOSED))
    if exclude_id:
        query = query.filter(VisaCase.id != exclude_id)
    return query.first()


def record_event(case, kind, label, old=None, new=None):
    case.events.append(VisaCaseEvent(kind=kind, label=label[:200], old_value=old[:160] if old else None,
                                     new_value=new[:160] if new else None))


def _check_selection(country, nationality, category, level):
    if nationality is None or not nationality.is_active:
        raise VisaError("Choose your nationality from the list.")
    if nationality.iso_code == country.iso_code:
        raise VisaError(f"You do not need a student visa for {country.name} as a national of that country.")
    if level and level not in DegreeLevel.ALL:
        raise VisaError("Choose a study level from the list.")
    if category is not None:
        if category.country_id != country.id or category.record_status == DeadlineStatus.INACTIVE:
            raise VisaError("Choose a visa category of the selected destination.")
        if not allows_level(category, level):
            raise VisaError(f"{category.name} is recorded for {', '.join(category.level_list)} only.")


def create_case(student, country, nationality, category=None, level=None):
    """Start tracking. The caller commits; a second open application for the destination is refused."""
    _check_selection(country, nationality, category, level)
    if open_case(student, country.id):
        raise VisaError(f"You already have an open visa application for {country.name}.")
    case = VisaCase(student_id=student.id, country=country, nationality=nationality, study_level=level or None,
                    category=category or default_category(country, nationality, level), status=VisaStatus.NOT_STARTED)
    db.session.add(case)
    record_event(case, "created", "Started tracking this application")
    db.session.flush()
    log_action("visa_case.create", "visa_case", case.id, user=student)      # no content: the log is visible to admins
    return case


def change_selection(case, nationality, category, level):
    _check_selection(case.country, nationality, category, level)
    for attr, label, new, show in (("nationality", "Nationality", nationality, lambda v: v.demonym),
                                   ("category", "Visa category", category, lambda v: v.name),
                                   ("study_level", "Study level", level or None, str)):
        old = getattr(case, attr)
        if old != new:
            setattr(case, attr, new)
            record_event(case, "details", f"{label} changed", show(old) if old else None, show(new) if new else None)


DATE_LABELS = {"target_date": "Target submission date", "documents_due": "Document submission deadline",
               "appointment_date": "Appointment date", "appointment_time": "Appointment time",
               "submitted_on": "Submission date", "decided_on": "Decision date",
               "arrival_deadline": "University arrival deadline"}


def _show(value):
    if value is None:
        return None
    return f"{value:%d %b %Y}" if isinstance(value, date) else f"{value:%H:%M}"


def update_case(case, data, today=None):
    """Apply the tracker form. Returns how many things changed. Notes are recorded as changed, never copied."""
    today = today or deadline_service.local_today()
    status = data.get("status", case.status)
    if status not in VisaStatus.LABELS:
        raise VisaError("Unknown status.")
    if status not in VisaStatus.CLOSED and not case.is_open:
        other = db.session.query(VisaCase.id).filter(
            VisaCase.student_id == case.student_id, VisaCase.country_id == case.country_id, VisaCase.id != case.id,
            VisaCase.status.notin_(VisaStatus.CLOSED)).first()
        if other:
            raise VisaError(f"You already have another open visa application for {case.country.name}. Close it first.")
    data = dict(data)
    if status != case.status:           # fill in only dates the student left empty
        if status in VisaStatus.SENT and not data.get("submitted_on"):
            # An application marked as decided may have been sent long ago, so that date is left to the student.
            data["submitted_on"] = today if status == VisaStatus.SUBMITTED else None
        if status in VisaStatus.DECIDED and not data.get("decided_on"):
            data["decided_on"] = today
    changes = 0
    if status != case.status:
        record_event(case, "status", "Status changed", case.status_label, VisaStatus.LABELS[status])
        case.status = status
        changes += 1
    for name, label in DATE_LABELS.items():
        if name in data and data[name] != getattr(case, name):
            record_event(case, "date", label, _show(getattr(case, name)), _show(data[name]))
            setattr(case, name, data[name])
            changes += 1
    for name, label in (("appointment_place", "Appointment place updated"), ("notes", "Notes updated")):
        new = (data.get(name) or "").strip() or None
        if name in data and new != getattr(case, name):
            record_event(case, "details", label)
            setattr(case, name, new)
            changes += 1
    return changes


def delete_case(case, student):
    log_action("visa_case.delete", "visa_case", case.id, user=student)
    db.session.delete(case)


def stage_states(case):
    """[(status, label, done|current|todo)] for the progress line."""
    status = VisaStatus.PROCESSING if case.status == VisaStatus.MORE_DOCUMENTS else case.status
    if status in VisaStatus.DECIDED:
        reached, current = len(VisaStatus.STAGES), None
    elif status == VisaStatus.WITHDRAWN:
        reached, current = 0, None
    else:
        reached = current = VisaStatus.STAGES.index(status)
    return [(s, VisaStatus.LABELS[s], "current" if i == current else ("done" if i < reached else "todo"))
            for i, s in enumerate(VisaStatus.STAGES)]


# ---------------------------------------------------------------------------------------------
# Document checklist
# ---------------------------------------------------------------------------------------------
@dataclass
class Entry:
    """One line of the checklist: a recorded requirement and/or the student's own row."""
    rule: object = None
    row: object = None
    unlisted: bool = False            # kept from an earlier selection, not part of the current requirements

    @property
    def title(self):
        return self.rule.title if self.rule else self.row.title

    @property
    def document_type(self):
        return self.rule.document_type if self.rule else self.row.document_type

    @property
    def type_label(self):
        return DOCUMENT_TYPE_LABELS.get(self.document_type, "Other document")

    @property
    def status(self):
        return self.row.status if self.row else VisaCaseDocument.TODO

    @property
    def status_label(self):
        return VisaCaseDocument.STATUSES[self.status]

    @property
    def tone(self):
        return VisaCaseDocument.TONES[self.status]

    @property
    def is_done(self):
        return self.status != VisaCaseDocument.TODO

    @property
    def is_personal(self):
        return self.rule is None and not self.unlisted

    @property
    def counts(self):
        """Counted in the progress: required without a condition, or added by the student."""
        return not self.unlisted and (self.rule is None or (self.rule.is_required and not self.rule.condition))

    @property
    def is_missing(self):
        return self.counts and not self.is_done

    @property
    def expires_on(self):
        return self.row.expires_on if self.row else None

    @property
    def is_expired(self):
        return self.expires_on is not None and self.expires_on < deadline_service.local_today()

    @property
    def key(self):
        return f"rule-{self.rule.id}" if self.rule else f"row-{self.row.id}"

    @property
    def store_category(self):
        """The category to preselect when uploading the file to the private document store."""
        return VISA_DOCUMENT_TYPES.get(self.document_type, VISA_DOCUMENT_TYPES["other"])[1]


def checklist(case, visa_guide):
    rows = {row.rule_id: row for row in case.documents if row.rule_id}
    entries = [Entry(rule, rows.pop(rule.id, None)) for rule in visa_guide.documents]
    entries += [Entry(None, row) for row in case.documents if row.rule_id is None]
    return entries + [Entry(None, row, unlisted=True) for row in rows.values()]


@dataclass
class Progress:
    total: int
    done: int
    missing: list

    @property
    def percent(self):
        return round(100 * self.done / self.total) if self.total else 0


def progress(entries):
    counted = [e for e in entries if e.counts]
    return Progress(len(counted), sum(e.is_done for e in counted), [e for e in counted if not e.is_done])


def save_document(case, entry, data):
    """Create or update the student's row for a checklist entry. `data`: status, expires_on, notes, document_id."""
    if data["status"] not in VisaCaseDocument.STATUSES:
        raise VisaError("Unknown document status.")
    document_id = data.get("document_id")
    if document_id and not Document.query.filter_by(id=document_id, student_id=case.student_id).first():
        raise VisaError("Choose one of your own documents.")
    row = entry.row
    if row is None:
        row = VisaCaseDocument(rule_id=entry.rule.id, title=entry.rule.title, status=VisaCaseDocument.TODO,
                               document_type=entry.rule.document_type)
        case.documents.append(row)
    if row.status != data["status"]:
        record_event(case, "document", entry.title, VisaCaseDocument.STATUSES[row.status],
                     VisaCaseDocument.STATUSES[data["status"]])
    row.status, row.expires_on = data["status"], data.get("expires_on")
    row.notes, row.document_id = (data.get("notes") or "").strip() or None, document_id or None
    return row


def add_document(case, title, document_type, expires_on=None):
    """A document the student adds themself."""
    personal = [d for d in case.documents if d.rule_id is None]
    if len(personal) >= MAX_PERSONAL_DOCUMENTS:
        raise VisaError(f"You can add up to {MAX_PERSONAL_DOCUMENTS} documents of your own.")
    title = " ".join(title.split())[:160]
    if any(d.title.lower() == title.lower() for d in case.documents):
        raise VisaError("This document is already on your checklist.")
    row = VisaCaseDocument(title=title, document_type=document_type, expires_on=expires_on,
                           status=VisaCaseDocument.TODO)
    case.documents.append(row)
    record_event(case, "document", f"Added {title}")
    return row


def add_common_documents(case, visa_guide):
    """Add general preparation items of types that are not on the checklist yet. They are not official requirements."""
    present = {e.document_type for e in checklist(case, visa_guide)}
    added = 0
    for key, label in DOCUMENT_TYPE_LABELS.items():
        if key != "other" and key not in present:
            case.documents.append(VisaCaseDocument(title=label, document_type=key, status=VisaCaseDocument.TODO))
            added += 1
    if added:
        record_event(case, "document", f"Added {added} common documents")
    return added


# ---------------------------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------------------------
def important_dates(student, case, items=None):
    """Dates for this application from the Deadline Center: the student's visa dates, dated visa tasks for the
    country, and verified official visa and intake dates of saved items there."""
    items = deadline_service.student_items(student) if items is None else items
    return [i for i in items if (i.visa_case.id == case.id if i.is_visa else
                                 i.country is not None and i.country.id == case.country_id
                                 and i.category in ("visa", "intake"))]


def next_dates(dates):
    """(the next date that is not the appointment, the upcoming appointment)"""
    ahead = [i for i in dates if i.status in deadline_service.OPEN]
    return (next((i for i in ahead if i.source != "visa_appointment"), None),
            next((i for i in ahead if i.source == "visa_appointment"), None))


def passport_note(entries, case):
    """A reminder to check the passport's validity. The destination's own validity rule is never assumed."""
    expiry = next((e.expires_on for e in entries if e.document_type == "passport" and e.expires_on), None)
    if expiry is None:
        return None
    today = deadline_service.local_today()
    if expiry < today:
        return "Your recorded passport expiry date has passed. Renew your passport before you apply."
    if case.arrival_deadline and expiry <= case.arrival_deadline:
        return "Your passport expires before your recorded arrival deadline. Renew it before you apply."
    if (expiry - today).days <= PASSPORT_WARNING_DAYS:
        return ("Your passport expires within a year. Check on the official page how long it must stay valid for "
                "your visa.")
    return None


def dashboard_summary(student):
    """The Visa Center card on the student dashboard, or None when nothing is tracked."""
    cases = cases_of(student)
    if not cases:
        return None
    case = cases[0]
    entries = checklist(case, case_guide(case))
    upcoming, appointment = next_dates(important_dates(student, case, deadline_service.visa_items(student)))
    return {"case": case, "progress": progress(entries), "next": upcoming, "appointment": appointment,
            "others": len(cases) - 1}


# ---------------------------------------------------------------------------------------------
# Interview practice
# ---------------------------------------------------------------------------------------------
def questions(country=None):
    """[(topic label, [VisaQuestion])]: general questions, plus those for the destination (listed first)."""
    condition = VisaQuestion.country_id.is_(None)
    if country is not None:
        condition = or_(condition, VisaQuestion.country_id == country.id)
    rows = VisaQuestion.query.filter(VisaQuestion.is_published.is_(True), condition).order_by(
        VisaQuestion.country_id.is_(None), VisaQuestion.sort_order, VisaQuestion.id).all()
    return [(label, [q for q in rows if q.topic == key]) for key, label in VisaQuestion.TOPICS.items()
            if any(q.topic == key for q in rows)]


def answers_of(student):
    return {a.question_id: a for a in VisaPracticeAnswer.query.filter_by(student_id=student.id)}


def save_answer(student, question, text):
    """Save, or clear with an empty text. The caller commits."""
    text = (text or "").strip()
    answer = VisaPracticeAnswer.query.filter_by(student_id=student.id, question_id=question.id).first()
    if not text:
        if answer is not None:
            db.session.delete(answer)
        return None
    if answer is None:
        answer = VisaPracticeAnswer(student_id=student.id, question_id=question.id)
        db.session.add(answer)
    answer.answer = text
    return answer
