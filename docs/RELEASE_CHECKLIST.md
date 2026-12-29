# TAEL v6.1.1 — Release & Soak-Test Checklist

**Target Baseline:** Windows 11 x64, Intel Core i5 (CPU-only), 8 GB RAM  

## Automated Verification Summary
- [x] **Boundary & Contract Linter (`python tools/lint_boundaries.py`):** Enforces `tael-core` isolation and `shared/ipc_contract.json` alignment.
- [x] **Python Unit, Integration & Regression Suite (`python -m pytest tests/ tael-agent/tests/ -q`):** Phase 1–9, v6.0, v6.1 Agent M1–M4, and v6.1.1 stability regression tests passing.
- [x] **8 GB Hardware Soak Test (`tests/soak/test_8gb_soak.py`):** 50-turn chat + memory + hybrid RAG + permission gate soak passes with bounded RSS drift and clean SQLite WAL checkpoint.
- [x] **Frontend Production Build (`npm --prefix frontend run build`):** `tsc --noEmit && vite build` passing.
- [x] **Rust Compile Check (`cargo check --manifest-path backend/Cargo.toml --offline`):** Passing (including Windows Job Object & unified `001..005` migrations).
- [ ] **Rust Unit Tests (`cargo test --manifest-path backend/Cargo.toml`):** Requires Visual Studio C++ Build Tools (`link.exe`) on host or PR CI (`windows-latest`).
- [x] **Zero Residual Processes Design:** Windows `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` Job Object + `shutdown` IPC + SQLite `PRAGMA wal_checkpoint(TRUNCATE)` on exit.

## Packaging & Release Notes (v6.1.1)
- **Self-Contained Runtime:** Run `.\installer\build_windows.ps1` (without `-SkipPythonBundle`) to stage Python 3.12 embeddable + `requirements.txt` into `python-runtime/` before building NSIS/MSI installers.
- **Tesseract OCR:** Optional external dependency; non-OCR PDFs/Markdown/text work out of the box, and scanned-image OCR degrades gracefully if Tesseract is not installed.
- **Updates:** `Settings -> About -> Check for Updates` performs an HTTPS-only manifest & SHA-256 check when `offline_only` is disabled; full Ed25519 self-updating installer orchestration is scheduled for **v6.2**.

## Manual Target-Laptop Soak Test (Release Gate)
1. Disable Wi-Fi / network adapter to verify 100% offline operation.
2. On a clean Windows 11 VM (no system Python), install the generated NSIS (`.exe`) or MSI (`.msi`) installer from `backend/target/release/bundle/`.
3. Launch **TAEL**, verify cold UI startup (`< 2.5s`), load a GGUF model, and test Chat + RAG + Agent (`rag_search` & workspace tools) + Cancel mid-run.
4. Close the window (and test forced Task Manager termination) and confirm `0` TAEL / `llama.cpp` / Python processes remain.
