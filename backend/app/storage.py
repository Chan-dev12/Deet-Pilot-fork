"""Content-addressed blob storage under DSP_STORAGE_DIR (D20)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.settings import get_settings


def _root() -> Path:
    root = Path(get_settings().storage_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def put(data: bytes) -> tuple[str, str]:
    """Store bytes; returns (storage_key, sha256). Identical content is stored once."""
    digest = hashlib.sha256(data).hexdigest()
    key = f"{digest[:2]}/{digest}"
    path = _root() / key
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    return key, digest


def read(key: str) -> bytes:
    path = (_root() / key).resolve()
    if _root().resolve() not in path.parents:
        raise ValueError("invalid storage key")
    return path.read_bytes()
