//! Async Tauri IPC commands for chat sessions and application settings.

use std::sync::Arc;
use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, State};

use crate::model_runtime::ModelRuntimeState;

async fn run_session_cmd(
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
pub async fn session_create(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    title: Option<String>,
    model_id: Option<String>,
) -> Result<Value, String> {
    run_session_cmd(
        app,
        runtime,
        "session_create",
        json!({
            "title": title.unwrap_or_else(|| "New Chat".to_string()),
            "model_id": model_id,
        }),
    )
    .await
}

#[tauri::command]
pub async fn session_list(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "session_list", json!({})).await
}

#[tauri::command]
pub async fn session_messages(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    session_id: String,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "session_messages", json!({ "session_id": session_id })).await
}

#[tauri::command]
pub async fn session_add_message(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    session_id: String,
    role: String,
    content: String,
    enhanced_prompt: Option<String>,
) -> Result<Value, String> {
    run_session_cmd(
        app,
        runtime,
        "session_add_message",
        json!({
            "session_id": session_id,
            "role": role,
            "content": content,
            "enhanced_prompt": enhanced_prompt,
        }),
    )
    .await
}

#[tauri::command]
pub async fn session_delete(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    session_id: String,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "session_delete", json!({ "session_id": session_id })).await
}

#[tauri::command]
pub async fn session_rename(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    session_id: String,
    title: String,
) -> Result<Value, String> {
    run_session_cmd(
        app,
        runtime,
        "session_rename",
        json!({ "session_id": session_id, "title": title }),
    )
    .await
}

#[tauri::command]
pub async fn session_export(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    session_id: String,
    format: Option<String>,
) -> Result<Value, String> {
    run_session_cmd(
        app,
        runtime,
        "session_export",
        json!({ "session_id": session_id, "format": format.unwrap_or_else(|| "markdown".to_string()) }),
    )
    .await
}

#[tauri::command]
pub async fn settings_get_all(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "settings_get_all", json!({})).await
}

#[tauri::command]
pub async fn settings_set(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    key: String,
    value: String,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "settings_set", json!({ "key": key, "value": value })).await
}

#[tauri::command]
pub async fn settings_reset(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "settings_reset", json!({})).await
}

#[tauri::command]
pub async fn data_wipe_all(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    confirm: bool,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "data_wipe_all", json!({ "confirm": confirm })).await
}

#[tauri::command]
pub async fn audit_list(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    limit: Option<u32>,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "audit_list", json!({ "limit": limit.unwrap_or(30) })).await
}

#[tauri::command]
pub async fn updater_check(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    manifest_url: Option<String>,
) -> Result<Value, String> {
    run_session_cmd(
        app,
        runtime,
        "updater_check",
        json!({ "manifest_url": manifest_url }),
    )
    .await
}

#[tauri::command]
pub async fn updater_history(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_session_cmd(app, runtime, "updater_history", json!({})).await
}
