"""Unified AI Engine orchestrator for TAEL AI v5."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from ai.analyzer import PromptAnalysis, PromptAnalyzer
from ai.enhancement import EnhancedPromptDraft, PromptEnhancer, ReviewAction
from ai.hardware import HardwareMonitor
from ai.inference import BuiltContext, ContextBuilder
from ai.memory import MemoryManager
from ai.rag import RagPipeline
from ai.parameters import AdaptiveParameterEngine, AdaptiveResult
from ai.prompts import TAEL_SYSTEM_PROMPT
from ai.providers.base import IModelProvider
from ai.router import CapabilityRouter, RoutingDecision
from config import load_config
from database import DatabaseManager


@dataclass
class PreparedInference:
    """Fully prepared, verified, token-bounded inference payload."""

    approved_prompt: str
    context: BuiltContext
    parameters: AdaptiveResult
    routing: Optional[RoutingDecision] = None


class AIEngine:
    """Coordinates Prompt Enhancement, Adaptive Parameters, Hardware Caps, and ContextBuilder."""

    def __init__(
        self,
        app_config: Optional[Dict[str, Any]] = None,
        hardware_monitor: Optional[HardwareMonitor] = None,
    ) -> None:
        self.config = app_config or load_config()
        self.analyzer = PromptAnalyzer()
        self.router = CapabilityRouter(self.analyzer)
        self.enhancer = PromptEnhancer(self.analyzer)
        self.adaptive = AdaptiveParameterEngine(self.analyzer)
        self.context_builder = ContextBuilder()
        self.hardware_monitor = hardware_monitor or HardwareMonitor(self.config)

    def analyze_prompt(self, prompt: str, *, has_rag_context: bool = False) -> PromptAnalysis:
        return self.analyzer.analyze(prompt, has_rag_context=has_rag_context)

    def route_prompt(
        self,
        prompt: str,
        *,
        use_rag: bool = False,
        has_focused_document: bool = False,
        workspace: Optional[str] = None,
        remember_memory: Optional[bool] = None,
    ) -> RoutingDecision:
        mem_cfg = self.config.get("memory", {})
        app_cfg = self.config.get("app", {})
        sec_cfg = self.config.get("security", {})
        mem_enabled = (
            remember_memory
            if remember_memory is not None
            else bool(
                mem_cfg.get("remember_personal_info", False)
                or mem_cfg.get("remember_long_term", False)
            )
        )
        return self.router.route(
            prompt,
            use_rag=use_rag,
            has_focused_document=has_focused_document,
            workspace=workspace,
            remember_memory=mem_enabled,
            offline_only=bool(app_cfg.get("offline_only", True)),
            allow_network_tools=bool(sec_cfg.get("allow_network_tools", False)),
        )

    def create_enhancement_draft(
        self,
        raw_prompt: str,
        *,
        provider: Optional[IModelProvider] = None,
        use_model: bool = False,
    ) -> EnhancedPromptDraft:
        return self.enhancer.enhance(raw_prompt, provider=provider, use_model=use_model)

    def resolve_draft(
        self,
        draft: EnhancedPromptDraft,
        action: ReviewAction,
        *,
        edited_prompt: Optional[str] = None,
        db: Optional[DatabaseManager] = None,
    ) -> str:
        return self.enhancer.resolve(draft, action, edited_prompt=edited_prompt, db=db)

    def prepare_from_draft(
        self,
        draft: EnhancedPromptDraft,
        *,
        memories: Sequence[str] = (),
        rag_chunks: Sequence[str] = (),
        history: Sequence[Dict[str, str]] = (),
        adaptive_enabled: Optional[bool] = None,
        manual_overrides: Optional[Dict[str, Any]] = None,
        hardware_caps: Optional[Dict[str, Any]] = None,
    ) -> PreparedInference:
        approved = self.enhancer.verify_ready_to_send(draft)
        return self.prepare_prompt(
            approved,
            memories=memories,
            rag_chunks=rag_chunks,
            history=history,
            adaptive_enabled=adaptive_enabled,
            manual_overrides=manual_overrides,
            hardware_caps=hardware_caps,
        )

    def prepare_prompt(
        self,
        approved_prompt: str,
        *,
        memories: Optional[Sequence[str]] = None,
        rag_chunks: Optional[Sequence[str]] = None,
        history: Optional[Sequence[Dict[str, str]]] = None,
        memory_manager: Optional[MemoryManager] = None,
        rag_pipeline: Optional[RagPipeline] = None,
        use_rag: bool = False,
        rag_document_id: Optional[str] = None,
        session_id: Optional[str] = None,
        adaptive_enabled: Optional[bool] = None,
        manual_overrides: Optional[Dict[str, Any]] = None,
        hardware_caps: Optional[Dict[str, Any]] = None,
    ) -> PreparedInference:
        mem_cfg = self.config.get("memory", {})
        app_cfg = self.config.get("app", {})
        sec_cfg = self.config.get("security", {})
        if memory_manager is not None:
            ms = memory_manager.get_settings()
            if isinstance(ms, dict):
                mem_enabled = bool(
                    ms.get("remember_personal_info", False)
                    or ms.get("remember_long_term", False)
                )
            else:
                mem_enabled = bool(
                    getattr(ms, "remember_personal_info", False)
                    or getattr(ms, "remember_long_term", False)
                )
        else:
            mem_enabled = bool(
                mem_cfg.get("remember_personal_info", False)
                or mem_cfg.get("remember_long_term", False)
            )
        routing = self.router.route(
            approved_prompt,
            use_rag=use_rag,
            has_focused_document=bool(rag_document_id),
            remember_memory=mem_enabled,
            offline_only=bool(app_cfg.get("offline_only", True)),
            allow_network_tools=bool(sec_cfg.get("allow_network_tools", False)),
        )

        resolved_memories: Sequence[str] = (
            memories
            if memories is not None
            else (
                memory_manager.retrieve_relevant_memories(approved_prompt)
                if (memory_manager is not None and mem_enabled)
                else ()
            )
        )
        resolved_rag: Sequence[str] = (
            rag_chunks
            if rag_chunks is not None
            else (
                rag_pipeline.retrieve_texts(approved_prompt, document_id=rag_document_id)
                if (rag_pipeline is not None and (use_rag or rag_document_id or routing.needs_rag))
                else ()
            )
        )
        resolved_history: List[Dict[str, str]] = list(
            history
            if history is not None
            else (
                memory_manager.get_conversation_history(session_id)
                if (memory_manager is not None and session_id is not None)
                else ()
            )
        )
        # Prevent duplicating the current user prompt if it was already persisted before streaming.
        if (
            resolved_history
            and resolved_history[-1].get("role") == "user"
            and resolved_history[-1].get("content", "").strip() == approved_prompt.strip()
        ):
            resolved_history.pop()

        effective_caps = hardware_caps
        if effective_caps is None and self.hardware_monitor is not None:
            effective_caps = self.hardware_monitor.current_policy().to_hardware_caps()

        params = self.adaptive.resolve(
            approved_prompt,
            self.config,
            has_rag_context=bool(resolved_rag),
            adaptive_enabled=adaptive_enabled,
            manual_overrides=manual_overrides,
            hardware_caps=effective_caps,
        )
        context = self.context_builder.build(
            approved_prompt,
            system_prompt=TAEL_SYSTEM_PROMPT,
            memories=resolved_memories,
            rag_chunks=resolved_rag,
            history=resolved_history,
            context_length=params.config.context_length,
            reserved_output_tokens=params.config.max_tokens,
        )
        return PreparedInference(
            approved_prompt=approved_prompt,
            context=context,
            parameters=params,
            routing=routing,
        )
