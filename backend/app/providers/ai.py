"""AI Provider interface (ADR-0008) with deterministic local default.

No external LLM API key is required or hardcoded; an external OpenAI-compatible provider
can be added later behind this protocol without changing domain/API code.
"""

from __future__ import annotations

from typing import Protocol

from app.domain.evidence import ResearchBrief


class AIAnalysisProvider(Protocol):
    """Produce a structured, evidence-bound research brief from a verified snapshot."""

    name: str
    model: str

    def analyze(self, snapshot: ResearchBrief) -> ResearchBrief: ...


class DeterministicEvidenceProvider:
    """Local rule-based provider: returns the evidence-bound brief unchanged (R4)."""

    name = "deterministic_mock"
    model = "deterministic-rules-v1"

    def analyze(self, snapshot: ResearchBrief) -> ResearchBrief:
        # Never invent or rewrite facts; the brief was derived strictly from provided data.
        return snapshot
