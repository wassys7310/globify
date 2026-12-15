"""The 12-step study abroad roadmap.

Shared by the public homepage (overview) and the student roadmap (Phase 3), where
each step's completion is stored in RoadmapProgress by ``key``.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class RoadmapStep:
    key: str
    title: str
    summary: str


ROADMAP_STEPS = (
    RoadmapStep("profile", "Build your profile", "Record your education, grades, test scores, budget and goals."),
    RoadmapStep("destinations", "Explore destinations", "Compare countries by language, degree options and cost of living."),
    RoadmapStep("shortlist", "Shortlist programs", "Save programs that match your background and interests."),
    RoadmapStep("requirements", "Check requirements", "Confirm entry, language and document requirements on official pages."),
    RoadmapStep("tests", "Plan language tests", "Book an English or local-language test early enough to meet deadlines."),
    RoadmapStep("scholarships", "Research scholarships", "Look for funding from governments, universities and foundations."),
    RoadmapStep("documents", "Prepare documents", "Gather transcripts, CV, statement of purpose and recommendation letters."),
    RoadmapStep("apply", "Submit applications", "Apply through each university's official portal before its deadline."),
    RoadmapStep("decisions", "Track decisions", "Follow each application and respond to interviews or requests."),
    RoadmapStep("offer", "Accept an offer", "Compare offers, then confirm your place and any deposit."),
    RoadmapStep("visa", "Apply for your visa", "Follow the official immigration guidance for your destination."),
    RoadmapStep("departure", "Prepare to depart", "Arrange accommodation, insurance, travel and arrival registration."),
)

ROADMAP_KEYS = tuple(step.key for step in ROADMAP_STEPS)
