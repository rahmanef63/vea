"""Persistent review state, deduplication, decisions, recovery, and single-run locking."""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tools.common.io_utils import (
    JAKARTA_TZ,
    FileLock,
    LockBusyError,
    atomic_write_json,
    now_iso_utc,
    read_json,
    release_nonblocking_lock,
    try_acquire_nonblocking_lock,
)

from . import reports as report_utils

ALLOWED_DECISIONS = {"ADOPT", "REJECT", "DEFER", "IGNORE"}
SUCCESS_FETCH_STATUSES = {"ok", "not_modified"}
FAILURE_FETCH_STATUSES = {"rate_limited", "network_error", "http_error"}
FORCE_REVIEW_CLASSIFICATIONS = {
    "relevant_update",
    "license_or_rights_change",
    "history_rewritten",
    "diff_truncated",
    "unknown_fetch_failed",
}
FORCE_REVIEW_FLAGS = (
    "license_changed",
    "attribution_changed",
    "history_rewritten",
    "diff_truncated",
    "requires_full_review",
)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STATE_FILENAME = "review-state.json"
BACKUP_FILENAME = f"{STATE_FILENAME}.bak"
LOCK_FILENAME = "weekly.lock"


def make_dedupe_key(source_id: str, revision: str, skill: str, technique_id: str) -> str:
    return f"{source_id}::{revision}::{skill}::{technique_id}"


def parse_dedupe_key(dedupe_key: str) -> tuple[str, str, str, str]:
    parts = dedupe_key.split("::", 3)
    if len(parts) != 4 or any(part == "" for part in parts):
        raise ValueError(f"Invalid dedupe key: {dedupe_key!r}")
    return parts[0], parts[1], parts[2], parts[3]


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "item"


def proposal_slug(dedupe_key: str) -> str:
    _source, _revision, skill, technique_id = parse_dedupe_key(dedupe_key)
    digest = hashlib.sha256(dedupe_key.encode("utf-8")).hexdigest()[:8]
    return f"{_slugify(skill)}-{_slugify(technique_id)}-{digest}"


def _default_source() -> dict[str, Any]:
    return {
        "last_seen": None,
        "last_seen_at": None,
        "last_seen_status": None,
        "last_revision": None,
        "last_reviewed": None,
        "last_reviewed_at": None,
    }


def new_state(field: str = "memory") -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "field": field,
        "updated_at": now_iso_utc(),
        "sources": {},
        "pending_reviews": {},
        "decisions": {},
        "deferred_queue": {},
        "adopted_releases": {},
        "proposals": {},
    }


def _normalize_state(data: dict[str, Any], field: str) -> dict[str, Any]:
    state = new_state(field)
    state.update({k: v for k, v in data.items() if k not in ("schema_version",)})
    state["schema_version"] = data.get("schema_version", "1.0.0")
    state["field"] = data.get("field", field)
    for key in ("sources", "pending_reviews", "decisions", "deferred_queue", "adopted_releases", "proposals"):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    for source_id, source in list(state["sources"].items()):
        if not isinstance(source, dict):
            state["sources"][source_id] = _default_source()
            continue
        merged = _default_source()
        merged.update(source)
        state["sources"][source_id] = merged
    return state


def _parse_json_file(path: Path) -> dict[str, Any] | None:
    try:
        data = read_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _state_dir_tmp_files(state_dir: Path) -> list[Path]:
    if not state_dir.exists():
        return []
    return sorted(
        p
        for p in state_dir.iterdir()
        if p.is_file() and p.name.endswith(".tmp")
    )


def load_state(state_dir: Path | str, field: str = "memory") -> dict[str, Any]:
    """Load state atomically and recover from stale temp files, backup, or interrupted commits."""
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    primary = state_dir / STATE_FILENAME
    backup = state_dir / BACKUP_FILENAME
    tmp_files = _state_dir_tmp_files(state_dir)

    parsed: dict[str, Any] | None = None
    recovered_from: str | None = None
    primary_existed = primary.exists()
    if primary_existed:
        data = _parse_json_file(primary)
        if data is not None:
            parsed = _normalize_state(data, field)

    if parsed is None:
        # A crash may have left a complete temp file before os.replace.
        for candidate in tmp_files:
            data = _parse_json_file(candidate)
            if data is not None and "schema_version" in data:
                parsed = _normalize_state(data, field)
                recovered_from = "tmp"
                break

    if parsed is None and backup.exists():
        data = _parse_json_file(backup)
        if data is not None and "schema_version" in data:
            parsed = _normalize_state(data, field)
            recovered_from = "backup"

    if parsed is None:
        parsed = new_state(field)
        if primary_existed:
            # Replace corrupt state with a clean atomic file; never leave corruption behind.
            atomic_write_json(primary, parsed)
    elif recovered_from is not None:
        # Repair the primary (and refresh the backup) atomically after recovery.
        atomic_write_json(primary, parsed)
        try:
            atomic_write_json(backup, parsed)
        except OSError:
            pass

    for candidate in tmp_files:
        try:
            candidate.unlink()
        except OSError:
            pass
    return parsed


