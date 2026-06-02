from __future__ import annotations
import json
import os
import re
from pathlib import Path
from app.models.schemas import EvidenceRecord, Medication, DocumentType
from app.models.state import PatientState
from app.services.gemini_service import GeminiService
from app.tools.pdf_tool import simple_fact_extract, make_evidence, normalize_date_to_iso


MED_LINE = re.compile(
    r"(?P<name>[A-Z][A-Za-z0-9\- ]{2,40})\s+"
    r"(?P<dose>\d+(?:\.\d+)?\s*(?:mg|mcg|g|units|mL))?"
    r"\s*(?P<frequency>(?:daily|bid|tid|qid|qhs|once daily|twice daily|every \d+ hours))?",
    re.IGNORECASE,
)


def _find_meds(state: PatientState, mode: str) -> list[Medication]:
    meds: list[Medication] = []
    keywords = ("home medications", "admission medications", "prior to admission") if mode == "admission" else ("discharge medications", "medications on discharge")
    for page in state.pages:
        lowered = page.text.lower()
        if not any(key in lowered for key in keywords):
            continue
        for line in page.text.splitlines():
            if not any(char.isdigit() for char in line):
                continue
            match = MED_LINE.search(line.strip())
            if not match:
                continue
            name = match.group("name").strip(" :-")
            if name.lower() in {"admission medications", "discharge medications"}:
                continue
            evidence = EvidenceRecord(
                id=f"{mode}-med-{page.page_number}-{len(meds)}",
                value=line.strip(),
                source_document=page.document_name,
                page=page.page_number,
                evidence_text=line.strip(),
                confidence="medium",
                field=f"{mode}_medications",
                document_type=page.document_type,
            )
            meds.append(
                Medication(
                    name=name,
                    dose=(match.group("dose") or "").strip() or None,
                    frequency=(match.group("frequency") or "").strip() or None,
                    evidence=[evidence],
                )
            )
            state.evidence_store.append(evidence)
    return meds


def generate_debug_files(state: PatientState) -> None:
    debug_dir = Path("outputs/debug")
    debug_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. page_classification.json
    pages_list = []
    summary_counts = {}
    for p in state.pages:
        doc_type_val = p.document_type.value if hasattr(p.document_type, "value") else str(p.document_type)
        pages_list.append({
            "page_number": p.page_number,
            "document_type": doc_type_val,
            "extraction_method": p.extraction_method,
            "confidence": p.confidence
        })
        summary_counts[doc_type_val] = summary_counts.get(doc_type_val, 0) + 1
        
    page_classification = {
        "pages": pages_list,
        "summary": summary_counts
    }
    (debug_dir / "page_classification.json").write_text(json.dumps(page_classification, indent=2), encoding="utf-8")
    
    # 2. extracted_evidence.json
    evidence_list = []
    for ev in state.evidence_store:
        doc_type_val = ev.document_type.value if hasattr(ev.document_type, "value") else str(ev.document_type)
        evidence_list.append({
            "id": ev.id,
            "field": ev.field,
            "value": ev.value,
            "page": ev.page,
            "confidence": ev.confidence,
            "evidence_text": ev.evidence_text,
            "document_type": doc_type_val
        })
    (debug_dir / "extracted_evidence.json").write_text(json.dumps(evidence_list, indent=2), encoding="utf-8")
    
    # 3. extraction_summary.json
    counts = {}
    for ev in state.evidence_store:
        if ev.field:
            counts[ev.field] = counts.get(ev.field, 0) + 1
            
    required_fields = [
        "patient_id", "admission_date", "discharge_date", "principal_diagnosis",
        "hospital_course", "allergy", "discharge_medication", "follow_up", "discharge_condition"
    ]
    missing_fields = []
    for f in required_fields:
        # Check standard and plural forms
        val = counts.get(f, 0)
        if f == "allergy":
            val += counts.get("allergies", 0)
        elif f == "discharge_medication":
            val += counts.get("discharge_medications", 0)
        elif f == "follow_up":
            val += counts.get("follow_ups", 0)
        elif f == "procedure":
            val += counts.get("procedures", 0)
        
        if val == 0:
            missing_fields.append(f)
            
    low_confidence_fields = []
    for ev in state.evidence_store:
        if ev.confidence == "low" and ev.field not in low_confidence_fields:
            low_confidence_fields.append(ev.field)

    extraction_failures = {
        "missing_fields": missing_fields,
        "low_confidence_fields": low_confidence_fields,
        "warnings": state.warnings,
        "tool_failures": state.tool_failures
    }
    
    extraction_summary = {
        "evidence_count_by_field": counts,
        "extraction_failures": extraction_failures
    }
    (debug_dir / "extraction_summary.json").write_text(json.dumps(extraction_summary, indent=2), encoding="utf-8")


