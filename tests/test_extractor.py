from __future__ import annotations
import json
import os
from pathlib import Path
from app.models.schemas import DocumentType, PageExtraction, EvidenceRecord, Medication
from app.models.state import PatientState
from app.services.gemini_service import GeminiService
from app.agents.document_classifier import DocumentClassifierAgent, parse_json_object
from app.agents.clinical_extractor import (
    ClinicalEvidenceExtractorAgent,
    is_template_pollution,
    calculate_confidence,
    parse_json_array,
    check_keyword_match
)
from app.agents.extractor import extract_clinical_facts, generate_debug_files
from app.tools.pdf_tool import normalize_date_to_iso


class MockGemini:
    def __init__(self, api_key: str | None = "present", response_text: str = ""):
        self.api_key = api_key
        self.response_text = response_text

    def generate(self, prompt: str) -> str:
        if "LLM_UNAVAILABLE" in (self.api_key or ""):
            raise Exception("LLM connection failed")
        return self.response_text


def test_parse_json_object() -> None:
    assert parse_json_object("") == {}
    assert parse_json_object("```json\n{\"a\": 1}\n```") == {"a": 1}
    assert parse_json_object("random text {\"a\": 1} more text") == {"a": 1}
    assert parse_json_object("invalid json") == {}


def test_parse_json_array() -> None:
    assert parse_json_array("") == []
    assert parse_json_array("```json\n[1, 2]\n```") == [1, 2]
    assert parse_json_array("random text [1, 2] more text") == [1, 2]
    assert parse_json_array("invalid json") == []


def test_document_classifier_agent_fallback() -> None:
    # No API Key fallback
    classifier = DocumentClassifierAgent(MockGemini(api_key=None))
    pages = [
        PageExtraction(page_number=1, document_name="doc.pdf", text="admission note chief complaint", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=2, document_name="doc.pdf", text="discharge summary final diagnosis", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=3, document_name="doc.pdf", text="progress note SOAP plan", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=4, document_name="doc.pdf", text="nursing flowsheets vitals record", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=5, document_name="doc.pdf", text="medication record MAR list", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=6, document_name="doc.pdf", text="lab results chemistry culture", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=7, document_name="doc.pdf", text="procedure note operative report", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=8, document_name="doc.pdf", text="unknown format page content", extraction_method="native", confidence=0.95),
    ]
    types = classifier.classify_pages(pages)
    assert types[0] == DocumentType.ADMISSION_RECORD
    assert types[1] == DocumentType.DISCHARGE_SUMMARY
    assert types[2] == DocumentType.PROGRESS_NOTE
    assert types[3] == DocumentType.NURSING_NOTE
    assert types[4] == DocumentType.MEDICATION_RECORD
    assert types[5] == DocumentType.LAB_REPORT
    assert types[6] == DocumentType.PROCEDURE_NOTE
    assert types[7] == DocumentType.UNKNOWN


def test_document_classifier_agent_llm() -> None:
    gemini = MockGemini(api_key="valid-key", response_text='{"1": "admission_record", "2": "progress_note"}')
    classifier = DocumentClassifierAgent(gemini)
    pages = [
        PageExtraction(page_number=1, document_name="doc.pdf", text="page 1", extraction_method="native", confidence=0.95),
        PageExtraction(page_number=2, document_name="doc.pdf", text="page 2", extraction_method="native", confidence=0.95),
    ]
    types = classifier.classify_pages(pages)
    assert types[0] == DocumentType.ADMISSION_RECORD
    assert types[1] == DocumentType.PROGRESS_NOTE


def test_is_template_pollution() -> None:
    assert is_template_pollution("Pink / Pale / Moist / Dry") is True
    assert is_template_pollution("Warm / Dry / Cool / Clammy") is True
    assert is_template_pollution("Yes / No") is True
    assert is_template_pollution("____") is True
    assert is_template_pollution("  ") is True
    assert is_template_pollution("Normal Patient Value") is False


