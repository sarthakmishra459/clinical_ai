from __future__ import annotations
import json
import re
from datetime import datetime
from app.models.schemas import EvidenceRecord, Medication, DocumentType, PageExtraction
from app.services.gemini_service import GeminiService
from app.tools.pdf_tool import make_evidence, normalize_date_to_iso, simple_fact_extract


GENERAL_EXTRACTION_PROMPT = """You are a clinical information extraction agent.
Extract evidence-backed records from the patient's medical records for the following fields:
{fields_list}

Below are the medical record pages (with page numbers):
{pages_text}

Rules:
1. ONLY extract information that is explicitly stated in the text. Do not make up or assume any values.
2. For each extracted value, you must provide:
   - "field": the target field name (must be one of: {fields_list_str})
   - "value": the extracted value (for date fields, normalize to ISO format YYYY-MM-DD if possible)
   - "page_number": the page number where this information was found
   - "evidence_text": the exact sentence or line of text from the record showing this value
   - "confidence": your confidence in this extraction ("low", "medium", or "high")
   - "justification": For "principal_diagnosis" and "secondary_diagnosis", you MUST justify the selection by explaining why it represents a valid diagnosis candidate, explicitly referring to: (a) the document type of the page, (b) the section type where it was found, and (c) the strength of the evidence (e.g. direct physician statement). For other fields, provide a brief justification or null.
3. Prevent template pollution: Do not extract text from blank checklists, template options, or empty forms (e.g., "Pink / Pale / Moist / Dry", "yes/no" check boxes, etc.) unless a specific option has been explicitly selected or checked, or a specific patient value has been written.
4. For diagnoses, search for patterns indicating a diagnosis (e.g., "Diagnosis", "Final Diagnosis", "Discharge Diagnosis", "Impression", "Assessment", "Clinical Diagnosis").

Respond with a valid JSON array of objects with the keys: "field", "value", "page_number", "evidence_text", "confidence", "justification".
Do not return any other text, prefix or markdown code blocks. If no facts are found for any fields, return an empty array []."""


MEDICATION_EXTRACTION_PROMPT = """You are a clinical medication extraction agent.
Extract structured medication records from the patient's medical records for:
- admission_medications (medications the patient was taking prior to or at admission)
- discharge_medications (medications prescribed at discharge)

Below are the medical record pages (with page numbers):
{pages_text}

Rules:
1. ONLY extract medications explicitly mentioned in the text.
2. For each medication, extract:
   - "name": the medication name
   - "dose": dose (e.g., "500 mg", "5 ml", "10 units"), or null if not found
   - "frequency": frequency (e.g., "daily", "twice daily", "bid", "qhs", "once daily"), or null if not found
   - "route": route (e.g., "oral", "IV", "subcutaneous"), or null if not found
   - "type": whether it is "admission" or "discharge"
   - "page_number": the page number where this medication was found
   - "evidence_text": the exact line of text from the record
   - "confidence": your confidence in this extraction ("low", "medium", or "high")
3. Do not include template headings or blank medication forms as medications.

Respond with a valid JSON array of objects with the keys: "name", "dose", "frequency", "route", "type", "page_number", "evidence_text", "confidence".
Do not return any other text, prefix or markdown code blocks. If no medications are found, return an empty array []."""


def parse_json_array(text: str) -> list:
    text = text.strip()
    if not text:
        return []
    match = re.search(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL)
    if match:
        text = match.group(1)
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
    except Exception:
        pass
    try:
        start_idx = text.find('[')
        end_idx = text.rfind(']')
        if start_idx != -1 and end_idx != -1:
            data = json.loads(text[start_idx:end_idx+1])
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []


def is_template_pollution(value: str) -> bool:
    val_lower = value.lower()
    template_patterns = [
        r"pink\s*/\s*pale\s*/\s*moist\s*/\s*dry",
        r"warm\s*/\s*dry\s*/\s*cool\s*/\s*clammy",
        r"yes\s*/\s*no",
        r"alert\s*/\s*oriented\s*/\s*confused",
        r"nausea\s*/\s*vomiting\s*/\s*diarrhea",
        r"male\s*/\s*female",
    ]
    for pattern in template_patterns:
        if re.search(pattern, val_lower):
            return True
    if re.match(r'^[\s_,\-\/\\()]*$', value):
        return True
    return False


