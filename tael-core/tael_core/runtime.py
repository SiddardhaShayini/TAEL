"""Core model runtime interfaces, registry helpers, and llama.cpp provider exports."""

from __future__ import annotations

import tael_core  # noqa: F401  (ensures repo root on sys.path)

from ai.models.gguf_inspector import GgufMetadata, inspect_gguf
from ai.models.registry import infer_quantization, sync_local_models
from ai.providers.base import GenerationConfig, IModelProvider, ModelProviderError
from ai.providers.llama_cpp_provider import LlamaCppProvider

__all__ = [
    "GenerationConfig",
    "GgufMetadata",
    "IModelProvider",
    "LlamaCppProvider",
    "ModelProviderError",
    "infer_quantization",
    "inspect_gguf",
    "sync_local_models",
]
