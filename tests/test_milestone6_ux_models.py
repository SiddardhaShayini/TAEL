"""Unit & integration tests for Milestone 6: GGUF Inspector, Session Rename/Export & Config Reset."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import tempfile
import unittest

from ai.memory import MemoryManager
from ai.models.gguf_inspector import inspect_gguf
from config import load_config
from database import DatabaseManager


def _pack_gguf_str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("<Q", len(b)) + b


def _build_synthetic_gguf() -> bytes:
    # Magic + version=3 + tensor_count=0 + kv_count=3
    buf = bytearray(b"GGUF")
    buf.extend(struct.pack("<IQQ", 3, 0, 3))
    # 1. general.architecture = "llama" (type 8 = string)
    buf.extend(_pack_gguf_str("general.architecture"))
    buf.extend(struct.pack("<I", 8))
    buf.extend(_pack_gguf_str("llama"))
    # 2. general.name = "TinyTest-3B"
    buf.extend(_pack_gguf_str("general.name"))
    buf.extend(struct.pack("<I", 8))
    buf.extend(_pack_gguf_str("TinyTest-3B"))
    # 3. llama.context_length = 8192 (type 4 = uint32)
    buf.extend(_pack_gguf_str("llama.context_length"))
    buf.extend(struct.pack("<II", 4, 8192))
    return bytes(buf)


class TestMilestone6UxModels(unittest.TestCase):
    def test_gguf_header_inspector_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gguf = Path(tmp) / "TinyTest-3B-Q4_K_M.gguf"
            gguf.write_bytes(_build_synthetic_gguf())
            meta = inspect_gguf(gguf)
            self.assertTrue(meta.valid_gguf)
            self.assertEqual(meta.version, 3)
            self.assertEqual(meta.architecture, "llama")
            self.assertEqual(meta.model_name, "TinyTest-3B")
            self.assertEqual(meta.quantization, "Q4_K_M")
            self.assertEqual(meta.context_length, 8192)
            self.assertGreater(meta.estimated_ram_mb, 0.0)

            bad = Path(tmp) / "not_a_gguf.gguf"
            bad.write_bytes(b"NOT_GGUF_DATA")
            meta_bad = inspect_gguf(bad, default_ctx=4096)
            self.assertFalse(meta_bad.valid_gguf)
            self.assertEqual(meta_bad.context_length, 4096)

    def test_session_rename_and_export_markdown_json(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            with DatabaseManager(Path(tmp) / "tael.db") as db:
                mgr = MemoryManager(db, cfg)
                sess = mgr.create_session("Initial Title")
                mgr.add_message(sess["id"], "user", "Hello TAEL")
                mgr.add_message(sess["id"], "assistant", "Hi! Running 100% locally.")

                renamed = mgr.rename_session(sess["id"], "Renamed Local Chat")
                self.assertIsNotNone(renamed)
                assert renamed is not None
                self.assertEqual(renamed["title"], "Renamed Local Chat")

                md = mgr.export_session(sess["id"], fmt="markdown")
                self.assertIn("# Renamed Local Chat", md)
                self.assertIn("Hello TAEL", md)

                js = json.loads(mgr.export_session(sess["id"], fmt="json"))
                self.assertEqual(js["title"], "Renamed Local Chat")
                self.assertEqual(len(js["messages"]), 2)
