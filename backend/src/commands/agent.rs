//! Async Tauri IPC commands for TAEL v6.1 Controlled Sequential Agent.

use std::sync::Arc;
use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, State};

use crate::model_runtime::ModelRuntimeState;

async fn run_agent_cmd(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    cmd: &'static str,
    payload: Value,
) -> Result<Value, String> {
    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || {
        inner.request(Some(app), cmd, payload, Duration::from_secs(30))
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn agent_plan(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    goal: String,
    workspace: Option<String>,
    use_rag: Option<bool>,
    session_id: Option<String>,
) -> Result<Value, String> {
    run_agent_cmd(
        app,
        runtime,
        "agent_plan",
        json!({
            "goal": goal,
            "workspace": workspace,
            "use_rag": use_rag.unwrap_or(false),
            "session_id": session_id,
        }),
    )
    .await
}

#[tauri::command]
pub async fn agent_approve(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    run_id: String,
) -> Result<Value, String> {
    run_agent_cmd(app, runtime, "agent_approve", json!({ "run_id": run_id })).await
}

#[tauri::command]
pub async fn agent_regenerate(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    run_id: String,
) -> Result<Value, String> {
    run_agent_cmd(app, runtime, "agent_regenerate", json!({ "run_id": run_id })).await
}

#[tauri::command]
pub async fn agent_cancel(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    run_id: String,
) -> Result<Value, String> {
    run_agent_cmd(app, runtime, "agent_cancel", json!({ "run_id": run_id })).await
}

#[tauri::command]
pub async fn agent_pause(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    run_id: String,
) -> Result<Value, String> {
    run_agent_cmd(app, runtime, "agent_pause", json!({ "run_id": run_id })).await
}

#[tauri::command]
pub async fn agent_resume(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    run_id: String,
) -> Result<Value, String> {
    run_agent_cmd(app, runtime, "agent_resume", json!({ "run_id": run_id })).await
}

#[tauri::command]
pub async fn agent_status(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    run_id: String,
) -> Result<Value, String> {
    run_agent_cmd(app, runtime, "agent_status", json!({ "run_id": run_id })).await
}

#[tauri::command]
pub async fn agent_list_tools(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_agent_cmd(app, runtime, "agent_list_tools", json!({})).await
}
