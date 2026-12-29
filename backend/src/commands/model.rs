//! Async Tauri IPC commands for local GGUF model management, inference, and hardware status.

use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;

use serde::Serialize;
use serde_json::{json, Value};
use tauri::{AppHandle, State};

use crate::database::DatabaseState;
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

fn collect_gguf_from_dir(dir: &std::path::Path, models: &mut Vec<LocalModelInfo>, seen_paths: &mut std::collections::HashSet<String>) {
    if let Ok(entries) = std::fs::read_dir(dir) {
        for entry in entries.flatten() {
            let path = entry.path();
            if path.extension().and_then(|e| e.to_str()).map(|e| e.eq_ignore_ascii_case("gguf")).unwrap_or(false)
                && path.is_file()
            {
                let norm = path.to_string_lossy().replace('\\', "/");
                let key = norm.to_lowercase();
                if seen_paths.insert(key) {
                    let name = path
                        .file_stem()
                        .and_then(|s| s.to_str())
                        .unwrap_or("model")
                        .to_string();
                    let size_mb = entry.metadata().map(|m| m.len() / (1024 * 1024)).unwrap_or(0);
                    models.push(LocalModelInfo {
                        id: name.to_lowercase(),
                        name,
                        file_path: norm,
                        size_mb,
                    });
                }
            }
        }
    }
}

#[tauri::command]
pub async fn model_list(
    runtime: State<'_, ModelRuntimeState>,
    db_state: State<'_, DatabaseState>,
) -> Result<Vec<LocalModelInfo>, String> {
    let inner = Arc::clone(&runtime.0);
    let mut db_paths: Vec<(String, String)> = Vec::new();
    if let Ok(guard) = db_state.conn.lock() {
        if let Some(conn) = guard.as_ref() {
            if let Ok(mut stmt) = conn.prepare("SELECT name, file_path FROM models") {
                if let Ok(rows) = stmt.query_map([], |row| {
                    Ok((row.get::<_, String>(0)?, row.get::<_, String>(1)?))
                }) {
                    for row in rows.flatten() {
                        db_paths.push(row);
                    }
                }
            }
        }
    }

    tauri::async_runtime::spawn_blocking(move || {
        let mut search_dirs = vec![inner.data_root().join("ai").join("models")];
        let code_models = inner.code_root().join("ai").join("models");
        if code_models != search_dirs[0] {
            search_dirs.push(code_models);
        }

        let mut models = Vec::new();
        let mut seen_paths = std::collections::HashSet::new();
        for models_dir in search_dirs {
            collect_gguf_from_dir(&models_dir, &mut models, &mut seen_paths);
        }

        for (db_name, raw_path) in db_paths {
            let candidate = PathBuf::from(&raw_path);
            let resolved = if candidate.is_absolute() {
                candidate
            } else if inner.data_root().join(&candidate).is_file() {
                inner.data_root().join(&candidate)
            } else {
                inner.code_root().join(&candidate)
            };
            if resolved.is_file() {
                let norm = resolved.to_string_lossy().replace('\\', "/");
                let key = norm.to_lowercase();
                if seen_paths.insert(key) {
                    let size_mb = std::fs::metadata(&resolved)
                        .map(|m| m.len() / (1024 * 1024))
                        .unwrap_or(0);
                    let name = resolved
                        .file_stem()
                        .and_then(|s| s.to_str())
                        .unwrap_or(&db_name)
                        .to_string();
                    models.push(LocalModelInfo {
                        id: name.to_lowercase(),
                        name,
                        file_path: norm,
                        size_mb,
                    });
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
pub async fn get_models_dir(runtime: State<'_, ModelRuntimeState>) -> Result<String, String> {
    let dir = runtime.0.data_root().join("ai").join("models");
    let _ = std::fs::create_dir_all(&dir);
    Ok(dir.to_string_lossy().to_string())
}

#[tauri::command]
pub async fn open_models_folder(runtime: State<'_, ModelRuntimeState>) -> Result<String, String> {
    let dir = runtime.0.data_root().join("ai").join("models");
    let _ = std::fs::create_dir_all(&dir);
    #[cfg(target_os = "windows")]
    {
        std::process::Command::new("explorer.exe")
            .arg(&dir)
            .spawn()
            .map_err(|e| format!("Failed to open models folder: {e}"))?;
    }
    Ok(dir.to_string_lossy().to_string())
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
        Duration::from_secs(180),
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
