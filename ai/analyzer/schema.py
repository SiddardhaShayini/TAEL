"""Typed schemas for TAEL AI v5 Multi-Dimensional Prompt & Task Analyzer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal

PromptIntent = Literal[
    "code_generation",
    "debugging",
    "refactoring",
    "code_review",
    "architecture_design",
    "explanation",
    "comparison",
    "summarization",
    "data_extraction",
    "math_reasoning",
    "writing_editing",
    "brainstorming",
    "qa_factual",
    "document_query",
    "translation",
    "general_chat",
]

ComplexityLevel = Literal["low", "medium", "high"]
LegacyTaskType = Literal["math_logic", "programming", "rag_factual", "creative", "general"]


@dataclass
class PromptAnalysis:
    """Structured multi-dimensional analysis of a user prompt."""

    primary_intent: PromptIntent
    secondary_intents: List[PromptIntent] = field(default_factory=list)
    complexity: ComplexityLevel = "low"
    clarity_score: float = 0.8
    ambiguity_reasons: List[str] = field(default_factory=list)
    detected_languages: List[str] = field(default_factory=list)
    detected_domains: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    needs_rag: bool = False
    needs_memory: bool = False
    needs_step_by_step: bool = False
    should_enhance: bool = True
    recommended_task_type: LegacyTaskType = "general"
    word_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
