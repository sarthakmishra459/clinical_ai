from __future__ import annotations

from app.models.schemas import Medication, MedicationChange, MedicationReconciliationResult
from app.models.state import PatientState


def _key(med: Medication) -> str:
    return med.name.strip().lower()


def reconcile_medications(state: PatientState) -> PatientState:
    admission = {_key(med): med for med in state.admission_medications}
    discharge = {_key(med): med for med in state.discharge_medications}
    result = MedicationReconciliationResult()
    for name, after in discharge.items():
        if name not in admission:
            change = MedicationChange(kind="added", medication=after.name, after=after, evidence=after.evidence, requires_review=after.rationale is None)
            result.added.append(change)
            if change.requires_review:
                result.unexplained.append(change)
        else:
            before = admission[name]
            if (before.dose, before.frequency, before.duration) != (after.dose, after.frequency, after.duration):
                evidence = before.evidence + after.evidence
                change = MedicationChange(kind="modified", medication=after.name, before=before, after=after, evidence=evidence, requires_review=after.rationale is None)
                result.modified.append(change)
                if change.requires_review:
                    result.unexplained.append(change)
    for name, before in admission.items():
        if name not in discharge:
            change = MedicationChange(kind="removed", medication=before.name, before=before, evidence=before.evidence, requires_review=True)
            result.removed.append(change)
            result.unexplained.append(change)
    state.medication_reconciliation = result
    return state
