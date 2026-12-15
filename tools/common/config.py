"""SSOT configuration and registry loaders."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .io_utils import read_json


def repo_root(start: Path | None = None) -> Path:
    base = (start or Path(__file__).resolve()).resolve()
    for candidate in (base, *base.parents):
        if (candidate / "registry" / "config.json").is_file():
            return candidate
    raise FileNotFoundError("Could not locate VEA repository root containing registry/config.json")


def load_config(root: Path | None = None) -> dict[str, Any]:
    r = root or repo_root()
    return read_json(r / "registry" / "config.json")


def load_sources(root: Path | None = None) -> dict[str, Any]:
    r = root or repo_root()
    return read_json(r / "registry" / "sources.json")


def load_lock(field: str = "memory", root: Path | None = None) -> dict[str, Any]:
    r = root or repo_root()
    cfg = load_config(r)
    field_cfg = cfg["fields"][field]
    return read_json(r / field_cfg["lock_path"])


def load_decisions(field: str = "memory", root: Path | None = None) -> dict[str, Any]:
    r = root or repo_root()
    cfg = load_config(r)
    field_cfg = cfg["fields"][field]
    return read_json(r / field_cfg["decisions_path"])