def check_keyword_match(field: str, value: str) -> float:
    val_lower = value.lower()
    if field in ["patient_id"]:
        if re.match(r'^[a-za-z0-9\-]+$', val_lower):
            return 1.0
        return 0.5
    elif field in ["admission_date", "discharge_date"]:
        if re.search(r'\d', val_lower):
            return 1.0
        return 0.1
    elif field in ["admission_medication", "discharge_medication", "admission_medications", "discharge_medications"]:
        if any(char.isdigit() for char in val_lower) or any(w in val_lower for w in ["mg", "mcg", "g", "ml", "tablet", "cap", "daily", "bid", "tid", "qid", "once"]):
            return 1.0
        return 0.4
    return 0.8


def calculate_confidence(field: str, value: str, doc_type: DocumentType, llm_conf: str) -> str:
    # 1. Structured section match
    section_score = 0.5
    if field in ["admission_date", "admission_medication", "admission_medications"]:
        if doc_type in [DocumentType.ADMISSION_RECORD, DocumentType.DISCHARGE_SUMMARY, DocumentType.DISCHARGE_CHECKLIST]:
            section_score = 1.0
    elif field in ["discharge_date", "discharge_condition", "hospital_course"]:
        if doc_type in [DocumentType.DISCHARGE_SUMMARY, DocumentType.DISCHARGE_CHECKLIST]:
            section_score = 1.0
    elif field in ["admission_medication", "discharge_medication", "admission_medications", "discharge_medications"]:
        if doc_type == DocumentType.MEDICATION_RECORD:
            section_score = 1.0
    elif field in ["pending_result", "pending_results"]:
        if doc_type == DocumentType.LAB_REPORT:
            section_score = 1.0

    # 2. Keyword match
    keyword_score = check_keyword_match(field, value)

    # 3. LLM confidence translation
    llm_score = 0.5
    if llm_conf.lower() == "high":
        llm_score = 1.0
    elif llm_conf.lower() == "low":
        llm_score = 0.2

    avg = (section_score + keyword_score + llm_score) / 3.0
    if avg >= 0.8:
        return "high"
    elif avg >= 0.4:
        return "medium"
    else:
        return "low"


