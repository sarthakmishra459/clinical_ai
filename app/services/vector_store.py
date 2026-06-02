from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

from app.models.schemas import EvidenceRecord, PageExtraction
from app.tools.pdf_tool import make_evidence


@dataclass
class SearchResult:
    evidence: EvidenceRecord
    score: float


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9]+", text.lower())


def _embedding(text: str, dims: int = 384) -> list[float]:
    vector = [0.0] * dims
    for token in _tokens(text):
        digest = hashlib.md5(token.encode("utf-8")).hexdigest()
        idx = int(digest[:8], 16) % dims
        vector[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


class EvidenceVectorStore:
    """FAISS-backed semantic-ish store using deterministic hashed embeddings."""

    def __init__(self) -> None:
        self.records: list[EvidenceRecord] = []
        self.vectors: list[list[float]] = []
        self.index = None

    def build_from_pages(self, pages: list[PageExtraction], chunk_size: int = 700) -> None:
        self.records = []
        for page in pages:
            clean = re.sub(r"\s+", " ", page.text).strip()
            for start in range(0, len(clean), chunk_size):
                chunk = clean[start : start + chunk_size]
                if len(chunk) < 20:
                    continue
                self.records.append(make_evidence("document_chunk", chunk[:120], page, chunk, "medium"))
        self.vectors = [_embedding(record.evidence_text) for record in self.records]
        try:
            import faiss
            import numpy as np

            matrix = np.array(self.vectors, dtype="float32")
            self.index = faiss.IndexFlatIP(matrix.shape[1])
            self.index.add(matrix)
        except Exception:
            self.index = None

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        if not self.records:
            return []
        query_vector = _embedding(query)
        if self.index is not None:
            try:
                import numpy as np

                scores, indexes = self.index.search(np.array([query_vector], dtype="float32"), top_k)
                return [
                    SearchResult(evidence=self.records[int(idx)], score=float(score))
                    for idx, score in zip(indexes[0], scores[0])
                    if int(idx) >= 0
                ]
            except Exception:
                pass
        scored = []
        for record, vector in zip(self.records, self.vectors):
            score = sum(a * b for a, b in zip(query_vector, vector))
            scored.append(SearchResult(record, score))
        return sorted(scored, key=lambda item: item.score, reverse=True)[:top_k]
