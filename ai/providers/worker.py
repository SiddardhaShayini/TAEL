"""JSON-lines worker process bridging Rust Tauri IPC to LlamaCppProvider, AIEngine, HardwareMonitor & MemoryManager.

Runs as a single child process managed by Tauri's lifecycle hooks and exits
immediately on `shutdown` or EOF so zero residual processes remain.
"""

from __future__ import annotations

from dataclasses import asdict
import gc
import importlib
import json
from pathlib import Path
import sys
import threading
import time
from typing import Any, Dict

from ai.diagnostics import export_diagnostics_bundle
from ai.engine import AIEngine
from ai.enhancement import EnhancedPromptDraft
from ai.errors import build_error_envelope
from ai.hardware import DegradationPolicy, HardwareMonitor, HardwareSnapshot, ResourceBudgeter
from ai.logging_config import setup_logging
from ai.memory import MemoryManager
from ai.models.gguf_inspector import inspect_gguf
from ai.models.verifier import verify_file_sha256
from ai.progress import make_progress_event
from ai.providers.base import GenerationConfig
from ai.providers.llama_cpp_provider import LlamaCppProvider
from ai.rag import RagPipeline
from ai.security import PermissionDeniedError, PermissionGate, UnsafePathError, validate_safe_local_path
from config import load_config
from config.config_loader import DATA_ROOT, PROJECT_ROOT
from database import DatabaseManager

_TAEL_CORE_DIR = PROJECT_ROOT / "tael-core"
if _TAEL_CORE_DIR.is_dir() and str(_TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_TAEL_CORE_DIR))

_TAEL_AGENT_DIR = PROJECT_ROOT / "tael-agent"
if _TAEL_AGENT_DIR.is_dir() and str(_TAEL_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(_TAEL_AGENT_DIR))

from tael_core.configuration import ConfigError, reset_user_overrides, set_config_key
from tael_core.database import checkpoint_wal
from tael_core.models import evaluate_model_compatibility, infer_quantization
from tael_core.plugins import discover_plugins
from tael_core.updater import check_for_updates

_EMIT_LOCK = threading.Lock()


_TOML_BOOL_KEYS = {
    "ai.adaptive_enabled": "adaptive_parameters.enabled",
    "ai.prompt_enhancement_enabled": "prompt_enhancement.enabled",
    "app.offline_only": "app.offline_only",
    "window.start_maximized": "window.start_maximized",
    "appearance.sidebar_collapsed": "appearance.sidebar_collapsed",
}
_TOML_INT_KEYS = {
    "model.max_tokens": "model.max_tokens",
    "model.context_length": "model.context_length",
    "model.threads": "model.threads",
}
_TOML_FLOAT_KEYS = {
    "model.temperature": "model.temperature",
    "model.top_p": "model.top_p",
}
_TOML_STR_KEYS = {
    "app.language": "app.language",
    "appearance.theme": "appearance.theme",
    "appearance.font_size": "appearance.font_size",
    "appearance.font_family": "appearance.font_family",
    "appearance.density": "appearance.density",
}


def _sync_setting_to_toml(key: str, raw_val: str) -> Dict[str, Any] | None:
    """Persist mapped UI setting keys atomically into config/user.toml."""
    if key in _TOML_BOOL_KEYS:
        return set_config_key(_TOML_BOOL_KEYS[key], raw_val.strip().lower() == "true")
    if key in _TOML_INT_KEYS:
        return set_config_key(_TOML_INT_KEYS[key], int(raw_val))
    if key in _TOML_FLOAT_KEYS:
        return set_config_key(_TOML_FLOAT_KEYS[key], float(raw_val))
    if key in _TOML_STR_KEYS:
        return set_config_key(_TOML_STR_KEYS[key], raw_val)
    return None


def _emit(payload: Dict[str, Any]) -> None:
    with _EMIT_LOCK:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def _emit_error(
    req_id: Any,
    code: str,
    detail: str = "",
    *,
    session_id: Any = None,
) -> None:
    env = build_error_envelope(code, detail=detail)
    payload: Dict[str, Any] = {
        "type": "error",
        "id": req_id,
        "error": detail or env.message,
        "error_envelope": env.to_dict(),
    }
    if session_id is not None:
        payload["session_id"] = session_id
    _emit(payload)


