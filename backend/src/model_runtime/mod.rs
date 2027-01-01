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
use std::os::windows::io::AsRawHandle;
#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager};

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[cfg(target_os = "windows")]
mod win_job {
    use std::ffi::c_void;
    use std::mem::size_of;
    use std::ptr::null_mut;

    type Handle = *mut c_void;
    const JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS: u32 = 9;
    const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: u32 = 0x0000_2000;

    #[repr(C)]
    struct JobObjectBasicLimitInformation {
        per_process_user_time_limit: i64,
        per_job_user_time_limit: i64,
        limit_flags: u32,
        minimum_working_set_size: usize,
        maximum_working_set_size: usize,
        active_process_limit: u32,
        affinity: usize,
        priority_class: u32,
        scheduling_class: u32,
    }

    #[repr(C)]
    struct IoCounters {
        read_operation_count: u64,
        write_operation_count: u64,
        other_operation_count: u64,
        read_transfer_count: u64,
        write_transfer_count: u64,
        other_transfer_count: u64,
    }

    #[repr(C)]
    struct JobObjectExtendedLimitInformation {
        basic_limit_information: JobObjectBasicLimitInformation,
        io_info: IoCounters,
        process_memory_limit: usize,
        job_memory_limit: usize,
        peak_process_memory_used: usize,
        peak_job_memory_used: usize,
    }

    extern "system" {
        fn CreateJobObjectW(lp_job_attributes: *mut c_void, lp_name: *const u16) -> Handle;
        fn SetInformationJobObject(
            h_job: Handle,
            job_object_information_class: u32,
            lp_job_object_information: *const c_void,
            cb_job_object_information_length: u32,
        ) -> i32;
        fn AssignProcessToJobObject(h_job: Handle, h_process: Handle) -> i32;
        fn CloseHandle(h_object: Handle) -> i32;
    }

    pub struct JobObject(Handle);

    // SAFETY: Windows Job Object handles are kernel handles safe to send across threads.
    unsafe impl Send for JobObject {}
    unsafe impl Sync for JobObject {}

    impl JobObject {
        pub fn new_kill_on_close() -> Result<Self, String> {
            unsafe {
                let handle = CreateJobObjectW(null_mut(), null_mut());
                if handle.is_null() {
                    return Err("CreateJobObjectW returned null".to_string());
                }
                let mut info: JobObjectExtendedLimitInformation = std::mem::zeroed();
                info.basic_limit_information.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let ok = SetInformationJobObject(
                    handle,
                    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
                    (&info as *const JobObjectExtendedLimitInformation).cast(),
                    size_of::<JobObjectExtendedLimitInformation>() as u32,
                );
                if ok == 0 {
                    CloseHandle(handle);
                    return Err("SetInformationJobObject(KILL_ON_JOB_CLOSE) failed".to_string());
                }
                Ok(Self(handle))
            }
        }

        pub fn assign_process(&self, process_handle: Handle) -> bool {
            unsafe { AssignProcessToJobObject(self.0, process_handle) != 0 }
        }
    }

    impl Drop for JobObject {
        fn drop(&mut self) {
            if !self.0.is_null() {
                unsafe {
                    CloseHandle(self.0);
                }
                self.0 = null_mut();
            }
        }
    }
}

type PendingMap = Arc<Mutex<HashMap<String, Sender<Value>>>>;

