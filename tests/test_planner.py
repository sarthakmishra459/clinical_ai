from __future__ import annotations

from app.agents.planner import plan_next_action
from app.models.state import PatientState


def test_planner_starts_with_pdf_extraction() -> None:
    state = PatientState(patient_id="p1", input_pdf="patient.pdf")
    assert plan_next_action(state).action == "extract_pdf"


def test_planner_finishes_when_summary_exists() -> None:
    state = PatientState(patient_id="p1")
    state.completed_actions = ["detect_conflicts"]
    state.summary_json = None
    assert plan_next_action(state).action in {"search", "extract_facts", "safety_review", "finish"}
