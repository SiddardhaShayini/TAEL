"""PathGuard-enforced workspace coding tools for TAEL Agent v6.1."""

from __future__ import annotations

import difflib
import os
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Optional

from tael_core.security import PathGuard, UnsafePathError

_IGNORED_DIRS = frozenset(
    {".git", "node_modules", "__pycache__", ".pytest_cache", "target", "dist", ".venv", "venv"}
)
_MAX_READ_BYTES = 262_144  # 256 KB raw read cap for 8 GB RAM safety
_MAX_SEARCH_FILE_BYTES = 524_288  # 512 KB per file in search_code

_SYMBOL_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(?:def|class|function|interface|type|struct|enum|impl|fn|pub\s+fn)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)


def _is_binary_bytes(sample: bytes) -> bool:
    return b"\x00" in sample


def _require_guard(get_guard: Callable[[], Optional[PathGuard]], args: Dict[str, Any]) -> PathGuard:
    guard = get_guard()
    if guard is not None:
        return guard
    ws = args.get("workspace")
    if ws:
        return PathGuard([str(ws)])
    raise UnsafePathError("No approved workspace root is active for this Agent session.")


def tool_read_file(
    args: Dict[str, Any],
    *,
    get_guard: Callable[[], Optional[PathGuard]],
) -> Dict[str, Any]:
    """Read a text file inside the approved workspace with optional 1-indexed line bounds."""
    guard = _require_guard(get_guard, args)
    raw_path = str(args.get("path") or "").strip()
    if not raw_path:
        raise ValueError("'path' is required for read_file.")

    target = guard.resolve_in_workspace(raw_path, must_exist=True, must_be_file=True)
    # Revalidate immediately before open to narrow TOCTOU window.
    target = guard.resolve_in_workspace(raw_path, must_exist=True, must_be_file=True)
    with target.open("rb") as fh:
        raw = fh.read(_MAX_READ_BYTES + 1)
    truncated_bytes = len(raw) > _MAX_READ_BYTES
    if truncated_bytes:
        raw = raw[:_MAX_READ_BYTES]
    if _is_binary_bytes(raw[:4096]):
        raise UnsafePathError(f"Refusing to read binary file: {target}")

    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    total_lines = len(lines)

    start_line = max(1, int(args.get("start_line") or 1))
    end_line = int(args.get("end_line") or total_lines or 1)
    end_line = max(start_line, min(total_lines, end_line)) if total_lines > 0 else 0

    sliced = lines[start_line - 1 : end_line] if total_lines > 0 else []
    rel = str(target.relative_to(guard.primary_root)) if target.is_relative_to(guard.primary_root) else str(target)

    return {
        "path": rel.replace("\\", "/"),
        "total_lines": total_lines,
        "start_line": start_line if total_lines > 0 else 0,
        "end_line": end_line,
        "truncated_bytes": truncated_bytes,
        "content": "\n".join(sliced),
    }


def tool_write_file(
    args: Dict[str, Any],
    *,
    get_guard: Callable[[], Optional[PathGuard]],
) -> Dict[str, Any]:
    """Write a text file inside the approved workspace with unified diff preview."""
    guard = _require_guard(get_guard, args)
    raw_path = str(args.get("path") or "").strip()
    if not raw_path:
        raise ValueError("'path' is required for write_file.")
    if "content" not in args or args["content"] is None:
        raise ValueError("'content' is required for write_file.")

    new_content = str(args["content"])
    preview_only = bool(args.get("preview_only", False))
    create_dirs = bool(args.get("create_dirs", True))

    target = guard.resolve_in_workspace(raw_path, must_exist=False)
    if target.exists() and target.is_dir():
        raise UnsafePathError(f"Target path is a directory, not a file: {target}")

    old_content = ""
    existed = target.exists()
    if existed:
        old_bytes = target.read_bytes()
        if _is_binary_bytes(old_bytes[:4096]):
            raise UnsafePathError(f"Refusing to overwrite binary file: {target}")
        old_content = old_bytes.decode("utf-8", errors="replace")

    rel = str(target.relative_to(guard.primary_root)) if target.is_relative_to(guard.primary_root) else str(target)
    rel_posix = rel.replace("\\", "/")

    diff_lines = list(
        difflib.unified_diff(
            old_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=f"a/{rel_posix}",
            tofile=f"b/{rel_posix}",
        )
    )
    diff_text = "".join(diff_lines)

    if preview_only:
        return {
            "applied": False,
            "preview_only": True,
            "path": rel_posix,
            "existed": existed,
            "diff": diff_text,
        }

    target = guard.resolve_in_workspace(raw_path, must_exist=False)
    if create_dirs:
        target.parent.mkdir(parents=True, exist_ok=True)
    # Revalidate immediately before write to narrow TOCTOU window.
    target = guard.resolve_in_workspace(raw_path, must_exist=False)
    target.write_text(new_content, encoding="utf-8")

    return {
        "applied": True,
        "preview_only": False,
        "path": rel_posix,
        "existed": existed,
        "bytes_written": len(new_content.encode("utf-8")),
        "diff": diff_text,
    }