def save_state(state_dir: Path | str, state: dict[str, Any]) -> Path:
    state_dir = Path(state_dir)
    state["updated_at"] = now_iso_utc()
    path = state_dir / STATE_FILENAME
    atomic_write_json(path, state)
    backup = state_dir / BACKUP_FILENAME
    try:
        atomic_write_json(backup, state)
    except OSError:
        pass
    return path


def _validate_next_review_date(value: Any) -> str:
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise ValueError("DEFER requires next_review_date in YYYY-MM-DD format")
    try:
        dt.date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid next_review_date: {value!r}") from exc
    return value


def _as_of_date(value: str | dt.date | dt.datetime | None) -> dt.date:
    if value is None:
        return dt.datetime.now(JAKARTA_TZ).date()
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        if not DATE_RE.match(value):
            raise ValueError(f"as_of_date must be YYYY-MM-DD: {value!r}")
        return dt.date.fromisoformat(value)
    raise ValueError(f"Unsupported as_of_date: {value!r}")


def _maybe_advance_last_reviewed(state: dict[str, Any], source_id: str) -> bool:
    source = state["sources"].get(source_id)
    if not source:
        return False
    has_pending = any(
        item.get("source_id") == source_id
        for item in state["pending_reviews"].values()
    )
    if has_pending:
        return False
    last_seen = source.get("last_seen")
    if last_seen is None:
        return False
    if source.get("last_reviewed") == last_seen:
        return False
    source["last_reviewed"] = last_seen
    source["last_reviewed_at"] = now_iso_utc()
    return True


def _extract_technique_ids(
    watch_result: dict[str, Any],
    techniques_by_source: dict[str, list[str]] | None,
) -> list[str]:
    raw: Any = (
        watch_result.get("techniques")
        or watch_result.get("technique_ids")
        or watch_result.get("changed_techniques")
    )
    if raw is None and techniques_by_source:
        raw = techniques_by_source.get(watch_result.get("source_id", ""))
    if raw is None:
        single = watch_result.get("technique_id")
        raw = [single] if single else None
    if isinstance(raw, dict):
        raw = list(raw.keys())
    if isinstance(raw, str):
        raw = [raw]
    ids: list[str] = []
    for entry in raw or []:
        if isinstance(entry, dict):
            value = entry.get("technique_id") or entry.get("id")
        else:
            value = entry
        if isinstance(value, str) and value.strip():
            value = value.strip()
            if value not in ids:
                ids.append(value)
    if not ids:
        default = watch_result.get("change_classification") or "unclassified"
        ids = [f"unclassified-{default}"]
    return ids


