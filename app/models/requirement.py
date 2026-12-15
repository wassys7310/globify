"""Shared fields and vocabulary for the two existing requirement tables.

AdmissionRequirement (programs and universities) and ScholarshipRequirement (scholarships) stay separate
tables, because they belong to different records, but they describe requirements the same way:

* kind            what is required (see KIND_CATEGORY for how kinds are grouped on pages)
* min_value       the listed number (grade, test score, years, age), read with `operator`
* operator        ">=" (at least, the default) or "<=" (at most; only meaningful for age limits)
* scale           the grading scale of a minimum grade (grades are never converted between scales)
* test / min_section  the language test and, if listed, the minimum in each section of that test
* required_level  a previous degree level ("Bachelor" ...), for "qualification" requirements
* document_category   the student document category that satisfies a "document" requirement
* exemptions      nationalities or countries the source says the requirement does not apply to
* is_required     False when the source lists it as optional or recommended
* source_label    the name of the official source (the URL and verification come from VerifiableMixin)

Nothing here is ever filled in automatically: every value is entered by an admin from an official source.
"""
from sqlalchemy import true
from sqlalchemy.orm import validates

from app.extensions import db

from .document import Document

# Previous-degree levels a requirement can name, in ascending order.
REQUIRED_LEVELS = {"Secondary": "Secondary school", "Bachelor": "Bachelor's degree", "Master": "Master's degree"}
# The comparisons a listed value can have. Anything else (equality, ranges...) is not supported: the model
# refuses it, and a legacy row with another value is shown as "Needs manual review".
OPERATORS = {">=": "At least (minimum)", "<=": "At most (maximum)"}
# Kinds whose listed value may be a maximum ("at most 35 years old", "at most 2 years of work experience").
MAXIMUM_KINDS = ("age", "work")
LANGUAGE_TESTS = ("IELTS", "TOEFL", "PTE", "Cambridge", "Duolingo")
# Document categories a requirement can point at ("other" is too vague to check automatically).
DOCUMENT_CATEGORIES = tuple((key, label) for key, label in Document.CATEGORIES if key != "other")

CATEGORIES = {"academic": "Academic requirements", "language": "Language requirements",
              "degree": "Degree prerequisites", "nationality": "Nationality requirements",
              "financial": "Financial requirements", "documents": "Required documents",
              "other": "Other explicit conditions"}
KIND_CATEGORY = {"gpa": "academic", "english": "language", "qualification": "degree", "field": "degree",
                 "prerequisite": "degree", "nationality": "nationality", "financial": "financial",
                 "document": "documents", "portfolio": "documents", "research_proposal": "documents",
                 "work": "other", "research": "other", "age": "other", "other": "other"}
DOCUMENT_KINDS = ("document", "portfolio", "research_proposal")
# Kinds whose `description` holds a list (one entry per line).
LIST_KINDS = ("nationality", "field")


def _num(value):
    return f"{value:g}"


def split_entries(text):
    return [line.strip() for line in (text or "").replace(",", "\n").splitlines() if line.strip()]


class RequirementMixin:
    """Columns and display helpers shared by AdmissionRequirement and ScholarshipRequirement.
    Each model keeps its own kind, test, min_value, scale and description columns and its KINDS labels."""

    is_required = db.Column(db.Boolean, nullable=False, default=True, server_default=true())
    operator = db.Column(db.String(2), nullable=False, default=">=", server_default=">=")
    required_level = db.Column(db.String(20))
    min_section = db.Column(db.Float)
    document_category = db.Column(db.String(30))
    exemptions = db.Column(db.Text)
    source_label = db.Column(db.String(160))

    # -- Value checks: every write goes through these, whichever screen or script makes it ---------------
    @validates("kind")
    def _check_kind(self, _key, value):
        if value not in self.KINDS:
            raise ValueError(f"Unknown requirement kind: {value!r}")
        return value

    @validates("operator")
    def _check_operator(self, _key, value):
        value = value or ">="
        if value not in OPERATORS:
            raise ValueError(f"Unsupported comparison {value!r}: use one of {', '.join(OPERATORS)}")
        return value

    @validates("required_level")
    def _check_level(self, _key, value):
        if value and value not in REQUIRED_LEVELS:
            raise ValueError(f"Unknown previous degree level: {value!r}")
        return value or None

    @validates("document_category")
    def _check_document_category(self, _key, value):
        if value and value not in dict(DOCUMENT_CATEGORIES):
            raise ValueError(f"Unknown document category: {value!r}")
        return value or None

    @validates("test")
    def _check_test(self, _key, value):
        if value and value not in LANGUAGE_TESTS:
            raise ValueError(f"Unknown language test: {value!r}")
        return value or None

    @validates("min_value", "min_section", "scale")
    def _check_number(self, key, value):
        if value is None:
            return None
        number = float(value)
        if number < 0 or (key == "scale" and number == 0):
            raise ValueError(f"{key} must be {'positive' if key == 'scale' else 'zero or more'}")
        return number

    @property
    def kind_label(self):
        return self.KINDS.get(self.kind, self.kind)

    @property
    def category(self):
        return KIND_CATEGORY.get(self.kind, "other")

    @property
    def optional(self):
        return self.is_required is False

    @property
    def at_most(self):
        return self.operator == "<="

    @property
    def entry_list(self):
        """The listed entries (nationalities, fields) for list kinds."""
        return split_entries(self.description)

    @property
    def nationality_list(self):
        return self.entry_list

    @property
    def exemption_list(self):
        return split_entries(self.exemptions)

    @property
    def document_label(self):
        return Document.CATEGORY_LABELS.get(self.document_category) if self.document_category else None

    @property
    def listed(self):
        """Human-readable requirement, e.g. "IELTS 6.5", "At least 3 on a 4 scale"."""
        kind, minimum = self.kind, self.min_value
        if kind == "gpa" and minimum is not None:
            return f"At least {_num(minimum)}" + (f" on a {_num(self.scale)} scale" if self.scale else "")
        if kind == "english" and minimum is not None:
            text = f"{self.test or 'English test'} {_num(minimum)}"
            return text + (f", at least {_num(self.min_section)} in each section" if self.min_section is not None else "")
        if kind in ("work", "research") and minimum is not None:
            bound = "At most" if (kind == "work" and self.at_most) else "At least"
            return f"{bound} {_num(minimum)} year{'' if minimum == 1 else 's'}"
        if kind == "age" and minimum is not None:
            return f"{'At most' if self.at_most else 'At least'} {_num(minimum)} years old"
        if kind == "qualification" and self.required_level in REQUIRED_LEVELS:
            level = REQUIRED_LEVELS[self.required_level]
            return f"{level} · {self.description}" if self.description else level
        if kind in LIST_KINDS:
            return ", ".join(self.entry_list) or self.description or "See the official source"
        if kind == "document" and not self.description and self.document_label:
            return self.document_label
        return self.description or self.kind_label
