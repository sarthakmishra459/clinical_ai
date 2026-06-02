from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path


class CorrectionMemory:
    def __init__(self, path: str | Path = "app/memory/correction_memory.json") -> None:
        self.path = Path(path)
        self.items: list[dict[str, object]] = self.load()

    def load(self) -> list[dict[str, object]]:
        if not self.path.exists():
            return []
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, indent=2, default=str), encoding="utf-8")

    def record(self, mistake: str, correction: str) -> None:
        for item in self.items:
            if item["mistake"] == mistake and item["correction"] == correction:
                item["frequency"] = int(item.get("frequency", 1)) + 1
                item["last_seen"] = datetime.now(UTC).isoformat()
                return
        self.items.append({"mistake": mistake, "correction": correction, "frequency": 1, "last_seen": datetime.now(UTC).isoformat()})

    def prompt_context(self) -> str:
        if not self.items:
            return "No prior correction memory."
        ranked = sorted(self.items, key=lambda item: int(item.get("frequency", 1)), reverse=True)[:10]
        return "\n".join(f"- Avoid: {item['mistake']} | Correction: {item['correction']} | Seen: {item['frequency']}" for item in ranked)
