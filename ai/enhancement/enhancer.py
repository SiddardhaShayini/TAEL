"""Human-verified Prompt Enhancement pipeline for TAEL AI v5 (Milestone 2)."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, Literal, Optional
import uuid

from ai.analyzer import PromptAnalysis, PromptAnalyzer, PromptIntent
from ai.prompts.system_prompt import PROMPT_ENHANCER_INSTRUCTION
from ai.providers.base import GenerationConfig, IModelProvider
from database.db_manager import DatabaseManager

DraftStatus = Literal["pending_review", "approved", "edited", "skipped"]
ReviewAction = Literal["approve", "edit", "skip"]


class PromptNotVerifiedError(RuntimeError):
    """Raised if an enhanced prompt draft is dispatched without user verification."""


@dataclass
class EnhancedPromptDraft:
    """Represents a prompt enhancement awaiting or resolved by human verification."""

    draft_id: str
    original_prompt: str
    enhanced_prompt: str
    status: DraftStatus = "pending_review"
    final_prompt: Optional[str] = None
    method: Literal["deterministic", "model"] = "deterministic"
    analysis: Optional[Dict[str, Any]] = None


_INTENT_GUIDANCE: Dict[PromptIntent, str] = {
    "debugging": (
        "Please identify the likely root cause, explain why it occurs concisely, "
        "and provide a clean working fix with key edge cases noted."
    ),
    "refactoring": (
        "Refactor for clarity, modularity, and maintainability while preserving behavior. "
        "Briefly summarize the key improvements."
    ),
    "code_review": (
        "Review for correctness, edge cases, performance, and security issues. "
        "Prioritize findings by severity and suggest concrete fixes."
    ),
    "architecture_design": (
        "Outline the recommended architecture, core components, data flow, and key trade-offs. "
        "Keep the design practical and easy to maintain."
    ),
    "code_generation": (
        "Provide clean, well-structured, runnable code with brief comments and a short usage note."
    ),
    "math_reasoning": (
        "Show the step-by-step mathematical reasoning clearly, verify intermediate steps, "
        "and state the final answer."
    ),
    "comparison": (
        "Compare the key differences, trade-offs, and practical scenarios for choosing each option."
    ),
    "summarization": (
        "Provide a concise summary highlighting the key takeaways, decisions, and important details."
    ),
    "data_extraction": (
        "Extract the requested fields accurately in a clean structured format, "
        "and note any missing or ambiguous values."
    ),
    "translation": (
        "Provide an accurate, natural-sounding translation preserving tone and technical terms."
    ),
    "document_query": (
        "Answer strictly based on the provided document context, citing specific sections or details, "
        "and state clearly if anything is not covered."
    ),
    "explanation": (
        "Explain clearly in plain language, cover the core steps or mechanism, "
        "and include a concise practical example."
    ),
    "writing_editing": (
        "Improve clarity, flow, and tone while preserving the original meaning and intent."
    ),
    "brainstorming": (
        "Keep the tone natural and engaging with diverse, practical ideas and clear structure."
    ),
    "qa_factual": (
        "Provide a direct, accurate answer first, followed by brief supporting context."
    ),
    "general_chat": (
        "Provide a clear, accurate, and well-structured response. "
        "If anything is ambiguous, state your assumptions briefly."
    ),
}

_DEFAULT_ANALYZER = PromptAnalyzer()


def _deterministic_enhance(raw_prompt: str, analysis: Optional[PromptAnalysis] = None) -> str:
    """Clarify and structure prompts using multi-dimensional PromptAnalysis without inventing facts."""
    cleaned = " ".join(raw_prompt.strip().split())
    if not cleaned:
        return ""

    resolved = analysis or _DEFAULT_ANALYZER.analyze(raw_prompt)
    if not resolved.should_enhance:
        return raw_prompt.strip()

    # Special case: code generation + explanation combined (regardless of which scored higher)
    intents_present = {resolved.primary_intent, *resolved.secondary_intents}
    if {"code_generation", "explanation"}.issubset(intents_present):
        guidance = (
            "Provide a clean, minimal, runnable code example first, followed by a clear "
            "step-by-step explanation of how the flow works."
        )
    elif resolved.primary_intent == "general_chat" and resolved.word_count > 6:
        return cleaned
    else:
        guidance = _INTENT_GUIDANCE[resolved.primary_intent]

    extras: list[str] = []
    if resolved.detected_languages:
        extras.append(f"Target language/stack: {', '.join(resolved.detected_languages)}.")
    if "format:json" in resolved.constraints:
        extras.append("Return valid JSON.")
    elif "format:table" in resolved.constraints:
        extras.append("Present the comparison or output as a clean Markdown table.")
    if "concise" in resolved.constraints:
        extras.append("Keep the response concise.")

    suffix = f"{guidance} {' '.join(extras)}".strip()
    return f"{raw_prompt.strip()}\n\n{suffix}"


class PromptEnhancer:
    """Generates enhanced prompt drafts and enforces mandatory human verification."""

    def __init__(self, analyzer: Optional[PromptAnalyzer] = None) -> None:
        self.analyzer = analyzer or PromptAnalyzer()

    def enhance(
        self,
        raw_prompt: str,
        *,
        provider: Optional[IModelProvider] = None,
        use_model: bool = False,
        has_rag_context: bool = False,
    ) -> EnhancedPromptDraft:
        """Create a pending-review draft with PromptAnalysis. Never auto-dispatches to inference."""
        original = raw_prompt.strip()
        analysis = self.analyzer.analyze(original, has_rag_context=has_rag_context)
        method: Literal["deterministic", "model"] = "deterministic"
        enhanced = _deterministic_enhance(original, analysis=analysis)

        if use_model and provider is not None and provider.health().get("loaded"):
            rewriter_prompt = (
                f"[SYSTEM]\n{PROMPT_ENHANCER_INSTRUCTION}\n\n"
                f"[USER]\n{original}\n\n[ASSISTANT]\n"
            )
            candidate = provider.generate(
                rewriter_prompt,
                GenerationConfig(temperature=0.2, top_p=0.9, max_tokens=256, threads=2),
            ).strip()
            candidate = re.sub(r"^[\"']|[\"']$", "", candidate).strip()
            if candidate:
                enhanced = candidate
                method = "model"

        return EnhancedPromptDraft(
            draft_id=str(uuid.uuid4()),
            original_prompt=original,
            enhanced_prompt=enhanced,
            status="pending_review",
            final_prompt=None,
            method=method,
            analysis=analysis.to_dict(),
        )

    def resolve(
        self,
        draft: EnhancedPromptDraft,
        action: ReviewAction,
        *,
        edited_prompt: Optional[str] = None,
        db: Optional[DatabaseManager] = None,
    ) -> str:
        """Apply human verification decision and optionally record in prompt_history."""
        if action == "approve":
            draft.status = "approved"
            draft.final_prompt = draft.enhanced_prompt
            accepted = True
        elif action == "edit":
            if edited_prompt is None or not edited_prompt.strip():
                raise ValueError("edited_prompt must be non-empty when action is 'edit'")
            draft.status = "edited"
            draft.final_prompt = edited_prompt.strip()
            draft.enhanced_prompt = draft.final_prompt
            accepted = True
        elif action == "skip":
            draft.status = "skipped"
            draft.final_prompt = draft.original_prompt
            accepted = False
        else:
            raise ValueError(f"Unsupported review action: {action}")

        if db is not None:
            db.prompt_history.record(
                original_prompt=draft.original_prompt,
                enhanced_prompt=draft.enhanced_prompt,
                accepted=accepted,
            )

        return draft.final_prompt

    @staticmethod
    def verify_ready_to_send(draft: EnhancedPromptDraft) -> str:
        """Ensure a draft has passed human verification before model dispatch."""
        if draft.status == "pending_review" or draft.final_prompt is None:
            raise PromptNotVerifiedError(
                "Prompt enhancement draft must be approved, edited, or skipped by the user before sending."
            )
        return draft.final_prompt
