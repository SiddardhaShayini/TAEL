"""llama.cpp provider implementation backed by llama-cpp-python (CPU-only)."""

from __future__ import annotations

import asyncio
import gc
from pathlib import Path
import threading
import time
from typing import Any, AsyncIterator, Dict, Iterator, Optional

import psutil

from ai.providers.base import GenerationConfig, IModelProvider, ModelProviderError


class LlamaCppProvider(IModelProvider):
    """CPU-safe GGUF model provider using llama-cpp-python."""

    def __init__(self) -> None:
        self._llm: Any = None
        self._model_path: Optional[str] = None
        self._model_name: Optional[str] = None
        self._n_ctx: int = 4096
        self._n_threads: int = 4
        self._n_batch: int = 256
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._generating = False

        self._stats: Dict[str, Any] = {
            "tokens_generated": 0,
            "prompt_eval_ms": 0.0,
            "generation_ms": 0.0,
            "tokens_per_second": 0.0,
            "load_time_ms": 0.0,
            "peak_ram_mb": 0.0,
            "cancelled": False,
        }

    @staticmethod
    def _process_rss_mb() -> float:
        return round(psutil.Process().memory_info().rss / (1024 * 1024), 2)

    def load(self, model_path: str, config: Dict[str, Any]) -> bool:
        resolved = Path(model_path)
        if not resolved.is_file():
            raise ModelProviderError(f"GGUF model file not found: {resolved}")

        # Always unload any previously loaded model first so 2 models never coexist in 8 GB RAM.
        self.unload()

        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise ModelProviderError(
                "llama-cpp-python is not installed. Run: python -m pip install -r requirements.txt"
            ) from exc

        model_cfg = config.get("model", config)
        caps = config.get("hardware_caps") or {}
        n_ctx = int(model_cfg.get("context_length", 4096))
        n_threads = min(int(model_cfg.get("threads", 4)), 4)
        n_batch = int(model_cfg.get("batch_size", 256))
        if caps:
            n_ctx = min(n_ctx, int(caps.get("max_context_length", n_ctx)))
            n_threads = min(n_threads, int(caps.get("max_threads", n_threads)))
            n_batch = min(n_batch, int(caps.get("max_batch_size", n_batch)))

        t0 = time.perf_counter()
        with self._lock:
            self._llm = Llama(
                model_path=str(resolved),
                n_ctx=n_ctx,
                n_threads=n_threads,
                n_threads_batch=n_threads,
                n_batch=n_batch,
                n_gpu_layers=0,
                use_mmap=True,
                use_mlock=False,
                verbose=False,
            )
            self._model_path = str(resolved)
            self._model_name = resolved.name
            self._n_ctx = n_ctx
            self._n_threads = n_threads
            self._n_batch = n_batch

        load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self._stats["load_time_ms"] = load_ms
        self._stats["peak_ram_mb"] = max(self._stats["peak_ram_mb"], self._process_rss_mb())
        return True

    def iter_tokens(self, prompt: str, params: GenerationConfig) -> Iterator[str]:
        """Synchronous token generator with immediate cancellation support."""
        if self._llm is None:
            raise ModelProviderError("No model is loaded. Call load() before generating.")

        self._cancel_event.clear()
        self._generating = True
        tokens_out = 0
        t_start = time.perf_counter()
        first_token_at: Optional[float] = None
        peak_ram = self._process_rss_mb()

        try:
            with self._lock:
                stream_iter = self._llm.create_completion(
                    prompt=prompt,
                    max_tokens=params.max_tokens,
                    temperature=params.temperature,
                    top_p=params.top_p,
                    stop=params.stop_sequences or [],
                    stream=True,
                )
                for chunk in stream_iter:
                    if self._cancel_event.is_set():
                        break
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    text = choices[0].get("text", "")
                    if not text:
                        continue
                    if first_token_at is None:
                        first_token_at = time.perf_counter()
                    tokens_out += 1
                    yield text
                    if tokens_out % 16 == 0:
                        peak_ram = max(peak_ram, self._process_rss_mb())
        finally:
            t_end = time.perf_counter()
            self._generating = False
            prompt_ms = ((first_token_at - t_start) * 1000.0) if first_token_at else 0.0
            gen_secs = (t_end - (first_token_at or t_start))
            gen_ms = gen_secs * 1000.0
            tps = (tokens_out / gen_secs) if (tokens_out > 0 and gen_secs > 0) else 0.0
            peak_ram = max(peak_ram, self._process_rss_mb())

            self._stats.update(
                {
                    "tokens_generated": tokens_out,
                    "prompt_eval_ms": round(prompt_ms, 2),
                    "generation_ms": round(gen_ms, 2),
                    "tokens_per_second": round(tps, 2),
                    "peak_ram_mb": round(peak_ram, 2),
                    "cancelled": self._cancel_event.is_set(),
                }
            )

    def generate(self, prompt: str, params: GenerationConfig) -> str:
        return "".join(self.iter_tokens(prompt, params))

    async def stream(self, prompt: str, params: GenerationConfig) -> AsyncIterator[str]:
        """Stream tokens asynchronously without blocking the event loop."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[Optional[tuple[str, Any]]] = asyncio.Queue()

        def _producer() -> None:
            try:
                for token in self.iter_tokens(prompt, params):
                    loop.call_soon_threadsafe(queue.put_nowait, ("token", token))
                loop.call_soon_threadsafe(queue.put_nowait, None)
            except Exception as exc:  # pragma: no cover - surfaced to consumer
                loop.call_soon_threadsafe(queue.put_nowait, ("error", exc))

        worker = threading.Thread(target=_producer, daemon=True)
        worker.start()

        while True:
            item = await queue.get()
            if item is None:
                break
            kind, payload = item
            if kind == "error":
                raise payload
            yield payload

    def cancel(self) -> None:
        self._cancel_event.set()

    def unload(self) -> None:
        self._cancel_event.set()
        with self._lock:
            if self._llm is not None:
                close_fn = getattr(self._llm, "close", None)
                if callable(close_fn):
                    try:
                        close_fn()
                    except Exception:
                        pass
                self._llm = None
            self._model_path = None
            self._model_name = None
        gc.collect()

    def health(self) -> Dict[str, Any]:
        return {
            "loaded": self._llm is not None,
            "generating": self._generating,
            "model_path": self._model_path,
            "model_name": self._model_name,
            "context_length": self._n_ctx,
            "threads": self._n_threads,
            "batch_size": self._n_batch,
            "rss_mb": self._process_rss_mb(),
        }

    def statistics(self) -> Dict[str, Any]:
        return dict(self._stats)
