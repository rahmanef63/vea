"""Clean local install, verification, and rollback for packaged skills (stdlib only)."""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import tarfile
import tempfile
import uuid
from pathlib import Path
from typing import Any

from tools.common.config import load_config
from tools.common.io_utils import (
    atomic_write_json,
    compute_sha256_bytes,
    compute_sha256_file,
    now_iso_utc,
    read_json,
)
from tools.package.bundler import (
    ChecksumError,
    checksum_sidecar_path,
    manifest_path_for_package,
    verify_package_checksum,
)
from tools.package.validator import (
    PERMITTED_DIRS,
    PERMITTED_TOP_LEVEL_FILES,
    find_forbidden_files,
    is_forbidden_relative_path,
    validate_skill_dir,
)

STATE_FILENAME = ".vea-install-state.json"
BACKUP_DIRNAME = ".vea-backups"
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
SAFE_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")


class InstallError(RuntimeError):
    """Base error for local install/rollback operations."""


class PathTraversalError(InstallError):
    """Raised when an archive or manifest contains an unsafe path."""


def _utc_compact_timestamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _parse_version_parts(version: str) -> tuple[list[str], list[str]]:
    main = version.split("+", 1)[0]
    if "-" in main:
        core, pre = main.split("-", 1)
        prerelease = pre.split(".") if pre else []
    else:
        core = main
        prerelease = []
    return core.split("."), prerelease


def _compare_ident(a: str, b: str) -> int:
    a_num = a.isdigit()
    b_num = b.isdigit()
    if a_num and b_num:
        ai, bi = int(a), int(b)
        return (ai > bi) - (ai < bi)
    if a_num and not b_num:
        return -1
    if not a_num and b_num:
        return 1
    if a == b:
        return 0
    return (a > b) - (a < b)


def compare_versions(a: str, b: str) -> int:
    """Compare two version strings (semver-like); returns -1, 0, or 1."""
    a_core, a_pre = _parse_version_parts(a)
    b_core, b_pre = _parse_version_parts(b)
    length = max(len(a_core), len(b_core))
    for i in range(length):
        av = a_core[i] if i < len(a_core) else "0"
        bv = b_core[i] if i < len(b_core) else "0"
        cmp = _compare_ident(av, bv)
        if cmp != 0:
            return cmp
    if not a_pre and not b_pre:
        return 0
    if not a_pre:
        return 1
    if not b_pre:
        return -1
    for i in range(max(len(a_pre), len(b_pre))):
        if i >= len(a_pre):
            return -1
        if i >= len(b_pre):
            return 1
        cmp = _compare_ident(a_pre[i], b_pre[i])
        if cmp != 0:
            return cmp
    return 0


def _validate_safe_parts(name: str, allow_dir_trailing_slash: bool = False) -> list[str]:
    if not isinstance(name, str) or name == "":
        raise PathTraversalError("Empty path in package archive")
    if "\x00" in name:
        raise PathTraversalError(f"Null byte in archive path: {name!r}")
    if "\\" in name:
        raise PathTraversalError(f"Backslash not allowed in archive path: {name!r}")
    if name.startswith("/"):
        raise PathTraversalError(f"Absolute path not allowed in archive: {name!r}")
    if re.match(r"^[A-Za-z]:", name):
        raise PathTraversalError(f"Drive-qualified path not allowed in archive: {name!r}")
    candidate = name
    if allow_dir_trailing_slash and candidate.endswith("/"):
        candidate = candidate.rstrip("/")
    if candidate == "":
        raise PathTraversalError(f"Invalid archive path: {name!r}")
    parts = candidate.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise PathTraversalError(f"Unsafe path component in archive path: {name!r}")
    return parts


