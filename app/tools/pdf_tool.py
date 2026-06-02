from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import fitz
from PIL import Image

from app.models.schemas import DocumentType, EvidenceRecord, PageExtraction
from app.tools.ocr_tool import ocr_image, tesseract_available


DOC_HINTS: list[tuple[DocumentType, tuple[str, ...]]] = [
    (DocumentType.ADMISSION_RECORD, ("admission", "chief complaint", "history of present illness", "hpi", "case record")),
    (DocumentType.PROGRESS_NOTE, ("progress", "subjective", "assessment and plan", "daily note")),
    (DocumentType.NURSING_NOTE, ("nursing", "vitals", "intake", "output")),
    (DocumentType.LAB_REPORT, ("lab", "result", "culture", "cbc", "bmp", "urine")),
    (DocumentType.MEDICATION_RECORD, ("medication", "mar", "home meds", "discharge medications")),
    (DocumentType.DISCHARGE_SUMMARY, ("discharge summary", "discharge diagnosis", "follow up")),
    (DocumentType.DISCHARGE_CHECKLIST, ("discharge checklist", "discharge check list")),
]


def _selected_ocr_pages(low_text_pages: list[int], max_ocr_pages: int) -> set[int]:
    """Choose OCR pages for large scanned PDFs without only reading the front matter."""
    if max_ocr_pages <= 0:
        return set()
    if len(low_text_pages) <= max_ocr_pages:
        return set(low_text_pages)
    strategy = os.getenv("OCR_PAGE_STRATEGY", "sample").lower()
    if strategy == "first":
        return set(low_text_pages[:max_ocr_pages])
    first_count = max(1, max_ocr_pages // 3)
    last_count = max(1, max_ocr_pages // 3)
    middle_count = max_ocr_pages - first_count - last_count
    selected = low_text_pages[:first_count] + low_text_pages[-last_count:]
    middle_pool = low_text_pages[first_count:-last_count]
    if middle_count > 0 and middle_pool:
        if middle_count >= len(middle_pool):
            selected.extend(middle_pool)
        else:
            step = (len(middle_pool) - 1) / max(middle_count - 1, 1)
            selected.extend(middle_pool[round(i * step)] for i in range(middle_count))
    return set(sorted(selected)[:max_ocr_pages])


def classify_document_type(text: str) -> DocumentType:
    from app.agents.document_classifier import DocumentClassifierAgent
    return DocumentClassifierAgent().classify_locally(text)


def _render_page(page: fitz.Page) -> Image.Image:
    scale = float(os.getenv("OCR_RENDER_SCALE", "1.0"))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)


def extract_pdf(pdf_path: str, threshold: int = 80) -> list[PageExtraction]:
    path = Path(pdf_path)
    pages: list[PageExtraction] = []
    max_ocr_pages = int(os.getenv("OCR_MAX_PAGES", "25"))
    ocr_timeout_seconds = int(os.getenv("OCR_TIMEOUT_SECONDS", "6"))
    with fitz.open(path) as document:
        native_texts = [page.get_text("text").strip() for page in document]
        low_text_pages = [idx + 1 for idx, text in enumerate(native_texts) if len(text) < threshold]
        ocr_pages = _selected_ocr_pages(low_text_pages, max_ocr_pages) if tesseract_available() else set()
        for index, page in enumerate(document, start=1):
            native_text = native_texts[index - 1]
            method = "native"
            confidence = 0.95 if len(native_text) >= threshold else 0.65
            text = native_text
            if len(native_text) < threshold:
                if index not in ocr_pages:
                    pages.append(
                        PageExtraction(
                            page_number=index,
                            document_name=path.name,
                            text=native_text,
                            extraction_method="ocr_skipped" if not native_text else "native",
                            confidence=0.0 if not native_text else confidence,
                            document_type=classify_document_type(native_text),
                        )
                    )
                    continue
                ocr_text, ocr_confidence = ocr_image(_render_page(page), timeout_seconds=ocr_timeout_seconds)
                if ocr_text.strip():
                    text = f"{native_text}\n{ocr_text}".strip()
                    method = "native+ocr" if native_text else "ocr"
                    confidence = max(ocr_confidence, 0.35)
                elif not native_text:
                    method = "failed"
                    confidence = 0.0
            pages.append(
                PageExtraction(
                    page_number=index,
                    document_name=path.name,
                    text=text,
                    extraction_method=method,
                    confidence=confidence,
                    document_type=classify_document_type(text),
                )
            )
    try:
        from app.agents.document_classifier import DocumentClassifierAgent
        classifier = DocumentClassifierAgent()
        types = classifier.classify_pages(pages)
        for p, t in zip(pages, types):
            p.document_type = t
    except Exception:
        pass
    return pages


def evidence_id(field: str, value: str, page: int) -> str:
    raw = f"{field}:{value}:{page}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def make_evidence(field: str, value: str, page: PageExtraction, evidence_text: str, confidence: str = "medium") -> EvidenceRecord:
    return EvidenceRecord(
        id=evidence_id(field, value, page.page_number),
        value=value.strip(),
        source_document=page.document_name,
        page=page.page_number,
        evidence_text=evidence_text.strip()[:500],
        confidence=confidence,  # type: ignore[arg-type]
        field=field,
        document_type=page.document_type,
    )


def normalize_date_to_iso(date_str: str) -> str:
    from datetime import datetime
    val = date_str.strip()
    if re.match(r'^\d{4}-\d{2}-\d{2}$', val):
        return val
    # Extract date portion
    date_match = re.search(r'(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\b[A-Za-z]+ \d{1,2},? \d{4}\b)', val)
    if date_match:
        val = date_match.group(1)
    val = re.sub(r'[./]', '-', val)
    match = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})$', val)
    if match:
        return f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
    match = re.match(r'^(\d{1,2})-(\d{1,2})-(\d{2,4})$', val)
    if match:
        v1, v2, year_str = int(match.group(1)), int(match.group(2)), match.group(3)
        year = f"20{year_str}" if len(year_str) == 2 else year_str
        if v1 <= 12:
            return f"{year}-{v1:02d}-{v2:02d}"
        else:
            return f"{year}-{v2:02d}-{v1:02d}"
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"):
        try:
            dt = datetime.strptime(val, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return date_str


def simple_fact_extract(pages: list[PageExtraction]) -> list[EvidenceRecord]:
    """Rule-based extractor used as a deterministic safety net around LLM extraction."""
    evidence: list[EvidenceRecord] = []
    patterns = {
        "patient_id": r"(?:mrn|patient id)\s*[:\-]\s*([A-Za-z0-9\-]+)",
        "admission_date": r"(?:admission date|date of admission|doa|admitted)\s*[:\-]?\s*([0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4}|[A-Za-z]+ \d{1,2},? \d{4})",
        "discharge_date": r"(?:discharge date|date of discharge|dod|discharged)\s*[:\-]?\s*([0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4}|[A-Za-z]+ \d{1,2},? \d{4})",
        "principal_diagnosis": r"(?:principal diagnosis|final diagnosis|discharge diagnosis|impression|assessment|clinical diagnosis)\s*[:\-]\s*([^\n;]+)",
        "allergies": r"(?:allergies)\s*[:\-]\s*([^\n]+)",
        "pending_results": r"(?:pending results?|pending)\s*[:\-]\s*([^\n]+)",
        "discharge_condition": r"(?:discharge condition|condition)\s*[:\-]\s*([^\n]+)",
        "follow_up": r"(?:follow up|follow-up)\s*[:\-]\s*([^\n]+)",
        "procedures": r"(?:procedure[s]?)\s*[:\-]\s*([^\n]+)",
    }
    for page in pages:
        for field, pattern in patterns.items():
            for match in re.finditer(pattern, page.text, flags=re.IGNORECASE):
                value = match.group(1).strip(" .")
                if value:
                    if field in ["admission_date", "discharge_date"]:
                        value = normalize_date_to_iso(value)
                    evidence.append(make_evidence(field, value, page, match.group(0), "high"))
        course_match = re.search(r"(?:hospital course)\s*[:\-]\s*(.{20,700})", page.text, flags=re.IGNORECASE | re.DOTALL)
        if course_match:
            value = re.sub(r"\s+", " ", course_match.group(1)).strip()
            evidence.append(make_evidence("hospital_course", value, page, course_match.group(0), "medium"))
    return evidence