def _apply_decision(
    state: dict[str, Any],
    state_dir: Path | str | None,
    dedupe_key: str,
    decision: str | None,
    reason: str = "",
    evidence: Any = "",
    next_review_date: str | None = None,
    reviewer: str | None = "neon",
    create_proposal: bool = True,
) -> dict[str, Any]:
    if decision is None or reviewer in (None, ""):
        return {
            "recorded": False,
            "dedupe_key": dedupe_key,
            "status": "pending",
            "reason": "reviewer_unavailable",
            "proposal_created": False,
            "proposal_path": None,
        }
    if decision not in ALLOWED_DECISIONS:
        raise ValueError(
            f"Invalid decision {decision!r}; expected one of {sorted(ALLOWED_DECISIONS)}"
        )
    source_id, revision, skill, technique_id = parse_dedupe_key(dedupe_key)

    deferred_date: str | None = None
    if decision == "DEFER":
        deferred_date = _validate_next_review_date(next_review_date)
    elif next_review_date is not None:
        deferred_date = _validate_next_review_date(next_review_date)

    timestamp = now_iso_utc()
    existing_pending = state["pending_reviews"].pop(dedupe_key, None)
    status = {
        "ADOPT": "candidate_unpublished",
        "REJECT": "decided",
        "DEFER": "deferred",
        "IGNORE": "decided",
    }[decision]

    record: dict[str, Any] = {
        "dedupe_key": dedupe_key,
        "source_id": source_id,
        "revision": revision,
        "skill": skill,
        "technique_id": technique_id,
        "decision": decision,
        "status": status,
        "reason": reason or "",
        "evidence": evidence if evidence is not None else "",
        "reviewer": reviewer,
        "decided_at": timestamp,
    }
    if decision == "DEFER":
        record["next_review_date"] = deferred_date
    elif next_review_date is not None and deferred_date is not None:
        record["next_review_date"] = deferred_date
    if existing_pending is not None:
        for field in (
            "change_classification",
            "changed_files",
            "license_changed",
            "attribution_changed",
            "history_rewritten",
            "diff_truncated",
            "requires_full_review",
            "created_at",
        ):
            if field in existing_pending and field not in record:
                record[field] = existing_pending[field]

    state["decisions"][dedupe_key] = record

    proposal_created = False
    proposal_path: Path | None = None
    if decision == "ADOPT":
        release_key = f"{source_id}::{skill}"
        release_entry = state["adopted_releases"].setdefault(
            release_key,
            {
                "source_id": source_id,
                "skill": skill,
                "last_adopted": None,
                "history": [],
            },
        )
        # ADOPT never advances last_adopted; only mark_released() may do that.
        release_entry.setdefault("last_adopted", None)
        if create_proposal and state_dir is not None:
            proposals_dir = Path(state_dir) / "proposals"
            slug = proposal_slug(dedupe_key)
            path = proposals_dir / f"{slug}.json"
            proposal_path = path
            already_indexed = dedupe_key in state["proposals"] and path.is_file()
            if not already_indexed:
                payload = {
                    "schema_version": "1.0.0",
                    "dedupe_key": dedupe_key,
                    "source_id": source_id,
                    "revision": revision,
                    "skill": skill,
                    "technique_id": technique_id,
                    "decision": "ADOPT",
                    "status": "local_review_proposal",
                    "published": False,
                    "last_adopted": None,
                    "reason": reason or "",
                    "evidence": evidence if evidence is not None else "",
                    "reviewer": reviewer,
                    "created_at": timestamp,
                    "note": (
                        "Local review proposal only. Never publishes, never modifies "
                        "skills/memory/, and never advances last_adopted."
                    ),
                }
                atomic_write_json(path, payload)
                proposal_created = True
            state["proposals"][dedupe_key] = {
                "slug": slug,
                "file": f"proposals/{slug}.json",
                "created_at": timestamp,
                "status": "local_review_proposal",
            }
    else:
        # Reopening a previously decided item as REJECT/IGNORE/DEFER keeps it out of proposals list.
        pass

    if decision == "DEFER":
        state["deferred_queue"][dedupe_key] = {
            "dedupe_key": dedupe_key,
            "source_id": source_id,
            "revision": revision,
            "skill": skill,
            "technique_id": technique_id,
            "decision": "DEFER",
            "status": "deferred",
            "next_review_date": deferred_date,
            "reason": reason or "",
            "evidence": evidence if evidence is not None else "",
            "reviewer": reviewer,
            "deferred_at": timestamp,
        }
    else:
        state["deferred_queue"].pop(dedupe_key, None)

    _maybe_advance_last_reviewed(state, source_id)

    return {
        "recorded": True,
        "dedupe_key": dedupe_key,
        "decision": decision,
        "status": status,
        "record": record,
        "proposal_created": proposal_created,
        "proposal_path": str(proposal_path) if proposal_path is not None else None,
    }


def _load_source_skill_map() -> dict[str, str]:
    """Map registered source IDs to their target skill ID (non-memory fields stay distinct)."""
    try:
        from tools.common.config import load_sources, repo_root

        sources = load_sources(repo_root()).get("sources", [])
    except Exception:
        return {}
    mapping: dict[str, str] = {}
    for source in sources:
        if not isinstance(source, dict):
            continue
        sid = source.get("id")
        fields = source.get("fields")
        if isinstance(sid, str) and sid and isinstance(fields, list) and fields:
            target = str(fields[0]).strip()
            if target:
                mapping[sid] = target
    return mapping


