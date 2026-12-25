"""Unit tests for TAEL v6.0 Milestone 3: tael-core models & hardware compatibility."""

from __future__ import annotations

from pathlib import Path
import struct
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
if str(TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_CORE_DIR))

from tael_core.models import (
    GgufMetadata,
    discover_gguf_models,
    evaluate_model_compatibility,
    inspect_gguf,
)


def _sample_meta(estimated_ram_mb: float) -> GgufMetadata:
    return GgufMetadata(
        file_path="ai/models/sample-Q4_K_M.gguf",
        filename="sample-Q4_K_M.gguf",
        valid_gguf=True,
        version=3,
        architecture="llama",
        model_name="Sample 3B",
        quantization="Q4_K_M",
        context_length=4096,
        file_size_mb=1800.0,
        estimated_ram_mb=estimated_ram_mb,
    )


class TestTaelCoreMilestone3(unittest.TestCase):
    def test_compatibility_tiers_fits_tight_exceeds(self) -> None:
        meta = _sample_meta(2200.0)

        fits = evaluate_model_compatibility(meta, available_ram_mb=3500.0)
        self.assertEqual(fits.status, "fits")
        self.assertEqual(fits.recommended_ctx, 4096)

        tight = evaluate_model_compatibility(meta, available_ram_mb=2600.0)
        self.assertEqual(tight.status, "tight")
        self.assertEqual(tight.recommended_ctx, 2048)

        exceeds = evaluate_model_compatibility(meta, available_ram_mb=2000.0)
        self.assertEqual(exceeds.status, "exceeds")
        self.assertEqual(exceeds.recommended_ctx, 1024)

    def test_discover_gguf_models_deduplicates_by_filename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dir_a = Path(tmp) / "a"
            dir_b = Path(tmp) / "b"
            dir_a.mkdir()
            dir_b.mkdir()
            (dir_a / "model1.gguf").write_bytes(b"GGUF")
            (dir_b / "model1.gguf").write_bytes(b"GGUF")
            (dir_b / "model2.gguf").write_bytes(b"GGUF")

            found = discover_gguf_models([dir_a, dir_b])
            self.assertEqual([p.name for p in found], ["model1.gguf", "model2.gguf"])

    def test_inspect_gguf_reads_minimal_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gguf = Path(tmp) / "mini-Q4_K_M.gguf"
            # GGUF v3 header with 0 tensors, 0 kv pairs
            gguf.write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 0, 0))
            meta = inspect_gguf(gguf)
            self.assertTrue(meta.valid_gguf)
            self.assertEqual(meta.version, 3)
            self.assertEqual(meta.quantization, "Q4_K_M")


if __name__ == "__main__":
    unittest.main()
