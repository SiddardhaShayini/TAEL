# TAEL v6.2.0 — Release & Soak-Test Checklist

**Target Baseline:** Windows 11 x64, Intel Core i5 (CPU-only), 8 GB RAM  

## Automated Verification Summary (M5 Hardening)
- [x] **Boundary & Contract Linter (`python tools/lint_boundaries.py`):** Enforces `tael-core` isolation, `shared/ipc_contract.json` alignment (`agent_list_runs`, `agent_get_run`, `agent_delete_run`, `progress_event`), and `backend/tauri.conf.json` bundle coverage.
- [x] **Full Python, Agent & Regression Suite (`python -m pytest tests/ tael-agent/tests/ -q`):** **103 passed, 1 skipped, 0 failed** (`34.76s`) — includes Phase 1–9, v6.0, v6.1 Agent M1–M4, v6.1.1 stability, **v6.2 M1 CapabilityRouter**, **v6.2 M2 Persistence & Recovery**, **v6.2 M3 Progress Narration**, and **v6.2 M4 pypdf/pypdfium2 PDF suite**.
- [x] **8 GB Hardware Soak Test (`python -m pytest tests/soak/test_8gb_soak.py -v`):** **PASS** (`2.40s` vs. M0 baseline `2.45s`) — 50-turn chat + memory + hybrid RAG + permission gate soak passes with bounded RSS drift and clean SQLite WAL checkpoint.
- [x] **License Remediation Check (`git grep -inE "pymupdf|import fitz|from fitz"`):** Zero `PyMuPDF`/`fitz` imports remain in code; 100% permissive runtime dependencies confirmed in [docs/LICENSE_AUDIT.md](LICENSE_AUDIT.md).
- [x] **Bundle Resource Audit (`backend/tauri.conf.json`):** `../ai/*.py`, `../database/migrations/*.sql`, `../tael-core/tael_core/*.py`, `../tael-agent/tael_agent/*.py`, and `../shared/*` cover all new v6.2 modules (`router.py`, `progress.py`, `006_agent_runs.sql`).
- [x] **Frontend Production Build (`npm --prefix frontend run build`):** **PASS** (`tsc --noEmit && vite build`).
- [x] **Rust Offline Compile Check (`cargo check --manifest-path backend/Cargo.toml --offline`):** **PASS**.
- [ ] **Rust Unit Tests (`cargo test --manifest-path backend/Cargo.toml`):** Requires Visual Studio C++ Build Tools (`link.exe`) on host or PR CI (`windows-latest`).
- [x] **Zero Residual Processes Design:** Windows `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` Job Object + `shutdown` IPC + SQLite `PRAGMA wal_checkpoint(TRUNCATE)` on exit.

## Packaging & Release Notes (v6.2.0)
- **Self-Contained Runtime:** Run `.\installer\build_windows.ps1` (without `-SkipPythonBundle`) to stage Python 3.12 embeddable + `requirements.txt` (now using `pypdf` + optional `pypdfium2`) into `python-runtime/` before building NSIS/MSI installers.
- **Database Upgrade:** Migration `006_agent_runs.sql` adds `agent_runs`, `agent_run_steps`, and `agent_artifacts`. Upgrading from v6.1 automatically creates both `tael.db.bak.v5.<timestamp>` and `tael.db.bak` before applying schema changes.
- **Offline Default:** `app.offline_only = true` and `security.allow_network_tools = false` remain factory defaults. `CapabilityRouter` emits temporal `needs_web_search` signals only; live opt-in web search is scheduled for **v6.3**.
- **Updates:** `Settings -> About -> Check for Updates` performs an HTTPS-only manifest & SHA-256 check when `offline_only` is disabled; Ed25519 self-updating installer orchestration is scheduled for **v6.5**.

## Live Target-Laptop RAM Benchmarks (Measured in `tauri dev`)
- **Model unloaded (idle):** `~340 MB`
- **Model loaded (normal / idle):** `~2270 MB`
- **Model loaded (running / generating):** `~2400 MB`
- **Live Feature Checks Passed:**
  - PNG image upload + OCR ingestion: **PASS**
  - DOCX Word file upload & ingestion: **PASS**
  - PDF support after syncing `python-runtime/Lib/site-packages` with `pypdf 6.21.4` + `pypdfium2 5.16.1` (and removing legacy `pymupdf`/`fitz`): **PASS** (runtime imports verified)
  - Legacy `document_ingest` `medium` → `low` risk reconciliation: **PASS**
  - Agent `summarize the project directory and also create summary.txt file` on `D:\Z_Temp`: **PASS** (`list_dir` 0 ms + `write_file` 5 ms with unified diff preview creating `summary.txt` containing real 4-file listing + collapsible **Activity details**)

## Manual Target-Laptop Soak Test (Release Gate before Tagging `v6.2.0`)
1. Disable Wi-Fi / network adapter to verify 100% offline operation.
2. On a clean Windows 11 VM (no system Python), install the generated NSIS (`.exe`) or MSI (`.msi`) installer from `backend/target/release/bundle/`.
3. Launch **TAEL**, verify cold UI startup (`< 1.5s` model unloaded, idle RSS `< 220 MB`).
4. Load a local GGUF model, verify Chat calm plain-language progress line (`Understanding your request…`, `Generating response…`) and subtle offline hint on a temporal query.
5. Ingest a text PDF (via `pypdf`) and run focused-document RAG.
6. In **Agent**, start a multi-step workspace plan, approve, pause or force-kill mid-run, reopen TAEL, and verify the saved run appears in **Runs** history and resumes cleanly; verify raw tool output stays collapsed under **Activity details**.
7. Test mid-generation cancel (`Esc` / Stop button).
8. Close the window (and test forced Task Manager termination) and confirm `0` TAEL / `llama.cpp` / Python processes remain.
