"""Explicit on-demand local skill loader with SHA-256 verified, content-addressed, bounded atomic cache (stdlib only).

Security & privacy invariants:
- Loads ONLY explicitly selected skills registered in the trusted routing catalog.
- Rejects arbitrary filesystem paths, path traversal, symlinks escaping root, and unknown skill IDs.
- Zero implicit network downloads; strictly local verified reads.
- Verifies exact SHA-256 digest before returning or caching any SKILL.md or reference file.
- Cache is content-addressed, bounded (max entries & max bytes), atomically persisted, and auto-recovers
  from corrupt index or corrupt/missing blobs.
- Zero conversation persistence: cache stores ONLY verified skill content blobs and technical metadata.
- Never grants permissions or executes skill instructions.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from tools.common.io_utils import FileLock, atomic_write_json, atomic_write_text

from .catalog import RouterError, RouterSecurityError, RouterValidationError

CACHE_SCHEMA_VERSION = "1.0.0"
DEFAULT_CACHE_REL = Path(".vea-state") / "skill-cache"


class RouterChecksumError(RouterError):
    """Raised when a local skill or reference file fails SHA-256 verification."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _resolve_trusted_local_path(root: Path, rel_path: str, expected_prefix: str) -> Path:
    if "\\" in rel_path or rel_path.startswith("/") or ".." in Path(rel_path).parts:
        raise RouterSecurityError(f"Refusing untrusted path: {rel_path!r}")
    if not rel_path.startswith(expected_prefix):
        raise RouterSecurityError(f"Path {rel_path!r} escapes trusted prefix {expected_prefix!r}")
    root_resolved = root.resolve()
    candidate = (root_resolved / rel_path).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise RouterSecurityError(f"Resolved path escapes repository root: {rel_path!r}") from exc
    return candidate


