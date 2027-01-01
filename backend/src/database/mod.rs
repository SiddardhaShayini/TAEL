//! SQLite + sqlite-vec database initialization, health check, and clean shutdown.

use std::path::{Path, PathBuf};
use std::sync::Mutex;

use rusqlite::{ffi::sqlite3_auto_extension, Connection, Result as SqliteResult};
use sqlite_vec::sqlite3_vec_init;

const MIGRATIONS: &[(i64, &str)] = &[
    (1, include_str!("../../../database/migrations/001_initial.sql")),
    (2, include_str!("../../../database/migrations/002_memory_vectors.sql")),
    (3, include_str!("../../../database/migrations/003_fts5_and_citations.sql")),
    (4, include_str!("../../../database/migrations/004_audit_log.sql")),
    (5, include_str!("../../../database/migrations/005_update_history.sql")),
    (6, include_str!("../../../database/migrations/006_agent_runs.sql")),
];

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

    let mut user_version: i64 = conn.query_row("PRAGMA user_version;", [], |row| row.get(0))?;
    let latest_version = MIGRATIONS.last().map(|(v, _)| *v).unwrap_or(0);
    if user_version < latest_version && db_path.is_file() {
        let bak_path = db_path.with_extension("db.bak");
        let _ = std::fs::copy(db_path, &bak_path);
    }

    for &(version, sql) in MIGRATIONS {
        if user_version >= version {
            continue;
        }
        conn.execute_batch("BEGIN IMMEDIATE;")?;
        if let Err(err) = conn.execute_batch(sql) {
            let _ = conn.execute_batch("ROLLBACK;");
            return Err(err);
        }
        conn.execute_batch(&format!("PRAGMA user_version = {version}; COMMIT;"))?;
        user_version = version;
    }

    // Verify referential integrity after migrations.
    let mut fk_stmt = conn.prepare("PRAGMA foreign_key_check;")?;
    let has_fk_violation = fk_stmt.exists([])?;
    drop(fk_stmt);
    if has_fk_violation {
        return Err(rusqlite::Error::InvalidQuery);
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
        assert_eq!(version, 6);

        let count: i64 = conn
            .query_row(
                "SELECT COUNT(*) FROM sqlite_master WHERE type IN ('table', 'view') AND name IN (
                    'users','settings','chat_sessions','messages','memories',
                    'documents','document_chunks','embeddings','tools',
                    'permissions','models','prompt_history','statistics',
                    'audit_log','update_history',
                    'agent_runs','agent_run_steps','agent_artifacts'
                );",
                [],
                |r| r.get(0),
            )
            .expect("count tables");
        assert_eq!(count, 18);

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
