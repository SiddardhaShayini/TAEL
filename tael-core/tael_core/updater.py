"""Offline-aware update manifest parser, semver comparator, and SHA-256 verifier."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Dict, Tuple
from urllib.error import URLError
from urllib.request import Request, urlopen

import tael_core  # noqa: F401

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)")


@dataclass(frozen=True)
class UpdateManifest:
    """Validated release manifest returned by the update endpoint."""

    version: str
    build: str
    release_notes: str
    download_url: str
    sha256: str
    published_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def parse_semver(version: str) -> Tuple[int, int, int]:
    """Parse ``MAJOR.MINOR.PATCH`` (with optional ``v`` prefix) into an integer tuple."""
    match = _SEMVER_RE.match(version.strip())
    if not match:
        raise ValueError(f"Invalid semantic version: {version!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def is_newer_version(current: str, candidate: str) -> bool:
    """Return True if ``candidate`` is strictly newer than ``current``."""
    return parse_semver(candidate) > parse_semver(current)


def parse_update_manifest(raw_json: str) -> UpdateManifest:
    """Parse and validate a release manifest JSON string."""
    data = json.loads(raw_json)
    if not isinstance(data, dict):
        raise ValueError("Update manifest must be a JSON object")

    version = str(data.get("version", "")).strip()
    parse_semver(version)
    download_url = str(data.get("download_url", "")).strip()
    sha256 = str(data.get("sha256", "")).strip().lower()
    if not download_url:
        raise ValueError("Update manifest missing 'download_url'")
    if not download_url.lower().startswith("https://"):
        raise ValueError("Update manifest 'download_url' must use HTTPS")
    if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
        raise ValueError("Update manifest 'sha256' must be a 64-char hex digest")

    return UpdateManifest(
        version=version,
        build=str(data.get("build", "")).strip(),
        release_notes=str(data.get("release_notes", "")).strip(),
        download_url=download_url,
        sha256=sha256,
        published_at=str(data.get("published_at", "")).strip(),
    )


def verify_update_payload(file_path: Path | str, expected_sha256: str) -> bool:
    """Verify SHA-256 checksum of a downloaded installer/archive."""
    path = Path(file_path)
    if not path.is_file():
        return False
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().lower() == expected_sha256.strip().lower()


def check_for_updates(
    current_version: str,
    *,
    offline_only: bool = True,
    manifest_url: str | None = None,
    timeout_s: float = 5.0,
) -> Dict[str, Any]:
    """Check for updates while strictly respecting offline_only mode."""
    if offline_only:
        return {
            "status": "offline_blocked",
            "current_version": current_version,
            "update_available": False,
            "message": "Offline-Only Mode is enabled. Disable it in Settings -> Privacy to check for updates.",
        }
    if not manifest_url:
        return {
            "status": "unconfigured",
            "current_version": current_version,
            "update_available": False,
            "message": "No update manifest URL configured.",
        }
    if not manifest_url.strip().lower().startswith("https://"):
        return {
            "status": "error",
            "current_version": current_version,
            "update_available": False,
            "message": "Update manifest URL must use HTTPS.",
        }
    try:
        req = Request(manifest_url, headers={"User-Agent": f"TAEL/{current_version}"})
        with urlopen(req, timeout=timeout_s) as resp:  # noqa: S310
            raw = resp.read().decode("utf-8")
        manifest = parse_update_manifest(raw)
        available = is_newer_version(current_version, manifest.version)
        return {
            "status": "update_available" if available else "up_to_date",
            "current_version": current_version,
            "update_available": available,
            "manifest": manifest.to_dict(),
            "message": (
                f"TAEL {manifest.version} is available."
                if available
                else f"TAEL {current_version} is up to date."
            ),
        }
    except (URLError, ValueError, OSError) as exc:
        return {
            "status": "error",
            "current_version": current_version,
            "update_available": False,
            "message": f"Update check failed: {exc}",
        }


__all__ = [
    "UpdateManifest",
    "check_for_updates",
    "is_newer_version",
    "parse_semver",
    "parse_update_manifest",
    "verify_update_payload",
]
