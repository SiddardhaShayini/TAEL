//! Async Tauri IPC commands for user-controlled memory privacy switches and CRUD.

use std::sync::Arc;
use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, State};

use crate::model_runtime::ModelRuntimeState;

async fn run_mem_cmd(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    cmd: &'static str,
    payload: Value,
) -> Result<Value, String> {
    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || {
        inner.request(Some(app), cmd, payload, Duration::from_secs(5))
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn memory_get_settings(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_mem_cmd(app, runtime, "memory_get_settings", json!({})).await
}

#[tauri::command]
pub async fn memory_set_settings(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    remember_chats: Option<bool>,
    remember_personal_info: Option<bool>,
    remember_long_term: Option<bool>,
) -> Result<Value, String> {
    run_mem_cmd(
        app,
        runtime,
        "memory_set_settings",
        json!({
            "remember_chats": remember_chats,
            "remember_personal_info": remember_personal_info,
            "remember_long_term": remember_long_term,
        }),
    )
    .await
}

#[tauri::command]
pub async fn memory_list(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    category: Option<String>,
) -> Result<Value, String> {
    run_mem_cmd(app, runtime, "memory_list", json!({ "category": category })).await
}

#[tauri::command]
pub async fn memory_add(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    category: String,
    content: String,
    session_id: Option<String>,
) -> Result<Value, String> {
    run_mem_cmd(
        app,
        runtime,
        "memory_add",
        json!({
            "category": category,
            "content": content,
            "session_id": session_id,
        }),
    )
    .await
}

#[tauri::command]
pub async fn memory_update(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    memory_id: String,
    content: String,
    category: Option<String>,
) -> Result<Value, String> {
    run_mem_cmd(
        app,
        runtime,
        "memory_update",
        json!({
            "memory_id": memory_id,
            "content": content,
            "category": category,
        }),
    )
    .await
}

#[tauri::command]
pub async fn memory_delete(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    memory_id: String,
) -> Result<Value, String> {
    run_mem_cmd(app, runtime, "memory_delete", json!({ "memory_id": memory_id })).await
}
