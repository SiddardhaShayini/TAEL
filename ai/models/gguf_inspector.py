"""Lightweight zero-load GGUF header metadata inspector (Milestone 6)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import struct
from typing import Any, BinaryIO, Dict, Optional

from ai.hardware.budgeter import ResourceBudgeter
from ai.models.registry import infer_quantization

_GGUF_MAGIC = b"GGUF"

# GGUF metadata value type IDs (subset needed for safe header skipping/reading)
_TYPE_UINT8 = 0
_TYPE_INT8 = 1
_TYPE_UINT16 = 2
_TYPE_INT16 = 3
_TYPE_UINT32 = 4
_TYPE_INT32 = 5
_TYPE_FLOAT32 = 6
_TYPE_BOOL = 7
_TYPE_STRING = 8
_TYPE_ARRAY = 9
_TYPE_UINT64 = 10
_TYPE_INT64 = 11
_TYPE_FLOAT64 = 12

_FIXED_SIZES: Dict[int, str] = {
    _TYPE_UINT8: "<B",
    _TYPE_INT8: "<b",
    _TYPE_UINT16: "<H",
    _TYPE_INT16: "<h",
    _TYPE_UINT32: "<I",
    _TYPE_INT32: "<i",
    _TYPE_FLOAT32: "<f",
    _TYPE_BOOL: "<?",
    _TYPE_UINT64: "<Q",
    _TYPE_INT64: "<q",
    _TYPE_FLOAT64: "<d",
}


@dataclass(frozen=True)
class GgufMetadata:
    """Inspected GGUF model metadata and RAM fit estimate."""

    file_path: str
    filename: str
    valid_gguf: bool
    version: int
    architecture: str
    model_name: str
    quantization: str
    context_length: int
    file_size_mb: float
    estimated_ram_mb: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _read_string(fh: BinaryIO) -> str:
    (length,) = struct.unpack("<Q", fh.read(8))
    if length > 65536:
        raise ValueError("GGUF string too large")
    return fh.read(length).decode("utf-8", errors="replace")


def _read_value(fh: BinaryIO, vtype: int, depth: int = 0) -> Any:
    if depth > 4:
        raise ValueError("GGUF nesting too deep")
    if vtype in _FIXED_SIZES:
        fmt = _FIXED_SIZES[vtype]
        size = struct.calcsize(fmt)
        return struct.unpack(fmt, fh.read(size))[0]
    if vtype == _TYPE_STRING:
        return _read_string(fh)
    if vtype == _TYPE_ARRAY:
        elem_type, count = struct.unpack("<IQ", fh.read(12))
        if count > 4096:
            # Skip large arrays (e.g., tokenizer vocab) without allocating
            if elem_type in _FIXED_SIZES:
                fh.seek(count * struct.calcsize(_FIXED_SIZES[elem_type]), 1)
                return None
            if elem_type == _TYPE_STRING:
                for _ in range(count):
                    (slen,) = struct.unpack("<Q", fh.read(8))
                    fh.seek(slen, 1)
                return None
            raise ValueError("Unsupported large GGUF array")
        return [_read_value(fh, elem_type, depth + 1) for _ in range(count)]
    raise ValueError(f"Unknown GGUF value type: {vtype}")


def inspect_gguf(file_path: Path | str, *, default_ctx: int = 4096) -> GgufMetadata:
    """Inspect a local .gguf file header in <2ms without loading weights into RAM."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"GGUF file not found: {path}")

    file_size_mb = round(path.stat().st_size / (1024.0 * 1024.0), 2)
    quant = infer_quantization(path.name)
    arch = "unknown"
    model_name = path.stem
    ctx_len = default_ctx
    version = 0
    valid = False

    try:
        with path.open("rb") as fh:
            magic = fh.read(4)
            if magic == _GGUF_MAGIC:
                valid = True
                version, _tensor_count, kv_count = struct.unpack("<IQQ", fh.read(20))
                kv_map: Dict[str, Any] = {}
                for _ in range(min(kv_count, 96)):
                    key = _read_string(fh)
                    (vtype,) = struct.unpack("<I", fh.read(4))
                    val = _read_value(fh, vtype)
                    if val is not None:
                        kv_map[key] = val

                arch = str(kv_map.get("general.architecture", "unknown"))
                if "general.name" in kv_map:
                    model_name = str(kv_map["general.name"])
                ctx_key = f"{arch}.context_length"
                if ctx_key in kv_map and isinstance(kv_map[ctx_key], int):
                    ctx_len = int(kv_map[ctx_key])
    except Exception:
        # Graceful fallback to file-size-based estimate if header is truncated/exotic
        pass

    est_ram = ResourceBudgeter.estimate_gguf_ram_mb(path, context_length=min(ctx_len, 8192))
    return GgufMetadata(
        file_path=str(path),
        filename=path.name,
        valid_gguf=valid,
        version=version,
        architecture=arch,
        model_name=model_name,
        quantization=quant,
        context_length=ctx_len,
        file_size_mb=file_size_mb,
        estimated_ram_mb=est_ram,
    )