def _ingest_into_state(
    state: dict[str, Any],
    watch_results: list[dict[str, Any]] | None,
    *,
    skill: str,
    techniques_by_source: dict[str, list[str]] | None = None,
    skills_by_source: dict[str, str] | None = None,
) -> dict[str, Any]:
    results = list(watch_results or [])
    source_skill_map = skills_by_source if skills_by_source is not None else _load_source_skill_map()
    summary: dict[str, Any] = {
        "checked": len(results),
        "unchanged": 0,
        "failed": 0,
        "new_pending_keys": [],
        "auto_ignored_keys": [],
        "failed_sources": [],
    }
    for result in results:
        if not isinstance(result, dict):
            summary["failed"] += 1
            summary["failed_sources"].append(
                {
                    "source_id": None,
                    "fetch_status": "invalid_result",
                    "http_status": None,
                    "error": "watch result must be an object",
                    "checked_at": None,
                }
            )
            continue
        source_id = result.get("source_id")
        if not isinstance(source_id, str) or not source_id:
            summary["failed"] += 1
            summary["failed_sources"].append(
                {
                    "source_id": source_id,
                    "fetch_status": result.get("fetch_status", "invalid_result"),
                    "http_status": result.get("http_status"),
                    "error": result.get("error") or "missing source_id",
                    "checked_at": result.get("checked_at"),
                }
            )
            continue

        item_skill = source_skill_map.get(source_id, skill)
        fetch_status = result.get("fetch_status", "ok")
        if fetch_status not in SUCCESS_FETCH_STATUSES:
            # Never advance last_seen or last_reviewed on failed observations.
            summary["failed"] += 1
            summary["failed_sources"].append(
                {
                    "source_id": source_id,
                    "fetch_status": fetch_status,
                    "http_status": result.get("http_status"),
                    "error": result.get("error"),
                    "checked_at": result.get("checked_at"),
                }
            )
            continue

        source = state["sources"].setdefault(source_id, _default_source())
        checked_at = result.get("checked_at") or now_iso_utc()
        observed_revision = result.get("observed_revision")
        previous_revision = result.get("previous_revision")
        revision = (
            observed_revision
            or previous_revision
            or source.get("last_seen")
            or source.get("last_revision")
            or checked_at
        )
        source["last_seen"] = revision
        source["last_seen_at"] = checked_at
        source["last_seen_status"] = fetch_status
        source["last_revision"] = revision

        classification = result.get("change_classification")
        if not classification:
            classification = "unchanged" if fetch_status == "not_modified" else "unknown"

        flags_present = [flag for flag in FORCE_REVIEW_FLAGS if result.get(flag)]
        force_review = bool(flags_present) or classification in FORCE_REVIEW_CLASSIFICATIONS
        if classification == "license_or_rights_change":
            force_review = True

        if fetch_status == "not_modified":
            summary["unchanged"] += 1
        elif classification == "unchanged" and not force_review:
            summary["unchanged"] += 1
        elif classification == "cosmetic_only" and not force_review:
            summary["unchanged"] += 1
            # Cosmetic-only changes are auto-ignored without dropping license/history triggers.
            for technique_id in _extract_technique_ids(result, techniques_by_source):
                key = make_dedupe_key(source_id, revision, item_skill, technique_id)
                if key in state["decisions"] or key in state["pending_reviews"]:
                    continue
                changed_files = result.get("changed_files") or []
                outcome = _apply_decision(
                    state,
                    None,
                    key,
                    "IGNORE",
                    reason="cosmetic_only change with no license, attribution, history, or diff-trigger flags",
                    evidence=f"changed_files={changed_files}; revision={revision}",
                    reviewer="auto",
                    create_proposal=False,
                )
                if outcome.get("recorded"):
                    summary["auto_ignored_keys"].append(key)
        elif force_review or classification not in ("unchanged", "cosmetic_only"):
            # Relevant, license/rights, rewritten history, truncated diff, or unknown update.
            pending_revision = (
                observed_revision
                or previous_revision
                or source.get("last_revision")
                or source.get("last_seen")
                or "unknown"
            )
            for technique_id in _extract_technique_ids(result, techniques_by_source):
                key = make_dedupe_key(source_id, pending_revision, item_skill, technique_id)
                if key in state["decisions"]:
                    continue
                if key in state["pending_reviews"]:
                    continue
                changed_files = result.get("changed_files") or []
                triggers = list(flags_present)
                if classification in FORCE_REVIEW_CLASSIFICATIONS:
                    triggers.append(classification)
                if result.get("license_changed"):
                    triggers.append("license_changed")
                # Supersede any older undecided pending item for the same (source_id, skill, technique_id)
                # so unresolved queue never grows unboundedly with stale revisions.
                superseded_revisions: list[str] = []
                stale_keys = [
                    existing_key
                    for existing_key, existing_item in state["pending_reviews"].items()
                    if existing_key != key
                    and existing_item.get("source_id") == source_id
                    and existing_item.get("skill") == item_skill
                    and existing_item.get("technique_id") == technique_id
                ]
                for stale_key in stale_keys:
                    old_item = state["pending_reviews"].pop(stale_key)
                    for prev_rev in old_item.get("superseded_revisions") or []:
                        if prev_rev not in superseded_revisions:
                            superseded_revisions.append(prev_rev)
                    old_rev = old_item.get("revision")
                    if old_rev and old_rev not in superseded_revisions:
                        superseded_revisions.append(old_rev)
                state["pending_reviews"][key] = {
                    "dedupe_key": key,
                    "source_id": source_id,
                    "revision": pending_revision,
                    "skill": item_skill,
                    "technique_id": technique_id,
                    "change_classification": classification,
                    "changed_files": changed_files,
                    "license_changed": bool(result.get("license_changed")),
                    "attribution_changed": bool(result.get("attribution_changed")),
                    "history_rewritten": bool(result.get("history_rewritten")),
                    "diff_truncated": bool(result.get("diff_truncated")),
                    "requires_full_review": bool(result.get("requires_full_review")),
                    "superseded_revisions": superseded_revisions,
                    "reason": f"Upstream {classification} requires review ({', '.join(sorted(set(triggers))) or classification})",
                    "evidence": (
                        f"{result.get('canonical_url', source_id)}@{pending_revision}; "
                        f"changed_files={changed_files}; fetch_status={fetch_status}"
                    ),
                    "created_at": now_iso_utc(),
                    "status": "pending",
                    "reviewer": None,
                }
                summary["new_pending_keys"].append(key)

        _maybe_advance_last_reviewed(state, source_id)

    return summary


