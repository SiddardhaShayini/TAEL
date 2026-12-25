//! Async Tauri IPC commands for local document ingestion and sqlite-vec RAG search.

use std::sync::Arc;
use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, State};

use crate::model_runtime::ModelRuntimeState;

async fn run_rag_cmd(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    cmd: &'static str,
    payload: Value,
    timeout: Duration,
) -> Result<Value, String> {
    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || inner.request(Some(app), cmd, payload, timeout))
        .await
        .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn rag_ingest(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    file_path: String,
) -> Result<Value, String> {
    run_rag_cmd(
        app,
        runtime,
        "rag_ingest",
        json!({ "file_path": file_path }),
        Duration::from_secs(120),
    )
    .await
}

#[tauri::command]
pub async fn rag_search(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    query: String,
    top_k: Option<u32>,
) -> Result<Value, String> {
    run_rag_cmd(
        app,
        runtime,
        "rag_search",
        json!({ "query": query, "top_k": top_k }),
        Duration::from_secs(30),
    )
    .await
}

#[tauri::command]
pub async fn global_search(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    query: String,
    scope: Option<String>,
    limit: Option<u32>,
) -> Result<Value, String> {
    run_rag_cmd(
        app,
        runtime,
        "global_search",
        json!({
            "query": query,
            "scope": scope.unwrap_or_else(|| "all".to_string()),
            "limit": limit.unwrap_or(12),
        }),
        Duration::from_secs(30),
    )
    .await
}

#[tauri::command]
pub async fn rag_list_documents(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_rag_cmd(app, runtime, "rag_list_documents", json!({}), Duration::from_secs(5)).await
}

#[tauri::command]
pub async fn rag_delete_document(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    document_id: String,
) -> Result<Value, String> {
    run_rag_cmd(
        app,
        runtime,
        "rag_delete_document",
        json!({ "document_id": document_id }),
        Duration::from_secs(5),
    )
    .await
}

/// Open a native OS file picker dialog for selecting a local document or image.
#[tauri::command]
pub async fn pick_document_file() -> Result<Option<String>, String> {
    let file = rfd::AsyncFileDialog::new()
        .set_title("Select a local document for TAEL RAG")
        .add_filter(
            "Documents & Images",
            &[
                "pdf", "docx", "txt", "md", "markdown", "py", "rs", "ts", "tsx", "js", "jsx",
                "json", "toml", "yaml", "yml", "sql", "csv", "log", "png", "jpg", "jpeg", "bmp",
                "tiff", "webp",
            ],
        )
        .pick_file()
        .await;

    Ok(file.map(|f| f.path().to_string_lossy().to_string()))
}
