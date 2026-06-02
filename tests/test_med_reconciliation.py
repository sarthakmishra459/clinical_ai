from __future__ import annotations

from app.agents.med_reconciliation import reconcile_medications
from app.models.schemas import Medication
from app.models.state import PatientState


def test_reconcile_added_removed_modified() -> None:
    state = PatientState(
        patient_id="p",
        admission_medications=[Medication(name="Metformin", dose="500 mg", frequency="daily"), Medication(name="Aspirin", dose="81 mg")],
        discharge_medications=[Medication(name="Metformin", dose="1000 mg", frequency="daily"), Medication(name="Lisinopril", dose="10 mg")],
    )
    reconcile_medications(state)
    assert len(state.medication_reconciliation.added) == 1
    assert len(state.medication_reconciliation.removed) == 1
    assert len(state.medication_reconciliation.modified) == 1
