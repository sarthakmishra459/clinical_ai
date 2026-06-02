from __future__ import annotations
import json
import re
from app.models.schemas import DocumentType, PageExtraction
from app.services.gemini_service import GeminiService


def parse_json_object(text: str) -> dict:
    text = text.strip()
    if not text:
        return {}
    # Strip markdown code blocks if present
    match = re.search(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL)
    if match:
        text = match.group(1)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    try:
        start_idx = text.find('{')
        end_idx = text.rfind('}')
        if start_idx != -1 and end_idx != -1:
            data = json.loads(text[start_idx:end_idx+1])
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


class DocumentClassifierAgent:
    def __init__(self, gemini_service: GeminiService | None = None):
        self.llm = gemini_service or GeminiService()

    def classify_pages(self, pages: list[PageExtraction]) -> list[DocumentType]:
        if not self.llm.api_key or "LLM_UNAVAILABLE" in self.llm.api_key:
            # Fallback to local keyword matcher if no API key
            return [self.classify_locally(page.text) for page in pages]

        # Prepare snippets for batch classification
        snippets = []
        for p in pages:
            # Take the first 500 characters of the page text to save tokens
            snippet = p.text[:500].replace("\n", " ")
            snippets.append(f"Page {p.page_number}: {snippet}")

        results = {}
        # Batch in groups of 20 to avoid exceeding output token limits
        for i in range(0, len(pages), 20):
            batch = snippets[i:i+20]
            batch_text = "\n".join(batch)
            prompt = f"""You are a clinical document classification agent.
Classify each of the following medical record pages into exactly one of these categories:
- admission_record
- discharge_summary
- discharge_checklist
- medication_record
- progress_note
- nursing_note
- lab_report
- procedure_note
- unknown

Page texts:
{batch_text}

Respond with a JSON object mapping the page number (as string) to the category name. Example:
{{"1": "admission_record", "2": "progress_note"}}
Do not include any other text, prefix or markdown code blocks."""

            try:
                response = self.llm.generate(prompt)
                data = parse_json_object(response)
                for page_num_str, cat in data.items():
                    try:
                        page_num = int(page_num_str)
                        cat_clean = re.sub(r'[^a-z_]', '', cat.strip().lower())
                        for doc_type in DocumentType:
                            if doc_type.value == cat_clean:
                                results[page_num] = doc_type
                                break
                    except Exception:
                        pass
            except Exception:
                pass

        # Fill in any missing pages with local fallback
        final_types = []
        for page in pages:
            if page.page_number in results:
                final_types.append(results[page.page_number])
            else:
                final_types.append(self.classify_locally(page.text))
        return final_types

    def classify_locally(self, text: str) -> DocumentType:
        lowered = text.lower()
        if any(w in lowered for w in ["discharge check list", "discharge checklist"]):
            return DocumentType.DISCHARGE_CHECKLIST
        if any(w in lowered for w in ["discharge summary", "discharge note", "discharge date", "discharge diagnosis", "dod", "discharge instruction", "final diagnosis", "diagnoses"]):
            return DocumentType.DISCHARGE_SUMMARY
        if any(w in lowered for w in ["case record", "admission record", "admission note", "chief complaint", "history of present illness", "hpi", "admitted on", "admitted:"]):
            return DocumentType.ADMISSION_RECORD
        if any(w in lowered for w in ["progress note", "daily note", "soap note", "subjective", "objective", "assessment/plan", "assessment and plan"]):
            return DocumentType.PROGRESS_NOTE
        if any(w in lowered for w in ["nursing note", "nurse note", "vitals", "intake", "output", "flowsheet"]):
            return DocumentType.NURSING_NOTE
        if any(w in lowered for w in ["medication record", "mar", "medication administration", "home medications", "discharge medications", "medication list"]):
            return DocumentType.MEDICATION_RECORD
        if any(w in lowered for w in ["lab results", "laboratory", "cbc", "bmp", "urinalysis", "culture", "blood gas", "labs:"]):
            return DocumentType.LAB_REPORT
        if any(w in lowered for w in ["procedure note", "operative report", "surgical note", "procedure:"]):
            return DocumentType.PROCEDURE_NOTE
        return DocumentType.UNKNOWN