class ClinicalEvidenceExtractorAgent:
    def __init__(self, gemini_service: GeminiService | None = None):
        self.llm = gemini_service or GeminiService()

    def select_pages_for_extraction(self, pages: list[PageExtraction]) -> list[PageExtraction]:
        selected = []
        always_include = {
            DocumentType.ADMISSION_RECORD,
            DocumentType.DISCHARGE_SUMMARY,
            DocumentType.DISCHARGE_CHECKLIST,
            DocumentType.MEDICATION_RECORD,
            DocumentType.LAB_REPORT,
            DocumentType.PROCEDURE_NOTE,
        }
        for p in pages:
            if p.document_type in always_include:
                selected.append(p)
        progress_count = 0
        for p in pages:
            if p.document_type == DocumentType.PROGRESS_NOTE:
                progress_count += 1
                if progress_count <= 5:
                    selected.append(p)
        other_count = 0
        for p in pages:
            if p.document_type in [DocumentType.NURSING_NOTE, DocumentType.UNKNOWN]:
                other_count += 1
                if other_count <= 5:
                    selected.append(p)
        seen = set()
        unique_selected = []
        for p in selected:
            if p.page_number not in seen:
                seen.add(p.page_number)
                unique_selected.append(p)
        selected = sorted(unique_selected, key=lambda p: p.page_number)
        return selected

    def extract_evidence(self, pages: list[PageExtraction]) -> list[EvidenceRecord]:
        target_fields = [
            "patient_id", "age", "gender", "admission_date", "discharge_date",
            "principal_diagnosis", "secondary_diagnosis", "hospital_course",
            "procedure", "allergy", "follow_up", "pending_result", "discharge_condition"
        ]
        
        selected_pages = self.select_pages_for_extraction(pages)
        if not selected_pages:
            return []

        # Batch pages (groups of 5)
        evidence_records = []
        for idx in range(0, len(selected_pages), 5):
            batch = selected_pages[idx:idx+5]
            pages_text = ""
            for p in batch:
                pages_text += f"\n--- Page {p.page_number} (Type: {p.document_type.value}) ---\n{p.text}\n"

            prompt = GENERAL_EXTRACTION_PROMPT.format(
                fields_list=", ".join(target_fields),
                fields_list_str=", ".join(f'"{f}"' for f in target_fields),
                pages_text=pages_text
            )

            try:
                response = self.llm.generate(prompt)
                facts = parse_json_array(response)
                for fact in facts:
                    field = fact.get("field", "").strip().lower()
                    if field not in target_fields:
                        continue
                    value = fact.get("value", "").strip()
                    if not value or is_template_pollution(value):
                        continue



                    # ISO Normalize Date fields
                    if field in ["admission_date", "discharge_date"]:
                        value = normalize_date_to_iso(value)

                    page_num = int(fact.get("page_number", batch[0].page_number))
                    matching_page = next((p for p in pages if p.page_number == page_num), batch[0])
                    
                    # Section-Aware constraint enforcement
                    if field in ["admission_date"]:
                        if matching_page.document_type not in [DocumentType.ADMISSION_RECORD, DocumentType.DISCHARGE_SUMMARY, DocumentType.DISCHARGE_CHECKLIST]:
                            continue

                    evidence_text = fact.get("evidence_text", value)
                    if is_template_pollution(evidence_text):
                        continue

                    conf = calculate_confidence(field, value, matching_page.document_type, fact.get("confidence", "medium"))

                    justification = fact.get("justification", "").strip() or None
                    ev = make_evidence(field, value, matching_page, evidence_text, conf)
                    ev.justification = justification
                    evidence_records.append(ev)
            except Exception:
                pass

        return evidence_records

    def extract_medications(self, pages: list[PageExtraction]) -> list[dict]:
        med_pages = [p for p in pages if p.document_type in [DocumentType.MEDICATION_RECORD, DocumentType.ADMISSION_RECORD, DocumentType.DISCHARGE_SUMMARY, DocumentType.DISCHARGE_CHECKLIST]]
        if not med_pages:
            return []

        # Batch medication pages in groups of 5
        all_medications = []
        for idx in range(0, len(med_pages), 5):
            batch = med_pages[idx:idx+5]
            pages_text = ""
            for p in batch:
                pages_text += f"\n--- Page {p.page_number} (Type: {p.document_type.value}) ---\n{p.text}\n"

            prompt = MEDICATION_EXTRACTION_PROMPT.format(pages_text=pages_text)

            try:
                response = self.llm.generate(prompt)
                meds = parse_json_array(response)
                for med in meds:
                    name = med.get("name", "").strip()
                    if not name or is_template_pollution(name):
                        continue

                    page_num = int(med.get("page_number", batch[0].page_number))
                    matching_page = next((p for p in pages if p.page_number == page_num), batch[0])

                    # Section-Aware constraints: Admission medications must only come from admission/discharge note
                    med_type = med.get("type", "discharge").strip().lower()
                    if "admission" in med_type:
                        if matching_page.document_type not in [DocumentType.ADMISSION_RECORD, DocumentType.DISCHARGE_SUMMARY, DocumentType.DISCHARGE_CHECKLIST]:
                            continue
                        med_type = "admission"
                    else:
                        med_type = "discharge"

                    evidence_text = med.get("evidence_text", name)
                    if is_template_pollution(evidence_text):
                        continue

                    conf = calculate_confidence(f"{med_type}_medications", name, matching_page.document_type, med.get("confidence", "medium"))
                    
                    all_medications.append({
                        "name": name,
                        "dose": med.get("dose") or None,
                        "frequency": med.get("frequency") or None,
                        "route": med.get("route") or None,
                        "type": med_type,
                        "page": matching_page,
                        "evidence_text": evidence_text,
                        "confidence": conf
                    })
            except Exception:
                pass

        return all_medications