def calculate_diagnosis_trust_score(ev: EvidenceRecord, page_text: str) -> float:
    if not ev.justification or not ev.justification.strip():
        return 0.0
        
    # 1. Document type score (up to 0.5)
    doc_type = ev.document_type
    doc_score = 0.0
    if doc_type == DocumentType.DISCHARGE_SUMMARY:
        doc_score = 0.5
    elif doc_type == DocumentType.DISCHARGE_CHECKLIST:
        doc_score = 0.4
    elif doc_type == DocumentType.ADMISSION_RECORD:
        doc_score = 0.3
    elif doc_type == DocumentType.PROGRESS_NOTE:
        doc_score = 0.2
        
    # 2. Section type score (up to 0.3)
    section_score = 0.05
    ev_text_lower = ev.evidence_text.lower()
    if any(h in ev_text_lower for h in ["final diagnosis", "discharge diagnosis", "principal diagnosis", "primary diagnosis"]):
        section_score = 0.3
    elif any(h in ev_text_lower for h in ["clinical diagnosis", "admission diagnosis", "assessment & plan", "assessment and plan"]):
        section_score = 0.2
    elif any(h in ev_text_lower for h in ["impression", "assessment"]):
        section_score = 0.1
        
    # 3. Evidence strength/confidence score (up to 0.2)
    conf_score = 0.0
    if ev.confidence == "high":
        conf_score = 0.2
    elif ev.confidence == "medium":
        conf_score = 0.1
        
    score = doc_score + section_score + conf_score
    return round(max(0.0, score), 2)


def validate_and_rank_diagnoses(state: PatientState) -> list[EvidenceRecord]:
    accepted = []
    ranking_log = []
    
    principal_candidates = [ev for ev in state.evidence_store if ev.field == "principal_diagnosis"]
    
    for ev in principal_candidates:
        page_num = ev.page
        page = next((p for p in state.pages if p.page_number == page_num), None)
        if not page:
            ranking_log.append({
                "value": ev.value,
                "candidate": ev.value,
                "page": page_num,
                "document_type": "unknown",
                "confidence": ev.confidence,
                "justification": ev.justification,
                "trust_score": 0.0,
                "status": "rejected",
                "accepted/rejected": "rejected",
                "reason": "Page not found in state.pages"
            })
            continue
            
        page_text = page.text.lower()
        doc_type = page.document_type
        
        # Disallowed sources
        is_nursing_assessment = "nursing assessment" in page_text or "nurse assessment" in page_text or "nursing database" in page_text or doc_type == DocumentType.NURSING_NOTE
        is_intake_output = "intake/output" in page_text or "intake & output" in page_text or "i/o chart" in page_text or "intake / output" in page_text or "fluid balance" in page_text
        is_lab_impression = "lab impression" in page_text or "laboratory impression" in page_text or "culture preliminary" in page_text or "preliminary gram" in page_text or "urinalysis positive" in page_text or doc_type == DocumentType.LAB_REPORT
        
        # Allowed sources
        is_allowed_source = doc_type in [DocumentType.DISCHARGE_SUMMARY, DocumentType.DISCHARGE_CHECKLIST, DocumentType.ADMISSION_RECORD]
        
        if "case record" in page_text or "admission record" in page_text:
            is_allowed_source = True
        if "final diagnosis" in page_text or "discharge summary" in page_text or "discharge diagnosis" in page_text or "discharge check list" in page_text or "discharge checklist" in page_text:
            is_allowed_source = True
            
        status = "accepted"
        reason = "Allowed source page"
        
        if is_nursing_assessment:
            status = "rejected"
            reason = f"Rejected: source is nursing assessment page {page_num}"
        elif is_intake_output:
            status = "rejected"
            reason = f"Rejected: source is intake/output chart page {page_num}"
        elif is_lab_impression:
            status = "rejected"
            reason = f"Rejected: source is lab impression page {page_num}"
        elif not is_allowed_source:
            status = "rejected"
            reason = f"Rejected: source page type '{doc_type.value if hasattr(doc_type, 'value') else str(doc_type)}' is not allowed for principal diagnosis"
            
        # Calculate trust score
        trust_score = 0.0
        if status == "accepted":
            trust_score = calculate_diagnosis_trust_score(ev, page_text)
            
        ev.trust_score = trust_score
            
        ranking_log.append({
            "value": ev.value,
            "candidate": ev.value,
            "page": page_num,
            "document_type": doc_type.value if hasattr(doc_type, 'value') else str(doc_type),
            "confidence": ev.confidence,
            "justification": ev.justification,
            "trust_score": trust_score,
            "status": status,
            "accepted/rejected": status,
            "reason": reason
        })
        
        if status == "accepted":
            accepted.append(ev)
            
    debug_dir = Path("outputs/debug")
    debug_dir.mkdir(parents=True, exist_ok=True)
    (debug_dir / "diagnosis_ranking.json").write_text(json.dumps(ranking_log, indent=2), encoding="utf-8")
    
    return accepted


