from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


Confidence = Literal["low", "medium", "high"]


class DocumentType(str, Enum):
    ADMISSION_RECORD = "admission_record"
    DISCHARGE_SUMMARY = "discharge_summary"
    DISCHARGE_CHECKLIST = "discharge_checklist"
    MEDICATION_RECORD = "medication_record"
    PROGRESS_NOTE = "progress_note"
    NURSING_NOTE = "nursing_note"
    LAB_REPORT = "lab_report"
    PROCEDURE_NOTE = "procedure_note"
    UNKNOWN = "unknown"


class EvidenceRecord(BaseModel):
    id: str
    value: str
    source_document: str
    page: int
    evidence_text: str
    confidence: Confidence = "medium"
    field: str | None = None
    document_type: DocumentType = DocumentType.UNKNOWN
    justification: str | None = None
    trust_score: float | None = None


class PageExtraction(BaseModel):
    page_number: int
    document_name: str
    text: str
    extraction_method: Literal["native", "ocr", "native+ocr", "failed", "ocr_skipped"]
    confidence: float = Field(ge=0, le=1)
    document_type: DocumentType = DocumentType.UNKNOWN


class Medication(BaseModel):
    name: str
    dose: str | None = None
    frequency: str | None = None
    duration: str | None = None
    route: str | None = None
    rationale: str | None = None
    evidence: list[EvidenceRecord] = Field(default_factory=list)


class MedicationChange(BaseModel):
    kind: Literal["added", "removed", "modified"]
    medication: str
    before: Medication | None = None
    after: Medication | None = None
    rationale: str | None = None
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    requires_review: bool = True


class MedicationReconciliationResult(BaseModel):
    added: list[MedicationChange] = Field(default_factory=list)
    removed: list[MedicationChange] = Field(default_factory=list)
    modified: list[MedicationChange] = Field(default_factory=list)
    unexplained: list[MedicationChange] = Field(default_factory=list)


class ConflictRecord(BaseModel):
    field: str
    values: list[str]
    sources: list[EvidenceRecord]
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    recommendation: str


class EscalationRecord(BaseModel):
    priority: Literal["routine", "urgent", "critical"]
    reason: str
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class DrugInteraction(BaseModel):
    severity: Literal["none", "low", "medium", "high", "critical"]
    interaction: str
    recommendation: str
    medications: list[str] = Field(default_factory=list)


class TraceStep(BaseModel):
    step: int
    goal: str
    reasoning: str
    selected_tool: str
    input: Any = None
    output: Any = None
    decision: str
    duration: float
    success: bool


class DischargeSummaryJSON(BaseModel):
    label: str = "DRAFT FOR CLINICIAN REVIEW ONLY"
    patient_demographics: dict[str, Any]
    admission_date: dict[str, Any]
    discharge_date: dict[str, Any]
    principal_diagnosis: dict[str, Any]
    secondary_diagnoses: list[dict[str, Any]]
    hospital_course: dict[str, Any]
    procedures: list[dict[str, Any]]
    medications: dict[str, Any]
    medication_changes: dict[str, Any]
    allergies: list[dict[str, Any]]
    follow_up: list[dict[str, Any]]
    pending_results: list[dict[str, Any]]
    discharge_condition: dict[str, Any]
    conflicts: list[dict[str, Any]]
    escalations: list[dict[str, Any]]


class ReviewerOutput(BaseModel):
    draft: dict[str, Any]
    edited_draft: dict[str, Any]
    change_log: list[dict[str, str]]


class EvaluationMetrics(BaseModel):
    reward: float
    edit_distance: float
    section_accuracy: float
    conflict_accuracy: float
    evidence_coverage: float
    completeness: float
