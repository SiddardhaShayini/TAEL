//! SQLite + sqlite-vec database initialization, health check, and clean shutdown.

use std::path::{Path, PathBuf};
use std::sync::Mutex;

use rusqlite::{ffi::sqlite3_auto_extension, Connection, Result as SqliteResult};
use sqlite_vec::sqlite3_vec_init;

const INITIAL_MIGRATION_SQL: &str = include_str!("../../../database/migrations/001_initial.sql");

/// Managed Tauri state holding the single SQLite connection.
pub struct DatabaseState {
    pub conn: Mutex<Option<Connection>>,
    pub db_path: PathBuf,
    pub init_error: Option<String>,
}

/// Resolve `database/tael.db` under the provided data root.
pub fn resolve_db_path_in(data_root: &Path) -> PathBuf {
    data_root.join("database").join("tael.db")
}

/// Resolve `database/tael.db` relative to the project root (dev) or current working directory.
pub fn resolve_db_path() -> PathBuf {
    let cwd_candidate = PathBuf::from("database/tael.db");
    if Path::new("database").is_dir() {
        return cwd_candidate;
    }
    let parent_candidate = PathBuf::from("../database/tael.db");
    if Path::new("../database").is_dir() {
        return parent_candidate;
    }
    cwd_candidate
}

/// Register sqlite-vec once per process and open + migrate `tael.db`.
pub fn init_database(db_path: &Path) -> SqliteResult<Connection> {
    if let Some(parent) = db_path.parent() {
        if !parent.as_os_str().is_empty() {
            let _ = std::fs::create_dir_all(parent);
        }
    }

    unsafe {
        #[allow(clippy::missing_transmute_annotations)]
        sqlite3_auto_extension(Some(std::mem::transmute(sqlite3_vec_init as *const ())));
    }

    let conn = Connection::open(db_path)?;
    conn.execute_batch(
        "PRAGMA foreign_keys = ON;
         PRAGMA journal_mode = WAL;
         PRAGMA synchronous = NORMAL;
         PRAGMA busy_timeout = 5000;",
    )?;

    let user_version: i64 = conn.query_row("PRAGMA user_version;", [], |row| row.get(0))?;
    if user_version < 1 {
        conn.execute_batch(INITIAL_MIGRATION_SQL)?;
        conn.execute_batch("PRAGMA user_version = 1;")?;
    }

    Ok(conn)
}

/// Checkpoint WAL and close the managed SQLite connection cleanly.
pub fn close_database(state: &DatabaseState) {
    if let Ok(mut guard) = state.conn.lock() {
        if let Some(conn) = guard.take() {
            let _ = conn.execute_batch("PRAGMA wal_checkpoint(TRUNCATE);");
            let _ = conn.close();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn opens_migrates_and_checkpoints_cleanly() {
        let mut temp_path = std::env::temp_dir();
        temp_path.push(format!("tael_rust_test_{}.db", std::process::id()));
        let _ = std::fs::remove_file(&temp_path);

        let conn = init_database(&temp_path).expect("init_database should succeed");
        let version: i64 = conn
            .query_row("PRAGMA user_version;", [], |r| r.get(0))
            .expect("query user_version");
        assert_eq!(version, 1);

        let count: i64 = conn
            .query_row(
                "SELECT COUNT(*) FROM sqlite_master WHERE type IN ('table', 'view') AND name IN (
                    'users','settings','chat_sessions','messages','memories',
                    'documents','document_chunks','embeddings','tools',
                    'permissions','models','prompt_history','statistics'
                );",
                [],
                |r| r.get(0),
            )
            .expect("count tables");
        assert_eq!(count, 13);

        let state = DatabaseState {
            conn: Mutex::new(Some(conn)),
            db_path: temp_path.clone(),
            init_error: None,
        };
        close_database(&state);

        let _ = std::fs::remove_file(&temp_path);
        let _ = std::fs::remove_file(format!("{}-wal", temp_path.display()));
        let _ = std::fs::remove_file(format!("{}-shm", temp_path.display()));
    }
}