def ingest_watch_results(
    state_dir: Path | str,
    watch_results: list[dict[str, Any]] | None,
    *,
    field: str = "memory",
    skill: str = "memory",
    techniques_by_source: dict[str, list[str]] | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Ingest watcher events into persistent state with strict pointer separation and dedupe."""
    state = load_state(state_dir, field=field)
    summary = _ingest_into_state(
        state,
        watch_results,
        skill=skill,
        techniques_by_source=techniques_by_source,
    )
    if persist:
        save_state(state_dir, state)
    summary["state"] = state
    return summary


def record_decision(
    state_dir: Path | str,
    dedupe_key: str,
    decision: str | None,
    reason: str = "",
    evidence: Any = "",
    next_review_date: str | None = None,
    reviewer: str | None = "neon",
    *,
    field: str = "memory",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Record an explicit reviewer decision; never publishes or advances last_adopted."""
    state = load_state(state_dir, field=field)
    result = _apply_decision(
        state,
        state_dir,
        dedupe_key,
        decision,
        reason=reason,
        evidence=evidence,
        next_review_date=next_review_date,
        reviewer=reviewer,
        create_proposal=True,
    )
    if result.get("recorded") and not dry_run:
        save_state(state_dir, state)
        # Persist any pending item removals even if reviewer unavailable? Only when changed.
    elif result.get("recorded") is False and not dry_run:
        # Ensure pending item stays intact; save is harmless but avoid mutating state.
        pass
    result["state"] = state
    return result


def mark_released(
    state_dir: Path | str,
    source_id: str,
    skill: str,
    *,
    released_at: str | None = None,
    version: str | None = None,
    dry_run: bool = False,
    field: str = "memory",
) -> dict[str, Any]:
    """Explicitly advance last_adopted for (source_id, skill) after actual public release."""
    state = load_state(state_dir, field=field)
    key = f"{source_id}::{skill}"
    entry = state["adopted_releases"].setdefault(
        key,
        {
            "source_id": source_id,
            "skill": skill,
            "last_adopted": None,
            "history": [],
        },
    )
    entry.setdefault("history", [])
    if dry_run:
        return {"updated": False, "release_key": key, "entry": entry, "state": state}
    timestamp = released_at or now_iso_utc()
    entry["last_adopted"] = timestamp
    entry["updated_at"] = timestamp
    if version:
        entry["version"] = version
    entry["history"].append(
        {"released_at": timestamp, "version": version, "skill": skill, "source_id": source_id}
    )
    save_state(state_dir, state)
    return {"updated": True, "release_key": key, "entry": entry, "state": state}


def collect_overdue_deferred(
    state: dict[str, Any],
    as_of_date: str | dt.date | dt.datetime | None = None,
) -> list[dict[str, Any]]:
    """Return deferred items whose next_review_date is due on or before as_of_date."""
    today = _as_of_date(as_of_date)
    overdue: list[tuple[str, str, dict[str, Any]]] = []
    for key, item in state.get("deferred_queue", {}).items():
        if not isinstance(item, dict):
            continue
        date_str = item.get("next_review_date")
        try:
            due = _as_of_date(date_str)
        except (ValueError, TypeError):
            continue
        if due <= today:
            overdue.append((due.isoformat(), key, dict(item)))
    overdue.sort(key=lambda row: (row[0], row[1]))
    return [row[2] for row in overdue]


def pending_items(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        dict(state["pending_reviews"][key])
        for key in sorted(state["pending_reviews"])
    ]


def _parse_iso_to_utc(value: str | dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = dt.datetime.fromisoformat(text)
    else:
        raise ValueError(f"Unsupported timestamp: {value!r}")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _pid_is_alive(pid: Any) -> bool | None:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False
    return True


def _os_lock_is_held(lock_path: Path) -> bool | None:
    """Probe advisory lock state without modifying lock file content."""
    try:
        with lock_path.open("a+", encoding="utf-8") as fp:
            try:
                try_acquire_nonblocking_lock(fp.fileno())
            except LockBusyError:
                return True
            except OSError:
                return None
            try:
                release_nonblocking_lock(fp.fileno())
            except OSError:
                pass
            return False
    except OSError:
        return None


def inspect_lock_health(
    state_dir: Path | str,
    lock_stale_seconds: float = 3600,
    *,
    now: str | dt.datetime | None = None,
    lock_name: str = LOCK_FILENAME,
) -> dict[str, Any]:
    """Inspect weekly.lock metadata and OS flock state without mutating anything.

    A lock is stale only when no active OS flock is held and the recorded PID is
    dead, the metadata is invalid, or the metadata age exceeds lock_stale_seconds.
    """
    state_dir = Path(state_dir)
    lock_path = state_dir / lock_name
    threshold = max(0.0, float(lock_stale_seconds))
    reference = _parse_iso_to_utc(now) or dt.datetime.now(dt.timezone.utc)
    report: dict[str, Any] = {
        "lock_path": str(lock_path),
        "exists": False,
        "active": False,
        "stale": False,
        "reason": "absent",
        "pid": None,
        "pid_alive": None,
        "acquired_at": None,
        "age_seconds": None,
        "stale_after_seconds": lock_stale_seconds,
        "metadata": None,
        "metadata_error": None,
        "recovery_recommended": False,
    }
    if not lock_path.is_file():
        return report

    report["exists"] = True
    metadata: dict[str, Any] | None = None
    metadata_error: str | None = None
    try:
        raw = lock_path.read_text(encoding="utf-8")
    except OSError as exc:
        metadata_error = f"unreadable: {exc}"
    else:
        try:
            decoded = json.loads(raw)
        except (ValueError, json.JSONDecodeError):
            metadata_error = "invalid_json"
        else:
            if isinstance(decoded, dict):
                metadata = decoded
            else:
                metadata_error = "invalid_metadata"
    report["metadata"] = metadata
    report["metadata_error"] = metadata_error
    if metadata is not None:
        report["pid"] = metadata.get("pid")
        report["acquired_at"] = metadata.get("acquired_at")
        report["pid_alive"] = _pid_is_alive(report["pid"])

    active = _os_lock_is_held(lock_path)
    report["active"] = bool(active)
    if active:
        report["reason"] = "active_lock"
        return report

    if metadata is None:
        report["stale"] = True
        report["reason"] = "stale_invalid_metadata"
        report["recovery_recommended"] = True
        return report

    age_seconds: float | None = None
    acquired_parsed: dt.datetime | None = None
    try:
        acquired_parsed = _parse_iso_to_utc(report["acquired_at"])
    except (ValueError, TypeError):
        acquired_parsed = None
    if acquired_parsed is not None:
        age_seconds = (reference - acquired_parsed).total_seconds()
        report["age_seconds"] = age_seconds

    pid_alive = report["pid_alive"]
    dead_pid = pid_alive is False
    expired = age_seconds is not None and age_seconds > threshold
    invalid_metadata = (
        report["pid"] is None
        or pid_alive is None
        or acquired_parsed is None
    )
    stale = dead_pid or expired or invalid_metadata
    if dead_pid and expired:
        reason = "stale_dead_pid_expired"
    elif dead_pid:
        reason = "stale_dead_pid"
    elif expired:
        reason = "stale_expired"
    elif invalid_metadata:
        reason = "stale_invalid_metadata"
    else:
        reason = "inactive_not_expired"
    report["stale"] = stale
    report["reason"] = reason
    report["recovery_recommended"] = stale
    return report


def recover_stale_lock(
    state_dir: Path | str,
    lock_stale_seconds: float = 3600,
    *,
    now: str | dt.datetime | None = None,
    lock_name: str = LOCK_FILENAME,
) -> dict[str, Any]:
    """Remove an abandoned lock file only when no active OS flock holds it."""
    health = inspect_lock_health(
        state_dir,
        lock_stale_seconds,
        now=now,
        lock_name=lock_name,
    )
    if not health["exists"]:
        return {"recovered": False, "removed": False, "reason": "absent", "health": health}
    if health["active"]:
        return {"recovered": False, "removed": False, "reason": "active_lock", "health": health}
    if not health["stale"]:
        return {
            "recovered": False,
            "removed": False,
            "reason": health["reason"],
            "health": health,
        }
    lock_path = Path(health["lock_path"])
    try:
        with lock_path.open("a+", encoding="utf-8") as fp:
            try:
                try_acquire_nonblocking_lock(fp.fileno())
            except LockBusyError:
                return {
                    "recovered": False,
                    "removed": False,
                    "reason": "active_lock",
                    "health": health,
                }
            try:
                release_nonblocking_lock(fp.fileno())
            except OSError:
                pass
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass
            return {
                "recovered": True,
                "removed": True,
                "reason": "stale_lock_removed",
                "health": health,
            }
    except OSError as exc:
        return {
            "recovered": False,
            "removed": False,
            "reason": f"remove_failed: {exc}",
            "health": health,
        }


def _schedule_tz(timezone: str | dt.tzinfo) -> dt.tzinfo:
    if isinstance(timezone, dt.tzinfo):
        return timezone
    if not isinstance(timezone, str) or not timezone.strip():
        raise ValueError(f"Invalid timezone: {timezone!r}")
    try:
        return ZoneInfo(timezone)
    except ZoneInfoNotFoundError:  # pragma: no cover - Windows without tzdata
        if timezone == "Asia/Jakarta":
            return dt.timezone(dt.timedelta(hours=7), name="WIB")
        if timezone in ("UTC", "Etc/UTC"):
            return dt.timezone.utc
        raise


def _monday_slot_at_or_before(moment: dt.datetime, tz: dt.tzinfo) -> dt.datetime:
    days_since_monday = moment.weekday()
    slot_date = moment.date() - dt.timedelta(days=days_since_monday)
    slot = dt.datetime.combine(slot_date, dt.time(7, 0, 0), tzinfo=tz)
    if slot > moment:
        slot_date -= dt.timedelta(days=7)
        slot = dt.datetime.combine(slot_date, dt.time(7, 0, 0), tzinfo=tz)
    return slot


def _next_monday_slot_after(moment: dt.datetime, tz: dt.tzinfo) -> dt.datetime:
    days_ahead = (0 - moment.weekday()) % 7
    slot_date = moment.date() + dt.timedelta(days=days_ahead)
    slot = dt.datetime.combine(slot_date, dt.time(7, 0, 0), tzinfo=tz)
    while slot <= moment:
        slot_date += dt.timedelta(days=7)
        slot = dt.datetime.combine(slot_date, dt.time(7, 0, 0), tzinfo=tz)
    return slot


def _parse_schedule_iso(
    value: str | dt.datetime,
    tz: dt.tzinfo,
    *,
    label: str,
) -> dt.datetime:
    if isinstance(value, dt.datetime):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError(f"{label} must be a non-empty ISO timestamp")
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = dt.datetime.fromisoformat(text)
    else:
        raise ValueError(f"Unsupported {label}: {value!r}")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(tz)


def evaluate_weekly_schedule_window(
    last_successful_run_iso: str | dt.datetime | None,
    now_iso: str | dt.datetime,
    timezone: str = "Asia/Jakarta",
    catch_up_limit: int = 1,
) -> dict[str, Any]:
    """Pure deterministic Monday 07:00 local-time schedule/catch-up evaluation.

    No cron/systemd calls or filesystem mutation occur here. Catch-up work is
    bounded by catch_up_limit even when multiple weekly slots were missed.
    """
    if (
        not isinstance(catch_up_limit, int)
        or isinstance(catch_up_limit, bool)
        or catch_up_limit < 0
    ):
        raise ValueError("catch_up_limit must be a non-negative integer")
    tz = _schedule_tz(timezone)
    now_local = _parse_schedule_iso(now_iso, tz, label="now_iso")
    latest_slot = _monday_slot_at_or_before(now_local, tz)
    next_slot = _next_monday_slot_after(now_local, tz)

    last_local: dt.datetime | None = None
    if last_successful_run_iso is None:
        missed_runs = 1 if catch_up_limit >= 1 else 0
        reason = "no_prior_success"
    else:
        last_local = _parse_schedule_iso(
            last_successful_run_iso,
            tz,
            label="last_successful_run_iso",
        )
        if last_local >= latest_slot:
            missed_runs = 0
            reason = "up_to_date"
        else:
            previous_slot = _monday_slot_at_or_before(last_local, tz)
            if previous_slot >= latest_slot:
                missed_runs = 0
                reason = "up_to_date"
            else:
                missed_runs = (latest_slot.date() - previous_slot.date()).days // 7
                reason = "catch_up_due" if missed_runs > 1 else "due"

    catch_up_runs = min(missed_runs, catch_up_limit)
    return {
        "timezone": timezone if isinstance(timezone, str) else str(timezone),
        "schedule": {
            "weekday": "Monday",
            "weekday_index": 0,
            "time": "07:00:00",
            "cron": "0 7 * * 1",
        },
        "now": now_local.isoformat(),
        "last_successful_run": last_local.isoformat() if last_local is not None else None,
        "latest_slot": latest_slot.isoformat(),
        "next_scheduled_run": next_slot.isoformat(),
        "due": catch_up_runs > 0,
        "missed_runs": missed_runs,
        "catch_up_runs": catch_up_runs,
        "catch_up_limit": catch_up_limit,
        "catch_up_bounded": missed_runs > catch_up_limit,
        "reason": reason,
    }


def _default_version_state(field: str, state: dict[str, Any]) -> dict[str, Any]:
    current_version = "0.1.0-experimental.1"
    channel = "experimental"
    published = False
    last_adopted: str | None = None
    try:
        from tools.common.config import load_config, load_lock

        cfg = load_config()
        field_cfg = cfg.get("fields", {}).get(field, {})
        current_version = field_cfg.get("current_version", current_version)
        channel = field_cfg.get("channel", channel)
        published = bool(field_cfg.get("published", published))
        lock = load_lock(field)
        if lock.get("last_adopted") is not None:
            last_adopted = lock.get("last_adopted")
    except Exception:
        pass
    if last_adopted is None:
        released = [
            entry.get("last_adopted")
            for entry in state.get("adopted_releases", {}).values()
            if isinstance(entry, dict) and entry.get("last_adopted")
        ]
        if released:
            last_adopted = max(released)
    return {
        "field": field,
        "current_version": current_version,
        "channel": channel,
        "published": published,
        "last_adopted": last_adopted,
    }


class ReviewEngine:
    """Single-run locked weekly review engine producing state, reports, and Neon prompt."""

    def __init__(
        self,
        state_dir: Path | str,
        *,
        field: str = "memory",
        skill: str = "memory",
        synthetic_demo: bool = False,
        timezone: str = "Asia/Jakarta",
        reviewer: str = "neon",
    ) -> None:
        self.state_dir = Path(state_dir)
        self.field = field
        self.skill = skill
        self.synthetic_demo = synthetic_demo
        self.timezone = timezone
        self.reviewer = reviewer
        self.lock_path = self.state_dir / LOCK_FILENAME
        self._lock: FileLock | None = None
        self._lock_held = False
        self.last_report_paths: dict[str, Path] | None = None

    def lock_health(
        self,
        lock_stale_seconds: float = 3600,
        *,
        now: str | dt.datetime | None = None,
    ):
        return inspect_lock_health(
            self.state_dir,
            lock_stale_seconds,
            now=now,
            lock_name=self.lock_path.name,
        )

    def recover_stale_lock(
        self,
        lock_stale_seconds: float = 3600,
        *,
        now: str | dt.datetime | None = None,
    ):
        return recover_stale_lock(
            self.state_dir,
            lock_stale_seconds,
            now=now,
            lock_name=self.lock_path.name,
        )

    def __enter__(self) -> "ReviewEngine":
        self._lock = FileLock(self.lock_path)
        self._lock.acquire()
        self._lock_held = True
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._lock is not None:
            self._lock.release()
        self._lock = None
        self._lock_held = False

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        if self._lock_held:
            yield
            return
        with FileLock(self.lock_path):
            self._lock_held = True
            try:
                yield
            finally:
                self._lock_held = False

    def run_weekly(
        self,
        watch_results: list[dict[str, Any]] | None = None,
        *,
        run_date: str | None = None,
        as_of_date: str | dt.date | dt.datetime | None = None,
        reviewer_decisions: list[dict[str, Any]] | None = None,
        techniques_by_source: dict[str, list[str]] | None = None,
        version_state: dict[str, Any] | None = None,
        synthetic_demo: bool | None = None,
        reviewer_available: bool = True,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        with self._locked():
            today = dt.datetime.now(JAKARTA_TZ).date()
            effective_run_date = run_date or today.isoformat()
            effective_as_of = _as_of_date(as_of_date or run_date or today)
            is_demo = self.synthetic_demo if synthetic_demo is None else synthetic_demo

            state = load_state(self.state_dir, field=self.field)
            summary = _ingest_into_state(
                state,
                watch_results,
                skill=self.skill,
                techniques_by_source=techniques_by_source,
            )

            decided_this_run = 0
            proposals_created = 0
            decision_results: list[dict[str, Any]] = []
            if reviewer_available and reviewer_decisions:
                for decision_spec in reviewer_decisions:
                    if not isinstance(decision_spec, dict):
                        raise ValueError("reviewer decision must be an object")
                    dedupe_key = decision_spec.get("dedupe_key")
                    if not dedupe_key:
                        raise ValueError("reviewer decision missing dedupe_key")
                    reviewer = decision_spec.get("reviewer", self.reviewer)
                    outcome = _apply_decision(
                        state,
                        self.state_dir,
                        dedupe_key,
                        decision_spec.get("decision"),
                        reason=decision_spec.get("reason", ""),
                        evidence=decision_spec.get("evidence", ""),
                        next_review_date=decision_spec.get("next_review_date"),
                        reviewer=reviewer,
                        create_proposal=not dry_run,
                    )
                    decision_results.append(outcome)
                    if outcome.get("recorded"):
                        decided_this_run += 1
                    if outcome.get("proposal_created"):
                        proposals_created += 1
            # If reviewer is unavailable or no decisions supplied, pending items remain untouched.

            overdue = collect_overdue_deferred(state, effective_as_of)
            pending = pending_items(state)
            failed_sources = list(summary["failed_sources"])

            counts = {
                "checked": summary["checked"],
                "unchanged": summary["unchanged"],
                "failed": summary["failed"],
                "pending": len(pending),
                "decided": decided_this_run,
                "overdue_deferred": len(overdue),
                "proposals_created": proposals_created,
            }

            if version_state is not None:
                defaults = _default_version_state(self.field, state)
                merged_version = dict(defaults)
                merged_version.update(version_state)
                merged_version.setdefault("field", self.field)
                merged_version.setdefault("last_adopted", defaults["last_adopted"])
            else:
                merged_version = _default_version_state(self.field, state)

            next_actions = report_utils.derive_next_actions(
                counts,
                pending,
                overdue,
                failed_sources,
                run_date=effective_run_date,
            )
            report = report_utils.build_weekly_report(
                run_date=effective_run_date,
                timezone=self.timezone,
                synthetic_demo=bool(is_demo),
                counts=counts,
                version_state=merged_version,
                pending_items=pending,
                overdue_deferred_items=overdue,
                failed_sources=failed_sources,
                next_actions=next_actions,
            )

            if dry_run:
                self.last_report_paths = {}
            else:
                save_state(self.state_dir, state)
                paths = report_utils.write_weekly_reports(self.state_dir, report)
                self.last_report_paths = paths
            return report
