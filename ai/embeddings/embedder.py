"""On-demand CPU ONNX embedder for BAAI/bge-small-en-v1.5 (384-dim)."""

from __future__ import annotations

import gc
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from config.config_loader import PROJECT_ROOT

DEFAULT_EMBEDDING_MODEL_DIR = PROJECT_ROOT / "ai" / "embeddings" / "models" / "bge-small-en-v1.5"


class EmbedderError(RuntimeError):
    """Raised when loading or running the local embedding model fails."""


class BgeSmallEmbedder:
    """CPU-only ONNX Runtime wrapper for BAAI/bge-small-en-v1.5 with load/unload."""

    def __init__(
        self,
        model_dir: Path | str = DEFAULT_EMBEDDING_MODEL_DIR,
        *,
        threads: int = 2,
        max_length: int = 512,
    ) -> None:
        self.model_dir = Path(model_dir)
        self.threads = min(max(1, int(threads)), 4)
        self.max_length = max_length
        self._session: Any = None
        self._tokenizer: Any = None

    @property
    def is_loaded(self) -> bool:
        return self._session is not None and self._tokenizer is not None

    def load(self) -> None:
        """Load ONNX session and tokenizer on demand."""
        if self.is_loaded:
            return

        onnx_path = self.model_dir / "onnx" / "model.onnx"
        if not onnx_path.is_file():
            onnx_path = self.model_dir / "model.onnx"
        tok_path = self.model_dir / "tokenizer.json"

        if not onnx_path.is_file() or not tok_path.is_file():
            raise EmbedderError(
                f"Local BAAI/bge-small-en-v1.5 files not found in {self.model_dir}. "
                "Expected onnx/model.onnx and tokenizer.json."
            )

        import onnxruntime as ort
        from tokenizers import Tokenizer

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = self.threads
        opts.inter_op_num_threads = 1

        self._session = ort.InferenceSession(
            str(onnx_path),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        tokenizer = Tokenizer.from_file(str(tok_path))
        tokenizer.enable_truncation(max_length=self.max_length)
        tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self._tokenizer = tokenizer

    def unload(self) -> None:
        """Release ONNX session and tokenizer to reclaim RAM."""
        self._session = None
        self._tokenizer = None
        gc.collect()

    def embed_batch(self, texts: Sequence[str]) -> List[List[float]]:
        """Encode a small batch of texts into L2-normalized 384-dim float vectors."""
        if not texts:
            return []
        if not self.is_loaded:
            self.load()

        encodings = self._tokenizer.encode_batch(list(texts))
        input_ids = np.array([e.ids for e in encodings], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)

        inputs: Dict[str, Any] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        session_input_names = {inp.name for inp in self._session.get_inputs()}
        if "token_type_ids" in session_input_names:
            inputs["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

        outputs = self._session.run(None, inputs)
        # BGE uses CLS token pooling (index 0) followed by L2 normalization.
        cls_embeddings = outputs[0][:, 0, :]
        norms = np.linalg.norm(cls_embeddings, axis=1, keepdims=True)
        norms = np.where(norms == 0.0, 1.0, norms)
        normalized = cls_embeddings / norms
        return normalized.astype(np.float32).tolist()

    def embed_texts(self, texts: Sequence[str], *, batch_size: int = 8) -> List[List[float]]:
        """Encode texts in bounded small batches with periodic garbage collection."""
        if not texts:
            return []
        bs = max(1, min(int(batch_size), 32))
        all_vectors: List[List[float]] = []
        for idx in range(0, len(texts), bs):
            batch = texts[idx : idx + bs]
            all_vectors.extend(self.embed_batch(batch))
            if idx > 0 and (idx // bs) % 4 == 0:
                gc.collect()
        return all_vectors
