from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.models.schemas import ReviewerOutput


def simulate_doctor_review(draft: dict[str, Any]) -> ReviewerOutput:
    edited = deepcopy(draft)
    changes: list[dict[str, str]] = []

    def replace_missing(section: str, value: str) -> None:
        current = edited.get(section)
        if current and "MISSING" in str(current):
            edited[section] = {"value": value, "evidence": current.get("evidence", []) if isinstance(current, dict) else []}
            changes.append({"mistake": f"missing_{section}", "correction": f"Surface {section} explicitly and search more evidence before generation."})

    replace_missing("allergies", "CLINICIAN EDIT: allergies documented during review")
    replace_missing("hospital_course", "CLINICIAN EDIT: hospital course expanded")
    if not edited.get("pending_results"):
        edited["pending_results"] = [{"value": "CLINICIAN EDIT: pending labs reviewed", "evidence": []}]
        changes.append({"mistake": "missing_pending_results", "correction": "Always search lab sections for pending or preliminary results."})
    med_changes = edited.get("medication_changes", {})
    if isinstance(med_changes, dict) and med_changes.get("unexplained"):
        changes.append({"mistake": "unexplained_medication_change", "correction": "Escalate unexplained medication changes prominently."})
    return ReviewerOutput(draft=draft, edited_draft=edited, change_log=changes)