def test_check_keyword_match() -> None:
    assert check_keyword_match("patient_id", "pt-12345") == 1.0
    assert check_keyword_match("patient_id", "pt_123_abc") == 0.5
    assert check_keyword_match("admission_date", "2026-05-12") == 1.0
    assert check_keyword_match("admission_date", "No date mentioned") == 0.1
    assert check_keyword_match("discharge_medications", "Metformin 500mg daily") == 1.0
    assert check_keyword_match("discharge_medications", "Normal aspirin") == 0.4
    assert check_keyword_match("other", "Some value") == 0.8


def test_calculate_confidence() -> None:
    assert calculate_confidence("admission_date", "2026-05-12", DocumentType.ADMISSION_RECORD, "high") == "high"
    assert calculate_confidence("admission_date", "2026-05-12", DocumentType.UNKNOWN, "low") == "medium"
    assert calculate_confidence("principal_diagnosis", "UTI", DocumentType.DISCHARGE_SUMMARY, "medium") in ["medium", "high"]


def test_clinical_evidence_extractor_agent_select_pages() -> None:
    extractor = ClinicalEvidenceExtractorAgent()
    pages = [
        PageExtraction(page_number=1, document_name="doc.pdf", text="p1", extraction_method="native", confidence=0.95, document_type=DocumentType.ADMISSION_RECORD),
        PageExtraction(page_number=2, document_name="doc.pdf", text="p2", extraction_method="native", confidence=0.95, document_type=DocumentType.PROGRESS_NOTE),
        PageExtraction(page_number=3, document_name="doc.pdf", text="p3", extraction_method="native", confidence=0.95, document_type=DocumentType.NURSING_NOTE),
        PageExtraction(page_number=4, document_name="doc.pdf", text="p4", extraction_method="native", confidence=0.95, document_type=DocumentType.LAB_REPORT),
        PageExtraction(page_number=5, document_name="doc.pdf", text="p5", extraction_method="native", confidence=0.95, document_type=DocumentType.UNKNOWN),
    ]
    selected = extractor.select_pages_for_extraction(pages)
    assert len(selected) == 5
    assert selected[0].document_type == DocumentType.ADMISSION_RECORD


def test_clinical_evidence_extractor_agent_extract_evidence() -> None:
    resp = """
    [
        {"field": "patient_id", "value": "patient-123", "page_number": 1, "evidence_text": "Patient ID: patient-123", "confidence": "high"},
        {"field": "admission_date", "value": "01/02/2026", "page_number": 1, "evidence_text": "Admission Date: 01/02/2026", "confidence": "high"},
        {"field": "principal_diagnosis", "value": "Urinary Tract Infection", "page_number": 1, "evidence_text": "Principal Diagnosis: Urinary Tract Infection", "confidence": "high"}
    ]
    """
    gemini = MockGemini(api_key="valid-key", response_text=resp)
    extractor = ClinicalEvidenceExtractorAgent(gemini)
    pages = [
        PageExtraction(page_number=1, document_name="doc.pdf", text="Patient ID: patient-123. Admission Date: 01/02/2026. Principal Diagnosis: Urinary Tract Infection", extraction_method="native", confidence=0.95, document_type=DocumentType.ADMISSION_RECORD)
    ]
    records = extractor.extract_evidence(pages)
    assert len(records) == 3
    assert records[0].field == "patient_id"
    assert records[0].value == "patient-123"
    assert records[1].value == "2026-01-02"  # ISO normalized


