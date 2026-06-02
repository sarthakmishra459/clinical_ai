from __future__ import annotations

from typing import Any

from app.models.schemas import DischargeSummaryJSON, EvidenceRecord
from app.models.state import PatientState

MISSING = "MISSING - CLINICIAN REVIEW REQUIRED"


def _field(record: EvidenceRecord | None) -> dict[str, Any]:
    if record is None:
        return {"value": MISSING, "evidence": []}
    return {"value": record.value, "evidence": [record.model_dump()]}


def _list(records: list[EvidenceRecord], pending_label: str | None = None) -> list[dict[str, Any]]:
    if not records and pending_label:
        return [{"value": pending_label, "evidence": []}]
    return [{"value": record.value, "evidence": [record.model_dump()]} for record in records]


def generate_summary(state: PatientState) -> PatientState:
    conflicts = [conflict.model_dump() for conflict in state.conflicts]
    escalations = [escalation.model_dump() for escalation in state.escalations]
    summary = DischargeSummaryJSON(
        patient_demographics=state.demographics or {"value": MISSING, "evidence": []},
        admission_date=_field(state.admission_date),
        discharge_date=_field(state.discharge_date),
        principal_diagnosis=_field(state.principal_diagnosis),
        secondary_diagnoses=_list(state.secondary_diagnoses),
        hospital_course=_field(state.hospital_course),
        procedures=_list(state.procedures),
        medications={
            "admission": [med.model_dump() for med in state.admission_medications],
            "discharge": [med.model_dump() for med in state.discharge_medications] or [{"value": MISSING, "evidence": []}],
        },
        medication_changes=state.medication_reconciliation.model_dump(),
        allergies=_list(state.allergies, MISSING),
        follow_up=_list(state.follow_up, MISSING),
        pending_results=_list(state.pending_results, "PENDING RESULT"),
        discharge_condition=_field(state.discharge_condition),
        conflicts=conflicts,
        escalations=escalations,
    )
    state.summary_json = summary
    state.summary_report = render_report(summary)
    state.status = "complete" if state.completion_score >= 0.85 and not state.conflicts else "partial"
    return state


def render_report(summary: DischargeSummaryJSON) -> str:
    data = summary.model_dump()
    lines = ["# DRAFT FOR CLINICIAN REVIEW ONLY", ""]
    sections = [
        ("Patient Demographics", data["patient_demographics"]),
        ("Admission Date", data["admission_date"]),
        ("Discharge Date", data["discharge_date"]),
        ("Principal Diagnosis", data["principal_diagnosis"]),
        ("Hospital Course", data["hospital_course"]),
        ("Discharge Condition", data["discharge_condition"]),
    ]
    for title, value in sections:
        lines.extend([f"## {title}", _format_value(value), ""])
    lines.extend(["## Allergies", *[_format_value(item) for item in data["allergies"]], ""])
    lines.extend(["## Medications", f"Admission: {len(data['medications']['admission'])} item(s)", f"Discharge: {len(data['medications']['discharge'])} item(s)", ""])
    lines.extend(["## Medication Changes", str(data["medication_changes"]), ""])
    lines.extend(["## Pending Results", *[_format_value(item) for item in data["pending_results"]], ""])
    lines.extend(["## Conflicts", *(str(item) for item in data["conflicts"] or ["None detected"]), ""])
    lines.extend(["## Escalations", *(f"{item['priority'].upper()}: {item['reason']}" for item in data["escalations"] or [{"priority": "routine", "reason": "None"}])])
    return "\n".join(lines)


def _format_value(item: Any) -> str:
    if isinstance(item, dict) and "value" in item:
        evidence = item.get("evidence") or []
        refs = ", ".join(f"{ev.get('source_document')} p.{ev.get('page')}" for ev in evidence if isinstance(ev, dict)) or "No supporting evidence"
        return f"{item['value']}\nEvidence: {refs}"
    return str(item)
