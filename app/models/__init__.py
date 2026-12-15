"""All SQLAlchemy models. Importing this package registers every table."""
from sqlalchemy import event

from .base import DEMO_DATA_LABEL, utcnow
from .user import ExpertProfile, Role, User
from .student import RoadmapProgress, StudentNote, StudentProfile
from .country import LINK_CATEGORIES, Country, CountryInfo
from .university import AdmissionRequirement, ProgramDeadline, University, UniversityInfo
from .program import DegreeLevel, Program, ProgramInfo
from .scholarship import Scholarship, ScholarshipBenefit, ScholarshipDeadline, ScholarshipRequirement, ScholarshipStatus
from .application import Application, ApplicationStatus
from .document import Document, DocumentStatus
from .deadline import DEADLINE_KINDS, DeadlineStatus, ReminderLog, UniversityDeadline, forget_reminders
from .task import Task, TaskPriority, TaskStatus
from .appointment import Appointment, AppointmentStatus
from .message import Message
from .notification import Notification, NotificationCategory
from .content import FAQ, Article
from .shortlist import ShortlistItem
from .audit import AuditLog
from .contact import ContactMessage, ContactStatus
from .setting import SiteSetting
from .search_stat import SearchStat
from .budget import BudgetPlan, CostFigure, ExchangeRate, ScholarshipAward
from .visa import (VisaCase, VisaCaseDocument, VisaCaseEvent, VisaCategory, VisaDocumentRule, VisaFinancialRule,
                   VisaNationality, VisaPracticeAnswer, VisaQuestion, VisaRoute, VisaRule, VisaStatus)
from .arrival import (ArrivalAirport, ArrivalChecklist, ArrivalChecklistItem, ArrivalContact, ArrivalFlight,
                      ArrivalGuide, ArrivalLink, ArrivalPlan, ArrivalStay, ArrivalTask)

for _model, _source in ((ProgramDeadline, "program"), (UniversityDeadline, "university"), (Task, "task"),
                        (ScholarshipDeadline, "scholarship"), (Application, "target"), (VisaCase, "visa_submit"),
                        (VisaCase, "visa_papers"), (VisaCase, "visa_appointment"), (VisaCase, "visa_arrival"),
                        (VisaCaseDocument, "visa_expiry"), (ArrivalPlan, "arrival_date"),
                        (ArrivalTask, "arrival_task")):
    event.listen(_model, "after_delete", forget_reminders(_source))

__all__ = [
    "DEMO_DATA_LABEL", "utcnow", "Role", "User", "ExpertProfile", "StudentProfile", "StudentNote",
    "RoadmapProgress", "Country", "CountryInfo", "LINK_CATEGORIES", "University", "UniversityInfo", "AdmissionRequirement", "ProgramDeadline", "Program", "ProgramInfo", "DegreeLevel", "Scholarship", "ScholarshipBenefit", "ScholarshipDeadline", "ScholarshipRequirement",
    "ScholarshipStatus", "Application", "ApplicationStatus", "Document", "DocumentStatus", "Task",
    "TaskStatus", "TaskPriority", "Appointment", "AppointmentStatus", "Message", "Notification",
    "NotificationCategory", "Article", "FAQ", "ShortlistItem", "AuditLog",
    "ContactMessage", "ContactStatus", "SiteSetting", "SearchStat",
    "DEADLINE_KINDS", "DeadlineStatus", "ReminderLog", "UniversityDeadline",
    "BudgetPlan", "CostFigure", "ExchangeRate", "ScholarshipAward",
    "VisaCase", "VisaCaseDocument", "VisaCaseEvent", "VisaCategory", "VisaDocumentRule", "VisaFinancialRule",
    "VisaNationality", "VisaPracticeAnswer", "VisaQuestion", "VisaRoute", "VisaRule", "VisaStatus",
    "ArrivalAirport", "ArrivalChecklist", "ArrivalChecklistItem", "ArrivalContact", "ArrivalFlight", "ArrivalGuide",
    "ArrivalLink", "ArrivalPlan", "ArrivalStay", "ArrivalTask",
]
