<p align="center">
  <img src="assets/logo/tael-logo-wordmark.svg" alt="TAEL Logo" width="340" />
</p>

<h3 align="center">Task-Adaptive Efficient Language AI</h3>

<p align="center">
  A lightweight, local-first, privacy-first desktop AI assistant engineered for ordinary consumer hardware.<br />
  <strong>100% offline &bull; Zero cloud APIs &bull; Zero background services &bull; Apache 2.0</strong>
</p>

<p align="center">
  <a href="https://github.com/SiddardhaShayini/TAEL/releases/tag/v6.2.0"><img src="https://img.shields.io/badge/release-v6.2.0-2563eb?style=for-the-badge" alt="Release v6.2.0" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-16a34a?style=for-the-badge" alt="Apache 2.0 License" /></a>
  <img src="https://img.shields.io/badge/platform-Windows%2011%20x64-0078d4?style=for-the-badge&logo=windows" alt="Windows 11" />
  <img src="https://img.shields.io/badge/Tauri-v2-24c8db?style=for-the-badge&logo=tauri&logoColor=white" alt="Tauri v2" />
  <img src="https://img.shields.io/badge/llama.cpp-GGUF-f97316?style=for-the-badge" alt="llama.cpp" />
  <img src="https://img.shields.io/badge/SQLite-sqlite--vec-003b57?style=for-the-badge&logo=sqlite" alt="SQLite + sqlite-vec" />
  <img src="https://img.shields.io/badge/offline-100%25%20local-0f172a?style=for-the-badge" alt="100% Offline" />
</p>

<p align="center">
  <a href="QUICKSTART.md">Quickstart Guide</a> &bull;
  <a href="docs/LICENSE_AUDIT.md">License Audit</a> &bull;
  <a href="docs/RELEASE_CHECKLIST.md">Release Checklist</a> &bull;
  <a href="CONTRIBUTING.md">Contributing</a> &bull;
  <a href="CODE_OF_CONDUCT.md">Code of Conduct</a>
</p>

---

## Why TAEL?

Modern AI tooling forces users to choose between cloud-only subscriptions that send private files to third-party servers, or heavyweight local stacks (Electron, Docker, vector DB daemons) that exhaust 8 GB RAM laptops.

**TAEL** (Task-Adaptive Efficient Language AI) is built from the ground up for an **Intel Core i5, 8 GB RAM, CPU-only Windows 11 laptop**—combining native Tauri v2 performance, an integrated Assistant, human-verified prompt enhancement, task-adaptive inference parameters, local RAG, and zero-daemon lifecycle management.

---

## Current Capabilities (`v6.2` Ready for Release)

### Assistant

TAEL provides a lightweight local AI assistant with:

- Local LLM inference (`llama.cpp` GGUF, CPU-only)
- Deterministic `CapabilityRouter` (skips RAG/memory overhead on simple queries; flags temporal queries offline)
- Conversation & three-switch user-controlled memory (`remember_chats`, `remember_personal_info`, `remember_long_term`)
- Hybrid RAG (FTS5 + `sqlite-vec` RRF) with **100% permissive** PDF parsing (`pypdf` + optional `pypdfium2`/Tesseract OCR)
- Human-verified prompt enhancement
- Calm plain-language progress narration (`Understanding your request…`, `Searching your documents…`, `Generating response…`) with ARIA live updates

### Agent (`v6.2`)

TAEL Agent (`tael-agent` + `AgentView`) provides bounded, human-in-the-loop execution:

- Structured sequential planning (2–8 steps) with explicit plan approval
- SQLite-persisted resumable runs (`006_agent_runs.sql`: `agent_runs`, `agent_run_steps`, `agent_artifacts`) with timestamped pre-migration backup (`tael.db.bak.v<ver>.<timestamp>`)
- **Runs** history panel to inspect, resume, or delete saved runs across restarts
- Workspace isolation via `PathGuard` (root enforcement + TOCTOU revalidation)
- Interactive `PermissionGate` (`allow_once`, `allow_session`, `deny`) & SQLite `audit_log` (with automatic reconciliation of built-in tool risk levels)
- Built-in tools: `read_file`, `write_file` (unified diff preview & deterministic workspace summary generation), `list_dir`, `search_code`, `explain_code`, `rag_research`
- Collapsible **Activity details** drawer keeping raw tool observations out of the default UI
- Emergency RAM pause & immediate cancellation

