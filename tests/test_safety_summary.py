from __future__ import annotations

from app.agents.safety_reviewer import safety_review
from app.agents.summary_generator import MISSING, generate_summary
from app.models.state import PatientState


def test_safety_review_marks_missing_and_summary_never_fabricates() -> None:
    state = PatientState(patient_id="p")
    safety_review(state)
    generate_summary(state)
    assert state.escalations
    assert state.summary_json is not None
    assert state.summary_json.principal_diagnosis["value"] == MISSING
    assert state.summary_json.label == "DRAFT FOR CLINICIAN REVIEW ONLY"
