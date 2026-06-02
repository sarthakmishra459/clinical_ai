from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.schemas import (
    ConflictRecord,
    DischargeSummaryJSON,
    EscalationRecord,
    EvidenceRecord,
    Medication,
    MedicationReconciliationResult,
    PageExtraction,
    TraceStep,
)


class AgentDecision(BaseModel):
    action: str
    goal: str
    reasoning: str
    query: str | None = None


class PatientState(BaseModel):
    patient_id: str
    input_pdf: str | None = None
    document_name: str | None = None
    pages: list[PageExtraction] = Field(default_factory=list)
    demographics: dict[str, Any] = Field(default_factory=dict)
    admission_date: EvidenceRecord | None = None
    discharge_date: EvidenceRecord | None = None
    principal_diagnosis: EvidenceRecord | None = None
    secondary_diagnoses: list[EvidenceRecord] = Field(default_factory=list)
    hospital_course: EvidenceRecord | None = None
    procedures: list[EvidenceRecord] = Field(default_factory=list)
    allergies: list[EvidenceRecord] = Field(default_factory=list)
    admission_medications: list[Medication] = Field(default_factory=list)
    discharge_medications: list[Medication] = Field(default_factory=list)
    medication_reconciliation: MedicationReconciliationResult = Field(default_factory=MedicationReconciliationResult)
    follow_up: list[EvidenceRecord] = Field(default_factory=list)
    pending_results: list[EvidenceRecord] = Field(default_factory=list)
    discharge_condition: EvidenceRecord | None = None
    conflicts: list[ConflictRecord] = Field(default_factory=list)
    escalations: list[EscalationRecord] = Field(default_factory=list)
    evidence_store: list[EvidenceRecord] = Field(default_factory=list)
    trace: list[TraceStep] = Field(default_factory=list)
    steps: int = 0
    status: Literal["initialized", "running", "partial", "complete", "failed"] = "initialized"
    completion_score: float = 0.0
    next_decision: AgentDecision | None = None
    summary_json: DischargeSummaryJSON | None = None
    summary_report: str | None = None
    warnings: list[str] = Field(default_factory=list)
    tool_failures: list[dict[str, Any]] = Field(default_factory=list)
    completed_actions: list[str] = Field(default_factory=list)

    def evidence_by_field(self, field: str) -> list[EvidenceRecord]:
        return [item for item in self.evidence_store if item.field == field]
