"""Task-Adaptive Parameter Engine v2 for TAEL AI v5 (Milestone 2)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Literal, Optional

from ai.analyzer import PromptAnalysis, PromptAnalyzer, PromptIntent
from ai.providers.base import GenerationConfig

TaskType = Literal["math_logic", "programming", "rag_factual", "creative", "general"]

_INTENT_PRESETS: Dict[PromptIntent, Dict[str, Any]] = {
    "math_reasoning": {"temperature": 0.1, "top_p": 0.85, "max_tokens": 1536},
    "debugging": {"temperature": 0.2, "top_p": 0.90, "max_tokens": 2048},
    "refactoring": {"temperature": 0.2, "top_p": 0.90, "max_tokens": 2048},
    "code_review": {"temperature": 0.2, "top_p": 0.88, "max_tokens": 2048},
    "architecture_design": {"temperature": 0.3, "top_p": 0.90, "max_tokens": 2048},
    "code_generation": {"temperature": 0.2, "top_p": 0.90, "max_tokens": 2048},
    "data_extraction": {"temperature": 0.1, "top_p": 0.85, "max_tokens": 1536},
    "document_query": {"temperature": 0.2, "top_p": 0.85, "max_tokens": 1536},
    "summarization": {"temperature": 0.25, "top_p": 0.88, "max_tokens": 1536},
    "comparison": {"temperature": 0.35, "top_p": 0.90, "max_tokens": 1536},
    "translation": {"temperature": 0.2, "top_p": 0.90, "max_tokens": 1536},
    "explanation": {"temperature": 0.4, "top_p": 0.90, "max_tokens": 1536},
    "qa_factual": {"temperature": 0.2, "top_p": 0.85, "max_tokens": 1024},
    "writing_editing": {"temperature": 0.65, "top_p": 0.92, "max_tokens": 1536},
    "brainstorming": {"temperature": 0.8, "top_p": 0.95, "max_tokens": 1536},
    "general_chat": {"temperature": 0.7, "top_p": 0.92, "max_tokens": 1536},
}


@dataclass
class AdaptiveResult:
    """Resolved task classification, PromptAnalysis, and final GenerationConfig."""

    task_type: TaskType
    adaptive_enabled: bool
    config: GenerationConfig
    analysis: Optional[PromptAnalysis] = None


class AdaptiveParameterEngine:
    """Detects task complexity/intent and produces hardware-bounded GenerationConfig."""

    def __init__(self, analyzer: Optional[PromptAnalyzer] = None) -> None:
        self.analyzer = analyzer or PromptAnalyzer()

    def detect_task(self, prompt: str, *, has_rag_context: bool = False) -> TaskType:
        return self.analyzer.analyze(prompt, has_rag_context=has_rag_context).recommended_task_type

    def resolve(
        self,
        prompt: str,
        app_config: Dict[str, Any],
        *,
        has_rag_context: bool = False,
        adaptive_enabled: Optional[bool] = None,
        manual_overrides: Optional[Dict[str, Any]] = None,
        hardware_caps: Optional[Dict[str, Any]] = None,
    ) -> AdaptiveResult:
        model_cfg = app_config.get("model", {})
        if adaptive_enabled is None:
            adaptive_enabled = bool(app_config.get("adaptive_parameters", {}).get("enabled", True))

        analysis = self.analyzer.analyze(prompt, has_rag_context=has_rag_context)
        task_type: TaskType = analysis.recommended_task_type

        if adaptive_enabled:
            preset = _INTENT_PRESETS[analysis.primary_intent]
            temperature = float(preset["temperature"])
            top_p = float(preset["top_p"])
            max_tokens = int(preset["max_tokens"])
            if has_rag_context and task_type == "rag_factual":
                temperature = min(temperature, 0.2)
                top_p = min(top_p, 0.85)
            if analysis.complexity == "high":
                max_tokens = max(max_tokens, 2048)
        else:
            temperature = float(model_cfg.get("temperature", 0.7))
            top_p = float(model_cfg.get("top_p", 0.9))
            max_tokens = int(model_cfg.get("max_tokens", 1024))

        context_length = int(model_cfg.get("context_length", 4096))
        threads = int(model_cfg.get("threads", 4))
        batch_size = int(model_cfg.get("batch_size", 256))

        if manual_overrides:
            if "temperature" in manual_overrides:
                temperature = float(manual_overrides["temperature"])
            if "top_p" in manual_overrides:
                top_p = float(manual_overrides["top_p"])
            if "max_tokens" in manual_overrides:
                max_tokens = int(manual_overrides["max_tokens"])

        # Hardware caps always take precedence to prevent OOM on 8 GB CPU-only systems.
        if hardware_caps:
            if "max_context_length" in hardware_caps:
                context_length = min(context_length, int(hardware_caps["max_context_length"]))
            if "max_tokens" in hardware_caps:
                max_tokens = min(max_tokens, int(hardware_caps["max_tokens"]))
            if "max_threads" in hardware_caps:
                threads = min(threads, int(hardware_caps["max_threads"]))
            if "max_batch_size" in hardware_caps:
                batch_size = min(batch_size, int(hardware_caps["max_batch_size"]))

        return AdaptiveResult(
            task_type=task_type,
            adaptive_enabled=adaptive_enabled,
            config=GenerationConfig(
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                context_length=context_length,
                threads=threads,
                batch_size=batch_size,
            ),
            analysis=analysis,
        )