struct WorkerHandle {
    child: Child,
    stdin: ChildStdin,
    pending: PendingMap,
    #[cfg(target_os = "windows")]
    _job: Option<win_job::JobObject>,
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

fn strip_verbatim_prefix(p: PathBuf) -> PathBuf {
    #[cfg(target_os = "windows")]
    {
        let s = p.to_string_lossy();
        if let Some(stripped) = s.strip_prefix(r"\\?\") {
            return PathBuf::from(stripped);
        }
    }
    p
}

fn has_worker_package(dir: &std::path::Path) -> bool {
    dir.join("ai").join("providers").join("worker.py").is_file()
}

fn is_source_repo(dir: &std::path::Path) -> bool {
    has_worker_package(dir)
        && (dir.join("backend").join("Cargo.toml").is_file() || dir.join(".git").exists())
}

/// Resolve project root when running from source repository.
pub fn resolve_project_root() -> PathBuf {
    if has_worker_package(std::path::Path::new(".")) {
        return strip_verbatim_prefix(
            std::fs::canonicalize(".").unwrap_or_else(|_| PathBuf::from(".")),
        );
    }
    if has_worker_package(std::path::Path::new("..")) {
        return strip_verbatim_prefix(
            std::fs::canonicalize("..").unwrap_or_else(|_| PathBuf::from("..")),
        );
    }
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
        .map(strip_verbatim_prefix)
        .unwrap_or_else(|| PathBuf::from("."))
}

/// Configure code_root (bundled resources or dev repo) and writable data_root.
pub fn configure_roots(state: &ModelRuntimeState, app: &AppHandle) -> (PathBuf, PathBuf) {
    let mut code_root = resolve_project_root();
    if !has_worker_package(&code_root) {
        if let Ok(res_dir) = app.path().resource_dir() {
            let clean = strip_verbatim_prefix(res_dir);
            if has_worker_package(&clean) {
                code_root = clean;
            }
        }
    }

    let data_root = if cfg!(debug_assertions) && is_source_repo(&code_root) {
        code_root.clone()
    } else {
        app.path()
            .app_local_data_dir()
            .map(strip_verbatim_prefix)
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

fn resolve_python_executable(code_root: &std::path::Path, data_root: &std::path::Path) -> PathBuf {
    if let Ok(custom) = std::env::var("TAEL_PYTHON") {
        let p = PathBuf::from(custom.trim());
        if p.is_file() {
            return p;
        }
    }
    for base in [code_root, data_root] {
        #[cfg(target_os = "windows")]
        let bundled_py = base.join("python-runtime").join("python.exe");
        #[cfg(not(target_os = "windows"))]
        let bundled_py = base.join("python-runtime").join("bin").join("python3");
        if bundled_py.is_file() {
            return bundled_py;
        }
    }
    for base in [code_root, data_root] {
        #[cfg(target_os = "windows")]
        let venv_py = base.join(".venv").join("Scripts").join("python.exe");
        #[cfg(not(target_os = "windows"))]
        let venv_py = base.join(".venv").join("bin").join("python");
        if venv_py.is_file() {
            return venv_py;
        }
    }
    PathBuf::from("python")
}

fn spawn_worker(
    app_handle: Option<AppHandle>,
    code_root: &PathBuf,
    data_root: &PathBuf,
) -> Result<WorkerHandle, String> {
    let python_exe = resolve_python_executable(code_root, data_root);
    let mut cmd = Command::new(&python_exe);
    cmd.args(["-u", "-m", "ai.providers.worker"])
        .current_dir(code_root)
        .env("PYTHONPATH", code_root)
        .env("TAEL_PROJECT_ROOT", code_root)
        .env("TAEL_DATA_ROOT", data_root)
        .env("PYTHONIOENCODING", "utf-8")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);

    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Failed to start Python/llama.cpp worker ({}): {e}", python_exe.display()))?;

    #[cfg(target_os = "windows")]
    let job_obj = match win_job::JobObject::new_kill_on_close() {
        Ok(job) => {
            let _ = job.assign_process(child.as_raw_handle().cast());
            Some(job)
        }
        Err(_) => None,
    };

    let stdin = child
        .stdin
        .take()
        .ok_or_else(|| "Worker stdin unavailable".to_string())?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Worker stdout unavailable".to_string())?;
    let stderr = child.stderr.take();

    let stderr_tail: Arc<Mutex<Vec<String>>> = Arc::new(Mutex::new(Vec::new()));
    if let Some(err_stream) = stderr {
        let tail_ref = Arc::clone(&stderr_tail);
        let log_path = data_root.join("logs").join("worker_stderr.log");
        std::thread::spawn(move || {
            let mut log_file = std::fs::OpenOptions::new()
                .create(true)
                .append(true)
                .open(log_path)
                .ok();
            let reader = BufReader::new(err_stream);
            for line_res in reader.lines() {
                let Ok(line) = line_res else {
                    break;
                };
                if let Some(f) = log_file.as_mut() {
                    let _ = writeln!(f, "{line}");
                }
                if let Ok(mut buf) = tail_ref.lock() {
                    if buf.len() >= 10 {
                        buf.remove(0);
                    }
                    buf.push(line);
                }
            }
        });
    }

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
                "progress_event" => {
                    if let Some(app) = &app_handle {
                        let _ = app.emit("tael://progress", &msg);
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
        let tail_detail = stderr_tail
            .lock()
            .ok()
            .and_then(|buf| {
                let joined = buf.join(" | ");
                if joined.trim().is_empty() { None } else { Some(joined) }
            });
        let err_msg = match &tail_detail {
            Some(detail) => format!("Python AI worker exited unexpectedly: {detail}"),
            None => "Python AI worker exited unexpectedly.".to_string(),
        };
        let mut drained = false;
        if let Ok(mut map) = pending_reader.lock() {
            for (_, tx) in map.drain() {
                let _ = tx.send(json!({
                    "type": "error",
                    "error": err_msg,
                    "error_envelope": {
                        "code": "TAEL_ERR_IPC_TIMEOUT",
                        "message": err_msg,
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
        #[cfg(target_os = "windows")]
        _job: job_obj,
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
