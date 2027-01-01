"""Unified deterministic CapabilityRouter for TAEL v6.2.

Zero extra dependencies, zero LLM calls, <1 ms typical execution.
Routes every request to the minimum required capabilities while preserving
offline-first, resource-aware, and human-controlled defaults.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any, Dict, List, Literal, Optional

from ai.analyzer import ComplexityLevel, PromptAnalysis, PromptAnalyzer

RouteMode = Literal["direct", "rag", "agent_handoff"]
ReasoningBudget = Literal["minimal", "standard", "extended"]

# Explicit temporal / current-external-fact signals.
_TEMPORAL_PATTERNS = re.compile(
    r"\b("
    r"today|yesterday|tomorrow|tonight|right now|currently|at the moment|"
    r"latest|newest|most recent|recent news|breaking news|this week|this month|this year|"
    r"up[- ]to[- ]date|release notes|changelog|what'?s new|"
    r"current (?:ceo|president|prime minister|leader|version|price|status|weather|score|stock)|"
    r"who is the (?:ceo|president|prime minister|founder|cfo|cto|owner|head|director|current)|"
    r"weather in|forecast for|stock price|share price|exchange rate|price of|"
    r"features of\b.{0,40}\bv?\d+\.\d+|"
    r"gpt[- ]?\d+(?:\.\d+)?|gemini[- ]?\d+(?:\.\d+)?|claude[- ]?\d+(?:\.\d+)?|"
    r"search (?:the )?(?:web|online|internet)|look up online|verify online|"
    r"202[6-9]|203\d"
    r")\b",
    re.IGNORECASE,
)

# Evergreen / static phrasing that should never trigger web search on its own.
_EVERGREEN_STATIC_PATTERNS = re.compile(
    r"^\s*(?:"
    r"what is (?:a |an |the )?(?:python|rust|javascript|typescript|sql|sqlite|html|css|http|"
    r"recursion|algorithm|binary tree|hash map|api|rest|json|git|docker|linux|memory|cpu)|"
    r"explain (?:recursion|oop|inheritance|polymorphism|closures|promises|async|sql joins|"
    r"big[- ]?o|binary search|dynamic programming|tcp|udp|dns)|"
    r"how does (?:a |an )?(?:compiler|garbage collector|hash table|b-tree|mutex|thread) work|"
    r"write a (?:haiku|poem|story|joke|summary|function|script)"
    r")\b",
    re.IGNORECASE,
)

# Explicit workspace / filesystem / multi-step codebase action signals.
_WORKSPACE_ACTION_PATTERNS = re.compile(
    r"\b("
    r"in (?:this|the|my) (?:repo|repository|project|codebase|workspace|folder|directory)|"
    r"(?:list|explore|browse|show|inspect|summarize|overview of) (?:the )?(?:project )?(?:files|dir|directory|folder|workspace|repo|repository|project)|"
    r"search (?:code|files|repo|project|workspace)|"
    r"find (?:in )?(?:code|files|repo|symbol|function|class)|"
    r"(?:read|open|edit|modify|update|write(?: to)?|create|save(?: to)?) (?:a |an |the )?(?:file|[\w.-]+\.(?:txt|md|json|csv|toml|yaml|yml|py|ts|tsx|js|rs|html))|"
    r"project (?:directory|folder|structure|files)|"
    r"refactor (?:the )?(?:repo|codebase|project|module|file)|"
    r"fix (?:the )?bug in|grep|workspace"
    r")\b",
    re.IGNORECASE,
)

# Signals that clearly refer to local user-uploaded documents.
_DOC_REFERENCE_PATTERNS = re.compile(
    r"\b("
    r"(?:in|from|search|read|check|summarize) (?:this|the|my|that) (?:document|doc|pdf|file|notes|paper|report|manual)|"
    r"according to (?:this|that|the|my) (?:document|doc|pdf|file|notes|paper|report|manual)|"
    r"uploaded (?:document|doc|pdf|file)|cite (?:the )?(?:page|section|source)|"
    r"page \d+|section \d+"
    r")\b",
    re.IGNORECASE,
)

# Conversational / static intents that should skip unnecessary retrieval when no docs are focused.
_DIRECT_INTENTS = frozenset(
    {"general_chat", "brainstorming", "math_reasoning", "translation", "writing_editing", "explanation"}
)

_HIGH_AGENT_INTENTS = frozenset(
    {"debugging", "refactoring", "code_review", "code_generation", "architecture_design"}
)


@dataclass(frozen=True)
class RoutingDecision:
    """Typed routing decision emitted by CapabilityRouter before inference or planning."""

    mode: RouteMode
    complexity: ComplexityLevel
    needs_memory: bool
    needs_rag: bool
    needs_workspace: bool
    needs_web_search: bool
    reasoning_budget: ReasoningBudget
    reasons: tuple[str, ...] = ()
    web_search_allowed: bool = False
    offline_only: bool = True

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["reasons"] = list(self.reasons)
        return data


class CapabilityRouter:
    """Deterministic task-adaptive router composing PromptAnalyzer."""

    def __init__(self, analyzer: Optional[PromptAnalyzer] = None) -> None:
        self.analyzer = analyzer or PromptAnalyzer()

    def route(
        self,
        prompt: str,
        *,
        use_rag: bool = False,
        has_focused_document: bool = False,
        workspace: Optional[str] = None,
        remember_memory: bool = True,
        offline_only: bool = True,
        allow_network_tools: bool = False,
        analysis: Optional[PromptAnalysis] = None,
    ) -> RoutingDecision:
        """Compute minimum required capabilities for a prompt without loading any LLM."""
        text = prompt.strip()
        has_doc_context = bool(use_rag or has_focused_document)
        parsed = analysis or self.analyzer.analyze(text, has_rag_context=has_doc_context)
        reasons: List[str] = []

        # 1. Temporal / current external-fact detection (signal only in v6.2).
        is_explicit_evergreen = bool(_EVERGREEN_STATIC_PATTERNS.search(text))
        needs_web_search = bool(_TEMPORAL_PATTERNS.search(text)) and not is_explicit_evergreen
        if _DOC_REFERENCE_PATTERNS.search(text) and "online" not in text.lower():
            # Document-grounded questions refer to local files, not live web.
            needs_web_search = False
        web_search_allowed = bool(needs_web_search and not offline_only and allow_network_tools)
        if needs_web_search:
            reasons.append("temporal_or_external_fact")
            if offline_only:
                reasons.append("temporal_query_offline_suppressed")
            elif not allow_network_tools:
                reasons.append("network_tools_disabled")

        # 2. Memory necessity (strictly honors user privacy toggle).
        if not remember_memory:
            needs_memory = False
            reasons.append("memory_disabled")
        else:
            needs_memory = bool(parsed.needs_memory)
            if needs_memory:
                reasons.append("memory_relevant")

        # 3. Local RAG necessity (explicit user focus/toggle OR document phrasing).
        doc_referenced = bool(_DOC_REFERENCE_PATTERNS.search(text))
        if has_doc_context:
            needs_rag = True
            reasons.append("focused_document_or_rag_enabled")
        elif doc_referenced or (parsed.needs_rag and parsed.primary_intent not in _DIRECT_INTENTS):
            needs_rag = True
            reasons.append("document_reference_detected")
        else:
            needs_rag = False

        # 4. Workspace tool necessity.
        has_workspace = bool(workspace and str(workspace).strip())
        workspace_signal = bool(_WORKSPACE_ACTION_PATTERNS.search(text))
        if has_workspace and (workspace_signal or parsed.primary_intent in _HIGH_AGENT_INTENTS):
            needs_workspace = True
            reasons.append("workspace_task_detected")
        else:
            needs_workspace = False

        # 5. Primary mode selection.
        if needs_workspace:
            mode: RouteMode = "agent_handoff"
            reasons.append("route_agent_handoff")
        elif needs_rag:
            mode = "rag"
            reasons.append("route_rag")
        else:
            mode = "direct"
            reasons.append("route_direct")

        # 6. Task-adaptive reasoning budget.
        if parsed.complexity == "high" or parsed.needs_step_by_step or (
            mode == "agent_handoff" and parsed.complexity != "low"
        ):
            reasoning_budget: ReasoningBudget = "extended"
        elif parsed.complexity == "low" and mode == "direct" and not needs_memory and not needs_web_search:
            reasoning_budget = "minimal"
        else:
            reasoning_budget = "standard"

        return RoutingDecision(
            mode=mode,
            complexity=parsed.complexity,
            needs_memory=needs_memory,
            needs_rag=needs_rag,
            needs_workspace=needs_workspace,
            needs_web_search=needs_web_search,
            reasoning_budget=reasoning_budget,
            reasons=tuple(reasons),
            web_search_allowed=web_search_allowed,
            offline_only=bool(offline_only),
        )


__all__ = ["CapabilityRouter", "ReasoningBudget", "RouteMode", "RoutingDecision"]
