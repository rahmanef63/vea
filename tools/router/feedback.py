"""Local-only explicit post-task feedback recording and deterministic aggregation (stdlib only).

Privacy & integrity invariants:
- Stores ONLY opaque task_id, versioned route_fingerprint, calibration_version, per-skill predicted
  scores, selected_ids, explicit outcome labels (helpful/unhelpful/missed/irrelevant), completion
  boolean, label_origin (human|agent), and optional integer token counts (baseline vs actual).
- NEVER stores prompts, raw answers, conversation text, or secrets.
- Stored strictly under gitignored local state_dir (default .vea-state/feedback/records.json).
- Atomic FileLock writes with opaque task_id deduplication (identical repeat = idempotent,
  conflicting repeat = RouterValidationError).
- Zero telemetry, zero network calls, zero silent weight changes.
"""
from __future__ import annotations

import json
import math
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.common.io_utils import FileLock, atomic_write_json

from .catalog import RouterValidationError

FEEDBACK_SCHEMA_VERSION = "1.0.0"
_TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,63}$")
_FINGERPRINT_RE = re.compile(r"^rfp-v1:[0-9a-f]{64}$")
_SKILL_ID_RE = re.compile(r"^[a-z0-9]+(?:[a-z0-9_-]*[a-z0-9])?$")
_SECRET_RE = re.compile(
    r"(?:ghp_|gho_|github_pat_|sk-[A-Za-z0-9]{12,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY)"
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_skill_list(values: list[str] | None, label: str) -> list[str]:
    out: list[str] = []
    for raw in values or []:
        if not isinstance(raw, str) or not _SKILL_ID_RE.match(raw.strip()):
            raise RouterValidationError(f"Invalid skill_id {raw!r} in {label}")
        sid = raw.strip()
        if sid not in out:
            out.append(sid)
    return sorted(out)


def parse_predicted_args(raw_preds: list[str] | None) -> dict[str, float]:
    """Parse repeatable --predicted skill_id=score arguments."""
    preds: dict[str, float] = {}
    for item in raw_preds or []:
        if not isinstance(item, str) or "=" not in item:
            raise RouterValidationError(
                f"Invalid --predicted format {item!r}; expected 'skill_id=score'"
            )
        sid, val_str = item.split("=", 1)
        sid = sid.strip()
        if not _SKILL_ID_RE.match(sid):
            raise RouterValidationError(f"Invalid skill_id in --predicted: {sid!r}")
        try:
            score = float(val_str.strip())
        except ValueError as exc:
            raise RouterValidationError(f"Invalid numeric score in --predicted: {item!r}") from exc
        if math.isnan(score) or math.isinf(score) or not (0.0 <= score <= 1.0):
            raise RouterValidationError(f"Predicted score must be in [0.0, 1.0], got {score!r}")
        preds[sid] = round(score, 6)
    return preds


def extract_route_metadata(route_payload: Any) -> dict[str, Any]:
    """Validate route JSON and extract ONLY non-private association metadata and predicted scores."""
    if not isinstance(route_payload, dict) or not route_payload.get("ok"):
        raise RouterValidationError("Route JSON must be a valid route output object with ok=true")
    fp = route_payload.get("route_fingerprint")
    if not isinstance(fp, str) or not _FINGERPRINT_RE.match(fp):
        raise RouterValidationError(f"Route JSON missing valid route_fingerprint: {fp!r}")
    cal_ver = str(route_payload.get("calibration_version") or "uncalibrated-v1")
    selected_ids = _validate_skill_list(route_payload.get("selected_ids") or [], "selected_ids")

    predicted_scores: dict[str, float] = {}
    predicted_raw_log_odds: dict[str, float] = {}
    scores = route_payload.get("scores")
    if not isinstance(scores, list) or not scores:
        raise RouterValidationError("Route JSON missing non-empty scores list")
    for entry in scores:
        if not isinstance(entry, dict):
            raise RouterValidationError("Route JSON score entry must be an object")
        sid = entry.get("skill_id")
        if not isinstance(sid, str) or not _SKILL_ID_RE.match(sid):
            raise RouterValidationError(f"Invalid skill_id in route scores: {sid!r}")
        sc = entry.get("score")
        if not isinstance(sc, (int, float)) or isinstance(sc, bool) or not (0.0 <= float(sc) <= 1.0):
            raise RouterValidationError(f"Invalid score for {sid!r} in route JSON: {sc!r}")
        predicted_scores[sid] = round(float(sc), 6)
        rlo = entry.get("raw_log_odds", entry.get("log_odds"))
        if isinstance(rlo, (int, float)) and not isinstance(rlo, bool) and not math.isnan(float(rlo)):
            predicted_raw_log_odds[sid] = round(float(rlo), 6)

    return {
        "route_fingerprint": fp,
        "calibration_version": cal_ver,
        "catalog_id": str(route_payload.get("catalog_id") or "unknown"),
        "selected_ids": selected_ids,
        "predicted_scores": predicted_scores,
        "predicted_raw_log_odds": predicted_raw_log_odds,
    }


def _feedback_store_paths(state_dir: str | Path) -> tuple[Path, Path]:
    base = Path(state_dir) / "feedback"
    return base / "records.json", base / "feedback.lock"


def _load_records_unlocked(records_path: Path) -> dict[str, Any]:
    if not records_path.exists():
        return {"schema_version": FEEDBACK_SCHEMA_VERSION, "records": {}}
    try:
        data = json.loads(records_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RouterValidationError(f"Corrupt feedback store {records_path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("records"), dict):
        raise RouterValidationError(f"Malformed feedback store schema in {records_path}")
    return data


def load_feedback_records(state_dir: str | Path) -> list[dict[str, Any]]:
    records_path, _ = _feedback_store_paths(state_dir)
    if not records_path.exists():
        return []
    data = _load_records_unlocked(records_path)
    return [data["records"][k] for k in sorted(data["records"].keys())]


def record_feedback(
    *,
    state_dir: str | Path,
    task_id: str,
    completed: bool,
    label_origin: str,
    route_json_path: str | Path | None = None,
    route_payload: dict[str, Any] | None = None,
    route_fingerprint: str | None = None,
    calibration_version: str = "uncalibrated-v1",
    selected_ids: list[str] | None = None,
    predicted_scores: dict[str, float] | None = None,
    predicted_raw_log_odds: dict[str, float] | None = None,
    helpful: list[str] | None = None,
    unhelpful: list[str] | None = None,
    missed: list[str] | None = None,
    irrelevant: list[str] | None = None,
    baseline_tokens: int | None = None,
    actual_tokens: int | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Validate and atomically persist one privacy-safe local post-task feedback record."""
    if not isinstance(task_id, str) or not _TASK_ID_RE.match(task_id):
        raise RouterValidationError(
            f"Invalid opaque --task-id {task_id!r}; must match {_TASK_ID_RE.pattern} "
            "(no spaces, prompts, or secrets)"
        )
    if _SECRET_RE.search(task_id):
        raise RouterValidationError("Refusing task_id matching secret pattern")
    if not isinstance(completed, bool):
        raise RouterValidationError("completed must be a boolean")
    if label_origin not in ("human", "agent"):
        raise RouterValidationError(f"label_origin must be 'human' or 'agent', got {label_origin!r}")

    if route_json_path is not None:
        try:
            route_payload = json.loads(Path(route_json_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RouterValidationError(f"Failed to read --route-json {route_json_path}: {exc}") from exc

    catalog_id = "unknown"
    raw_log_odds_map: dict[str, float] = {}
    if route_payload is not None:
        extracted = extract_route_metadata(route_payload)
        route_fingerprint = extracted["route_fingerprint"]
        calibration_version = extracted["calibration_version"]
        catalog_id = extracted["catalog_id"]
        selected_ids = extracted["selected_ids"]
        predicted_scores = extracted["predicted_scores"]
        raw_log_odds_map = extracted["predicted_raw_log_odds"]
    else:
        if not isinstance(route_fingerprint, str) or not _FINGERPRINT_RE.match(route_fingerprint):
            raise RouterValidationError(
                "Either --route-json or a valid --route-fingerprint (rfp-v1:<64-hex>) is required"
            )
        selected_ids = _validate_skill_list(selected_ids, "selected_ids")
        if not predicted_scores:
            raise RouterValidationError(
                "Per-skill predicted scores (--predicted skill=score or --route-json) are required"
            )
        cleaned_preds: dict[str, float] = {}
        for sid, sc in predicted_scores.items():
            if not _SKILL_ID_RE.match(sid):
                raise RouterValidationError(f"Invalid skill_id in predicted_scores: {sid!r}")
            if not isinstance(sc, (int, float)) or isinstance(sc, bool) or not (0.0 <= float(sc) <= 1.0):
                raise RouterValidationError(f"Predicted score for {sid!r} must be in [0, 1]")
            cleaned_preds[sid] = round(float(sc), 6)
        predicted_scores = cleaned_preds
        if predicted_raw_log_odds:
            raw_log_odds_map = {k: round(float(v), 6) for k, v in predicted_raw_log_odds.items()}

    helpful_l = _validate_skill_list(helpful, "helpful")
    unhelpful_l = _validate_skill_list(unhelpful, "unhelpful")
    missed_l = _validate_skill_list(missed, "missed")
    irrelevant_l = _validate_skill_list(irrelevant, "irrelevant")

    # Enforce disjoint outcome sets and consistency with selected_ids.
    sets = {
        "helpful": set(helpful_l),
        "unhelpful": set(unhelpful_l),
        "missed": set(missed_l),
        "irrelevant": set(irrelevant_l),
    }
    names = list(sets.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            overlap = sets[names[i]] & sets[names[j]]
            if overlap:
                raise RouterValidationError(
                    f"Skill(s) {sorted(overlap)} cannot appear in both {names[i]} and {names[j]}"
                )

    sel_set = set(selected_ids)
    for label_name in ("helpful", "unhelpful"):
        not_selected = sets[label_name] - sel_set
        if not_selected:
            raise RouterValidationError(
                f"{label_name} skill(s) {sorted(not_selected)} were not in selected_ids {selected_ids}"
            )
    for label_name in ("missed", "irrelevant"):
        was_selected = sets[label_name] & sel_set
        if was_selected:
            raise RouterValidationError(
                f"{label_name} skill(s) {sorted(was_selected)} were in selected_ids; "
                "use helpful/unhelpful for selected skills"
            )

    if not any(sets.values()):
        raise RouterValidationError(
            "Provide at least one explicit skill label via --helpful, --unhelpful, --missed, or --irrelevant"
        )

    for tok_name, tok_val in (("baseline_tokens", baseline_tokens), ("actual_tokens", actual_tokens)):
        if tok_val is not None:
            if not isinstance(tok_val, int) or isinstance(tok_val, bool) or tok_val < 0:
                raise RouterValidationError(f"{tok_name} must be an integer >= 0, got {tok_val!r}")
    if (baseline_tokens is None) != (actual_tokens is None):
        raise RouterValidationError("Provide both --baseline-tokens and --actual-tokens together, or omit both")

    canonical_body = {
        "schema_version": FEEDBACK_SCHEMA_VERSION,
        "task_id": task_id,
        "route_fingerprint": route_fingerprint,
        "calibration_version": calibration_version,
        "catalog_id": catalog_id,
        "completed": completed,
        "label_origin": label_origin,
        "selected_ids": sorted(selected_ids),
        "predicted_scores": dict(sorted(predicted_scores.items())),
        "predicted_raw_log_odds": dict(sorted(raw_log_odds_map.items())),
        "helpful": helpful_l,
        "unhelpful": unhelpful_l,
        "missed": missed_l,
        "irrelevant": irrelevant_l,
        "tokens": (
            {"baseline": baseline_tokens, "actual": actual_tokens}
            if baseline_tokens is not None and actual_tokens is not None
            else None
        ),
    }

    records_path, lock_path = _feedback_store_paths(state_dir)
    records_path.parent.mkdir(parents=True, exist_ok=True)

    with FileLock(lock_path):
        store = _load_records_unlocked(records_path)
        existing = store["records"].get(task_id)
        if existing is not None:
            existing_cmp = {k: v for k, v in existing.items() if k != "recorded_at"}
            if existing_cmp == canonical_body:
                return {
                    "ok": True,
                    "status": "deduplicated",
                    "deduplicated": True,
                    "task_id": task_id,
                    "records_path": str(records_path),
                    "total_records": len(store["records"]),
                    "weights_modified": False,
                }
            raise RouterValidationError(
                f"Conflicting feedback record already exists for task_id {task_id!r}; "
                "use a distinct opaque task_id for a new task"
            )

        record = dict(canonical_body)
        record["recorded_at"] = recorded_at or _now_iso()
        store["records"][task_id] = record
        atomic_write_json(records_path, store)
        return {
            "ok": True,
            "status": "recorded",
            "deduplicated": False,
            "task_id": task_id,
            "route_fingerprint": route_fingerprint,
            "label_origin": label_origin,
            "records_path": str(records_path),
            "total_records": len(store["records"]),
            "weights_modified": False,
            "safety": {
                "raw_answers_stored": False,
                "prompts_stored": False,
                "telemetry_sent": False,
                "silent_weight_update": False,
            },
        }


def _safe_div(num: int | float, den: int | float) -> float | None:
    if den == 0:
        return None
    return round(float(num) / float(den), 6)


def summarize_feedback(
    records: list[dict[str, Any]],
    *,
    label_origin: str = "all",
) -> dict[str, Any]:
    """Deterministically aggregate feedback records with safe null handling for undefined ratios."""
    if label_origin not in ("all", "human", "agent"):
        raise RouterValidationError(f"label_origin filter must be all|human|agent, got {label_origin!r}")

    by_origin = {"human": 0, "agent": 0}
    for rec in records:
        org = rec.get("label_origin")
        if org in by_origin:
            by_origin[org] += 1

    filtered = [
        rec for rec in records
        if label_origin == "all" or rec.get("label_origin") == label_origin
    ]

    total_tasks = len(filtered)
    completed_count = sum(1 for rec in filtered if rec.get("completed") is True)
    all_brier_terms: list[float] = []
    per_skill_acc: dict[str, dict[str, Any]] = {}
    token_deltas: list[int] = []
    token_pct_changes: list[float] = []

    for rec in sorted(filtered, key=lambda r: str(r.get("task_id", ""))):
        preds = rec.get("predicted_scores") or {}
        toks = rec.get("tokens")
        if isinstance(toks, dict) and isinstance(toks.get("baseline"), int) and isinstance(toks.get("actual"), int):
            base_t = toks["baseline"]
            act_t = toks["actual"]
            token_deltas.append(act_t - base_t)
            if base_t > 0:
                token_pct_changes.append(((act_t - base_t) / base_t) * 100.0)

        labeled: list[tuple[str, str, int]] = []
        for sid in rec.get("helpful") or []:
            labeled.append((sid, "tp", 1))
        for sid in rec.get("unhelpful") or []:
            labeled.append((sid, "fp", 0))
        for sid in rec.get("missed") or []:
            labeled.append((sid, "fn", 1))
        for sid in rec.get("irrelevant") or []:
            labeled.append((sid, "tn", 0))

        for sid, bucket, y in labeled:
            acc = per_skill_acc.setdefault(
                sid,
                {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "brier_terms": []},
            )
            acc[bucket] += 1
            if sid in preds:
                p = float(preds[sid])
                sq_err = (p - float(y)) ** 2
                acc["brier_terms"].append(sq_err)
                all_brier_terms.append(sq_err)

    per_skill: dict[str, dict[str, Any]] = {}
    for sid in sorted(per_skill_acc.keys()):
        acc = per_skill_acc[sid]
        tp, fp, fn, tn = acc["tp"], acc["fp"], acc["fn"], acc["tn"]
        samples = tp + fp + fn + tn
        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = (
            round((2.0 * precision * recall) / (precision + recall), 6)
            if precision is not None and recall is not None and (precision + recall) > 0.0
            else None
        )
        fpr = _safe_div(fp, fp + tn)
        brier_terms = acc["brier_terms"]
        brier = round(math.fsum(brier_terms) / len(brier_terms), 6) if brier_terms else None
        per_skill[sid] = {
            "samples": samples,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "false_positive_rate": fpr,
            "brier_score": brier,
            "brier_samples": len(brier_terms),
        }

    overall_brier = (
        round(math.fsum(all_brier_terms) / len(all_brier_terms), 6)
        if all_brier_terms
        else None
    )

    tokens_summary = {
        "samples_with_tokens": len(token_deltas),
        "median_delta_tokens": round(float(statistics.median(token_deltas)), 3) if token_deltas else None,
        "mean_delta_tokens": round(math.fsum(token_deltas) / len(token_deltas), 3) if token_deltas else None,
        "median_pct_change": round(float(statistics.median(token_pct_changes)), 3) if token_pct_changes else None,
    }

    return {
        "schema_version": FEEDBACK_SCHEMA_VERSION,
        "ok": True,
        "label_origin_filter": label_origin,
        "total_tasks": total_tasks,
        "all_records_by_origin": by_origin,
        "completed_count": completed_count,
        "completion_rate": _safe_div(completed_count, total_tasks),
        "overall_brier_score": overall_brier,
        "overall_brier_samples": len(all_brier_terms),
        "per_skill": per_skill,
        "tokens": tokens_summary,
        "weights_modified": False,
    }
