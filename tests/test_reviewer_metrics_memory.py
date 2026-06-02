from __future__ import annotations

from app.evaluation.metrics import compute_metrics
from app.evaluation.reviewer import simulate_doctor_review
from app.memory.correction_memory import CorrectionMemory


def test_review_metrics_and_memory(tmp_path) -> None:
    draft = {"hospital_course": {"value": "MISSING - CLINICIAN REVIEW REQUIRED", "evidence": []}, "conflicts": []}
    review = simulate_doctor_review(draft)
    metrics = compute_metrics(review.draft, review.edited_draft)
    assert 0 <= metrics.reward <= 1
    memory = CorrectionMemory(tmp_path / "memory.json")
    for change in review.change_log:
        memory.record(change["mistake"], change["correction"])
    memory.save()
    assert CorrectionMemory(tmp_path / "memory.json").items