def tool_list_dir(
    args: Dict[str, Any],
    *,
    get_guard: Callable[[], Optional[PathGuard]],
) -> Dict[str, Any]:
    """List files and subdirectories inside the approved workspace."""
    guard = _require_guard(get_guard, args)
    raw_path = str(args.get("path") or ".").strip() or "."
    recursive = bool(args.get("recursive", False))
    max_entries = max(1, min(500, int(args.get("max_entries") or 200)))

    target_dir = guard.resolve_in_workspace(raw_path, must_exist=True, must_be_dir=True)
    entries: List[Dict[str, Any]] = []

    if not recursive:
        for child in sorted(target_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if child.name in _IGNORED_DIRS:
                continue
            rel = str(child.relative_to(guard.primary_root)).replace("\\", "/")
            entries.append(
                {
                    "name": child.name,
                    "relative_path": rel,
                    "type": "dir" if child.is_dir() else "file",
                    "size_bytes": child.stat().st_size if child.is_file() else 0,
                }
            )
            if len(entries) >= max_entries:
                break
    else:
        for root_str, dirnames, filenames in os.walk(target_dir):
            dirnames[:] = sorted(d for d in dirnames if d not in _IGNORED_DIRS)
            root_path = Path(root_str)
            for d in dirnames:
                p = root_path / d
                rel = str(p.relative_to(guard.primary_root)).replace("\\", "/")
                entries.append({"name": d, "relative_path": rel, "type": "dir", "size_bytes": 0})
                if len(entries) >= max_entries:
                    break
            if len(entries) >= max_entries:
                break
            for f in sorted(filenames):
                p = root_path / f
                rel = str(p.relative_to(guard.primary_root)).replace("\\", "/")
                entries.append(
                    {
                        "name": f,
                        "relative_path": rel,
                        "type": "file",
                        "size_bytes": p.stat().st_size,
                    }
                )
                if len(entries) >= max_entries:
                    break
            if len(entries) >= max_entries:
                break

    rel_root = str(target_dir.relative_to(guard.primary_root)).replace("\\", "/")
    return {
        "directory": "." if rel_root == "." else rel_root,
        "count": len(entries),
        "truncated": len(entries) >= max_entries,
        "entries": entries,
    }


def tool_search_code(
    args: Dict[str, Any],
    *,
    get_guard: Callable[[], Optional[PathGuard]],
) -> Dict[str, Any]:
    """Search text files inside the approved workspace for a query string."""
    guard = _require_guard(get_guard, args)
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("'query' is required for search_code.")

    raw_path = str(args.get("path") or ".").strip() or "."
    case_sensitive = bool(args.get("case_sensitive", False))
    max_matches = max(1, min(200, int(args.get("max_matches") or 50)))

    search_root = guard.resolve_in_workspace(raw_path, must_exist=True)
    needle = query if case_sensitive else query.lower()
    matches: List[Dict[str, Any]] = []

    def _scan_file(file_path: Path) -> None:
        if len(matches) >= max_matches:
            return
        try:
            if file_path.stat().st_size > _MAX_SEARCH_FILE_BYTES:
                return
            raw = file_path.read_bytes()
            if _is_binary_bytes(raw[:2048]):
                return
            text = raw.decode("utf-8", errors="replace")
        except OSError:
            return

        rel = str(file_path.relative_to(guard.primary_root)).replace("\\", "/")
        for idx, line in enumerate(text.splitlines(), start=1):
            hay = line if case_sensitive else line.lower()
            if needle in hay:
                matches.append({"path": rel, "line": idx, "text": line.strip()[:240]})
                if len(matches) >= max_matches:
                    return

    if search_root.is_file():
        _scan_file(search_root)
    else:
        for root_str, dirnames, filenames in os.walk(search_root):
            dirnames[:] = sorted(d for d in dirnames if d not in _IGNORED_DIRS)
            for fname in sorted(filenames):
                _scan_file(Path(root_str) / fname)
                if len(matches) >= max_matches:
                    break
            if len(matches) >= max_matches:
                break

    return {
        "query": query,
        "count": len(matches),
        "truncated": len(matches) >= max_matches,
        "matches": matches,
    }


def tool_explain_code(
    args: Dict[str, Any],
    *,
    get_guard: Callable[[], Optional[PathGuard]],
    llm_explain_fn: Optional[Callable[[str], str]] = None,
) -> Dict[str, Any]:
    """Read a workspace file slice, extract symbols, and produce an explanation."""
    read_res = tool_read_file(args, get_guard=get_guard)
    content = read_res["content"]
    symbols = _SYMBOL_RE.findall(content)[:30]
    ext = Path(read_res["path"]).suffix.lstrip(".") or "text"
    question = str(args.get("question") or "").strip()

    explanation = ""
    if llm_explain_fn is not None and content:
        prompt = (
            f"Explain the following {ext} code from `{read_res['path']}`"
            + (f" focusing on: {question}" if question else "")
            + f":\n\n```{ext}\n{content[:4000]}\n```"
        )
        try:
            explanation = llm_explain_fn(prompt).strip()
        except Exception:
            explanation = ""

    if not explanation:
        sym_desc = ", ".join(symbols) if symbols else "no top-level symbols detected"
        explanation = (
            f"File `{read_res['path']}` ({ext}, lines {read_res['start_line']}-{read_res['end_line']} "
            f"of {read_res['total_lines']}): {sym_desc}."
        )

    return {
        "path": read_res["path"],
        "language": ext,
        "symbols": symbols,
        "start_line": read_res["start_line"],
        "end_line": read_res["end_line"],
        "total_lines": read_res["total_lines"],
        "explanation": explanation,
    }
