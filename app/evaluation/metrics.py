from __future__ import annotations

import json
from difflib import SequenceMatcher
from typing import Any

from app.models.schemas import EvaluationMetrics


def normalized_edit_distance(a: Any, b: Any) -> float:
    left = json.dumps(a, sort_keys=True, default=str)
    right = json.dumps(b, sort_keys=True, default=str)
    ratio = SequenceMatcher(None, left, right).ratio()
    return 1.0 - ratio


def section_accuracy(draft: dict[str, Any], edited: dict[str, Any]) -> float:
    if not edited:
        return 1.0
    matches = sum(1 for key, value in edited.items() if draft.get(key) == value)
    return matches / len(edited)


def evidence_coverage(draft: dict[str, Any]) -> float:
    leaves = 0
    covered = 0

    def visit(value: Any) -> None:
        nonlocal leaves, covered
        if isinstance(value, dict):
            if "value" in value:
                leaves += 1
                if value.get("evidence"):
                    covered += 1
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(draft)
    return covered / leaves if leaves else 1.0


def completeness(draft: dict[str, Any]) -> float:
    required = ["admission_date", "discharge_date", "principal_diagnosis", "hospital_course", "allergies", "follow_up", "discharge_condition"]
    present = 0
    for key in required:
        value = draft.get(key)
        if value and "MISSING" not in json.dumps(value):
            present += 1
    return present / len(required)


def compute_metrics(draft: dict[str, Any], edited: dict[str, Any]) -> EvaluationMetrics:
    edit = normalized_edit_distance(draft, edited)
    return EvaluationMetrics(
        reward=1.0 - edit,
        edit_distance=edit,
        section_accuracy=section_accuracy(draft, edited),
        conflict_accuracy=1.0 if draft.get("conflicts") == edited.get("conflicts") else 0.5,
        evidence_coverage=evidence_coverage(draft),
        completeness=completeness(draft),
    )
