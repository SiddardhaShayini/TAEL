"""Architectural boundary and shared-contract linter for TAEL AI v5."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import sys
import tomllib
from typing import List

REPO_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_TOP_LEVEL_IMPORTS = {"frontend", "backend", "tael_ai", "tael_agent"}


def check_core_import_boundaries(repo_root: Path = REPO_ROOT) -> List[str]:
    """Ensure core Python modules never import UI, Rust host, or Agent-only packages."""
    violations: List[str] = []
    scan_dirs = [
        repo_root / "tael-core" / "tael_core",
        repo_root / "ai",
        repo_root / "database",
        repo_root / "config",
    ]
    for base in scan_dirs:
        if not base.is_dir():
            continue
        for py_file in base.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        if top in FORBIDDEN_TOP_LEVEL_IMPORTS:
                            violations.append(f"{py_file}: forbidden import '{alias.name}'")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    if top in FORBIDDEN_TOP_LEVEL_IMPORTS:
                        violations.append(f"{py_file}: forbidden from-import '{node.module}'")
    return violations


def check_shared_contracts(repo_root: Path = REPO_ROOT) -> List[str]:
    """Validate shared/ipc_contract.json, shared/error_codes.toml, and worker alignment."""
    errors: List[str] = []
    ipc_path = repo_root / "shared" / "ipc_contract.json"
    err_path = repo_root / "shared" / "error_codes.toml"
    worker_path = repo_root / "ai" / "providers" / "worker.py"

    if not ipc_path.is_file():
        errors.append(f"Missing {ipc_path}")
        return errors
    if not err_path.is_file():
        errors.append(f"Missing {err_path}")
        return errors

    ipc = json.loads(ipc_path.read_text(encoding="utf-8"))
    with err_path.open("rb") as fh:
        err_toml = tomllib.load(fh)

    if not err_toml.get("errors"):
        errors.append("shared/error_codes.toml has no [errors.*] entries")

    if worker_path.is_file():
        worker_src = worker_path.read_text(encoding="utf-8")
        handled = set(re.findall(r'cmd\s*==\s*"([a-z0-9_]+)"', worker_src))
        contract_cmds = set(ipc.get("commands", []))
        missing = sorted(contract_cmds - handled)
        if missing:
            errors.append(f"Commands in shared/ipc_contract.json missing from worker.py: {missing}")

    # Verify every Python subpackage under ai/ is bundled in backend/tauri.conf.json
    tauri_conf = repo_root / "backend" / "tauri.conf.json"
    ai_dir = repo_root / "ai"
    if tauri_conf.is_file() and ai_dir.is_dir():
        conf_data = json.loads(tauri_conf.read_text(encoding="utf-8"))
        resources = conf_data.get("bundle", {}).get("resources", {})
        bundled_targets = set(resources.values())
        for sub in sorted(ai_dir.iterdir()):
            if sub.is_dir() and (sub / "__init__.py").is_file():
                expected_target = f"ai/{sub.name}/"
                if expected_target not in bundled_targets:
                    errors.append(
                        f"Python package 'ai/{sub.name}' is missing from backend/tauri.conf.json bundle.resources"
                    )

    return errors


def main() -> int:
    issues = check_core_import_boundaries() + check_shared_contracts()
    if issues:
        for issue in issues:
            print(f"BOUNDARY ERROR: {issue}", file=sys.stderr)
        return 1
    print("Boundary and shared-contract checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
