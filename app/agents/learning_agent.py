from __future__ import annotations

from app.memory.correction_memory import CorrectionMemory
from app.models.schemas import ReviewerOutput


def update_learning_memory(reviewer_output: ReviewerOutput, memory: CorrectionMemory | None = None) -> CorrectionMemory:
    memory = memory or CorrectionMemory()
    for change in reviewer_output.change_log:
        memory.record(change.get("mistake", "unknown"), change.get("correction", ""))
    memory.save()
    return memory
