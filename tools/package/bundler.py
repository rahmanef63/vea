"""Deterministic local skill packaging (stdlib only)."""
from __future__ import annotations

import gzip
import io
import json
import os
import re
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from tools.common.config import load_config, repo_root
from tools.common.io_utils import (
    atomic_write_json,
    atomic_write_text,
    compute_sha256_bytes,
    compute_sha256_file,
)
from tools.package.validator import (
    PERMITTED_DIRS,
    PERMITTED_TOP_LEVEL_FILES,
    SkillValidationError,
    validate_skill_dir,
)

VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")


class PackagingError(RuntimeError):
    """Base error for local packaging/checksum operations."""


class ChecksumError(PackagingError):
    """Raised when a package checksum is missing, malformed, or mismatched."""


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def checksum_sidecar_path(package_path: Path | str) -> Path:
    p = Path(package_path)
    return p.with_name(p.name + ".sha256")


def manifest_path_for_package(package_path: Path | str) -> Path:
    p = Path(package_path)
    name = p.name
    if name.endswith(".tar.gz"):
        base = name[: -len(".tar.gz")]
    elif name.endswith(".tgz"):
        base = name[: -len(".tgz")]
    else:
        base = p.stem
    return p.with_name(base + ".manifest.json")


def _parse_checksum_file(checksum_path: Path) -> str:
    try:
        text = checksum_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ChecksumError(f"Cannot read checksum file {checksum_path}: {exc}") from exc
    tokens = text.strip().split()
    if not tokens:
        raise ChecksumError(f"Checksum file is empty: {checksum_path}")
    digest = tokens[0].strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ChecksumError(f"Malformed SHA-256 checksum in {checksum_path}")
    return digest


def verify_package_checksum(
    package_path: Path | str, checksum_path: Path | str | None = None
) -> str:
    """Verify package against its .sha256 sidecar, raising ChecksumError on mismatch."""
    pkg = Path(package_path)
    if not pkg.is_file():
        raise ChecksumError(f"Package file not found: {pkg}")
    sidecar = Path(checksum_path) if checksum_path is not None else checksum_sidecar_path(pkg)
    if not sidecar.is_file():
        raise ChecksumError(f"Missing checksum file: {sidecar}")
    expected = _parse_checksum_file(sidecar)
    actual = compute_sha256_file(pkg)
    if actual.lower() != expected:
        raise ChecksumError(
            f"SHA-256 mismatch for {pkg.name}: expected {expected}, got {actual}"
        )
    return actual


def _collect_package_files(skill_dir: Path) -> list[tuple[str, bytes]]:
    entries: list[tuple[str, bytes]] = []
    for fname in PERMITTED_TOP_LEVEL_FILES:
        fpath = skill_dir / fname
        if fname == "SKILL.md" or (fpath.is_file() and not fpath.is_symlink()):
            if fpath.is_symlink():
                raise PackagingError(f"Symlink not allowed in package: {fpath}")
            entries.append((fname, fpath.read_bytes()))
    for dir_name in PERMITTED_DIRS:
        subdir = skill_dir / dir_name
        if not subdir.is_dir() or subdir.is_symlink():
            continue
        for path in sorted(subdir.rglob("*"), key=lambda p: p.relative_to(skill_dir).as_posix()):
            if path.is_symlink():
                raise PackagingError(f"Symlink not allowed in package: {path}")
            if path.is_file():
                rel = path.relative_to(skill_dir).as_posix()
                entries.append((rel, path.read_bytes()))
    entries.sort(key=lambda item: item[0])
    return entries


def _build_deterministic_tar_gz(entries: list[tuple[str, bytes]]) -> bytes:
    tar_buffer = io.BytesIO()
    gz_buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=gz_buffer, mtime=0, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for rel_path, data in entries:
                info = tarfile.TarInfo(name=rel_path)
                info.size = len(data)
                info.mtime = 0
                info.mode = 0o644
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.type = tarfile.REGTYPE
                tar.addfile(info, io.BytesIO(data))
        gz.flush()
    return gz_buffer.getvalue()


def build_package(
    skill_dir: Path | str,
    version: str,
    channel: str = "experimental",
    dist_dir: Path | str | None = None,
    *,
    published: bool = False,
    spec_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate, deterministically package, and emit sidecar checksum + manifest."""
    cfg = load_config()
    packaging_cfg = cfg.get("packaging", {})
    allowed_channels = packaging_cfg.get("allowed_channels", ["experimental", "stable"])
    if published:
        raise PackagingError("Refusing to mark package published=true without explicit authorization")
    if channel not in allowed_channels:
        raise PackagingError(
            f"Channel {channel!r} is not allowed; allowed: {', '.join(allowed_channels)}"
        )
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise PackagingError(f"Invalid package version: {version!r}")

    source = Path(skill_dir)
    validation = validate_skill_dir(source, spec_config=spec_config)
    if not validation["valid"]:
        raise SkillValidationError(
            f"Refusing to package invalid skill directory {source}: "
            + "; ".join(validation["errors"]),
            report=validation,
        )

    skill_name = validation["skill_name"]
    assert isinstance(skill_name, str)

    if dist_dir is None:
        out_dir = repo_root() / str(packaging_cfg.get("dist_dir", "dist"))
    else:
        out_dir = Path(dist_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    entries = _collect_package_files(source)
    archive_bytes = _build_deterministic_tar_gz(entries)
    package_sha256 = compute_sha256_bytes(archive_bytes)

    base_name = f"{skill_name}-{version}"
    archive_name = f"{base_name}.tar.gz"
    checksum_name = f"{archive_name}.sha256"
    manifest_name = f"{base_name}.manifest.json"
    archive_path = out_dir / archive_name
    checksum_path = out_dir / checksum_name
    manifest_path = out_dir / manifest_name

    file_entries = [
        {
            "path": rel_path,
            "size": len(data),
            "sha256": compute_sha256_bytes(data),
        }
        for rel_path, data in entries
    ]
    manifest: dict[str, Any] = {
        "schema_version": "1.0.0",
        "skill_name": skill_name,
        "version": version,
        "channel": channel,
        "published": False,
        "package_file": archive_name,
        "checksum_file": checksum_name,
        "checksum_algorithm": "sha256",
        "package_sha256": package_sha256,
        "files": file_entries,
        "total_files": len(file_entries),
        "spec_validation": {
            "passed": True,
            "skill_name": skill_name,
            "line_count": validation["line_count"],
            "estimated_tokens": validation["estimated_tokens"],
            "warnings": validation["warnings"],
        },
    }

    _atomic_write_bytes(archive_path, archive_bytes)
    atomic_write_text(checksum_path, f"{package_sha256}  {archive_name}\n")
    atomic_write_json(manifest_path, manifest)

    return {
        "ok": True,
        "skill_name": skill_name,
        "version": version,
        "channel": channel,
        "published": False,
        "package_path": str(archive_path),
        "checksum_path": str(checksum_path),
        "manifest_path": str(manifest_path),
        "package_sha256": package_sha256,
        "files": file_entries,
        "manifest": manifest,
        "spec_validation": validation,
    }


# Convenience alias used by some callers/runbook examples.
bundle_skill = build_package
