from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from PIL import Image

from app.agents.learning_agent import update_learning_memory
from app.evaluation.run_evaluation import run_evaluation, save_improvement_curve
from app.memory.correction_memory import CorrectionMemory
from app.models.schemas import ReviewerOutput
from app.models.state import PatientState
from app.services.gemini_service import GeminiService
from app.services.vector_store import EvidenceVectorStore
from app.tools.ocr_tool import ocr_image
from app.tools.search_tool import DocumentSearchTool
from sample_data.create_sample_pdf import create_sample_pdf


def test_gemini_service_mock_without_key() -> None:
    service = GeminiService(api_key=None)
    assert "evidence" in service.generate("generate summary").lower()


def test_vector_store_and_search_tool_return_evidence() -> None:
    from app.tools.pdf_tool import extract_pdf

    pages = extract_pdf(str(create_sample_pdf()))
    store = EvidenceVectorStore()
    store.build_from_pages(pages)
    assert store.search("urine culture")
    tool = DocumentSearchTool()
    tool.index(pages)
    assert tool.search_documents("principal diagnosis")


def test_learning_agent_updates_memory(tmp_path, monkeypatch) -> None:
    path = tmp_path / "correction_memory.json"
    memory = CorrectionMemory(path)
    review = ReviewerOutput(draft={}, edited_draft={}, change_log=[{"mistake": "missing_allergies", "correction": "search allergy sections"}])
    updated = update_learning_memory(review, memory)
    assert updated.items[0]["frequency"] == 1
    assert path.exists()


def test_ocr_tool_success(monkeypatch) -> None:
    class FakeTesseract:
        class Output:
            DICT = "dict"

        @staticmethod
        def image_to_data(*args, **kwargs):
            assert kwargs["timeout"] == 8
            return {"text": ["hello", "", "world"], "conf": ["90", "-1", "80"]}

    monkeypatch.setitem(sys.modules, "pytesseract", FakeTesseract)
    text, confidence = ocr_image(Image.new("RGB", (10, 10)))
    assert text == "hello world"
    assert confidence == 0.85


def test_run_evaluation_with_mocked_agent(tmp_path, monkeypatch) -> None:
    class Summary:
        @staticmethod
        def model_dump():
            return {
                "hospital_course": {"value": "MISSING - CLINICIAN REVIEW REQUIRED", "evidence": []},
                "allergies": {"value": "MISSING - CLINICIAN REVIEW REQUIRED", "evidence": []},
                "pending_results": [],
                "conflicts": [],
            }

    state = PatientState(patient_id="mock")
    state.summary_json = Summary()  # type: ignore[assignment]

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("app.evaluation.run_evaluation.run_agent", lambda pdf_path, patient_id=None: state)
    df = run_evaluation(["patient.pdf"], iterations=2)
    assert len(df) == 2
    assert Path("outputs/evaluation.csv").exists()
    assert Path("app/evaluation/improvement_curve.png").exists()


def test_save_improvement_curve_empty(tmp_path) -> None:
    path = tmp_path / "curve.png"
    save_improvement_curve(pd.DataFrame(), str(path))
    assert path.exists()
