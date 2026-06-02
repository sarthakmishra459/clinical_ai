from __future__ import annotations

from app.models.schemas import EvidenceRecord, PageExtraction
from app.services.vector_store import EvidenceVectorStore


class DocumentSearchTool:
    def __init__(self) -> None:
        self.store = EvidenceVectorStore()

    def index(self, pages: list[PageExtraction]) -> None:
        self.store.build_from_pages(pages)

    def search_documents(self, query: str, top_k: int = 5) -> list[EvidenceRecord]:
        return [result.evidence for result in self.store.search(query, top_k=top_k)]
