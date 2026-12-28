# TAEL v6.1.0 — Release & Soak-Test Checklist

**Target Baseline:** Windows 11, Intel Core i5, 8 GB RAM, CPU-only  

## Automated Verification Summary
- [x] **Boundary & Contract Linter (`python tools/lint_boundaries.py`):** Enforces `tael-core` isolation and `shared/ipc_contract.json` alignment.
- [x] **Unit, Integration & Milestone Suite (`python -m unittest discover -s tests -v` & `python -m pytest tael-agent/tests/ -v`):** All Phase 1–9, v6.0, and v6.1 Agent M1–M4 tests passing.
- [x] **8 GB Hardware Soak Test (`tests/soak/test_8gb_soak.py`):** 50-turn chat + memory + hybrid RAG + permission gate soak passes with bounded RSS drift and clean SQLite WAL checkpoint.
- [x] **Frontend Production Build (`npm --prefix frontend run build`):** `tsc --noEmit && vite build` passing (including `AgentView`, `PermissionModal`, and `AuditLogModal`).
- [x] **PR-Only CI (`.github/workflows/ci.yml`):** Automated Python, Frontend, and Rust checks on all Pull Requests to `main`.
- [x] **Zero Residual Processes:** Verified `worker.py` exits cleanly (`pid_exists == False`) and Rust `on_shutdown` terminates runtime + checkpoints SQLite WAL.

## Manual Target-Laptop Soak Test (User Verification)
1. Disable Wi-Fi / network adapter to verify 100% offline operation.
2. Run `.\installer\build_windows.ps1` and install the generated NSIS (`.exe`) or MSI (`.msi`) installer from `backend/target/release/bundle/`.
3. Launch **TAEL AI**, complete the First-Run Setup Wizard, verify cold UI startup (< 2.0s), and model load (`2–5s` from SSD).
4. Run a 30-minute chat + PDF/DOCX RAG + Memory + `Ctrl+K` Global Search session while watching the footer Hardware Status Pill (target peak RSS <= 3.5 GB, CPU capped <= 85%).
5. Close the window and confirm `0` TAEL / `llama.cpp` / Python processes remain in Task Manager.
