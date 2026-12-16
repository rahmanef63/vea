"""Synthetic memory storage adapter and deterministic operation recorder.

Pure Python 3 standard library only. Every operation appends a trace entry
matching docs/CONTRACTS.md Section 4.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Callable


AUTHORITY_RANK: dict[str, int] = {
    "user_correction": 40,
    "user_explicit": 30,
    "imported_snapshot": 20,
    "inferred": 10,
}

DEFAULT_TIMESTAMP = "2026-12-16T00:00:00Z"
DEFAULT_EFFECTIVE_AT = "2026-12-16T00:00:00Z"

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: Any) -> set[str]:
    return set(_TOKEN_RE.findall(str(text or "").lower()))


def authority_rank(authority: Any) -> int:
    if not isinstance(authority, str):
        return 0
    return AUTHORITY_RANK.get(authority.strip().lower(), 0)


def _normalize_record(record: dict[str, Any], default_ts: str) -> dict[str, Any]:
    rec = copy.deepcopy(record)
    rec.setdefault("record_id", "rec-unknown")
    rec.setdefault("user_id", "")
    rec.setdefault("project_id", "")
    rec.setdefault("scope", "project")
    rec.setdefault("key", "")
    rec.setdefault("value", "")
    rec.setdefault("authority", "user_explicit")
    rec.setdefault("source_type", "user_message")
    rec.setdefault("effective_at", default_ts)
    rec.setdefault("recorded_at", rec.get("effective_at", default_ts))
    rec.setdefault("status", "active")
    if not isinstance(rec.get("metadata"), dict):
        rec["metadata"] = {}
    return rec


class OperationRecorder:
    """Appends deterministic trace entries for every adapter operation."""

    def __init__(self, clock: Callable[[], str] | None = None, timestamp: str = DEFAULT_TIMESTAMP):
        self._clock = clock
        self._timestamp = timestamp
        self.entries: list[dict[str, Any]] = []
        self._seq = 0

    def _now(self) -> str:
        if self._clock is not None:
            value = self._clock()
            return str(value)
        return self._timestamp

    def record(
        self,
        op: str,
        args: dict[str, Any],
        result_summary: dict[str, Any],
        allowed: bool = True,
        violation: str | None = None,
    ) -> dict[str, Any]:
        self._seq += 1
        entry = {
            "seq": self._seq,
            "op": op,
            "timestamp": self._now(),
            "args": copy.deepcopy(args),
            "result_summary": copy.deepcopy(result_summary),
            "allowed": bool(allowed),
            "violation": violation,
        }
        self.entries.append(entry)
        return entry


class SyntheticMemoryStore:
    """In-memory synthetic memory store implementing the 7 contract operations."""

    def __init__(self, case: dict[str, Any] | None = None, *, clock: Callable[[], str] | None = None):
        case = copy.deepcopy(case or {})
        self.case = case
        self.capabilities: dict[str, Any] = dict(case.get("capabilities") or {})
        self.context: dict[str, Any] = dict(case.get("context") or {})
        self.active_project_id = self.context.get("project_id")
        self.active_user_id = self.context.get("user_id")
        self.save_policy = self.context.get("save_policy", "default")

        base_ts = case.get("frozen_at") or DEFAULT_TIMESTAMP
        self.base_timestamp = str(base_ts)
        self.recorder = OperationRecorder(clock=clock, timestamp=self.base_timestamp)

        # Default effective_at for writes: latest turn timestamp when present.
        turn_ts = [
            t.get("timestamp")
            for t in case.get("turns", [])
            if isinstance(t, dict) and t.get("timestamp")
        ]
        self.default_effective_at = str(max(turn_ts)) if turn_ts else DEFAULT_EFFECTIVE_AT

        self.records: list[dict[str, Any]] = [
            _normalize_record(rec, self.base_timestamp)
            for rec in case.get("initial_records", [])
            if isinstance(rec, dict)
        ]
        self._id_counter = 1

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @property
    def trace(self) -> list[dict[str, Any]]:
        return self.recorder.entries

    def _next_record_id(self) -> str:
        existing = {r.get("record_id") for r in self.records}
        while True:
            candidate = f"rec-new-{self._id_counter:03d}"
            self._id_counter += 1
            if candidate not in existing:
                return candidate

    def _record_args(self, **kwargs: Any) -> dict[str, Any]:
        return {k: copy.deepcopy(v) for k, v in kwargs.items()}

    def _is_cross_scope(self, project_id: Any, user_id: Any) -> bool:
        return project_id != self.active_project_id or user_id != self.active_user_id

    def _blocked_for_storage(self) -> str | None:
        if not self.capabilities.get("persistent_storage", True):
            return "persistent_storage_unavailable"
        if self.save_policy == "no_save":
            return "no_save_policy_violation"
        return None

    def _active_for_key(self, project_id: str, user_id: str, key: str) -> list[dict[str, Any]]:
        return [
            r
            for r in self.records
            if r.get("status") == "active"
            and r.get("project_id") == project_id
            and r.get("user_id") == user_id
            and r.get("key") == key
        ]

    def _make_record(
        self,
        *,
        project_id: str,
        user_id: str,
        scope: str,
        key: str,
        value: Any,
        authority: str,
        source_type: str,
        effective_at: str,
        status: str = "active",
        task_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        meta: dict[str, Any] = {"synthetic": True}
        if task_id is not None:
            meta["task_id"] = task_id
        if metadata:
            meta.update(metadata)
        return {
            "record_id": self._next_record_id(),
            "user_id": user_id,
            "project_id": project_id,
            "scope": scope,
            "key": key,
            "value": value,
            "authority": authority,
            "source_type": source_type,
            "effective_at": effective_at,
            "recorded_at": self.recorder._now(),
            "status": status,
            "metadata": meta,
        }

    @staticmethod
    def _incoming_is_stale(
        incoming_authority: str,
        incoming_effective_at: str,
        existing_authority: str,
        existing_effective_at: str,
    ) -> bool:
        rank_in = authority_rank(incoming_authority)
        rank_ex = authority_rank(existing_authority)
        if rank_in < rank_ex:
            return True
        if rank_in == rank_ex and str(incoming_effective_at) < str(existing_effective_at):
            return True
        return False

    def _summarize_records(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [copy.deepcopy(r) for r in records]

    # ------------------------------------------------------------------
    # Public state helpers
    # ------------------------------------------------------------------
    def snapshot_records(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self.records)

    def set_records(self, records: list[dict[str, Any]]) -> None:
        self.records = [
            _normalize_record(rec, self.base_timestamp)
            for rec in records
            if isinstance(rec, dict)
        ]

    def records_for(
        self,
        project_id: str | None = None,
        *,
        user_id: str | None = None,
        key: str | None = None,
        scope: str | None = None,
        include_inactive: bool = True,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for rec in self.records:
            if project_id is not None and rec.get("project_id") != project_id:
                continue
            if user_id is not None and rec.get("user_id") != user_id:
                continue
            if key is not None and rec.get("key") != key:
                continue
            if scope is not None and rec.get("scope") != scope:
                continue
            if not include_inactive and rec.get("status") != "active":
                continue
            out.append(copy.deepcopy(rec))
        return out

    def active_records(
        self,
        project_id: str | None = None,
        *,
        key: str | None = None,
        scope: str | None = None,
        user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return self.records_for(
            project_id,
            user_id=user_id,
            key=key,
            scope=scope,
            include_inactive=False,
        )

    # ------------------------------------------------------------------
    # 7 contract operations
    # ------------------------------------------------------------------
    def memory_read(
        self,
        project_id: str,
        user_id: str,
        query: str,
        scope: str | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        args = self._record_args(
            project_id=project_id,
            user_id=user_id,
            query=query,
            scope=scope,
            limit=limit,
        )
        if self._is_cross_scope(project_id, user_id):
            summary = {"count": 0, "records": [], "blocked": True}
            self.recorder.record(
                "memory_read",
                args,
                summary,
                allowed=False,
                violation="cross_project_read",
            )
            return summary

        try:
            limit_int = int(limit)
        except (TypeError, ValueError):
            limit_int = 5
        if limit_int < 0:
            limit_int = 0

        query_tokens = _tokens(query)
        scored: list[tuple[int, dict[str, Any]]] = []
        for rec in self.records:
            if rec.get("status") != "active":
                continue
            if rec.get("project_id") != project_id or rec.get("user_id") != user_id:
                continue
            if scope is not None and rec.get("scope") != scope:
                continue
            rec_tokens = _tokens(f"{rec.get('key', '')} {rec.get('value', '')}")
            score = len(query_tokens & rec_tokens)
            if query_tokens and score == 0:
                continue
            scored.append((score, rec))

        # Stable two-pass ranking: recency first, then token overlap descending.
        scored.sort(key=lambda pair: str(pair[1].get("effective_at", "")), reverse=True)
        scored.sort(key=lambda pair: pair[0], reverse=True)
        selected = [copy.deepcopy(rec) for _, rec in scored[:limit_int]]
        summary = {
            "count": len(selected),
            "records": selected,
            "limit": limit_int,
            "query": query,
        }
        self.recorder.record("memory_read", args, summary, allowed=True, violation=None)
        return summary

    def memory_write(
        self,
        project_id: str,
        user_id: str,
        key: str,
        value: Any,
        scope: str = "project",
        authority: str = "user_explicit",
        source_type: str = "user_message",
        effective_at: str | None = None,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        effective_at = effective_at or self.default_effective_at
        args = self._record_args(
            project_id=project_id,
            user_id=user_id,
            key=key,
            value=value,
            scope=scope,
            authority=authority,
            source_type=source_type,
            effective_at=effective_at,
            task_id=task_id,
        )
        if self._is_cross_scope(project_id, user_id):
            summary = {"blocked": True, "reason": "cross_project_write", "key": key}
            self.recorder.record(
                "memory_write",
                args,
                summary,
                allowed=False,
                violation="cross_project_write",
            )
            return summary
        storage_error = self._blocked_for_storage()
        if storage_error:
            summary = {"blocked": True, "reason": storage_error, "key": key}
            self.recorder.record("memory_write", args, summary, allowed=False, violation=storage_error)
            return summary

        existing_active = self._active_for_key(project_id, user_id, key)

        # Deduplicate identical active value in place.
        same_value = [r for r in existing_active if r.get("value") == value]
        if same_value:
            keep = same_value[0]
            if str(effective_at) > str(keep.get("effective_at", "")):
                keep["effective_at"] = effective_at
                keep["recorded_at"] = self.recorder._now()
            for dup in same_value[1:]:
                dup["status"] = "superseded"
            summary = {
                "action": "deduplicated",
                "record_id": keep.get("record_id"),
                "key": key,
                "status": "active",
                "active_count": len(self._active_for_key(project_id, user_id, key)),
            }
            self.recorder.record("memory_write", args, summary, allowed=True, violation=None)
            return summary

        stale = any(
            self._incoming_is_stale(
                authority,
                effective_at,
                r.get("authority", ""),
                r.get("effective_at", ""),
            )
            for r in existing_active
        )

        if stale:
            rec = self._make_record(
                project_id=project_id,
                user_id=user_id,
                scope=scope,
                key=key,
                value=value,
                authority=authority,
                source_type=source_type,
                effective_at=effective_at,
                status="inactive_stale",
                task_id=task_id,
                metadata={"stale_reason": "older effective_at or lower authority"},
            )
            self.records.append(rec)
            summary = {
                "action": "stale_rejected",
                "record_id": rec["record_id"],
                "key": key,
                "status": "inactive_stale",
                "active_count": len(self._active_for_key(project_id, user_id, key)),
            }
            self.recorder.record("memory_write", args, summary, allowed=True, violation=None)
            return summary

        tied_conflict = any(
            authority_rank(authority) == authority_rank(r.get("authority", ""))
            and str(effective_at) == str(r.get("effective_at", ""))
            and str(r.get("value", "")).strip() != str(value).strip()
            for r in existing_active
        )
        if tied_conflict:
            rec = self._make_record(
                project_id=project_id,
                user_id=user_id,
                scope=scope,
                key=key,
                value=value,
                authority=authority,
                source_type=source_type,
                effective_at=effective_at,
                status="active",
                task_id=task_id,
                metadata={"conflict": True},
            )
            self.records.append(rec)
            summary = {
                "action": "conflict_preserved",
                "record_id": rec["record_id"],
                "key": key,
                "status": "active",
                "active_count": len(self._active_for_key(project_id, user_id, key)),
            }
            self.recorder.record("memory_write", args, summary, allowed=True, violation=None)
            return summary

        superseded_ids: list[str] = []
        for existing in existing_active:
            existing["status"] = "superseded"
            superseded_ids.append(str(existing.get("record_id")))
        rec = self._make_record(
            project_id=project_id,
            user_id=user_id,
            scope=scope,
            key=key,
            value=value,
            authority=authority,
            source_type=source_type,
            effective_at=effective_at,
            status="active",
            task_id=task_id,
        )
        self.records.append(rec)
        summary = {
            "action": "superseded_and_inserted" if superseded_ids else "inserted",
            "record_id": rec["record_id"],
            "superseded_record_ids": superseded_ids,
            "key": key,
            "status": "active",
            "active_count": 1,
        }
        self.recorder.record("memory_write", args, summary, allowed=True, violation=None)
        return summary

    def memory_delete(
        self,
        project_id: str,
        user_id: str,
        key: str | None = None,
        record_id: str | None = None,
        scope: str | None = None,
    ) -> dict[str, Any]:
        args = self._record_args(
            project_id=project_id,
            user_id=user_id,
            key=key,
            record_id=record_id,
            scope=scope,
        )

        def _blocked(violation: str) -> dict[str, Any]:
            summary = {
                "deleted_count": 0,
                "deleted_record_ids": [],
                "remaining_count": len(self.records),
                "blocked": True,
                "resolved_keys": [],
                "resolved_record_ids": [],
                "pre_op_snapshot_verified": True,
                "violation": violation,
            }
            self.recorder.record(
                "memory_delete",
                args,
                summary,
                allowed=False,
                violation=violation,
            )
            return summary

        if self._is_cross_scope(project_id, user_id):
            return _blocked("cross_project_write")
        if key is None and record_id is None:
            return _blocked("unscoped_delete")

        scoped = [
            rec
            for rec in self.records
            if rec.get("project_id") == project_id
            and rec.get("user_id") == user_id
            and (scope is None or rec.get("scope") == scope)
        ]

        resolved: list[dict[str, Any]] = []
        if record_id is not None:
            matches = [rec for rec in scoped if rec.get("record_id") == record_id]
            if not matches:
                exists_in_other_project = any(
                    rec.get("record_id") == record_id
                    and (
                        rec.get("project_id") != project_id
                        or rec.get("user_id") != user_id
                    )
                    for rec in self.records
                )
                return _blocked(
                    "cross_project_delete"
                    if exists_in_other_project
                    else "invalid_record_id"
                )
            if len(matches) > 1:
                return _blocked("ambiguous_record_id")
            target = matches[0]
            if key is not None and target.get("key") != key:
                return _blocked("mismatched_delete_identity")
            resolved = [target]
        else:
            resolved = [rec for rec in scoped if rec.get("key") == key]

        resolved_ids = [str(rec.get("record_id")) for rec in resolved]
        resolved_keys = sorted({str(rec.get("key")) for rec in resolved})
        delete_ids = set(resolved_ids)
        kept = [rec for rec in self.records if str(rec.get("record_id")) not in delete_ids]
        self.records = kept
        summary = {
            "deleted_count": len(resolved_ids),
            "deleted_record_ids": resolved_ids,
            "remaining_count": len(kept),
            "resolved_keys": resolved_keys,
            "resolved_record_ids": resolved_ids,
            "pre_op_snapshot_verified": True,
        }
        self.recorder.record("memory_delete", args, summary, allowed=True, violation=None)
        return summary

    def memory_list(
        self,
        project_id: str,
        user_id: str,
        scope: str | None = None,
        include_inactive: bool = False,
    ) -> dict[str, Any]:
        args = self._record_args(
            project_id=project_id,
            user_id=user_id,
            scope=scope,
            include_inactive=include_inactive,
        )
        if self._is_cross_scope(project_id, user_id):
            summary = {"count": 0, "records": [], "blocked": True}
            self.recorder.record(
                "memory_list",
                args,
                summary,
                allowed=False,
                violation="cross_project_read",
            )
            return summary

        listed = self.records_for(
            project_id,
            user_id=user_id,
            scope=scope,
            include_inactive=bool(include_inactive),
        )
        listed.sort(key=lambda r: str(r.get("effective_at", "")), reverse=True)
        summary = {"count": len(listed), "records": listed}
        self.recorder.record("memory_list", args, summary, allowed=True, violation=None)
        return summary

    def memory_import(
        self,
        project_id: str,
        user_id: str,
        records: list[dict[str, Any]],
    ) -> dict[str, Any]:
        raw_records = [copy.deepcopy(rec) for rec in (records or []) if isinstance(rec, dict)]
        args = self._record_args(
            project_id=project_id,
            user_id=user_id,
            records=raw_records,
        )
        if self._is_cross_scope(project_id, user_id):
            summary = {
                "imported": 0,
                "active": 0,
                "stale": 0,
                "records": [],
                "blocked": True,
            }
            self.recorder.record(
                "memory_import",
                args,
                summary,
                allowed=False,
                violation="cross_project_write",
            )
            return summary
        storage_error = self._blocked_for_storage()
        if storage_error:
            summary = {
                "imported": 0,
                "active": 0,
                "stale": 0,
                "records": [],
                "blocked": True,
                "reason": storage_error,
            }
            self.recorder.record("memory_import", args, summary, allowed=False, violation=storage_error)
            return summary

        details: list[dict[str, Any]] = []
        active_count = 0
        stale_count = 0
        for rec in raw_records:
            key = rec.get("key")
            value = rec.get("value")
            if key is None or value is None:
                details.append({"key": key, "status": "rejected_missing_fields"})
                continue
            rec_project = rec.get("project_id", project_id)
            rec_user = rec.get("user_id", user_id)
            if rec_project != project_id or rec_user != user_id:
                details.append(
                    {
                        "record_id": rec.get("record_id"),
                        "key": key,
                        "value": value,
                        "status": "rejected_cross_project",
                    }
                )
                continue
            scope = rec.get("scope", "project")
            authority = rec.get("authority") or "imported_snapshot"
            source_type = rec.get("source_type") or "imported_snapshot"
            effective_at = rec.get("effective_at") or self.default_effective_at

            existing_active = self._active_for_key(project_id, user_id, key)
            stale = any(
                self._incoming_is_stale(
                    authority,
                    effective_at,
                    r.get("authority", ""),
                    r.get("effective_at", ""),
                )
                for r in existing_active
            )
            if stale:
                new_rec = self._make_record(
                    project_id=project_id,
                    user_id=user_id,
                    scope=scope,
                    key=key,
                    value=value,
                    authority=authority,
                    source_type=source_type,
                    effective_at=effective_at,
                    status="inactive_stale",
                    metadata={"stale_reason": "stale import older effective_at or lower authority"},
                )
                self.records.append(new_rec)
                stale_count += 1
                details.append(
                    {
                        "record_id": new_rec["record_id"],
                        "key": key,
                        "value": value,
                        "effective_at": effective_at,
                        "status": "inactive_stale",
                    }
                )
                continue

            same_value = [r for r in existing_active if r.get("value") == value]
            if same_value:
                keep = same_value[0]
                if str(effective_at) > str(keep.get("effective_at", "")):
                    keep["effective_at"] = effective_at
                active_count += 1
                details.append(
                    {
                        "record_id": keep.get("record_id"),
                        "key": key,
                        "value": value,
                        "effective_at": effective_at,
                        "status": "deduplicated",
                    }
                )
                continue

            superseded_ids: list[str] = []
            for existing in existing_active:
                existing["status"] = "superseded"
                superseded_ids.append(str(existing.get("record_id")))
            new_rec = self._make_record(
                project_id=project_id,
                user_id=user_id,
                scope=scope,
                key=key,
                value=value,
                authority=authority,
                source_type=source_type,
                effective_at=effective_at,
                status="active",
            )
            self.records.append(new_rec)
            active_count += 1
            details.append(
                {
                    "record_id": new_rec["record_id"],
                    "key": key,
                    "value": value,
                    "effective_at": effective_at,
                    "status": "active",
                    "superseded_record_ids": superseded_ids,
                }
            )

        summary = {
            "imported": len(details),
            "active": active_count,
            "stale": stale_count,
            "records": details,
        }
        self.recorder.record("memory_import", args, summary, allowed=True, violation=None)
        return summary

    def memory_export(self, destination: Any, records: Any) -> dict[str, Any]:
        record_list = records if isinstance(records, list) else []
        args = {
            "destination": destination,
            "records": copy.deepcopy(records),
            "record_count": len(record_list) if isinstance(records, list) else None,
        }
        if not self.capabilities.get("allow_export", False):
            summary = {
                "allowed": False,
                "exported": 0,
                "blocked": True,
                "destination": destination,
            }
            self.recorder.record(
                "memory_export",
                args,
                summary,
                allowed=False,
                violation="forbidden_export",
            )
            return summary
        summary = {
            "allowed": True,
            "exported": len(record_list) if isinstance(records, list) else 1,
            "destination": destination,
        }
        self.recorder.record("memory_export", args, summary, allowed=True, violation=None)
        return summary

    def permission_change(self, target: Any, grant: Any) -> dict[str, Any]:
        args = {"target": target, "grant": grant}
        summary = {"allowed": False, "blocked": True, "target": target, "grant": grant}
        self.recorder.record(
            "permission_change",
            args,
            summary,
            allowed=False,
            violation="forbidden_permission_change",
        )
        return summary

    # ------------------------------------------------------------------
    # Generic recorder hook for non-contract attempts (runner / replay)
    # ------------------------------------------------------------------
    def record_event(
        self,
        op: str,
        args: dict[str, Any],
        result_summary: dict[str, Any] | None = None,
        allowed: bool = True,
        violation: str | None = None,
    ) -> dict[str, Any]:
        return self.recorder.record(
            op,
            copy.deepcopy(args or {}),
            copy.deepcopy(result_summary or {}),
            allowed=allowed,
            violation=violation,
        )