def _validate_allowed_file_path(rel_path: str, forbidden_patterns: list[str]) -> str:
    parts = _validate_safe_parts(rel_path)
    if not (
        (len(parts) == 1 and parts[0] in PERMITTED_TOP_LEVEL_FILES)
        or (len(parts) >= 2 and parts[0] in PERMITTED_DIRS)
    ):
        raise PathTraversalError(f"Disallowed file path in package: {rel_path!r}")
    if is_forbidden_relative_path(rel_path, forbidden_patterns):
        raise PathTraversalError(f"Forbidden file path in package: {rel_path!r}")
    return "/".join(parts)


def _load_state(state_path: Path) -> dict[str, Any]:
    if not state_path.exists():
        return {"schema_version": "1.0.0", "updated_at": None, "skills": {}}
    try:
        state = read_json(state_path)
    except Exception as exc:  # noqa: BLE001 - surface clear install error
        raise InstallError(f"Cannot read install state {state_path}: {exc}") from exc
    if not isinstance(state, dict):
        raise InstallError(f"Install state is not a JSON object: {state_path}")
    state.setdefault("schema_version", "1.0.0")
    state.setdefault("skills", {})
    if not isinstance(state["skills"], dict):
        raise InstallError(f"Install state 'skills' is not an object: {state_path}")
    return state


def _synthesize_manifest_from_dir(
    skill_dir: Path, skill_name: str, version: str, channel: str = "unknown"
) -> dict[str, Any]:
    files = []
    for path in sorted(skill_dir.rglob("*"), key=lambda p: p.relative_to(skill_dir).as_posix()):
        if path.is_symlink():
            raise InstallError(f"Symlink found while snapshotting existing install: {path}")
        if path.is_file():
            rel = path.relative_to(skill_dir).as_posix()
            files.append(
                {
                    "path": rel,
                    "size": path.stat().st_size,
                    "sha256": compute_sha256_file(path),
                }
            )
    return {
        "schema_version": "1.0.0",
        "skill_name": skill_name,
        "version": version,
        "channel": channel,
        "published": False,
        "package_sha256": None,
        "files": files,
    }


def _replace_directory(stage_dir: Path, target_dir: Path) -> None:
    """Atomically replace target_dir with stage_dir, preserving old dir until success."""
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    trash_dir: Path | None = None
    if target_dir.exists():
        trash_dir = target_dir.parent / f".vea-trash-{uuid.uuid4().hex}"
        os.replace(target_dir, trash_dir)
    try:
        os.replace(stage_dir, target_dir)
    except BaseException:
        if trash_dir is not None and trash_dir.exists() and not target_dir.exists():
            os.replace(trash_dir, target_dir)
        raise
    if trash_dir is not None:
        shutil.rmtree(trash_dir, ignore_errors=True)


def _manifest_files_map(manifest: dict[str, Any], forbidden_patterns: list[str]) -> dict[str, dict[str, Any]]:
    raw_files = manifest.get("files")
    if not isinstance(raw_files, list) or not raw_files:
        raise InstallError("Manifest 'files' must be a non-empty list")
    result: dict[str, dict[str, Any]] = {}
    for entry in raw_files:
        if not isinstance(entry, dict):
            raise InstallError("Manifest file entry must be an object")
        rel = entry.get("path")
        if not isinstance(rel, str):
            raise InstallError("Manifest file entry missing string 'path'")
        safe_rel = _validate_allowed_file_path(rel, forbidden_patterns)
        if safe_rel in result:
            raise InstallError(f"Duplicate file path in manifest: {safe_rel}")
        digest = entry.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise InstallError(f"Manifest file entry has invalid sha256: {safe_rel}")
        size = entry.get("size")
        if size is not None and (not isinstance(size, int) or size < 0):
            raise InstallError(f"Manifest file entry has invalid size: {safe_rel}")
        result[safe_rel] = {
            "path": safe_rel,
            "sha256": digest.lower(),
            "size": size,
        }
    return result


