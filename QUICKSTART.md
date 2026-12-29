# TAEL — Quickstart Guide

This guide gets you running **TAEL** locally on Windows 11 (target baseline: Intel Core i5, 8 GB RAM, CPU-only).

---

## Prerequisites

1. **Python 3.12+** (in `PATH`) with project dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
2. **Tesseract OCR** (optional, required only for scanned PDFs and image OCR):
   ```powershell
   winget install --id UB-Mannheim.TesseractOCR -e
   ```
3. **A Local GGUF Model** (default: `Ministral-3-3B-Instruct-2512-Q4_K_M.gguf`, ~2.00 GB).

---

## Option 1: Using the Windows Installer (`v6.1.1`)

1. Download and run `TAEL_6.1.0_x64-setup.exe` (or `TAEL_6.1.0_x64_en-US.msi`) from the release artifacts (built via `.\installer\build_windows.ps1`).
   - *Note:* A self-contained Python 3.12 runtime and `BAAI/bge-small-en-v1.5` ONNX embeddings are bundled inside the installer (no system Python required for end users). The `.gguf` LLM is kept separate due to installer size limits. Tesseract OCR is optional (only needed for scanned PDFs/image OCR).
2. Launch **TAEL** from your Desktop or Start Menu.
3. Open the **Models** tab and click **Browse GGUF...** to select your local `.gguf` model file — **or** copy it into:
   ```text
   %LOCALAPPDATA%\com.tael.app\ai\models\
   ```
   and click **Refresh → Load**.

---

## Option 2: Running from Source

1. Install **Rust** (`stable-x86_64-pc-windows-msvc`), **MSVC C++ Build Tools**, and **Node.js LTS**.
2. Install frontend and Python dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   cd frontend; npm install; cd ..
   ```
3. Place your `.gguf` model in `ai/models/` (default: `ai/models/Ministral-3-3B-Instruct-2512-Q4_K_M.gguf`).
4. Start the desktop app from the repository root:
   ```powershell
   $env:CARGO_BUILD_JOBS = "2"
   .\frontend\node_modules\.bin\tauri.cmd dev --config .\backend\tauri.conf.json
   ```
   *(Or: `npm --prefix frontend run tauri dev -- --config ../backend/tauri.conf.json`)*

---

## Using TAEL

- **Chat & Prompt Enhancement:** Type a prompt and review the editable **Enhanced Prompt Preview** (with Intent, Complexity, and Stack analysis badges) before clicking **Approve & Send**, **Send Edited**, or **Use Original**. You can toggle Prompt Enhancement or Adaptive Parameters in **Settings**, or click **Remember** on any message to save it directly.
- **Local Documents & Hybrid RAG:** Click **Upload File** inside Chat (or **Browse...** / drag-and-drop in the **Documents** tab) to index PDFs, DOCX, Markdown, code, text files, or images using hybrid FTS5 + `sqlite-vec` search with page citations. Uploading in Chat sets a **`Focused: <filename> ×`** chip so queries target that document.
- **Global Search (`Ctrl+K`):** Press `Ctrl+K` (or click the search icon in the sidebar) to search across Documents, Chats, and Memories.
- **Keyboard Shortcuts:** `Ctrl+N` (New Chat), `Ctrl+K` (Global Search), `Esc` (Stop Generation).
- **Memory & Privacy:** In the **Memory** tab, toggle **Remember Chats** (default `ON`), **Remember Personal Information** (default `OFF`), and **Remember Long-Term Memories** (default `OFF`) independently.
- **Hardware Monitoring:** The footer status pill shows live RAM RSS, free RAM, CPU %, degradation tier, and token speed (`tok/s`).

---

## Running Tests

```powershell
# Recommended: sequential 8 GB RAM-safe full test runner
.\tools\test_all.ps1

# Or run individual stages:
python tools/lint_boundaries.py
python -m pytest tests/ tael-agent/tests/ -q
npm --prefix frontend run build
cargo test --manifest-path backend/Cargo.toml --offline -j 2
```
