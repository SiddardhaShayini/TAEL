-- Migration 001: Initial TAEL AI v5 schema (13 core tables + indexes)
-- Applied when PRAGMA user_version < 1.

-- Users & Local Profiles
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL DEFAULT 'User',
    created_at TEXT NOT NULL
);

-- Application Settings (mirrors/overrides TOML)
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Chat Sessions
CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    model_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Messages
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('system', 'user', 'assistant', 'tool')),
    content TEXT NOT NULL,
    enhanced_prompt TEXT,
    token_count INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
);

-- Long-Term & Personal Memories
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('personal', 'long_term', 'preference')),
    content TEXT NOT NULL,
    source_session_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Documents & RAG
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending', 'indexed', 'failed')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER DEFAULT 0,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

-- Vector Embeddings (sqlite-vec virtual table, 384-dim for BAAI/bge-small-en-v1.5)
CREATE VIRTUAL TABLE IF NOT EXISTS embeddings USING vec0(
    chunk_id TEXT PRIMARY KEY,
    embedding FLOAT[384]
);

-- Registered Tools & Permissions
CREATE TABLE IF NOT EXISTS tools (
    name TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS permissions (
    id TEXT PRIMARY KEY,
    tool_name TEXT NOT NULL,
    scope TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('allow_once', 'always_allow', 'deny')),
    created_at TEXT NOT NULL,
    FOREIGN KEY (tool_name) REFERENCES tools(name) ON DELETE CASCADE
);

-- Local Models Registry
CREATE TABLE IF NOT EXISTS models (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    quantization TEXT,
    context_length INTEGER DEFAULT 4096,
    is_default INTEGER NOT NULL DEFAULT 0
);

-- Prompt Enhancement History
CREATE TABLE IF NOT EXISTS prompt_history (
    id TEXT PRIMARY KEY,
    original_prompt TEXT NOT NULL,
    enhanced_prompt TEXT NOT NULL,
    accepted INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

-- Inference & Hardware Statistics
CREATE TABLE IF NOT EXISTS statistics (
    id TEXT PRIMARY KEY,
    session_id TEXT,
    model_id TEXT,
    tokens_generated INTEGER NOT NULL,
    tokens_per_second REAL NOT NULL,
    peak_ram_mb REAL NOT NULL,
    created_at TEXT NOT NULL
);

-- Performance Indexes
CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_updated
    ON chat_sessions(user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_messages_session_created
    ON messages(session_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_memories_user_category
    ON memories(user_id, category);
CREATE INDEX IF NOT EXISTS idx_document_chunks_doc_idx
    ON document_chunks(document_id, chunk_index ASC);
CREATE INDEX IF NOT EXISTS idx_permissions_tool_scope
    ON permissions(tool_name, scope);
CREATE INDEX IF NOT EXISTS idx_statistics_created
    ON statistics(created_at DESC);
