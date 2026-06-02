from __future__ import annotations

from app.models.schemas import EscalationRecord, EvidenceRecord


def flag_for_clinician(priority: str, reason: str, evidence: list[EvidenceRecord] | None = None) -> EscalationRecord:
    if priority not in {"routine", "urgent", "critical"}:
        priority = "routine"
    return EscalationRecord(priority=priority, reason=reason, evidence=evidence or [])  # type: ignore[arg-type]
