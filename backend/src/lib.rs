//! TAEL — Tauri v2 backend entry point.

pub mod commands;
pub mod database;
pub mod lifecycle;
pub mod model_runtime;

use tauri::{Manager, WindowEvent};

use crate::database::DatabaseState;
use crate::model_runtime::ModelRuntimeState;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            let (db_state, model_state) = lifecycle::on_startup(app.handle());
            app.manage(db_state);
            app.manage(model_state);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::health::ping,
            commands::health::db_health,
            commands::health::export_diagnostics,
            commands::health::verify_checksum,
            commands::model::model_list,
            commands::model::get_models_dir,
            commands::model::open_models_folder,
            commands::model::model_inspect,
            commands::model::model_load,
            commands::model::model_stream,
            commands::model::model_cancel,
            commands::model::model_unload,
            commands::model::model_health,
            commands::model::model_statistics,
            commands::model::ai_enhance_prompt,
            commands::model::ai_resolve_prompt,
            commands::model::ai_detect_params,
            commands::model::hardware_status,
            commands::model::pick_gguf_file,
            commands::memory::memory_get_settings,
            commands::memory::memory_set_settings,
            commands::memory::memory_list,
            commands::memory::memory_add,
            commands::memory::memory_update,
            commands::memory::memory_delete,
            commands::rag::rag_ingest,
            commands::rag::rag_search,
            commands::rag::global_search,
            commands::rag::rag_list_documents,
            commands::rag::rag_delete_document,
            commands::rag::pick_document_file,
            commands::session::session_create,
            commands::session::session_list,
            commands::session::session_messages,
            commands::session::session_add_message,
            commands::session::session_delete,
            commands::session::session_rename,
            commands::session::session_export,
            commands::session::settings_get_all,
            commands::session::settings_set,
            commands::session::settings_reset,
            commands::session::data_wipe_all,
            commands::session::audit_list,
            commands::session::updater_check,
            commands::session::updater_history,
            commands::agent::agent_plan,
            commands::agent::agent_approve,
            commands::agent::agent_permission_respond,
            commands::agent::agent_regenerate,
            commands::agent::agent_cancel,
            commands::agent::agent_pause,
            commands::agent::agent_resume,
            commands::agent::agent_status,
            commands::agent::agent_list_runs,
            commands::agent::agent_get_run,
            commands::agent::agent_delete_run,
            commands::agent::agent_list_tools,
            commands::agent::audit_export,
            commands::agent::pick_workspace_folder,
        ])
        .on_window_event(|window, event| {
            if matches!(event, WindowEvent::CloseRequested { .. } | WindowEvent::Destroyed) {
                if let (Some(db_state), Some(model_state)) = (
                    window.try_state::<DatabaseState>(),
                    window.try_state::<ModelRuntimeState>(),
                ) {
                    lifecycle::on_shutdown(&db_state, &model_state);
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running TAEL");
}
