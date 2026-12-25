//! Basic health-check IPC commands (`ping` and `db_health`).

use std::sync::Arc;
use std::time::Duration;

use serde::Serialize;
use serde_json::{json, Value};
use tauri::{AppHandle, State};

use crate::database::DatabaseState;
use crate::model_runtime::ModelRuntimeState;

#[derive(Debug, Serialize)]
pub struct HealthResponse {
    pub status: &'static str,
    pub app_name: &'static str,
    pub version: &'static str,
    pub offline_only: bool,
}

#[derive(Debug, Serialize)]
pub struct DbHealthResponse {
    pub ok: bool,
    pub schema_version: i64,
    pub table_count: i64,
    pub db_path: String,
}

/// Lightweight IPC health check called by the frontend to verify backend connectivity.
#[tauri::command]
pub fn ping() -> HealthResponse {
    HealthResponse {
        status: "ok",
        app_name: "TAEL",
        version: env!("CARGO_PKG_VERSION"),
        offline_only: true,
    }
}

/// Report SQLite + sqlite-vec readiness and schema version to the frontend.
#[tauri::command]
pub fn db_health(state: State<'_, DatabaseState>) -> Result<DbHealthResponse, String> {
    if let Some(err) = &state.init_error {
        return Err(format!("Database initialization failed: {err}"));
    }
    let guard = state
        .conn
        .lock()
        .map_err(|_| "Database lock poisoned".to_string())?;
    let conn = guard
        .as_ref()
        .ok_or_else(|| "Database connection is closed".to_string())?;

    let schema_version: i64 = conn
        .query_row("PRAGMA user_version;", [], |row| row.get(0))
        .map_err(|e| e.to_string())?;
    let table_count: i64 = conn
        .query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' AND name NOT LIKE 'embeddings_%';",
            [],
            |row| row.get(0),
        )
        .map_err(|e| e.to_string())?;

    Ok(DbHealthResponse {
        ok: schema_version >= 1 && table_count >= 13,
        schema_version,
        table_count,
        db_path: state.db_path.display().to_string(),
    })
}

/// Export a redacted diagnostics bundle (hardware, model health, log tail; no user chats/memories).
#[tauri::command]
pub async fn export_diagnostics(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || {
        inner.request(Some(app), "diagnostics_export", json!({}), Duration::from_secs(10))
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

/// Compute and optionally verify the SHA-256 checksum of a local GGUF or installer file.
#[tauri::command]
pub async fn verify_checksum(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    file_path: String,
    expected_sha256: Option<String>,
) -> Result<Value, String> {
    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || {
        inner.request(
            Some(app),
            "verify_checksum",
            json!({
                "file_path": file_path,
                "expected_sha256": expected_sha256.unwrap_or_default(),
            }),
            Duration::from_secs(30),
        )
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}
