from __future__ import annotations

from collections import defaultdict

from app.models.schemas import ConflictRecord, EvidenceRecord
from app.models.state import PatientState


CONFLICT_FIELDS = {"principal_diagnosis", "allergies", "discharge_date", "discharge_condition"}


def _norm(value: str) -> str:
    return value.strip().lower().replace("none known", "nka").replace("no known allergies", "nka")


def detect_conflicts(state: PatientState) -> PatientState:
    by_field: dict[str, list[EvidenceRecord]] = defaultdict(list)
    for evidence in state.evidence_store:
        if evidence.field in CONFLICT_FIELDS:
            by_field[evidence.field].append(evidence)
    conflicts: list[ConflictRecord] = []
    for field, records in by_field.items():
        unique = {}
        for record in records:
            unique.setdefault(_norm(record.value), record)
        if len(unique) > 1:
            conflicts.append(
                ConflictRecord(
                    field=field,
                    values=[record.value for record in unique.values()],
                    sources=list(unique.values()),
                    severity="high" if field in {"allergies", "discharge_date"} else "medium",
                    recommendation="Do not resolve automatically. Escalate for clinician review.",
                )
            )
    state.conflicts = conflicts
    return state