### Measured Memory Footprint (Windows 11 x64, CPU-only, 8 GB RAM)

Measured live with `tauri dev` running locally (`Ministral-3-3B-Instruct-2512-Q4_K_M.gguf`):

| State | Approx. RAM Usage | Notes |
|---|---|---|
| **Model unloaded (idle)** | **~340 MB** | UI + Rust host + Python worker idle |
| **Model loaded (normal / idle)** | **~2270 MB** | Ready for instant local inference |
| **Model loaded (running / generating)** | **~2400 MB** | Active generation / RAG (+~130 MB delta) |
| **After closing window** | **0 MB / 0 processes** | Windows Job Object kills worker + checkpoints WAL |

> **Planned Next Versions:** Opt-in privacy-conscious **Internet Search** (`ISearchProvider`) and **ContextBudgetManager** arrive in **v6.3**; multi-workspace isolation and a more conversational, Codex-style **Agent loop** (GBNF-constrained tool calling) are planned for **v6.4+**.

---

## Key Capabilities

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>&#128274; Local-First &amp; Privacy-First</h3>
      All chat history, documents, embeddings, and inference stay strictly on your machine. Zero telemetry, zero cloud sync, and zero paid APIs.
    </td>
    <td width="50%" valign="top">
      <h3>&#9889; Hardware-Aware Degradation</h3>
      Continuous <code>psutil</code> monitoring across <strong>Normal</strong>, <strong>Constrained</strong>, <strong>Critical</strong>, and <strong>Emergency</strong> tiers automatically adjusts context, batch size, and threads before OOM crashes occur.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>&#10024; Human-Verified Prompt Enhancement</h3>
      Clarifies underspecified prompts into structured instructions and always shows an editable preview (<strong>Approve &amp; Send</strong>, <strong>Send Edited</strong>, or <strong>Use Original</strong>).
    </td>
    <td width="50%" valign="top">
      <h3>&#128218; 100% Local RAG + OCR</h3>
      Ingest PDFs (<strong>pypdf</strong>), Markdown/text, and scanned images (<strong>Tesseract OCR</strong>) into <code>sqlite-vec</code> using bundled <strong>BAAI/bge-small-en-v1.5</strong> ONNX embeddings.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>&#129504; Three-Switch User Memory</h3>
      Independent privacy toggles for <strong>Remember Chats</strong> (ON), <strong>Remember Personal Information</strong> (OFF), and <strong>Remember Long-Term Memories</strong> (OFF), with full view/edit/delete CRUD.
    </td>
    <td width="50%" valign="top">
      <h3>&#128268; Replaceable GGUF Models</h3>
      Unified <code>IModelProvider</code> interface powered by <code>llama.cpp</code>. Default: <code>Ministral-3-3B-Instruct-2512-Q4_K_M.gguf</code>. Swap in Qwen, Gemma, Phi, or SmolLM anytime.
    </td>
  </tr>
</table>

---

## Architecture Overview

```mermaid
flowchart TB
    UI["Desktop UI (Tauri v2 + React + TypeScript + shadcn/ui + Tailwind)"]
    Core["Rust Backend (Async IPC + Lifecycle + Native File Dialogs)"]
    AI["Python AI Worker (Prompt Enhancement, Adaptive Params, ContextBuilder, HardwareMonitor)"]
    LLM["llama.cpp (GGUF Runtime, CPU-only)"]
    RAG["Local RAG (pypdf + optional pypdfium2/Tesseract OCR + bge-small-en-v1.5 ONNX)"]
    DB[("SQLite + sqlite-vec (tael.db)")]

    UI <--> Core
    Core <--> AI
    AI <--> LLM
    AI <--> RAG
    Core <--> DB
    AI <--> DB
```

- **Zero Background Services:** Closing the window cancels active generation, unloads the model, terminates the worker, checkpoints SQLite WAL, and exits with `0` lingering processes.
- **Focused Document RAG:** Uploading a file in Chat automatically focuses retrieval on that document (`Focused: <filename> ×`).

