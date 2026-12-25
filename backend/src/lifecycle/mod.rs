//! Application startup and clean shutdown lifecycle hooks.
//!
//! TAEL enforces a zero-background-process policy: every resource opened in
//! `on_startup` must be cleanly released in `on_shutdown` (SQLite in Phase 2,
//! `llama.cpp` runtime termination in Phase 3).

use std::path::Path;
use std::sync::Mutex;

use tauri::AppHandle;

use crate::database::{close_database, init_database, resolve_db_path_in, DatabaseState};
use crate::model_runtime::{configure_roots, shutdown_runtime, ModelRuntimeState};

/// Ensure required local workspace directories exist on first run.
pub fn ensure_first_run_dirs(root: &Path) {
    for rel in ["database", "documents", "logs", "config", "ai/models"] {
        let dir = root.join(rel);
        if !dir.exists() {
            let _ = std::fs::create_dir_all(&dir);
        }
    }
}

/// Initialize startup resources using Tauri's resolved paths (never panicking on DB errors).
pub fn on_startup(app: &AppHandle) -> (DatabaseState, ModelRuntimeState) {
    let model_state = ModelRuntimeState::default();
    let (_code_root, data_root) = configure_roots(&model_state, app);
    ensure_first_run_dirs(&data_root);

    let db_path = resolve_db_path_in(&data_root);
    let (conn_opt, init_error) = match init_database(&db_path) {
        Ok(conn) => (Some(conn), None),
        Err(err) => (None, Some(err.to_string())),
    };

    let db_state = DatabaseState {
        conn: Mutex::new(conn_opt),
        db_path,
        init_error,
    };
    (db_state, model_state)
}

/// Runs when the main window receives `CloseRequested` so no child processes or DB locks remain.
pub fn on_shutdown(db_state: &DatabaseState, model_state: &ModelRuntimeState) {
    shutdown_runtime(model_state);
    close_database(db_state);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn first_run_creates_required_directories() {
        let mut temp_root = std::env::temp_dir();
        temp_root.push(format!("tael_first_run_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&temp_root);

        ensure_first_run_dirs(&temp_root);
        assert!(temp_root.join("database").is_dir());
        assert!(temp_root.join("documents").is_dir());
        assert!(temp_root.join("logs").is_dir());
        assert!(temp_root.join("config").is_dir());
        assert!(temp_root.join("ai/models").is_dir());

        let _ = std::fs::remove_dir_all(&temp_root);
    }
}