def test_clinical_evidence_extractor_agent_extract_medications() -> None:
    resp = """
    [
        {"name": "Metformin", "dose": "500 mg", "frequency": "twice daily", "route": "oral", "type": "admission", "page_number": 1, "evidence_text": "Metformin 500 mg twice daily", "confidence": "high"},
        {"name": "Nitrofurantoin", "dose": "100 mg", "frequency": "bid", "route": "oral", "type": "discharge", "page_number": 1, "evidence_text": "Nitrofurantoin 100 mg bid", "confidence": "medium"}
    ]
    """
    gemini = MockGemini(api_key="valid-key", response_text=resp)
    extractor = ClinicalEvidenceExtractorAgent(gemini)
    pages = [
        PageExtraction(page_number=1, document_name="doc.pdf", text="Metformin 500 mg twice daily. Nitrofurantoin 100 mg bid", extraction_method="native", confidence=0.95, document_type=DocumentType.ADMISSION_RECORD)
    ]
    meds = extractor.extract_medications(pages)
    assert len(meds) == 2
    assert meds[0]["name"] == "Metformin"
    assert meds[0]["type"] == "admission"
    assert meds[1]["name"] == "Nitrofurantoin"
    assert meds[1]["type"] == "discharge"


def test_extract_clinical_facts_llm(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "mock-api-key")
    
    resp_facts = """
    [
        {"field": "age", "value": "45", "page_number": 1, "evidence_text": "Age: 45", "confidence": "high"},
        {"field": "admission_date", "value": "01/02/2026", "page_number": 1, "evidence_text": "Admission Date: 01/02/2026", "confidence": "high"}
    ]
    """
    resp_meds = """
    [
        {"name": "Metformin", "dose": "500 mg", "frequency": "twice daily", "route": "oral", "type": "admission", "page_number": 1, "evidence_text": "Metformin 500 mg twice daily", "confidence": "high"}
    ]
    """
    
    # We will mock GeminiService.generate to return custom responses based on the prompt content
    def mock_generate(self, prompt: str) -> str:
        if "medication" in prompt.lower():
            return resp_meds
        return resp_facts
        
    monkeypatch.setattr(GeminiService, "generate", mock_generate)
    
    state = PatientState(patient_id="test_patient", document_name="patient.pdf")
    state.pages = [
        PageExtraction(page_number=1, document_name="patient.pdf", text="Age: 45. Admission Date: 01/02/2026. Metformin 500 mg twice daily", extraction_method="native", confidence=0.95, document_type=DocumentType.ADMISSION_RECORD)
    ]
    
    updated_state = extract_clinical_facts(state)
    assert updated_state.demographics["age"]["value"] == "45"
    assert updated_state.admission_date is not None
    assert updated_state.admission_date.value == "2026-01-02"
    assert len(updated_state.admission_medications) == 1
    assert updated_state.admission_medications[0].name == "Metformin"


def test_generate_debug_files(tmp_path, monkeypatch) -> None:
    # Change CWD or mock output path so it writes inside tmp_path
    monkeypatch.chdir(tmp_path)
    
    state = PatientState(patient_id="debug_test", document_name="patient.pdf")
    state.pages = [
        PageExtraction(page_number=1, document_name="patient.pdf", text="demo", extraction_method="native", confidence=0.95, document_type=DocumentType.ADMISSION_RECORD)
    ]
    ev = EvidenceRecord(
        id="ev1",
        value="Jane Doe",
        source_document="patient.pdf",
        page=1,
        evidence_text="Patient Name: Jane Doe",
        confidence="high",
        field="patient_id",
        document_type=DocumentType.ADMISSION_RECORD
    )
    state.evidence_store.append(ev)
    
    generate_debug_files(state)
    
    p_classification = tmp_path / "outputs/debug/page_classification.json"
    p_evidence = tmp_path / "outputs/debug/extracted_evidence.json"
    p_summary = tmp_path / "outputs/debug/extraction_summary.json"
    
    assert p_classification.exists()
    assert p_evidence.exists()
    assert p_summary.exists()
    
    classification_data = json.loads(p_classification.read_text(encoding="utf-8"))
    assert classification_data["summary"]["admission_record"] == 1
    
    evidence_data = json.loads(p_evidence.read_text(encoding="utf-8"))
    assert len(evidence_data) == 1
    assert evidence_data[0]["value"] == "Jane Doe"
    
    summary_data = json.loads(p_summary.read_text(encoding="utf-8"))
    assert summary_data["evidence_count_by_field"]["patient_id"] == 1
    assert "admission_date" in summary_data["extraction_failures"]["missing_fields"]