---

## Technology Stack

| Layer | Technology | Role |
|---|---|---|
| **Desktop Shell** | Tauri v2 (WebView2) | Lightweight native Windows app & bundler |
| **Frontend** | React + TypeScript + Tailwind CSS + `shadcn/ui` + Lucide | ChatGPT-style workspace UI |
| **Rendering** | `markdown-it` + Shiki | Markdown & syntax-highlighted code blocks with copy button |
| **Native Backend** | Rust (`rusqlite`, `sqlite-vec`, `rfd`) | Async IPC, DB lifecycle, native file picker |
| **Local LLM** | `llama.cpp` (`llama-cpp-python`) | CPU-only quantized GGUF inference |
| **Embeddings & RAG** | `BAAI/bge-small-en-v1.5` (ONNX Runtime) + `pypdf` + optional `pypdfium2`/Tesseract OCR | 384-dim local vector retrieval & OCR |
| **Database** | SQLite + `sqlite-vec` | Single-file relational + vector storage (`tael.db`) |
| **Monitoring & Logs** | `psutil` + `loguru` | Hardware-aware degradation & rotating logs |
| **Config** | TOML (`config/default.toml`) | Human-editable configuration |

### What TAEL Will Never Depend On
No OpenAI/Anthropic/Gemini/HF Inference APIs, no LangChain/LangGraph/AutoGen/CrewAI, no Electron, no Docker, no Ollama runtime dependency, no PostgreSQL/Redis/ChromaDB/Milvus/Weaviate, and no cloud sync or background daemons.

---

## Quick Start

See **[QUICKSTART.md](QUICKSTART.md)** for full step-by-step instructions.

### Option A — Windows Installer (`v6.2.0`)
Download `TAEL_6.2.0_x64-setup.exe` (or `.msi`) from the [Releases](https://github.com/SiddardhaShayini/TAEL/releases/tag/v6.2.0) page, install it, and load your `.gguf` model via **Models → Browse GGUF...**.

### Option B — Run from Source
```powershell
python -m pip install -r requirements.txt
cd frontend; npm install; cd ..
$env:CARGO_BUILD_JOBS = "2"
.\frontend\node_modules\.bin\tauri.cmd dev --config .\backend\tauri.conf.json
```

> **Note on bundled `python-runtime/`:** If a local embeddable `python-runtime\python.exe` exists in the repo, TAEL uses it ahead of system Python. After dependency updates (such as the `v6.2` swap from `pymupdf` to `pypdf` + `pypdfium2`), sync it with:
> ```powershell
> python -m pip install --target .\python-runtime\Lib\site-packages --upgrade -r requirements.txt
> ```

### Build Windows Installers
```powershell
.\installer\build_windows.ps1
```
*(Outputs NSIS `.exe` and `.msi` installers in `backend/target/release/bundle/`.)*

---

## Documentation Map

| Document | Description |
|---|---|
| [QUICKSTART.md](QUICKSTART.md) | Step-by-step installation, model loading, RAG, and dev setup |
| [TAEL_Vision_Plan.md](TAEL_Vision_Plan.md) | Complete 26-section architecture, DB schema, and System Prompt |
| [docs/LICENSE_AUDIT.md](docs/LICENSE_AUDIT.md) | Full permissive license compliance table (v6.2) |
| [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) | Verification results & 30-minute target-laptop soak test |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute to TAEL |
| [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | Community standards & Contributor Covenant 2.1 |
| [LICENSE](LICENSE) | Apache License 2.0 (Open-Source License) |
| [LICENSE-COMMERCIAL.md](LICENSE-COMMERCIAL.md) | Commercial Use License (Enterprise / OEM / Proprietary) |

---

## Dual Licensing

TAEL is dual-licensed:
- **Open-Source:** [Apache License, Version 2.0](LICENSE)
- **Commercial:** [Commercial Use License](LICENSE-COMMERCIAL.md) (for proprietary distribution, white-label/managed offerings, or enterprise support/SLA)

---

<p align="center">
  Dual-licensed under <a href="LICENSE">Apache License 2.0</a> and <a href="LICENSE-COMMERCIAL.md">Commercial Use License</a>
</p>
