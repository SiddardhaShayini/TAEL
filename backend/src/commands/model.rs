//! Async Tauri IPC commands for local GGUF model management, inference, and hardware status.

use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;

use serde::Serialize;
use serde_json::{json, Value};
use tauri::{AppHandle, State};

use crate::model_runtime::ModelRuntimeState;

#[derive(Debug, Serialize)]
pub struct LocalModelInfo {
    pub id: String,
    pub name: String,
    pub file_path: String,
    pub size_mb: u64,
}

async fn run_worker_cmd(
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
pub async fn model_list(runtime: State<'_, ModelRuntimeState>) -> Result<Vec<LocalModelInfo>, String> {
    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || {
        let mut search_dirs = vec![inner.data_root().join("ai").join("models")];
        let code_models = inner.code_root().join("ai").join("models");
        if code_models != search_dirs[0] {
            search_dirs.push(code_models);
        }

        let mut models = Vec::new();
        for models_dir in search_dirs {
            if let Ok(entries) = std::fs::read_dir(&models_dir) {
                for entry in entries.flatten() {
                    let path = entry.path();
                    if path.extension().and_then(|e| e.to_str()) == Some("gguf") {
                        let name = path
                            .file_stem()
                            .and_then(|s| s.to_str())
                            .unwrap_or("model")
                            .to_string();
                        let size_mb = entry.metadata().map(|m| m.len() / (1024 * 1024)).unwrap_or(0);
                        let full_path = path.to_string_lossy().replace('\\', "/");
                        if !models.iter().any(|m: &LocalModelInfo| m.name == name) {
                            let rel_or_abs = PathBuf::from(&full_path).to_string_lossy().to_string();
                            models.push(LocalModelInfo {
                                id: name.to_lowercase(),
                                name,
                                file_path: rel_or_abs,
                                size_mb,
                            });
                        }
                    }
                }
            }
        }
        models.sort_by(|a, b| a.name.cmp(&b.name));
        Ok(models)
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn model_load(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    model_path: Option<String>,
) -> Result<Value, String> {
    run_worker_cmd(
        app,
        runtime,
        "load",
        json!({ "model_path": model_path }),
        Duration::from_secs(60),
    )
    .await
}

#[tauri::command]
#[allow(clippy::too_many_arguments)]
pub async fn model_stream(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    prompt: String,
    temperature: Option<f64>,
    top_p: Option<f64>,
    max_tokens: Option<u32>,
    session_id: Option<String>,
    use_context_builder: Option<bool>,
    use_rag: Option<bool>,
    rag_document_id: Option<String>,
    adaptive_enabled: Option<bool>,
) -> Result<String, String> {
    let mut params = serde_json::Map::new();
    if let Some(t) = temperature {
        params.insert("temperature".to_string(), json!(t));
    }
    if let Some(p) = top_p {
        params.insert("top_p".to_string(), json!(p));
    }
    if let Some(m) = max_tokens {
        params.insert("max_tokens".to_string(), json!(m));
    }
    if let Some(sid) = session_id {
        params.insert("session_id".to_string(), json!(sid));
    }
    if let Some(ucb) = use_context_builder {
        params.insert("use_context_builder".to_string(), json!(ucb));
    }
    if let Some(rag) = use_rag {
        params.insert("use_rag".to_string(), json!(rag));
    }
    if let Some(doc_id) = rag_document_id {
        params.insert("rag_document_id".to_string(), json!(doc_id));
    }
    if let Some(adp) = adaptive_enabled {
        params.insert("adaptive_enabled".to_string(), json!(adp));
    }

    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || {
        inner.start_stream(
            app,
            json!({
                "prompt": prompt,
                "params": Value::Object(params),
            }),
        )
    })
    .await
    .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn model_cancel(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_worker_cmd(app, runtime, "cancel", json!({}), Duration::from_secs(5)).await
}

#[tauri::command]
pub async fn model_unload(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_worker_cmd(app, runtime, "unload", json!({}), Duration::from_secs(10)).await
}

#[tauri::command]
pub async fn model_health(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    let inner = Arc::clone(&runtime.0);
    tauri::async_runtime::spawn_blocking(move || inner.quick_health(Some(app)))
        .await
        .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
pub async fn model_statistics(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_worker_cmd(app, runtime, "statistics", json!({}), Duration::from_secs(5)).await
}

#[tauri::command]
pub async fn ai_enhance_prompt(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    prompt: String,
    use_model: Option<bool>,
) -> Result<Value, String> {
    run_worker_cmd(
        app,
        runtime,
        "enhance_prompt",
        json!({
            "prompt": prompt,
            "use_model": use_model.unwrap_or(false),
        }),
        Duration::from_secs(15),
    )
    .await
}

#[tauri::command]
pub async fn ai_resolve_prompt(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    draft_id: String,
    action: String,
    edited_prompt: Option<String>,
) -> Result<Value, String> {
    run_worker_cmd(
        app,
        runtime,
        "resolve_prompt",
        json!({
            "draft_id": draft_id,
            "action": action,
            "edited_prompt": edited_prompt,
        }),
        Duration::from_secs(5),
    )
    .await
}

#[tauri::command]
pub async fn ai_detect_params(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    prompt: String,
    has_rag_context: Option<bool>,
    adaptive_enabled: Option<bool>,
) -> Result<Value, String> {
    run_worker_cmd(
        app,
        runtime,
        "detect_params",
        json!({
            "prompt": prompt,
            "has_rag_context": has_rag_context.unwrap_or(false),
            "adaptive_enabled": adaptive_enabled,
        }),
        Duration::from_secs(5),
    )
    .await
}

#[tauri::command]
pub async fn hardware_status(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
) -> Result<Value, String> {
    run_worker_cmd(app, runtime, "hardware_status", json!({}), Duration::from_secs(5)).await
}

#[tauri::command]
pub async fn model_inspect(
    app: AppHandle,
    runtime: State<'_, ModelRuntimeState>,
    model_path: Option<String>,
) -> Result<Value, String> {
    run_worker_cmd(
        app,
        runtime,
        "model_inspect",
        json!({ "model_path": model_path }),
        Duration::from_secs(10),
    )
    .await
}

/// Open a native OS file picker for selecting any local .gguf model file.
#[tauri::command]
pub async fn pick_gguf_file() -> Result<Option<String>, String> {
    let file = rfd::AsyncFileDialog::new()
        .set_title("Select a local GGUF model file")
        .add_filter("GGUF Model", &["gguf"])
        .pick_file()
        .await;

    Ok(file.map(|f| f.path().to_string_lossy().to_string()))
}
