//! Managed child worker bridge to `ai.providers.worker` (llama.cpp).
//!
//! Uses `Arc<ModelRuntimeInner>` so all Tauri IPC commands run off the main UI
//! thread via `tauri::async_runtime::spawn_blocking`, keeping window resize,
//! maximize, and close actions responsive at all times.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{
    atomic::{AtomicU64, Ordering},
    mpsc::{self, Sender},
    Arc, Mutex,
};
use std::time::Duration;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager};

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

type PendingMap = Arc<Mutex<HashMap<String, Sender<Value>>>>;

struct WorkerHandle {
    child: Child,
    stdin: ChildStdin,
    pending: PendingMap,
}

impl Drop for WorkerHandle {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

pub struct ModelRuntimeInner {
    worker: Mutex<Option<WorkerHandle>>,
    next_id: AtomicU64,
    code_root: Mutex<PathBuf>,
    data_root: Mutex<PathBuf>,
}

/// Managed Tauri state for the local LLM worker process.
#[derive(Clone)]
pub struct ModelRuntimeState(pub Arc<ModelRuntimeInner>);

impl Default for ModelRuntimeState {
    fn default() -> Self {
        let fallback_code = resolve_project_root();
        let fallback_data = fallback_code.clone();
        Self(Arc::new(ModelRuntimeInner {
            worker: Mutex::new(None),
            next_id: AtomicU64::new(1),
            code_root: Mutex::new(fallback_code),
            data_root: Mutex::new(fallback_data),
        }))
    }
}

/// Resolve project root when running from source repository.
pub fn resolve_project_root() -> PathBuf {
    if PathBuf::from("ai").is_dir() {
        return std::fs::canonicalize(".").unwrap_or_else(|_| PathBuf::from("."));
    }
    if PathBuf::from("../ai").is_dir() {
        return std::fs::canonicalize("..").unwrap_or_else(|_| PathBuf::from(".."));
    }
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
        .unwrap_or_else(|| PathBuf::from("."))
}

/// Configure code_root (bundled resources or dev repo) and writable data_root.
pub fn configure_roots(state: &ModelRuntimeState, app: &AppHandle) -> (PathBuf, PathBuf) {
    let mut code_root = resolve_project_root();
    if !code_root.join("ai").is_dir() {
        if let Ok(res_dir) = app.path().resource_dir() {
            if res_dir.join("ai").is_dir() {
                code_root = res_dir;
            }
        }
    }

    let data_root = if PathBuf::from("ai").is_dir() || PathBuf::from("../ai").is_dir() {
        code_root.clone()
    } else {
        app.path()
            .app_local_data_dir()
            .unwrap_or_else(|_| code_root.clone())
    };

    if let Ok(mut g) = state.0.code_root.lock() {
        *g = code_root.clone();
    }
    if let Ok(mut g) = state.0.data_root.lock() {
        *g = data_root.clone();
    }

    (code_root, data_root)
}

fn spawn_worker(
    app_handle: Option<AppHandle>,
    code_root: &PathBuf,
    data_root: &PathBuf,
) -> Result<WorkerHandle, String> {
    let mut cmd = Command::new("python");
    cmd.args(["-u", "-m", "ai.providers.worker"])
        .current_dir(code_root)
        .env("PYTHONPATH", code_root)
        .env("TAEL_PROJECT_ROOT", code_root)
        .env("TAEL_DATA_ROOT", data_root)
        .env("PYTHONIOENCODING", "utf-8")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());

    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);

    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Failed to start Python/llama.cpp worker: {e}"))?;

    let stdin = child
        .stdin
        .take()
        .ok_or_else(|| "Worker stdin unavailable".to_string())?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Worker stdout unavailable".to_string())?;

    let pending: PendingMap = Arc::new(Mutex::new(HashMap::new()));
    let pending_reader = Arc::clone(&pending);

    std::thread::spawn(move || {
        let reader = BufReader::new(stdout);
        for line_res in reader.lines() {
            let Ok(line) = line_res else {
                break;
            };
            let Ok(msg) = serde_json::from_str::<Value>(&line) else {
                continue;
            };
            let msg_type = msg.get("type").and_then(|v| v.as_str()).unwrap_or("");
            match msg_type {
                "token" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("llm://token", &msg);
                    }
                }
                "done" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("llm://done", &msg);
                    }
                }
                "hardware" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("hardware://telemetry", &msg);
                    }
                }
                "hardware_warning" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("hardware://warning", &msg);
                    }
                }
                "agent_state" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("agent://state", &msg);
                    }
                }
                "agent_step" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("agent://step", &msg);
                    }
                }
                "agent_permission_request" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("agent://permission_request", &msg);
                    }
                }
                "error" => {
                    let req_id = msg.get("id").and_then(|v| v.as_str()).map(str::to_string);
                    let mut routed = false;
                    if let Some(id) = req_id {
                        if let Ok(mut map) = pending_reader.lock() {
                            if let Some(tx) = map.remove(&id) {
                                let _ = tx.send(msg.clone());
                                routed = true;
                            }
                        }
                    }
                    if !routed {
                        if let Some(app) = &app_handle {
                            let _ = app.emit("llm://error", &msg);
                        }
                    }
                }
                "ok" => {
                    if let Some(id) = msg.get("id").and_then(|v| v.as_str()) {
                        if let Ok(mut map) = pending_reader.lock() {
                            if let Some(tx) = map.remove(id) {
                                let _ = tx.send(msg);
                            }
                        }
                    }
                }
                _ => {}
            }
        }
        // Drain any in-flight synchronous callers immediately on unexpected worker EOF.
        let mut drained = false;
        if let Ok(mut map) = pending_reader.lock() {
            for (_, tx) in map.drain() {
                let _ = tx.send(json!({
                    "type": "error",
                    "error": "Python AI worker exited unexpectedly.",
                    "error_envelope": {
                        "code": "TAEL_ERR_IPC_TIMEOUT",
                        "message": "The local AI worker exited unexpectedly.",
                        "recoverable": true,
                        "user_action": "Retry your request; TAEL will respawn the worker automatically."
                    }
                }));
                drained = true;
            }
        }
        if let Some(app) = &app_handle {
            if drained {
                let _ = app.emit("worker://crashed", json!({ "recoverable": true }));
            }
        }
    });

    Ok(WorkerHandle {
        child,
        stdin,
        pending,
    })
}

