# TAEL AI v5 — Bundled & Runtime License Audit

**Project License:** Apache License 2.0 (`LICENSE`)  
**Audit Date:** 2026-12-21  

## Component License Table

| Component | Purpose | License | Commercial / Distribution Status |
|---|---|---|---|
| **Tauri v2** | Desktop shell & bundler | Apache-2.0 / MIT | Permissive — compliant |
| **React / ReactDOM** | UI library | MIT | Permissive — compliant |
| **TypeScript / Vite / Tailwind CSS** | Frontend build & styling | MIT | Permissive — compliant |
| **shadcn/ui** | UI primitives | MIT | Permissive — compliant |
| **Lucide Icons** | Vector icons | ISC | Permissive — compliant |
| **markdown-it** | Markdown parser | MIT | Permissive — compliant |
| **Shiki** | Code syntax highlighting | MIT | Permissive — compliant |
| **Rust (`rusqlite`, `serde`, `toml`)** | Native backend crates | MIT / Apache-2.0 | Permissive — compliant |
| **SQLite** | Embedded database | Public Domain | Permissive — compliant |
| **sqlite-vec** | Vector search extension | Apache-2.0 / MIT | Permissive — compliant |
| **llama.cpp / llama-cpp-python** | Local GGUF runtime | MIT | Permissive — compliant |
| **Ministral-3-3B-Instruct Q4_K_M** | Default local LLM | Apache-2.0 | Permissive — compliant |
| **BAAI/bge-small-en-v1.5** | Local 384-dim embeddings | MIT | Permissive — compliant |
| **ONNX Runtime / Tokenizers / NumPy** | CPU embedding inference | MIT / Apache-2.0 / BSD-3-Clause | Permissive — compliant |
| **Tesseract OCR** | Scanned PDF / image OCR | Apache-2.0 | Permissive — compliant |
| **psutil** | Hardware monitoring | BSD-3-Clause | Permissive — compliant |
| **loguru** | Rotating file logging | MIT | Permissive — compliant |
| **PyMuPDF (`pymupdf`)** | PDF text & page rendering | **AGPL-3.0** | **Copyleft Notice** (see below) |

## Actionable Note on PyMuPDF (AGPL-3.0)
- For personal/internal use or source distributions under compatible terms, PyMuPDF (`AGPL-3.0`) is free and open-source.
- Before distributing closed-source or non-AGPL standalone binary installers containing Python PDF dependencies, either comply with AGPL-3.0 source-disclosure terms or swap `ai/rag/parsers.py` to `pypdf` (BSD-3-Clause) + `pypdfium2` (Apache-2.0).
