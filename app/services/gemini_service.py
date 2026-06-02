from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class GeminiService:
    """Small Gemini wrapper with deterministic local fallback."""

    model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
    api_key: str | None = os.getenv("GEMINI_API_KEY")

    def generate(self, prompt: str) -> str:
        if not self.api_key:
            return self._mock_response(prompt)
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(model=self.model, google_api_key=self.api_key, temperature=0)
            response = llm.invoke(prompt)
            return str(response.content)
        except Exception as exc:
            return f"LLM_UNAVAILABLE: {exc}"

    @staticmethod
    def _mock_response(prompt: str) -> str:
        if "plan" in prompt.lower():
            return "Use available evidence only; search for missing required sections; escalate conflicts and unsupported fields."
        return "Draft only from cited evidence. Missing values require clinician review."