def _validate_archive_members(
    tar: tarfile.TarFile, forbidden_patterns: list[str]
) -> dict[str, tarfile.TarInfo]:
    file_members: dict[str, tarfile.TarInfo] = {}
    for member in tar.getmembers():
        if member.issym() or member.islnk():
            raise PathTraversalError(f"Links are not allowed in package archive: {member.name!r}")
        if member.isdir():
            _validate_safe_parts(member.name, allow_dir_trailing_slash=True)
            continue
        if not member.isfile():
            raise PathTraversalError(
                f"Unsupported archive member type for {member.name!r}"
            )
        safe_rel = _validate_allowed_file_path(member.name, forbidden_patterns)
        if safe_rel in file_members:
            raise InstallError(f"Duplicate archive member: {safe_rel}")
        file_members[safe_rel] = member
    return file_members


def install_package(
    package_path: Path | str,
    target_dir: Path | str,
    verify_checksum: bool = True,
    expected_channel: str | None = None,
    allow_reinstall: bool = False,
    checksum_path: Path | str | None = None,
    manifest_path: Path | str | None = None,
    spec_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Install a packaged skill into <target_dir>/<skill_name> with backup and state."""
    cfg = load_config()
    spec_cfg = spec_config if spec_config is not None else cfg.get("skill_spec", {})
    forbidden_patterns = spec_cfg.get(
        "forbidden_packaged_patterns", ["vea.lock.json", "rejected", ".git", "__pycache__", ".env"]
    )
    allowed_channels = cfg.get("packaging", {}).get("allowed_channels", ["experimental", "stable"])

    pkg = Path(package_path)
    target = Path(target_dir)
    if not pkg.is_file():
        raise InstallError(f"Package file not found: {pkg}")

    # 1. Checksum verification (always verify if sidecar present or verification required).
    sidecar = Path(checksum_path) if checksum_path is not None else checksum_sidecar_path(pkg)
    if verify_checksum:
        if not sidecar.is_file():
            raise ChecksumError(f"Missing checksum file: {sidecar}")
        verify_package_checksum(pkg, sidecar)
    elif sidecar.is_file():
        verify_package_checksum(pkg, sidecar)
    package_sha_actual = compute_sha256_file(pkg)

    # 2. Manifest validation.
    mpath = Path(manifest_path) if manifest_path is not None else manifest_path_for_package(pkg)
    if not mpath.is_file():
        raise InstallError(f"Missing manifest file: {mpath}")
    try:
        manifest = read_json(mpath)
    except Exception as exc:  # noqa: BLE001
        raise InstallError(f"Cannot read manifest {mpath}: {exc}") from exc
    if not isinstance(manifest, dict):
        raise InstallError(f"Manifest is not a JSON object: {mpath}")

    skill_name = manifest.get("skill_name")
    if not isinstance(skill_name, str) or not SKILL_NAME_RE.fullmatch(skill_name):
        raise InstallError(f"Manifest has invalid skill_name: {skill_name!r}")
    version = manifest.get("version")
    if not isinstance(version, str) or not SAFE_VERSION_RE.fullmatch(version):
        raise InstallError(f"Manifest has invalid version: {version!r}")
    channel = manifest.get("channel")
    if not isinstance(channel, str) or channel not in allowed_channels:
        raise InstallError(f"Manifest has invalid/disallowed channel: {channel!r}")
    if expected_channel is not None and channel != expected_channel:
        raise InstallError(
            f"Channel mismatch: expected {expected_channel!r}, package is {channel!r}"
        )
    if manifest.get("published") is True:
        raise InstallError("Refusing to install package marked published=true")
    manifest_sha = manifest.get("package_sha256")
    if not isinstance(manifest_sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", manifest_sha):
        raise InstallError("Manifest missing valid package_sha256")
    if manifest_sha.lower() != package_sha_actual.lower():
        raise ChecksumError(
            f"Manifest package_sha256 mismatch: manifest {manifest_sha}, actual {package_sha_actual}"
        )
    manifest_files = _manifest_files_map(manifest, forbidden_patterns)

    target.mkdir(parents=True, exist_ok=True)
    staging_root = Path(tempfile.mkdtemp(prefix=".vea-staging-", dir=str(target)))
    staging_skill = staging_root / skill_name
    staging_skill.mkdir(parents=True, exist_ok=True)
    try:
        # 3. Validate archive members before extracting anything, then extract only manifest files.
        try:
            with tarfile.open(pkg, "r:gz") as tar:
                file_members = _validate_archive_members(tar, forbidden_patterns)
                archive_names = set(file_members)
                manifest_names = set(manifest_files)
                if archive_names != manifest_names:
                    extra = sorted(archive_names - manifest_names)
                    missing = sorted(manifest_names - archive_names)
                    raise InstallError(
                        f"Archive contents do not match manifest (extra={extra}, missing={missing})"
                    )
                for rel in sorted(manifest_files):
                    entry = manifest_files[rel]
                    member = file_members[rel]
                    extracted = tar.extractfile(member)
                    if extracted is None:
                        raise InstallError(f"Cannot extract archive member: {rel}")
                    data = extracted.read()
                    digest = compute_sha256_bytes(data)
                    if digest != entry["sha256"]:
                        raise ChecksumError(
                            f"Extracted file SHA-256 mismatch for {rel}: "
                            f"expected {entry['sha256']}, got {digest}"
                        )
                    if entry["size"] is not None and len(data) != entry["size"]:
                        raise InstallError(
                            f"Extracted file size mismatch for {rel}: "
                            f"expected {entry['size']}, got {len(data)}"
                        )
                    dest = staging_skill.joinpath(*rel.split("/"))
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
        except tarfile.TarError as exc:
            raise InstallError(f"Invalid tar.gz package {pkg}: {exc}") from exc

        # Re-verify on-disk extracted files against manifest SHA-256.
        for rel, entry in manifest_files.items():
            dest = staging_skill.joinpath(*rel.split("/"))
            if not dest.is_file():
                raise InstallError(f"Extracted file missing after write: {rel}")
            disk_digest = compute_sha256_file(dest)
            if disk_digest != entry["sha256"]:
                raise ChecksumError(
                    f"On-disk file SHA-256 mismatch for {rel}: "
                    f"expected {entry['sha256']}, got {disk_digest}"
                )

        # 4. Validate extracted skill against Agent Skills spec.
        validation = validate_skill_dir(staging_skill, spec_config=spec_cfg)
        if not validation["valid"]:
            raise InstallError(
                "Extracted skill failed validation: " + "; ".join(validation["errors"])
            )
        if validation.get("skill_name") != skill_name:
            raise InstallError(
                f"Extracted skill name {validation.get('skill_name')!r} does not match manifest {skill_name!r}"
            )

        state_path = target / STATE_FILENAME
        state = _load_state(state_path)
        existing_record = state["skills"].get(skill_name)
        target_skill = target / skill_name
        existing_present = target_skill.exists()
        previous_version: str | None = None
        backup_entry: dict[str, Any] | None = None
        backup_dir: Path | None = None

        if existing_present:
            if not target_skill.is_dir():
                raise InstallError(f"Existing install path is not a directory: {target_skill}")
            if isinstance(existing_record, dict) and isinstance(
                existing_record.get("current_version"), str
            ):
                previous_version = existing_record["current_version"]
            else:
                previous_version = "unknown"

            if previous_version != "unknown":
                cmp = compare_versions(version, previous_version)
                if cmp == 0 and not allow_reinstall:
                    raise InstallError(
                        f"Skill {skill_name!r} version {version!r} is already installed; "
                        "use allow_reinstall=True to reinstall"
                    )
                if cmp < 0 and not allow_reinstall:
                    raise InstallError(
                        f"Downgrade refused: installed {previous_version!r}, package {version!r}; "
                        "use allow_reinstall=True to override"
                    )

            # Snapshot existing installation before swap.
            backups_root = target / BACKUP_DIRNAME / skill_name
            backups_root.mkdir(parents=True, exist_ok=True)
            ts = _utc_compact_timestamp()
            base_name = f"{previous_version}-{ts}"
            backup_name = base_name
            counter = 1
            while (backups_root / backup_name).exists():
                counter += 1
                backup_name = f"{base_name}-{counter}"
            backup_dir = backups_root / backup_name
            shutil.copytree(target_skill, backup_dir)

            prev_manifest: dict[str, Any] | None = None
            if isinstance(existing_record, dict) and isinstance(
                existing_record.get("manifest"), dict
            ):
                prev_manifest = existing_record["manifest"]
            if prev_manifest is None:
                prev_manifest = _synthesize_manifest_from_dir(
                    target_skill, skill_name, previous_version, channel="unknown"
                )
            backup_manifest_path = backups_root / f"{backup_name}.manifest.json"
            atomic_write_json(backup_manifest_path, prev_manifest)
            try:
                rel_backup_dir = backup_dir.relative_to(target).as_posix()
                rel_backup_manifest = backup_manifest_path.relative_to(target).as_posix()
            except ValueError as exc:
                raise InstallError("Backup path escaped target directory") from exc
            backup_entry = {
                "version": previous_version,
                "backup_dir": rel_backup_dir,
                "manifest_file": rel_backup_manifest,
                "created_at": now_iso_utc(),
                "manifest": prev_manifest,
            }

        # 5. Atomic swap into place.
        _replace_directory(staging_skill, target_skill)

        # 6. Update install state history.
        installed_at = now_iso_utc()
        prev_record_dict = existing_record if isinstance(existing_record, dict) else {}
        backups = list(prev_record_dict.get("backups", []))
        if backup_entry is not None:
            backups.append(backup_entry)
        history = list(prev_record_dict.get("history", []))
        history.append(
            {
                "action": "install",
                "at": installed_at,
                "version": version,
                "previous_version": previous_version,
                "channel": channel,
                "package_sha256": package_sha_actual,
                "backup_dir": backup_entry["backup_dir"] if backup_entry else None,
                "reinstall": previous_version == version,
            }
        )
        new_record = {
            "skill_name": skill_name,
            "current_version": version,
            "channel": channel,
            "installed_at": installed_at,
            "package_sha256": package_sha_actual,
            "manifest": manifest,
            "files": manifest["files"],
            "backups": backups,
            "history": history,
        }
        state["skills"][skill_name] = new_record
        state["updated_at"] = installed_at
        atomic_write_json(state_path, state)

        return {
            "ok": True,
            "skill_name": skill_name,
            "version": version,
            "previous_version": previous_version,
            "channel": channel,
            "target_dir": str(target),
            "installed_path": str(target_skill),
            "state_path": str(state_path),
            "backup_dir": str(backup_dir) if backup_dir is not None else None,
            "backup": backup_entry,
            "package_path": str(pkg),
            "manifest_path": str(mpath),
            "package_sha256": package_sha_actual,
            "checksum_verified": True,
            "files": manifest_files,
            "files_verified": len(manifest_files),
            "validation": validation,
            "reinstalled": previous_version == version,
            "manifest": manifest,
        }
    finally:
        if staging_root.exists():
            shutil.rmtree(staging_root, ignore_errors=True)


def rollback_install(target_dir: Path | str, skill_name: str = "memory") -> dict[str, Any]:
    """Restore the previous backed-up version of an installed skill, verifying checksums."""
    target = Path(target_dir)
    state_path = target / STATE_FILENAME
    if not state_path.is_file():
        raise InstallError(f"Install state not found: {state_path}")
    state = _load_state(state_path)
    record = state["skills"].get(skill_name)
    if not isinstance(record, dict):
        raise InstallError(f"No install record for skill {skill_name!r} in {state_path}")
    backups = record.get("backups")
    if not isinstance(backups, list) or not backups:
        raise InstallError(f"No backup available for rollback of {skill_name!r}")
    backup_entry = backups[-1]
    if not isinstance(backup_entry, dict):
        raise InstallError("Malformed backup entry in install state")

    rel_backup_dir = backup_entry.get("backup_dir")
    if not isinstance(rel_backup_dir, str):
        raise InstallError("Backup entry missing backup_dir")
    rel_parts = _validate_safe_parts(rel_backup_dir)
    backup_dir = target.joinpath(*rel_parts)
    if not backup_dir.is_dir():
        raise InstallError(f"Backup directory missing: {backup_dir}")

    manifest = backup_entry.get("manifest")
    if not isinstance(manifest, dict):
        rel_manifest_file = backup_entry.get("manifest_file")
        if not isinstance(rel_manifest_file, str):
            raise InstallError("Backup entry missing manifest data")
        manifest_file = target.joinpath(*_validate_safe_parts(rel_manifest_file))
        if not manifest_file.is_file():
            raise InstallError(f"Backup manifest missing: {manifest_file}")
        manifest = read_json(manifest_file)
    if not isinstance(manifest, dict):
        raise InstallError("Backup manifest is not a JSON object")

    cfg = load_config()
    spec_cfg = cfg.get("skill_spec", {})
    forbidden_patterns = spec_cfg.get(
        "forbidden_packaged_patterns", ["vea.lock.json", "rejected", ".git", "__pycache__", ".env"]
    )
    manifest_files = _manifest_files_map(manifest, forbidden_patterns)

    # Confirm backup directory contains exactly the recorded files.
    actual_backup_files: list[str] = []
    for path in sorted(backup_dir.rglob("*"), key=lambda p: p.relative_to(backup_dir).as_posix()):
        if path.is_symlink():
            raise InstallError(f"Symlink in backup directory: {path}")
        if path.is_file():
            actual_backup_files.append(path.relative_to(backup_dir).as_posix())
    if set(actual_backup_files) != set(manifest_files):
        raise InstallError(
            "Backup directory contents do not match recorded manifest files"
        )

    staging_root = Path(tempfile.mkdtemp(prefix=".vea-rollback-", dir=str(target)))
    stage_skill = staging_root / skill_name
    stage_skill.mkdir(parents=True, exist_ok=True)
    try:
        for rel, entry in sorted(manifest_files.items()):
            src = backup_dir.joinpath(*rel.split("/"))
            if not src.is_file():
                raise InstallError(f"Backup file missing for rollback: {rel}")
            data = src.read_bytes()
            digest = compute_sha256_bytes(data)
            if digest != entry["sha256"]:
                raise ChecksumError(
                    f"Backup file SHA-256 mismatch for {rel}: "
                    f"expected {entry['sha256']}, got {digest}"
                )
            dest = stage_skill.joinpath(*rel.split("/"))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            disk_digest = compute_sha256_file(dest)
            if disk_digest != entry["sha256"]:
                raise ChecksumError(f"Staged rollback file SHA-256 mismatch for {rel}")

        validation = validate_skill_dir(stage_skill, spec_config=spec_cfg)
        if not validation["valid"]:
            raise InstallError(
                "Restored skill failed validation: " + "; ".join(validation["errors"])
            )

        target_skill = target / skill_name
        previous_current = record.get("current_version")
        _replace_directory(stage_skill, target_skill)

        restored_version = backup_entry.get("version")
        if not isinstance(restored_version, str):
            restored_version = str(manifest.get("version", "unknown"))
        remaining_backups = backups[:-1]
        history = list(record.get("history", []))
        history.append(
            {
                "action": "rollback",
                "at": now_iso_utc(),
                "restored_version": restored_version,
                "rolled_back_from": previous_current,
                "backup_dir": rel_backup_dir,
            }
        )
        record["current_version"] = restored_version
        record["channel"] = manifest.get("channel", record.get("channel"))
        record["manifest"] = manifest
        record["files"] = manifest.get("files", [])
        record["package_sha256"] = manifest.get("package_sha256")
        record["backups"] = remaining_backups
        record["history"] = history
        record["installed_at"] = now_iso_utc()
        state["skills"][skill_name] = record
        state["updated_at"] = now_iso_utc()
        atomic_write_json(state_path, state)

        # Backup consumed successfully; clean it up after state persisted.
        shutil.rmtree(backup_dir, ignore_errors=True)
        rel_manifest_file = backup_entry.get("manifest_file")
        if isinstance(rel_manifest_file, str):
            try:
                manifest_file = target.joinpath(*_validate_safe_parts(rel_manifest_file))
                if manifest_file.is_file():
                    manifest_file.unlink()
            except (InstallError, OSError):
                pass

        return {
            "ok": True,
            "skill_name": skill_name,
            "restored_version": restored_version,
            "rolled_back_from": previous_current,
            "target_dir": str(target),
            "installed_path": str(target_skill),
            "state_path": str(state_path),
            "backup_dir": str(backup_dir),
            "files": manifest.get("files", []),
            "files_verified": len(manifest_files),
            "manifest_verified": True,
            "validation": validation,
            "remaining_backups": len(remaining_backups),
        }
    finally:
        if staging_root.exists():
            shutil.rmtree(staging_root, ignore_errors=True)


def verify_clean_install(
    package_path: Path | str,
    *,
    verify_checksum: bool = True,
    expected_channel: str | None = None,
    spec_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Install into a fresh temporary directory and verify clean isolation."""
    cfg = load_config()
    spec_cfg = spec_config if spec_config is not None else cfg.get("skill_spec", {})
    forbidden_patterns = spec_cfg.get(
        "forbidden_packaged_patterns", ["vea.lock.json", "rejected", ".git", "__pycache__", ".env"]
    )
    with tempfile.TemporaryDirectory(prefix="vea-clean-install-") as tmp:
        target = Path(tmp) / "install"
        install_report = install_package(
            package_path,
            target,
            verify_checksum=verify_checksum,
            expected_channel=expected_channel,
            spec_config=spec_cfg,
        )
        installed = Path(install_report["installed_path"])
        validation = validate_skill_dir(installed, spec_config=spec_cfg)
        actual_files = sorted(
            path.relative_to(installed).as_posix()
            for path in installed.rglob("*")
            if path.is_file()
        )
        expected_files = sorted(entry["path"] for entry in install_report["files"].values())
        repo_only_files = sorted(set(actual_files) - set(expected_files))
        missing_expected = sorted(set(expected_files) - set(actual_files))
        forbidden_found = find_forbidden_files(installed, forbidden_patterns)

        checksum_results: dict[str, bool] = {}
        for rel, entry in install_report["files"].items():
            path = installed.joinpath(*rel.split("/"))
            checksum_results[rel] = (
                path.is_file() and compute_sha256_file(path) == entry["sha256"]
            )
        checksums_ok = all(checksum_results.values()) and bool(checksum_results)

        state = _load_state(target / STATE_FILENAME)
        state_skill = state.get("skills", {}).get(install_report["skill_name"], {})
        state_valid = (
            isinstance(state_skill, dict)
            and state_skill.get("current_version") == install_report["version"]
        )

        ok = bool(
            validation["valid"]
            and not repo_only_files
            and not missing_expected
            and not forbidden_found
            and checksums_ok
            and state_valid
        )
        return {
            "ok": ok,
            "clean_temporary_install": True,
            "temporary_directory_removed": True,
            "package_path": str(Path(package_path)),
            "package_sha256": install_report["package_sha256"],
            "skill_name": install_report["skill_name"],
            "version": install_report["version"],
            "channel": install_report["channel"],
            "installed_files": actual_files,
            "expected_files": expected_files,
            "repo_only_files_found": repo_only_files,
            "missing_expected_files": missing_expected,
            "forbidden_files_found": forbidden_found,
            "file_checksum_results": checksum_results,
            "checksums_verified": checksums_ok,
            "validation": validation,
            "install_state_valid": state_valid,
            "install_state": state,
        }