def extract_clinical_facts(state: PatientState) -> PatientState:
    api_key = os.getenv("GEMINI_API_KEY")
    use_llm = api_key and "LLM_UNAVAILABLE" not in api_key
    
    if use_llm:
        try:
            from app.agents.clinical_extractor import ClinicalEvidenceExtractorAgent
            extractor_agent = ClinicalEvidenceExtractorAgent()
            
            # Extract EvidenceRecords
            records = extractor_agent.extract_evidence(state.pages)
            existing_ids = {item.id for item in state.evidence_store}
            for record in records:
                if record.id not in existing_ids:
                    state.evidence_store.append(record)
                    existing_ids.add(record.id)
                    
            # Extract medications
            med_dicts = extractor_agent.extract_medications(state.pages)
            for med in med_dicts:
                med_type = med["type"]
                field = "admission_medications" if med_type == "admission" else "discharge_medications"
                
                ev = make_evidence(field, f"{med['name']} {med['dose'] or ''} {med['frequency'] or ''}".strip(), med["page"], med["evidence_text"], med["confidence"])
                if ev.id not in existing_ids:
                    state.evidence_store.append(ev)
                    existing_ids.add(ev.id)
                
                med_obj = Medication(
                    name=med["name"],
                    dose=med["dose"],
                    frequency=med["frequency"],
                    route=med["route"],
                    evidence=[ev]
                )
                
                if med_type == "admission":
                    if not any(m.name.lower() == med_obj.name.lower() for m in state.admission_medications):
                        state.admission_medications.append(med_obj)
                else:
                    if not any(m.name.lower() == med_obj.name.lower() for m in state.discharge_medications):
                        state.discharge_medications.append(med_obj)
                        
        except Exception as exc:
            state.warnings.append(f"LLM extraction failed, falling back to regex: {exc}")
            use_llm = False
            
    if not use_llm:
        new_evidence = simple_fact_extract(state.pages)
        existing_ids = {item.id for item in state.evidence_store}
        state.evidence_store.extend([item for item in new_evidence if item.id not in existing_ids])
        
        if not state.admission_medications:
            state.admission_medications = _find_meds(state, "admission")
        if not state.discharge_medications:
            state.discharge_medications = _find_meds(state, "discharge")

    # Map demographics and other fields from the evidence store
    for ev in state.evidence_store:
        # Demographics
        if ev.field == "patient_id":
            state.demographics["patient_id"] = {"value": ev.value, "evidence": [ev.model_dump()]}
        elif ev.field == "age":
            state.demographics["age"] = {"value": ev.value, "evidence": [ev.model_dump()]}
        elif ev.field == "gender":
            state.demographics["gender"] = {"value": ev.value, "evidence": [ev.model_dump()]}
            
        # Core fields
        elif ev.field == "admission_date" and state.admission_date is None:
            state.admission_date = ev
        elif ev.field == "discharge_date" and state.discharge_date is None:
            state.discharge_date = ev
        elif ev.field in ["secondary_diagnosis", "secondary_diagnoses"]:
            if ev not in state.secondary_diagnoses:
                state.secondary_diagnoses.append(ev)
        elif ev.field == "hospital_course" and state.hospital_course is None:
            state.hospital_course = ev
        elif ev.field in ["procedures", "procedure"]:
            if ev not in state.procedures:
                state.procedures.append(ev)
        elif ev.field in ["allergies", "allergy"]:
            if ev not in state.allergies:
                state.allergies.append(ev)
        elif ev.field in ["pending_results", "pending_result"]:
            if ev not in state.pending_results:
                state.pending_results.append(ev)
        elif ev.field == "discharge_condition" and state.discharge_condition is None:
            state.discharge_condition = ev
        elif ev.field in ["follow_up", "follow_ups"]:
            if ev not in state.follow_up:
                state.follow_up.append(ev)

    # Validate and rank principal diagnoses
    accepted_pdx = validate_and_rank_diagnoses(state)
    
    # Prioritize based on computed trust score. The final diagnosis should come from the highest-ranked supported evidence.
    # We require a minimum trust threshold of 0.4. Regex extractions (with trust_score < 0.4 due to penalty) are excluded.
    accepted_pdx = [ev for ev in accepted_pdx if (ev.trust_score or 0.0) >= 0.4]
    accepted_pdx = sorted(accepted_pdx, key=lambda ev: ev.trust_score or 0.0, reverse=True)
    if accepted_pdx:
        state.principal_diagnosis = accepted_pdx[0]
        for other in accepted_pdx[1:]:
            if other not in state.secondary_diagnoses:
                state.secondary_diagnoses.append(other)
    else:
        state.principal_diagnosis = None

    # Write clinical recall debugging files
    generate_debug_files(state)
    
    return state
