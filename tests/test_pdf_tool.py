from __future__ import annotations

from pathlib import Path

from sample_data.create_sample_pdf import create_sample_pdf
from app.tools.pdf_tool import classify_document_type, extract_pdf
from app.models.schemas import DocumentType


def test_extract_pdf_native_pages() -> None:
    pdf = create_sample_pdf()
    pages = extract_pdf(str(pdf))
    assert pages
    assert pages[0].extraction_method in {"native", "native+ocr"}
    assert "Jane Doe" in "\n".join(page.text for page in pages)


def test_classify_document_type() -> None:
    assert classify_document_type("Discharge Summary\nDischarge Diagnosis: UTI") == DocumentType.DISCHARGE_SUMMARY
    assert classify_document_type("CBC lab result urine culture") == DocumentType.LAB_REPORT
