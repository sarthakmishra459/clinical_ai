from __future__ import annotations

from app.agents.conflict_detector import detect_conflicts
from app.models.schemas import EvidenceRecord
from app.models.state import PatientState


def ev(value: str, page: int) -> EvidenceRecord:
    return EvidenceRecord(id=f"e{page}", value=value, source_document="x.pdf", page=page, evidence_text=value, confidence="high", field="allergies")


def test_detects_allergy_conflict() -> None:
    state = PatientState(patient_id="p", evidence_store=[ev("Penicillin", 1), ev("No known allergies", 2)])
    detect_conflicts(state)
    assert len(state.conflicts) == 1
    assert state.conflicts[0].severity == "high"