def test_normalize_date_to_iso() -> None:
    assert normalize_date_to_iso("01/02/2026") == "2026-01-02"
    assert normalize_date_to_iso("Date of Admission: 12-05-2025") == "2025-12-05"
    assert normalize_date_to_iso("January 15, 2026") == "2026-01-15"
    assert normalize_date_to_iso("invalid-date") == "invalid-date"





def test_diagnosis_ranking(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    state = PatientState(patient_id="ranking_test")
    
    # Page 1: nursing assessment (disallowed)
    p1 = PageExtraction(page_number=1, document_name="doc.pdf", text="nursing assessment intake/output chart UTI", extraction_method="native", confidence=0.95, document_type=DocumentType.NURSING_NOTE)
    # Page 2: case record (allowed)
    p2 = PageExtraction(page_number=2, document_name="doc.pdf", text="CASE RECORD / ADMISSION RECORD: Urinary Tract Infection", extraction_method="native", confidence=0.95, document_type=DocumentType.ADMISSION_RECORD)
    # Page 3: progress note (disallowed)
    p3 = PageExtraction(page_number=3, document_name="doc.pdf", text="progress note UTI", extraction_method="native", confidence=0.95, document_type=DocumentType.PROGRESS_NOTE)
    
    state.pages = [p1, p2, p3]
    
    ev1 = EvidenceRecord(id="dx1", value="UTI", source_document="doc.pdf", page=1, evidence_text="nursing assessment UTI", confidence="high", field="principal_diagnosis", document_type=DocumentType.NURSING_NOTE, justification="nursing note entry")
    ev2 = EvidenceRecord(id="dx2", value="Urinary Tract Infection", source_document="doc.pdf", page=2, evidence_text="Urinary Tract Infection", confidence="high", field="principal_diagnosis", document_type=DocumentType.ADMISSION_RECORD, justification="Physician case record admission note")
    ev3 = EvidenceRecord(id="dx3", value="UTI", source_document="doc.pdf", page=3, evidence_text="progress note UTI", confidence="high", field="principal_diagnosis", document_type=DocumentType.PROGRESS_NOTE, justification="Progress note assessment")
    ev4 = EvidenceRecord(id="dx4", value="Regex UTI", source_document="doc.pdf", page=2, evidence_text="Urinary Tract Infection", confidence="high", field="principal_diagnosis", document_type=DocumentType.ADMISSION_RECORD, justification=None)
    
    state.evidence_store.extend([ev1, ev2, ev3, ev4])
    
    extract_clinical_facts(state)
    
    assert state.principal_diagnosis is not None
    assert state.principal_diagnosis.value == "Urinary Tract Infection"
    assert state.principal_diagnosis.justification == "Physician case record admission note"
    assert state.principal_diagnosis.trust_score is not None
    assert state.principal_diagnosis.trust_score >= 0.4
    
    ranking_file = tmp_path / "outputs/debug/diagnosis_ranking.json"
    assert ranking_file.exists()
    ranking_data = json.loads(ranking_file.read_text(encoding="utf-8"))
    assert len(ranking_data) == 4
    
    # UTI from page 1 rejected as nursing assessment
    assert ranking_data[0]["status"] == "rejected"
    assert "nursing assessment" in ranking_data[0]["reason"]
    
    # Urinary Tract Infection accepted
    assert ranking_data[1]["status"] == "accepted"
    
    # Regex UTI should have a trust score of 0.0 because it has no justification
    assert ranking_data[3]["trust_score"] == 0.0
