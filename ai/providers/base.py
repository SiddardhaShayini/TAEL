"""Unified model provider interface for TAEL AI v5 (TAEL_Vision_Plan.md §11)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, List, Optional


class ModelProviderError(RuntimeError):
    """Raised when loading, streaming, or unloading a local model fails."""


@dataclass
class GenerationConfig:
    """Sampling and hardware-bounded generation parameters."""

    temperature: float = 0.7
    top_p: float = 0.9
    max_tokens: int = 1024
    context_length: int = 4096
    threads: int = 4
    batch_size: int = 256
    stop_sequences: Optional[List[str]] = None


class IModelProvider(ABC):
    """Unified interface for all local GGUF model runtimes."""

    @abstractmethod
    def load(self, model_path: str, config: Dict[str, Any]) -> bool:
        """Load model weights into memory with specified hardware constraints."""
        ...

    @abstractmethod
    def generate(self, prompt: str, params: GenerationConfig) -> str:
        """Run synchronous completion and return full text."""
        ...

    @abstractmethod
    async def stream(self, prompt: str, params: GenerationConfig) -> AsyncIterator[str]:
        """Stream generated tokens asynchronously."""
        ...

    @abstractmethod
    def cancel(self) -> None:
        """Abort an in-flight generation immediately."""
        ...

    @abstractmethod
    def unload(self) -> None:
        """Release model weights and free RAM."""
        ...

    @abstractmethod
    def health(self) -> Dict[str, Any]:
        """Return runtime status, loaded model name, and memory footprint."""
        ...

    @abstractmethod
    def statistics(self) -> Dict[str, Any]:
        """Return tokens/sec, prompt eval time, and total tokens generated."""
        ...