impl ModelRuntimeInner {
    fn next_req_id(&self) -> String {
        let n = self.next_id.fetch_add(1, Ordering::Relaxed);
        format!("req-{n}")
    }

    pub fn code_root(&self) -> PathBuf {
        self.code_root
            .lock()
            .map(|g| g.clone())
            .unwrap_or_else(|_| resolve_project_root())
    }

    pub fn data_root(&self) -> PathBuf {
        self.data_root
            .lock()
            .map(|g| g.clone())
            .unwrap_or_else(|_| resolve_project_root())
    }

    fn ensure_worker<'a>(
        &self,
        guard: &'a mut Option<WorkerHandle>,
        app_handle: Option<AppHandle>,
    ) -> Result<&'a mut WorkerHandle, String> {
        let needs_spawn = match guard.as_mut() {
            Some(handle) => matches!(handle.child.try_wait(), Ok(Some(_)) | Err(_)),
            None => true,
        };
        if needs_spawn {
            let code_root = self.code_root();
            let data_root = self.data_root();
            *guard = Some(spawn_worker(app_handle, &code_root, &data_root)?);
        }
        guard
            .as_mut()
            .ok_or_else(|| "Worker handle missing after spawn".to_string())
    }

    /// Send a synchronous JSON command to the worker and wait for its `"ok"` / `"error"` reply.
    pub fn request(
        &self,
        app_handle: Option<AppHandle>,
        cmd: &str,
        payload: Value,
        timeout: Duration,
    ) -> Result<Value, String> {
        let id = self.next_req_id();
        let (tx, rx) = mpsc::channel::<Value>();

        {
            let mut guard = self
                .worker
                .lock()
                .map_err(|_| "Model runtime lock poisoned".to_string())?;
            let handle = self.ensure_worker(&mut guard, app_handle)?;
            if let Ok(mut map) = handle.pending.lock() {
                map.insert(id.clone(), tx);
            }

            let mut obj = match payload {
                Value::Object(m) => m,
                _ => serde_json::Map::new(),
            };
            obj.insert("cmd".to_string(), json!(cmd));
            obj.insert("id".to_string(), json!(id));

            let line = serde_json::to_string(&Value::Object(obj)).map_err(|e| e.to_string())?;
            if let Err(e) = writeln!(handle.stdin, "{line}").and_then(|_| handle.stdin.flush()) {
                if let Ok(mut map) = handle.pending.lock() {
                    map.remove(&id);
                }
                return Err(format!("Failed to write to worker: {e}"));
            }
        }

        let resp = rx
            .recv_timeout(timeout)
            .map_err(|_| format!("Timed out waiting for worker response to '{cmd}'"))?;
        if resp.get("type").and_then(|v| v.as_str()) == Some("error") {
            let err_msg = resp
                .get("error")
                .and_then(|v| v.as_str())
                .unwrap_or("Unknown worker error");
            return Err(err_msg.to_string());
        }
        Ok(resp)
    }

    /// Send a fire-and-forget streaming request (tokens arrive as `llm://token` events).
    pub fn start_stream(&self, app_handle: AppHandle, payload: Value) -> Result<String, String> {
        let id = self.next_req_id();
        let mut guard = self
            .worker
            .lock()
            .map_err(|_| "Model runtime lock poisoned".to_string())?;
        let handle = self.ensure_worker(&mut guard, Some(app_handle))?;

        let mut obj = match payload {
            Value::Object(m) => m,
            _ => serde_json::Map::new(),
        };
        obj.insert("cmd".to_string(), json!("stream"));
        obj.insert("id".to_string(), json!(id));

        let line = serde_json::to_string(&Value::Object(obj)).map_err(|e| e.to_string())?;
        writeln!(handle.stdin, "{line}")
            .and_then(|_| handle.stdin.flush())
            .map_err(|e| format!("Failed to start stream: {e}"))?;

        Ok(id)
    }

    /// Return health immediately without spawning a worker if none is running yet.
    pub fn quick_health(&self, app_handle: Option<AppHandle>) -> Result<Value, String> {
        let has_active = {
            let mut guard = self
                .worker
                .lock()
                .map_err(|_| "Model runtime lock poisoned".to_string())?;
            match guard.as_mut() {
                Some(h) => matches!(h.child.try_wait(), Ok(None)),
                None => false,
            }
        };
        if !has_active {
            return Ok(json!({
                "type": "ok",
                "health": {
                    "loaded": false,
                    "generating": false,
                    "model_path": null,
                    "model_name": null
                }
            }));
        }
        self.request(app_handle, "health", json!({}), Duration::from_secs(5))
    }
}

/// Terminate the worker process cleanly on application shutdown.
pub fn shutdown_runtime(state: &ModelRuntimeState) {
    if let Ok(mut guard) = state.0.worker.lock() {
        if let Some(mut handle) = guard.take() {
            let _ = writeln!(handle.stdin, "{{\"cmd\":\"cancel\",\"id\":\"shutdown-cancel\"}}");
            let _ = writeln!(handle.stdin, "{{\"cmd\":\"shutdown\",\"id\":\"shutdown\"}}");
            let _ = handle.stdin.flush();

            for _ in 0..10 {
                if let Ok(Some(_)) = handle.child.try_wait() {
                    return;
                }
                std::thread::sleep(Duration::from_millis(30));
            }
            let _ = handle.child.kill();
            let _ = handle.child.wait();
        }
    }
}
