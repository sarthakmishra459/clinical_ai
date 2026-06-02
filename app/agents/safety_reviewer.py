from __future__ import annotations

from app.models.state import PatientState
from app.tools.escalation_tool import flag_for_clinician


REQUIRED_FIELDS = [
    "admission_date",
    "discharge_date",
    "principal_diagnosis",
    "hospital_course",
    "allergies",
    "discharge_medications",
    "follow_up",
    "discharge_condition",
]


def safety_review(state: PatientState) -> PatientState:
    missing: list[str] = []
    failed_pages = [page for page in state.pages if page.extraction_method in {"failed", "ocr_skipped"}]
    if state.admission_date is None:
        missing.append("admission_date")
    if state.discharge_date is None:
        missing.append("discharge_date")
    if state.principal_diagnosis is None:
        missing.append("principal_diagnosis")
    if state.hospital_course is None:
        missing.append("hospital_course")
    if not state.allergies:
        missing.append("allergies")
    if not state.discharge_medications:
        missing.append("discharge_medications")
    if not state.follow_up:
        missing.append("follow_up")
    if state.discharge_condition is None:
        missing.append("discharge_condition")
    for field in missing:
        state.escalations.append(flag_for_clinician("routine", f"Missing or unsupported field: {field}", []))
    if failed_pages:
        page_numbers = ", ".join(str(page.page_number) for page in failed_pages[:20])
        suffix = "..." if len(failed_pages) > 20 else ""
        state.escalations.append(flag_for_clinician("urgent", f"OCR skipped or failed for {len(failed_pages)} page(s): {page_numbers}{suffix}", []))
    for conflict in state.conflicts:
        state.escalations.append(flag_for_clinician("urgent", f"CONFLICT DETECTED in {conflict.field}: {', '.join(conflict.values)}", conflict.sources))
    for change in state.medication_reconciliation.unexplained:
        state.escalations.append(flag_for_clinician("urgent", f"Unexplained medication {change.kind}: {change.medication}", change.evidence))
    completed = len(REQUIRED_FIELDS) - len(set(missing))
    state.completion_score = max(0.0, min(1.0, completed / len(REQUIRED_FIELDS)))
    return state
