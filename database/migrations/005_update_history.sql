-- TAEL v6.0 — Migration 005: Update History & Version Tracking

CREATE TABLE IF NOT EXISTS update_history (
    id TEXT PRIMARY KEY,
    version TEXT NOT NULL,
    build_number TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK(status IN ('checked', 'available', 'installed', 'failed')),
    release_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_update_history_created_at ON update_history(created_at DESC);
