-- TAEL AI v5 — Migration 002: Memory Vectors & Provenance Metadata
-- Adds source_type, confidence to memories and 384-dim memory_embeddings vec0 table.

ALTER TABLE memories ADD COLUMN source_type TEXT NOT NULL DEFAULT 'auto_pattern';
ALTER TABLE memories ADD COLUMN confidence REAL NOT NULL DEFAULT 1.0;

CREATE VIRTUAL TABLE IF NOT EXISTS memory_embeddings USING vec0(
    memory_id TEXT PRIMARY KEY,
    embedding FLOAT[384]
);
