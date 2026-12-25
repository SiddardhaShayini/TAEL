-- TAEL AI v5 — Migration 004: Security Audit Log (Milestone 7)

CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    tool_name TEXT,
    scope TEXT,
    decision TEXT NOT NULL CHECK(decision IN ('allow', 'deny', 'allow_once', 'always_allow')),
    detail TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at DESC);
