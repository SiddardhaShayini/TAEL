# `shared/` — Cross-Language Contracts

This directory holds canonical, language-agnostic specifications shared across:
- `tael-core/` (Python core runtime, memory, RAG, analyzer, hardware, database)
- `backend/` & `frontend/` (`tael-ai` Tauri v2 desktop assistant)
- `tael-agent/` (future TAEL Agent v6 autonomous platform)

## Files
- `ipc_contract.json`: Canonical list of worker JSON-lines commands and emitted events.
- `error_codes.toml`: Standardized `TAEL_ERR_*` structured error definitions.