def _install_offline_socket_guard() -> None:
    """Block outbound non-loopback sockets in Python when offline_only is active."""
    import socket

    _orig_connect = socket.socket.connect

    def _guarded_connect(self: socket.socket, address: Any) -> Any:
        host = address[0] if isinstance(address, tuple) and address else None
        if host not in (None, "127.0.0.1", "::1", "localhost", ""):
            raise PermissionError(f"Outbound network connection to {host!r} blocked by TAEL offline_only mode.")
        return _orig_connect(self, address)

    socket.socket.connect = _guarded_connect  # type: ignore[method-assign]


def main() -> int:
    cfg = load_config()
    if bool(cfg.get("app", {}).get("offline_only", True)):
        _install_offline_socket_guard()
    setup_logging(cfg)
    provider = LlamaCppProvider()
    db_rel = cfg["paths"]["database"]
    db_path = db_rel if (db_rel.startswith("/") or ":" in db_rel) else str(DATA_ROOT / db_rel)
    db = DatabaseManager(db_path)
    memory_mgr = MemoryManager(db, cfg)

    def _on_hw_sample(snapshot: HardwareSnapshot, policy: DegradationPolicy) -> None:
        _emit({"type": "hardware", "snapshot": snapshot.to_dict(), "policy": policy.to_dict()})

    def _on_hw_emergency(snapshot: HardwareSnapshot, policy: DegradationPolicy) -> None:
        provider.cancel()
        rag_pipeline.unload_embedder()
        if provider.health().get("loaded"):
            provider.unload()
        gc.collect()
        _emit(
            {
                "type": "hardware_warning",
                "tier": policy.tier,
                "message": policy.warning_message,
                "model_unloaded": True,
                "snapshot": snapshot.to_dict(),
            }
        )

    hw_monitor = HardwareMonitor(
        cfg,
        on_sample=_on_hw_sample,
        on_emergency=_on_hw_emergency,
    )
    rag_pipeline = RagPipeline(db, cfg, hardware_monitor=hw_monitor)
    memory_mgr.embedder = rag_pipeline.embedder
    budgeter = ResourceBudgeter(hw_monitor, cfg)
    perm_gate = PermissionGate(db)
    engine = AIEngine(cfg, hardware_monitor=hw_monitor)
    _tael_agent_mod = importlib.import_module("tael_agent")
    def _emit_agent_step(payload: Dict[str, Any]) -> None:
        _emit({"type": "agent_step", **payload})
        step = payload.get("step") if isinstance(payload.get("step"), dict) else {}
        phase = str(step.get("tool_name") or step.get("action") or "analyze_goal")
        status_raw = str(step.get("status") or "running")
        p_state = "done" if status_raw == "completed" else ("error" if status_raw == "failed" else "running")
        _emit(
            make_progress_event(
                "agent",
                phase,
                state=p_state,  # type: ignore[arg-type]
                detail=str(step.get("description") or phase),
                run_id=str(payload.get("run_id") or "") or None,
            )
        )

    agent = _tael_agent_mod.TaelAgent(
        db,
        cfg,
        hardware_monitor=hw_monitor,
        on_state_change=lambda ctx: _emit({"type": "agent_state", "context": ctx.to_dict()}),
        on_step_event=_emit_agent_step,
        on_permission_request=lambda payload: _emit({"type": "agent_permission_request", **payload}),
    )
    agent.tools.register_manifest(
        _tael_agent_mod.ToolManifest(
            name="rag_search",
            category="research",
            description="Search local indexed documents via Hybrid RAG.",
            permission="rag_read",
            risk_level="low",
            requires_workspace=False,
            destructive=False,
        ),
        handler=lambda args: rag_pipeline.retrieve(str(args.get("query", "")), top_k=4),
    )
    drafts: Dict[str, EnhancedPromptDraft] = {}
    gen_thread: threading.Thread | None = None
    active_stream_id: str | None = None
    stream_lock = threading.Lock()
    model_op_lock = threading.Lock()
    agent_thread: threading.Thread | None = None
    rag_thread: threading.Thread | None = None
    hw_monitor.start()

    def _record_stats(stats: Dict[str, Any], params_dict: Dict[str, Any]) -> None:
        try:
            with DatabaseManager(db_path) as stats_db:
                stats_db.statistics.record(
                    tokens_generated=int(stats.get("tokens_generated", 0)),
                    tokens_per_second=float(stats.get("tokens_per_second", 0.0)),
                    peak_ram_mb=float(stats.get("peak_ram_mb", 0.0)),
                    session_id=params_dict.get("session_id"),
                    model_id=params_dict.get("model_id") or provider.health().get("model_name"),
                )
        except Exception:
            pass

    def _run_stream(req_id: str, final_prompt: str, params: GenerationConfig, params_dict: Dict[str, Any]) -> None:
        nonlocal active_stream_id
        sid = params_dict.get("session_id")
        try:
            for token in provider.iter_tokens(final_prompt, params):
                with stream_lock:
                    if active_stream_id != req_id:
                        return
                _emit({"type": "token", "id": req_id, "session_id": sid, "token": token})
            with stream_lock:
                if active_stream_id != req_id:
                    return
                active_stream_id = None
            stats = provider.statistics()
            _record_stats(stats, params_dict)
            _emit({"type": "done", "id": req_id, "session_id": sid, "statistics": stats})
        except Exception as exc:
            with stream_lock:
                if active_stream_id != req_id:
                    return
                active_stream_id = None
            _emit({"type": "error", "id": req_id, "session_id": sid, "error": str(exc)})

    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except json.JSONDecodeError as exc:
                _emit({"type": "error", "id": None, "error": f"Invalid JSON: {exc}"})
                continue

            cmd = req.get("cmd")
            req_id = req.get("id")

            try:
                if cmd == "load":
                    raw_path = str(req.get("model_path") or cfg["model"]["default_file"])
                    candidate = Path(raw_path)
                    if not candidate.is_absolute():
                        if (DATA_ROOT / candidate).is_file():
                            candidate = DATA_ROOT / candidate
                        elif (PROJECT_ROOT / candidate).is_file():
                            candidate = PROJECT_ROOT / candidate
                    with model_op_lock:
                        if gen_thread is not None and gen_thread.is_alive():
                            provider.cancel()
                            gen_thread.join(timeout=1.5)
                        if provider.health().get("loaded"):
                            provider.unload()
                            gc.collect()
                            # Allow OS/allocator brief settle time for RSS recovery on 8 GB systems.
                            for _ in range(5):
                                time.sleep(0.1)
                                snap, _ = hw_monitor.sample_once()
                                if snap.available_ram_mb > 0:
                                    break
                        budget = budgeter.check_model_load(candidate)
                        if not budget.allowed:
                            _emit_error(req_id, budget.error_code or "TAEL_ERR_RAM_PRESSURE", budget.message)
                            continue
                        caps = hw_monitor.current_policy().to_hardware_caps()
                        load_cfg = dict(cfg)
                        load_cfg["hardware_caps"] = caps
                        try:
                            provider.load(str(candidate), load_cfg)
                        except Exception:
                            provider.unload()
                            raise
                    try:
                        db.models.register(
                            model_id=candidate.stem.lower().replace(" ", "-"),
                            name=candidate.stem,
                            file_path=str(candidate),
                            quantization=infer_quantization(candidate.name),
                            context_length=int(provider.health().get("context_length") or cfg["model"].get("context_length", 4096)),
                            is_default=False,
                        )
                    except Exception:
                        pass
                    _emit({"type": "ok", "id": req_id, "health": provider.health(), "statistics": provider.statistics()})
                elif cmd == "model_inspect":
                    raw_path = str(req.get("model_path") or cfg["model"]["default_file"])
                    candidate = Path(raw_path)
                    if not candidate.is_absolute():
                        if (DATA_ROOT / candidate).is_file():
                            candidate = DATA_ROOT / candidate
                        elif (PROJECT_ROOT / candidate).is_file():
                            candidate = PROJECT_ROOT / candidate
                    meta = inspect_gguf(candidate, default_ctx=int(cfg["model"].get("context_length", 4096)))
                    snapshot, _policy = hw_monitor.sample_once()
                    compat = evaluate_model_compatibility(
                        meta, available_ram_mb=snapshot.available_ram_mb
                    )
                    _emit(
                        {
                            "type": "ok",
                            "id": req_id,
                            "metadata": meta.to_dict(),
                            "compatibility": compat.to_dict(),
                        }
                    )
                elif cmd == "enhance_prompt":
                    raw_prompt = str(req.get("prompt", ""))
                    use_model = bool(req.get("use_model", False))
                    draft = engine.create_enhancement_draft(raw_prompt, provider=provider, use_model=use_model)
                    drafts[draft.draft_id] = draft
                    _emit({"type": "ok", "id": req_id, "draft": asdict(draft)})
                elif cmd == "resolve_prompt":
                    draft_id = str(req.get("draft_id", ""))
                    action = str(req.get("action", "approve"))
                    edited_prompt = req.get("edited_prompt")
                    draft = drafts.pop(draft_id, None)
                    if draft is None:
                        _emit({"type": "error", "id": req_id, "error": f"Unknown draft_id: {draft_id}"})
                        continue
                    final_prompt = engine.resolve_draft(
                        draft,
                        action,  # type: ignore[arg-type]
                        edited_prompt=edited_prompt,
                        db=db,
                    )
                    _emit({"type": "ok", "id": req_id, "final_prompt": final_prompt, "status": draft.status})
                elif cmd == "detect_params":
                    prompt = str(req.get("prompt", ""))
                    has_rag = bool(req.get("has_rag_context", False))
                    adaptive_enabled = req.get("adaptive_enabled")
                    res = engine.adaptive.resolve(
                        prompt,
                        cfg,
                        has_rag_context=has_rag,
                        adaptive_enabled=adaptive_enabled,
                        hardware_caps=hw_monitor.current_policy().to_hardware_caps(),
                    )
                    _emit(
                        {
                            "type": "ok",
                            "id": req_id,
                            "task_type": res.task_type,
                            "adaptive_enabled": res.adaptive_enabled,
                            "config": asdict(res.config),
                            "analysis": res.analysis.to_dict() if res.analysis else None,
                        }
                    )
                elif cmd == "hardware_status":
                    snapshot, policy = hw_monitor.sample_once()
                    _emit(
                        {
                            "type": "ok",
                            "id": req_id,
                            "snapshot": snapshot.to_dict(),
                            "policy": policy.to_dict(),
                        }
                    )
                elif cmd == "memory_get_settings":
                    _emit({"type": "ok", "id": req_id, "settings": memory_mgr.get_settings().to_dict()})
                elif cmd == "memory_set_settings":
                    updated = memory_mgr.update_settings(
                        remember_chats=req.get("remember_chats"),
                        remember_personal_info=req.get("remember_personal_info"),
                        remember_long_term=req.get("remember_long_term"),
                    )
                    _emit({"type": "ok", "id": req_id, "settings": updated.to_dict()})
                elif cmd == "memory_list":
                    items = memory_mgr.list_memories(category=req.get("category"))
                    _emit({"type": "ok", "id": req_id, "memories": items})
                elif cmd == "memory_add":
                    saved = memory_mgr.save_memory(
                        str(req.get("category", "long_term")),
                        str(req.get("content", "")),
                        source_session_id=req.get("session_id"),
                        source_type=str(req.get("source_type", "manual")),
                    )
                    _emit({"type": "ok", "id": req_id, "memory": saved, "stored": saved is not None})
                elif cmd == "memory_update":
                    updated_mem = memory_mgr.update_memory(
                        str(req.get("memory_id", "")),
                        str(req.get("content", "")),
                        category=req.get("category"),
                    )
                    _emit({"type": "ok", "id": req_id, "memory": updated_mem})
                elif cmd == "memory_delete":
                    deleted = memory_mgr.delete_memory(str(req.get("memory_id", "")))
                    _emit({"type": "ok", "id": req_id, "deleted": deleted})
                elif cmd == "session_create":
                    sess = memory_mgr.create_session(
                        title=str(req.get("title", "New Chat")),
                        model_id=req.get("model_id"),
                    )
                    _emit({"type": "ok", "id": req_id, "session": sess})
                elif cmd == "session_list":
                    _emit({"type": "ok", "id": req_id, "sessions": memory_mgr.list_sessions()})
                elif cmd == "session_messages":
                    sid = str(req.get("session_id", ""))
                    _emit({"type": "ok", "id": req_id, "messages": memory_mgr.get_conversation_history(sid)})
                elif cmd == "session_add_message":
                    sid = str(req.get("session_id", ""))
                    role = str(req.get("role", "user"))
                    content = str(req.get("content", ""))
                    saved_msg = memory_mgr.add_message(
                        sid,
                        role,
                        content,
                        enhanced_prompt=req.get("enhanced_prompt"),
                        token_count=int(req.get("token_count", 0)),
                    )
                    extracted_memories = (
                        memory_mgr.extract_and_store_from_message(content, session_id=sid)
                        if role == "user"
                        else []
                    )
                    _emit(
                        {
                            "type": "ok",
                            "id": req_id,
                            "message": saved_msg,
                            "extracted_memories": extracted_memories,
                        }
                    )
                elif cmd == "session_delete":
                    sid = str(req.get("session_id", ""))
                    _emit({"type": "ok", "id": req_id, "deleted": memory_mgr.delete_session(sid)})
                elif cmd == "session_rename":
                    sid = str(req.get("session_id", ""))
                    title = str(req.get("title", ""))
                    _emit({"type": "ok", "id": req_id, "session": memory_mgr.rename_session(sid, title)})
                elif cmd == "session_export":
                    sid = str(req.get("session_id", ""))
                    fmt = str(req.get("format", "markdown"))
                    _emit({"type": "ok", "id": req_id, "content": memory_mgr.export_session(sid, fmt=fmt), "format": fmt})
                elif cmd == "settings_get_all":
                    _emit({"type": "ok", "id": req_id, "settings": db.settings.list_all(), "config": cfg})
                elif cmd == "settings_set":
                    key = str(req.get("key", ""))
                    val = str(req.get("value", ""))
                    try:
                        updated_cfg = _sync_setting_to_toml(key, val)
                    except (ConfigError, ValueError) as cfg_exc:
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", str(cfg_exc))
                        continue
                    if updated_cfg is not None:
                        cfg = updated_cfg
                    row = db.settings.set(key, val)
                    _emit({"type": "ok", "id": req_id, "setting": row, "config": cfg})
                elif cmd == "settings_reset":
                    defaults_cfg = reset_user_overrides()
                    cfg = defaults_cfg
                    db.settings.set("ai.adaptive_enabled", str(bool(defaults_cfg["adaptive_parameters"].get("enabled", True))).lower())
                    db.settings.set("ai.prompt_enhancement_enabled", str(bool(defaults_cfg["prompt_enhancement"].get("enabled", True))).lower())
                    mem_defaults = defaults_cfg["memory"]
                    updated_mem = memory_mgr.update_settings(
                        remember_chats=bool(mem_defaults.get("remember_chats", True)),
                        remember_personal_info=bool(mem_defaults.get("remember_personal_info", False)),
                        remember_long_term=bool(mem_defaults.get("remember_long_term", False)),
                    )
                    _emit({"type": "ok", "id": req_id, "settings": db.settings.list_all(), "memory_settings": updated_mem.to_dict(), "config": cfg})
                elif cmd == "rag_ingest":
                    if rag_thread is not None and rag_thread.is_alive():
                        _emit_error(req_id, "TAEL_ERR_RAG_PAUSED", "A document ingestion is already in progress.")
                        continue
                    try:
                        ingest_path = validate_safe_local_path(str(req.get("file_path", "")))
                        perm_gate.require("document_ingest", scope=str(ingest_path))
                    except (UnsafePathError, PermissionDeniedError) as sec_exc:
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", str(sec_exc))
                        continue
                    budget = budgeter.check_rag_ingest(ingest_path)
                    if not budget.allowed:
                        _emit_error(req_id, budget.error_code or "TAEL_ERR_RAG_PAUSED", budget.message)
                        continue

                    def _run_rag_ingest(r_id: Any, target_path: Path) -> None:
                        try:
                            res = rag_pipeline.ingest_file(target_path)
                            _emit({"type": "ok", "id": r_id, "document": asdict(res)})
                        except Exception as exc:
                            _emit_error(r_id, "TAEL_ERR_RAG_PAUSED", str(exc))

                    rag_thread = threading.Thread(
                        target=_run_rag_ingest,
                        args=(req_id, ingest_path),
                        daemon=True,
                    )
                    rag_thread.start()
                elif cmd == "rag_search":
                    hits = rag_pipeline.retrieve(
                        str(req.get("query", "")),
                        top_k=req.get("top_k"),
                    )
                    _emit({"type": "ok", "id": req_id, "hits": hits})
                elif cmd == "global_search":
                    mem_settings = memory_mgr.get_settings()
                    hits = rag_pipeline.search_service.search_all(
                        str(req.get("query", "")),
                        scope=str(req.get("scope", "all")),  # type: ignore[arg-type]
                        limit=int(req.get("limit", 12)),
                        user_id=memory_mgr.user_id,
                        remember_chats=mem_settings.remember_chats,
                        remember_personal=mem_settings.remember_personal_info,
                        remember_long_term=mem_settings.remember_long_term,
                    )
                    _emit({"type": "ok", "id": req_id, "results": hits})
                elif cmd == "rag_list_documents":
                    _emit({"type": "ok", "id": req_id, "documents": db.documents.list_all()})
                elif cmd == "rag_delete_document":
                    did = str(req.get("document_id", ""))
                    _emit({"type": "ok", "id": req_id, "deleted": db.documents.delete(did)})
                elif cmd == "rag_unload_embedder":
                    rag_pipeline.unload_embedder()
                    _emit({"type": "ok", "id": req_id, "unloaded": True})
                elif cmd == "diagnostics_export":
                    out_path = export_diagnostics_bundle(DATA_ROOT, cfg, hw_monitor, provider)
                    _emit({"type": "ok", "id": req_id, "path": str(out_path)})
                elif cmd == "data_wipe_all":
                    if not bool(req.get("confirm", False)):
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", "Explicit confirm=true is required to wipe all data.")
                        continue
                    memory_mgr.close_session_cleanup()
                    existing_tables = {
                        row[0]
                        for row in db.conn.execute(  # type: ignore[union-attr]
                            "SELECT name FROM sqlite_master WHERE type='table'"
                        ).fetchall()
                    }
                    wipe_manifest = (
                        "embeddings",
                        "memory_embeddings",
                        "document_chunks",
                        "documents",
                        "messages",
                        "chat_sessions",
                        "memories",
                        "prompt_history",
                        "statistics",
                    )
                    with db.conn:  # type: ignore[union-attr]
                        for tbl in wipe_manifest:
                            if tbl in existing_tables:
                                db.conn.execute(f"DELETE FROM {tbl}")  # type: ignore[union-attr]
                    db.audit_log.record(
                        "wipe_all_data",
                        "allow_once",
                        tool_name="wipe_all_data",
                        detail="User confirmed full local data wipe (audit_log retained)",
                    )
                    _emit({"type": "ok", "id": req_id, "wiped": True})
                elif cmd == "audit_list":
                    _emit({"type": "ok", "id": req_id, "entries": db.audit_log.list_recent(limit=int(req.get("limit", 30)))})
                elif cmd == "verify_checksum":
                    try:
                        res = verify_file_sha256(
                            str(req.get("file_path", "")),
                            str(req.get("expected_sha256", "")),
                        )
                        _emit({"type": "ok", "id": req_id, "verification": res})
                    except UnsafePathError as sec_exc:
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", str(sec_exc))
                elif cmd == "stream":
                    if gen_thread is not None and gen_thread.is_alive():
                        _emit({"type": "error", "id": req_id, "error": "Generation already in progress"})
                        continue
                    prompt = str(req.get("prompt", ""))
                    params_dict = req.get("params") or {}
                    try:
                        if params_dict.get("use_context_builder"):
                            sess_id = params_dict.get("session_id")
                            _emit(make_progress_event("chat", "analyze_prompt", state="running", session_id=str(sess_id) if sess_id else None))
                            manual_overrides: Dict[str, Any] = {}
                            if params_dict.get("adaptive_enabled") is False:
                                for key in ("temperature", "top_p", "max_tokens"):
                                    if params_dict.get(key) is not None:
                                        manual_overrides[key] = params_dict[key]

                            prepared = engine.prepare_prompt(
                                prompt,
                                memories=params_dict.get("memories"),
                                rag_chunks=params_dict.get("rag_chunks"),
                                history=params_dict.get("history"),
                                memory_manager=memory_mgr,
                                rag_pipeline=rag_pipeline,
                                use_rag=bool(params_dict.get("use_rag", False)),
                                rag_document_id=params_dict.get("rag_document_id"),
                                session_id=sess_id,
                                adaptive_enabled=params_dict.get("adaptive_enabled"),
                                manual_overrides=manual_overrides or None,
                            )
                            if prepared.routing is not None:
                                if prepared.routing.needs_rag:
                                    _emit(make_progress_event("chat", "rag_search", state="done", session_id=str(sess_id) if sess_id else None))
                                if prepared.routing.needs_web_search and prepared.routing.offline_only:
                                    _emit(make_progress_event("chat", "offline_notice", state="running", session_id=str(sess_id) if sess_id else None))
                            _emit(make_progress_event("chat", "generate_response", state="running", session_id=str(sess_id) if sess_id else None))
                            final_prompt = prepared.context.rendered_prompt
                            params = prepared.parameters.config
                            if not params.stop_sequences:
                                params.stop_sequences = ["\n[USER]", "[USER]"]
                        else:
                            caps = hw_monitor.current_policy().to_hardware_caps()
                            final_prompt = prompt
                            params = GenerationConfig(
                                temperature=float(params_dict.get("temperature", cfg["model"]["temperature"])),
                                top_p=float(params_dict.get("top_p", cfg["model"]["top_p"])),
                                max_tokens=min(int(params_dict.get("max_tokens", cfg["model"]["max_tokens"])), caps["max_tokens"]),
                                context_length=min(
                                    int(params_dict.get("context_length", cfg["model"]["context_length"])),
                                    caps["max_context_length"],
                                ),
                                threads=min(int(params_dict.get("threads", cfg["model"]["threads"])), caps["max_threads"]),
                                batch_size=min(int(params_dict.get("batch_size", cfg["model"]["batch_size"])), caps["max_batch_size"]),
                                stop_sequences=params_dict.get("stop_sequences"),
                            )
                    except Exception as exc:
                        _emit({"type": "error", "id": req_id, "error": str(exc)})
                        continue

                    with stream_lock:
                        active_stream_id = str(req_id)
                    gen_thread = threading.Thread(
                        target=_run_stream,
                        args=(str(req_id), final_prompt, params, params_dict),
                        daemon=True,
                    )
                    gen_thread.start()
                elif cmd == "cancel":
                    with stream_lock:
                        active_stream_id = None
                    provider.cancel()
                    active = gen_thread is not None and gen_thread.is_alive()
                    _emit({"type": "ok", "id": req_id, "cancelled": True, "active": active})
                elif cmd == "unload":
                    provider.unload()
                    _emit({"type": "ok", "id": req_id, "health": provider.health()})
                elif cmd == "health":
                    _emit({"type": "ok", "id": req_id, "health": provider.health()})
                elif cmd == "statistics":
                    _emit({"type": "ok", "id": req_id, "statistics": provider.statistics()})
                elif cmd == "updater_check":
                    current_ver = str(cfg.get("app", {}).get("version", "6.0.0"))
                    offline_only = bool(cfg.get("app", {}).get("offline_only", True))
                    manifest_url = req.get("manifest_url") or cfg.get("app", {}).get("update_manifest_url")
                    result = check_for_updates(
                        current_ver,
                        offline_only=offline_only,
                        manifest_url=str(manifest_url) if manifest_url else None,
                    )
                    _emit({"type": "ok", "id": req_id, "result": result})
                elif cmd == "updater_history":
                    rows = [
                        dict(r)
                        for r in db.conn.execute(
                            "SELECT id, version, build_number, status, release_notes, created_at "
                            "FROM update_history ORDER BY created_at DESC LIMIT 20"
                        ).fetchall()
                    ]
                    plugins = [p.to_dict() for p in discover_plugins(DATA_ROOT / "plugins")]
                    _emit({"type": "ok", "id": req_id, "history": rows, "plugins": plugins})
                elif cmd == "agent_plan":
                    goal = str(req.get("goal") or "").strip()
                    if not goal:
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", "Agent goal must not be empty.")
                        continue
                    status = agent.start_plan(
                        goal,
                        workspace=req.get("workspace"),
                        use_rag=bool(req.get("use_rag", False)),
                        session_id=req.get("session_id"),
                    )
                    _emit({"type": "ok", "id": req_id, "agent": status})
                elif cmd == "agent_approve":
                    if agent_thread is not None and agent_thread.is_alive():
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", "An agent step is already executing.")
                        continue
                    run_id = str(req.get("run_id") or "").strip()
                    interactive = bool(req.get("interactive_permissions", True))

                    def _run_agent_approve(r_id: Any, r_run_id: str, r_interactive: bool) -> None:
                        try:
                            res = agent.approve_plan(r_run_id, interactive_permissions=r_interactive)
                            _emit({"type": "ok", "id": r_id, "result": res.to_dict()})
                        except Exception as exc:
                            _emit_error(r_id, "TAEL_ERR_UNKNOWN", str(exc))

                    agent_thread = threading.Thread(
                        target=_run_agent_approve,
                        args=(req_id, run_id, interactive),
                        daemon=True,
                    )
                    agent_thread.start()
                elif cmd == "agent_permission_respond":
                    if agent_thread is not None and agent_thread.is_alive():
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", "An agent step is already executing.")
                        continue
                    run_id = str(req.get("run_id") or "").strip()
                    decision = str(req.get("decision") or "deny").strip()
                    if decision not in ("allow_once", "allow_session", "deny"):
                        _emit_error(
                            req_id,
                            "TAEL_ERR_INVALID_INPUT",
                            f"Invalid permission decision: {decision}",
                        )
                        continue

                    def _run_agent_perm(r_id: Any, r_run_id: str, r_dec: str) -> None:
                        try:
                            res = agent.resolve_permission(r_run_id, r_dec)  # type: ignore[arg-type]
                            _emit({"type": "ok", "id": r_id, "result": res.to_dict()})
                        except Exception as exc:
                            _emit_error(r_id, "TAEL_ERR_UNKNOWN", str(exc))

                    agent_thread = threading.Thread(
                        target=_run_agent_perm,
                        args=(req_id, run_id, decision),
                        daemon=True,
                    )
                    agent_thread.start()
                elif cmd == "audit_export":
                    fmt = str(req.get("format") or "json").strip().lower()
                    limit = int(req.get("limit") or 200)
                    content = _tael_agent_mod.export_audit_log(db, fmt=fmt, limit=limit)
                    _emit({"type": "ok", "id": req_id, "format": fmt, "content": content})
                elif cmd == "agent_regenerate":
                    run_id = str(req.get("run_id") or "").strip()
                    status = agent.regenerate_plan(run_id)
                    _emit({"type": "ok", "id": req_id, "agent": status})
                elif cmd == "agent_cancel":
                    run_id = str(req.get("run_id") or "").strip()
                    status = agent.cancel_run(run_id)
                    _emit({"type": "ok", "id": req_id, "agent": status})
                elif cmd == "agent_pause":
                    run_id = str(req.get("run_id") or "").strip()
                    status = agent.pause_run(run_id)
                    _emit({"type": "ok", "id": req_id, "agent": status})
                elif cmd == "agent_resume":
                    if agent_thread is not None and agent_thread.is_alive():
                        _emit_error(req_id, "TAEL_ERR_INVALID_INPUT", "An agent step is already executing.")
                        continue
                    run_id = str(req.get("run_id") or "").strip()

                    def _run_agent_resume(r_id: Any, r_run_id: str) -> None:
                        try:
                            res = agent.resume_run(r_run_id)
                            _emit({"type": "ok", "id": r_id, "result": res.to_dict()})
                        except Exception as exc:
                            _emit_error(r_id, "TAEL_ERR_UNKNOWN", str(exc))

                    agent_thread = threading.Thread(
                        target=_run_agent_resume,
                        args=(req_id, run_id),
                        daemon=True,
                    )
                    agent_thread.start()
                elif cmd == "agent_status":
                    run_id = str(req.get("run_id") or "").strip()
                    status = agent.get_run_status(run_id)
                    _emit({"type": "ok", "id": req_id, "agent": status})
                elif cmd == "agent_list_runs":
                    limit = int(req.get("limit") or 50)
                    _emit({"type": "ok", "id": req_id, "runs": agent.list_persisted_runs(limit=limit)})
                elif cmd == "agent_get_run":
                    run_id = str(req.get("run_id") or "").strip()
                    row = agent.get_persisted_run(run_id)
                    if row is None:
                        _emit_error(req_id, "TAEL_ERR_NOT_FOUND", f"Unknown agent run_id: {run_id}")
                    else:
                        _emit({"type": "ok", "id": req_id, "run": row})
                elif cmd == "agent_delete_run":
                    run_id = str(req.get("run_id") or "").strip()
                    deleted = agent.delete_persisted_run(run_id)
                    _emit({"type": "ok", "id": req_id, "deleted": deleted})
                elif cmd == "agent_list_tools":
                    _emit({"type": "ok", "id": req_id, "tools": agent.list_tools()})
                elif cmd == "shutdown":
                    hw_monitor.stop()
                    memory_mgr.close_session_cleanup()
                    rag_pipeline.unload_embedder()
                    provider.unload()
                    _emit({"type": "ok", "id": req_id, "shutdown": True})
                    break
                else:
                    _emit({"type": "error", "id": req_id, "error": f"Unknown command: {cmd}"})
            except Exception as exc:
                _emit({"type": "error", "id": req_id, "error": str(exc)})
    finally:
        hw_monitor.stop()
        memory_mgr.close_session_cleanup()
        rag_pipeline.unload_embedder()
        provider.unload()
        db.close()
        checkpoint_wal(db_path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
