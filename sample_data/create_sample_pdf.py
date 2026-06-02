from __future__ import annotations

from pathlib import Path

import fitz


def create_sample_pdf() -> Path:
    root = Path(__file__).parent
    text = (root / "sample_patient.txt").read_text(encoding="utf-8")
    pdf_path = root / "sample_patient.pdf"
    doc = fitz.open()
    for block in text.split("\n\n"):
        page = doc.new_page()
        page.insert_text((72, 72), block, fontsize=11)
    doc.save(pdf_path)
    doc.close()
    return pdf_path


if __name__ == "__main__":
    print(create_sample_pdf())