class SkillCache:
    """Content-addressed, bounded, atomic local cache with corrupt-state recovery."""

    def __init__(
        self,
        cache_dir: str | Path,
        *,
        max_entries: int = 16,
        max_bytes: int = 262144,
    ) -> None:
        if max_entries < 1:
            raise RouterValidationError(f"cache max_entries must be >= 1, got {max_entries}")
        if max_bytes < 1:
            raise RouterValidationError(f"cache max_bytes must be >= 1, got {max_bytes}")
        self.cache_dir = Path(cache_dir)
        self.objects_dir = self.cache_dir / "objects"
        self.index_path = self.cache_dir / "index.json"
        self.lock_path = self.cache_dir / "cache.lock"
        self.max_entries = int(max_entries)
        self.max_bytes = int(max_bytes)

    def _empty_index(self) -> dict[str, Any]:
        return {
            "schema_version": CACHE_SCHEMA_VERSION,
            "access_seq": 0,
            "entries": {},
        }

    def _load_or_recover_index(self) -> tuple[dict[str, Any], list[str]]:
        recovery_reasons: list[str] = []
        if not self.index_path.exists():
            return self._empty_index(), recovery_reasons
        try:
            raw = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            recovery_reasons.append(f"corrupt_index_reset: {type(exc).__name__}")
            return self._empty_index(), recovery_reasons

        if (
            not isinstance(raw, dict)
            or raw.get("schema_version") != CACHE_SCHEMA_VERSION
            or not isinstance(raw.get("entries"), dict)
            or not isinstance(raw.get("access_seq"), int)
        ):
            recovery_reasons.append("corrupt_index_schema_reset")
            return self._empty_index(), recovery_reasons

        cleaned_entries: dict[str, dict[str, Any]] = {}
        for sha, meta in raw["entries"].items():
            if (
                isinstance(sha, str)
                and len(sha) == 64
                and isinstance(meta, dict)
                and isinstance(meta.get("size_bytes"), int)
                and isinstance(meta.get("last_accessed_seq"), int)
            ):
                cleaned_entries[sha] = {
                    "sha256": sha,
                    "skill_id": str(meta.get("skill_id", "")),
                    "artifact_kind": str(meta.get("artifact_kind", "skill_md")),
                    "size_bytes": int(meta["size_bytes"]),
                    "last_accessed_seq": int(meta["last_accessed_seq"]),
                }
            else:
                recovery_reasons.append(f"dropped_malformed_index_entry:{sha}")

        return {
            "schema_version": CACHE_SCHEMA_VERSION,
            "access_seq": int(raw["access_seq"]),
            "entries": cleaned_entries,
        }, recovery_reasons

    def _blob_path(self, sha256: str) -> Path:
        return self.objects_dir / f"{sha256}.blob"

    def _enforce_bounds(self, index: dict[str, Any], *, protect_sha: str | None = None) -> list[str]:
        evicted: list[str] = []
        entries = index["entries"]

        def total_bytes() -> int:
            return sum(int(m["size_bytes"]) for m in entries.values())

        while len(entries) > self.max_entries or total_bytes() > self.max_bytes:
            candidates = [
                (int(meta["last_accessed_seq"]), sha)
                for sha, meta in entries.items()
                if sha != protect_sha
            ]
            if not candidates:
                break
            candidates.sort()
            _, victim_sha = candidates[0]
            entries.pop(victim_sha, None)
            blob = self._blob_path(victim_sha)
            if blob.exists():
                try:
                    blob.unlink()
                except OSError:
                    pass
            evicted.append(victim_sha)
        return evicted

    def fetch_or_store(
        self,
        *,
        expected_sha256: str,
        skill_id: str,
        artifact_kind: str,
        source_path: Path,
    ) -> dict[str, Any]:
        """Load verified UTF-8 content via content-addressed cache with corrupt recovery."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.objects_dir.mkdir(parents=True, exist_ok=True)

        with FileLock(self.lock_path):
            index, recovery_reasons = self._load_or_recover_index()
            entries = index["entries"]
            blob_path = self._blob_path(expected_sha256)
            cache_status = "miss"
            content_bytes: bytes | None = None

            if expected_sha256 in entries or blob_path.exists():
                if blob_path.is_file():
                    try:
                        cached_bytes = blob_path.read_bytes()
                    except OSError:
                        cached_bytes = b""
                    if _sha256_bytes(cached_bytes) == expected_sha256:
                        content_bytes = cached_bytes
                        cache_status = "hit"
                    else:
                        recovery_reasons.append(f"corrupt_blob_hash_mismatch:{expected_sha256[:12]}")
                        try:
                            blob_path.unlink()
                        except OSError:
                            pass
                        entries.pop(expected_sha256, None)
                else:
                    recovery_reasons.append(f"missing_cached_blob:{expected_sha256[:12]}")
                    entries.pop(expected_sha256, None)

            if content_bytes is None:
                if not source_path.is_file():
                    raise RouterValidationError(
                        f"Trusted local skill file not found for {skill_id} ({artifact_kind}): {source_path.name}"
                    )
                source_bytes = source_path.read_bytes()
                actual_sha = _sha256_bytes(source_bytes)
                if actual_sha != expected_sha256:
                    raise RouterChecksumError(
                        f"SHA-256 mismatch for {skill_id} ({artifact_kind}): "
                        f"expected {expected_sha256}, actual {actual_sha}"
                    )
                content_bytes = source_bytes
                cache_status = "recovered" if recovery_reasons else "miss"
                if len(content_bytes) <= self.max_bytes:
                    atomic_write_text(blob_path, content_bytes.decode("utf-8"))

            index["access_seq"] = int(index["access_seq"]) + 1
            stored_in_cache = len(content_bytes) <= self.max_bytes
            if stored_in_cache:
                entries[expected_sha256] = {
                    "sha256": expected_sha256,
                    "skill_id": skill_id,
                    "artifact_kind": artifact_kind,
                    "size_bytes": len(content_bytes),
                    "last_accessed_seq": index["access_seq"],
                }
                evicted = self._enforce_bounds(index, protect_sha=expected_sha256)
            else:
                entries.pop(expected_sha256, None)
                evicted = self._enforce_bounds(index)

            atomic_write_json(self.index_path, index)

            return {
                "content": content_bytes.decode("utf-8"),
                "sha256": expected_sha256,
                "size_bytes": len(content_bytes),
                "cache_status": cache_status,
                "stored_in_cache": stored_in_cache,
                "cache_recovered": bool(recovery_reasons),
                "recovery_reasons": recovery_reasons,
                "evicted_shas": evicted,
                "cache_stats": {
                    "entries": len(entries),
                    "total_bytes": sum(int(m["size_bytes"]) for m in entries.values()),
                    "max_entries": self.max_entries,
                    "max_bytes": self.max_bytes,
                },
            }


def _resolve_trusted_blob_path(blob_store_dir: Path, expected_sha256: str) -> Path:
    if len(expected_sha256) != 64 or any(c not in "0123456789abcdef" for c in expected_sha256):
        raise RouterSecurityError(f"Refusing non-SHA256 blob digest: {expected_sha256!r}")
    base = blob_store_dir.resolve()
    candidate = (base / f"{expected_sha256}.blob").resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise RouterSecurityError("Resolved blob path escapes blob store directory") from exc
    return candidate


def _resolve_model_guidance_refs(
    skill_entry: dict[str, Any],
    model_profile: str | None,
) -> tuple[list[str], dict[str, Any] | None]:
    """Resolve optional on-demand guidance reference names for a model profile key.

    The model string is strictly a lookup key for local metadata; it never
    selects, switches, or invokes any model. Unknown keys receive only the
    concise fallback checklist when one is registered.
    """
    if model_profile is None:
        return [], None
    requested = str(model_profile).strip()
    if not requested:
        raise RouterValidationError("model profile key must be non-empty when provided")
    guidance = skill_entry.get("model_guidance")
    if not isinstance(guidance, dict):
        return [], {
            "requested_model": requested,
            "matched_profile": False,
            "profile_key": None,
            "loaded_reference_names": [],
            "fallback_used": False,
        }
    profiles = guidance.get("profiles") if isinstance(guidance.get("profiles"), dict) else {}
    fallback = guidance.get("fallback")
    resolved_names: list[str] = []
    matched_key: str | None = None
    if isinstance(fallback, str) and fallback.strip():
        resolved_names.append(fallback.strip())
    if requested in profiles and isinstance(profiles[requested], str) and profiles[requested].strip():
        matched_key = requested
        profile_ref = profiles[requested].strip()
        if profile_ref not in resolved_names:
            resolved_names.append(profile_ref)
    return resolved_names, {
        "requested_model": requested,
        "matched_profile": matched_key is not None,
        "profile_key": matched_key,
        "loaded_reference_names": resolved_names,
        "fallback_used": isinstance(fallback, str) and bool(fallback.strip()),
    }


def load_selected_skills(
    catalog: dict[str, Any],
    *,
    root: Path,
    skill_ids: list[str],
    include_references: list[str] | None = None,
    cache_dir: str | Path | None = None,
    cache_max_entries: int | None = None,
    cache_max_bytes: int | None = None,
    blob_store_dir: str | Path | None = None,
    model_profile: str | None = None,
) -> dict[str, Any]:
    """Explicitly load ONLY selected local skill(s) from the trusted catalog via verified cache."""
    if not skill_ids:
        raise RouterValidationError("At least one --skill <id> must be specified")

    defaults = catalog.get("defaults", {})
    max_entries = int(cache_max_entries if cache_max_entries is not None else defaults.get("cache_max_entries", 16))
    max_bytes = int(cache_max_bytes if cache_max_bytes is not None else defaults.get("cache_max_bytes", 262144))
    resolved_cache_dir = Path(cache_dir) if cache_dir is not None else (Path(root) / DEFAULT_CACHE_REL)
    cache = SkillCache(resolved_cache_dir, max_entries=max_entries, max_bytes=max_bytes)
    resolved_blob_dir = Path(blob_store_dir) if blob_store_dir is not None else None

    skills_by_id = {s["skill_id"]: s for s in catalog["skills"]}
    requested_refs = list(dict.fromkeys(include_references or []))
    for ref_name in requested_refs:
        if "/" in ref_name or "\\" in ref_name or ".." in ref_name or not ref_name.strip():
            raise RouterSecurityError(f"Refusing untrusted reference name: {ref_name!r}")

    # Deduplicate requested skill IDs while preserving caller order.
    deduped_ids: list[str] = []
    for raw_sid in skill_ids:
        sid = raw_sid.strip()
        if "/" in sid or "\\" in sid or ".." in sid or ":" in sid:
            raise RouterSecurityError(f"Refusing arbitrary path as skill id: {raw_sid!r}")
        if sid not in skills_by_id:
            raise RouterValidationError(
                f"Unknown skill id {sid!r}; registered skills: {sorted(skills_by_id)}"
            )
        if sid not in deduped_ids:
            deduped_ids.append(sid)

    loaded_skills: list[dict[str, Any]] = []
    last_cache_stats: dict[str, Any] = {}

    for sid in deduped_ids:
        entry = skills_by_id[sid]
        if resolved_blob_dir is not None:
            skill_path = _resolve_trusted_blob_path(resolved_blob_dir, entry["skill_md_sha256"])
        else:
            skill_path = _resolve_trusted_local_path(root, entry["skill_md_path"], f"skills/{sid}/")
        res = cache.fetch_or_store(
            expected_sha256=entry["skill_md_sha256"],
            skill_id=sid,
            artifact_kind="skill_md",
            source_path=skill_path,
        )
        last_cache_stats = res["cache_stats"]

        refs_meta = entry.get("references", {})
        guidance_ref_names, guidance_info = _resolve_model_guidance_refs(entry, model_profile)
        for ref_name in guidance_ref_names:
            if ref_name not in refs_meta:
                raise RouterValidationError(
                    f"Skill {sid!r} registered model_guidance reference {ref_name!r} is missing from references"
                )
        ref_names_to_load = list(dict.fromkeys([*requested_refs, *guidance_ref_names]))
        if guidance_info is not None:
            guidance_info["loaded_reference_names"] = [
                name for name in ref_names_to_load if name in guidance_ref_names
            ]

        loaded_refs: list[dict[str, Any]] = []
        for ref_name in ref_names_to_load:
            if ref_name not in refs_meta:
                raise RouterValidationError(
                    f"Skill {sid!r} has no registered reference {ref_name!r}; "
                    f"available: {sorted(refs_meta)}"
                )
            ref_info = refs_meta[ref_name]
            if resolved_blob_dir is not None:
                ref_path = _resolve_trusted_blob_path(resolved_blob_dir, ref_info["sha256"])
            else:
                ref_path = _resolve_trusted_local_path(root, ref_info["path"], f"skills/{sid}/references/")
            ref_res = cache.fetch_or_store(
                expected_sha256=ref_info["sha256"],
                skill_id=sid,
                artifact_kind=f"reference:{ref_name}",
                source_path=ref_path,
            )
            last_cache_stats = ref_res["cache_stats"]
            loaded_refs.append(
                {
                    "name": ref_name,
                    "sha256": ref_res["sha256"],
                    "size_bytes": ref_res["size_bytes"],
                    "cache_status": ref_res["cache_status"],
                    "cache_recovered": ref_res["cache_recovered"],
                    "recovery_reasons": ref_res["recovery_reasons"],
                    "guidance_for_model_profile": (
                        ref_name in guidance_ref_names if guidance_info is not None else False
                    ),
                    "content": ref_res["content"],
                }
            )

        skill_output = {
            "skill_id": sid,
            "version": entry.get("version"),
            "channel": entry.get("channel"),
            "governance_status": entry.get(
                "governance_status",
                "synthetic_test" if entry.get("synthetic") else "experimental_routing_preview",
            ),
            "governed_eval": bool(entry.get("governed_eval", False)),
            "synthetic": bool(entry.get("synthetic", False)),
            "sha256": res["sha256"],
            "size_bytes": res["size_bytes"],
            "cache_status": res["cache_status"],
            "stored_in_cache": res["stored_in_cache"],
            "cache_recovered": res["cache_recovered"],
            "recovery_reasons": res["recovery_reasons"],
            "evicted_shas": res["evicted_shas"],
            "available_references": sorted(refs_meta.keys()),
            "loaded_references": loaded_refs,
            "content": res["content"],
        }
        if guidance_info is not None:
            skill_output["model_guidance"] = guidance_info
        loaded_skills.append(skill_output)

    result: dict[str, Any] = {
        "schema_version": CACHE_SCHEMA_VERSION,
        "ok": True,
        "skills": loaded_skills,
        "cache_stats": last_cache_stats,
        "safety": {
            "permissions_granted": False,
            "skills_executed": False,
            "implicit_downloads": False,
            "conversation_persisted": False,
        },
    }
    if model_profile is not None:
        result["model_profile_requested"] = str(model_profile).strip()
        result["model_profile_note"] = (
            "Model string is used only as a local guidance profile key; no model was selected, switched, or invoked."
        )
    return result
