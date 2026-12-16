"""Versioned, strictly opt-in deterministic calibration from explicit human labels only (stdlib only).

Safety & scientific invariants:
- Uses ONLY records where label_origin == "human" (agent labels are excluded and reported).
- Enforces minimum sample and minimum held-out sample requirements per skill.
- Deterministic stratified train/holdout split keyed by SHA-256(task_id::skill_id).
- Tunes ONLY on the train split via L2-regularized grid search in log-odds space (keeping
  original metadata priors and likelihoods transparent and untouched).
- Evaluates strictly on the held-out split; rejects calibration if held-out Brier fails to
  improve by min_brier_improvement or if held-out false positives increase or recall regresses.
- Stores versioned calibration artifacts atomically under <state_dir>/calibrations/ with
  verified rollback to prior version or uncalibrated-v1.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.common.io_utils import FileLock, atomic_write_json

from .catalog import RouterValidationError
from .engine import UNCALIBRATED_VERSION

CALIBRATION_SCHEMA_VERSION = "1.0.0"
_EPS_PROB = 1e-6


def _sigmoid(x: float) -> float:
    if x >= 0.0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _logit(p: float) -> float:
    clamped = min(1.0 - _EPS_PROB, max(_EPS_PROB, float(p)))
    return math.log(clamped / (1.0 - clamped))


def _cal_dir(state_dir: str | Path) -> Path:
    return Path(state_dir) / "calibrations"


def _extract_human_skill_examples(
    records: list[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], int, int]:
    """Extract per-skill (log_odds, raw_p, y) pairs strictly from explicit human labels."""
    by_skill: dict[str, list[dict[str, Any]]] = {}
    human_records = 0
    agent_records_excluded = 0

    for rec in sorted(records, key=lambda r: str(r.get("task_id", ""))):
        if rec.get("label_origin") != "human":
            agent_records_excluded += 1
            continue
        human_records += 1
        preds = rec.get("predicted_scores") or {}
        raw_los = rec.get("predicted_raw_log_odds") or {}
        tid = str(rec["task_id"])

        labeled: list[tuple[str, int]] = []
        for sid in rec.get("helpful") or []:
            labeled.append((sid, 1))
        for sid in rec.get("missed") or []:
            labeled.append((sid, 1))
        for sid in rec.get("unhelpful") or []:
            labeled.append((sid, 0))
        for sid in rec.get("irrelevant") or []:
            labeled.append((sid, 0))

        for sid, y in labeled:
            if sid not in preds:
                continue
            raw_p = float(preds[sid])
            lo = float(raw_los[sid]) if sid in raw_los else _logit(raw_p)
            by_skill.setdefault(sid, []).append(
                {"task_id": tid, "raw_p": raw_p, "raw_log_odds": lo, "y": y}
            )
    return by_skill, human_records, agent_records_excluded


def _deterministic_stratified_split(
    skill_id: str,
    examples: list[dict[str, Any]],
    holdout_fraction: float = 0.30,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministic stratified split keyed by SHA-256(task_id::skill_id) — never tunes on holdout."""
    pos = sorted(
        [e for e in examples if e["y"] == 1],
        key=lambda e: hashlib.sha256(f"{e['task_id']}::{skill_id}".encode("utf-8")).hexdigest(),
    )
    neg = sorted(
        [e for e in examples if e["y"] == 0],
        key=lambda e: hashlib.sha256(f"{e['task_id']}::{skill_id}".encode("utf-8")).hexdigest(),
    )

    train: list[dict[str, Any]] = []
    holdout: list[dict[str, Any]] = []
    for bucket in (pos, neg):
        if not bucket:
            continue
        n_hold = max(1, int(round(len(bucket) * holdout_fraction))) if len(bucket) >= 2 else 0
        holdout.extend(bucket[:n_hold])
        train.extend(bucket[n_hold:])
    return train, holdout


def _eval_slice(
    examples: list[dict[str, Any]],
    *,
    scale: float,
    bias: float,
    threshold: float,
) -> dict[str, Any]:
    briers: list[float] = []
    tp = fp = fn = tn = 0
    for e in examples:
        p = _sigmoid(scale * e["raw_log_odds"] + bias)
        y = e["y"]
        briers.append((p - float(y)) ** 2)
        pred = p + 1e-12 >= threshold
        if pred and y == 1:
            tp += 1
        elif pred and y == 0:
            fp += 1
        elif not pred and y == 1:
            fn += 1
        else:
            tn += 1
    n = len(examples)
    brier = round(math.fsum(briers) / n, 6) if n else None
    precision = round(tp / (tp + fp), 6) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 6) if (tp + fn) > 0 else None
    return {
        "n": n,
        "brier": brier,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
    }


def _fit_skill_platt_grid(
    train_examples: list[dict[str, Any]],
    *,
    smoothing_lambda: float = 0.015,
) -> tuple[float, float]:
    """Deterministic L2-regularized grid search in log-odds space on train split ONLY."""
    scales = [round(0.35 + 0.05 * i, 3) for i in range(19)]  # 0.35 .. 1.25
    biases = [round(-1.50 + 0.10 * i, 3) for i in range(31)]  # -1.50 .. +1.50
    best_obj = float("inf")
    best_pair = (1.0, 0.0)
    n = len(train_examples)
    if n == 0:
        return best_pair

    for s in scales:
        for b in biases:
            sq_err = math.fsum(
                (_sigmoid(s * e["raw_log_odds"] + b) - float(e["y"])) ** 2
                for e in train_examples
            )
            reg = smoothing_lambda * ((s - 1.0) ** 2 + (b ** 2))
            obj = (sq_err / n) + reg
            if obj < best_obj - 1e-12:
                best_obj = obj
                best_pair = (s, b)
    return best_pair


def fit_and_validate_calibration(
    records: list[dict[str, Any]],
    *,
    state_dir: str | Path | None = None,
    select_threshold: float = 0.65,
    min_human_samples_per_skill: int = 12,
    min_holdout_samples_per_skill: int = 4,
    min_brier_improvement: float = 0.005,
    smoothing_lambda: float = 0.015,
    version_label: str | None = None,
    save: bool = False,
) -> dict[str, Any]:
    """Fit opt-in calibration from human labels, validate on holdout, and reject bad/small fits."""
    if min_human_samples_per_skill < 6:
        raise RouterValidationError("min_human_samples_per_skill must be >= 6")
    if min_holdout_samples_per_skill < 2:
        raise RouterValidationError("min_holdout_samples_per_skill must be >= 2")

    by_skill, human_records, agent_excluded = _extract_human_skill_examples(records)
    per_skill_reports: dict[str, dict[str, Any]] = {}
    accepted_skills: dict[str, dict[str, Any]] = {}
    rejection_reasons: list[str] = []

    if not by_skill:
        return {
            "schema_version": CALIBRATION_SCHEMA_VERSION,
            "ok": False,
            "status": "rejected_insufficient_data",
            "accepted": False,
            "human_records_used": human_records,
            "agent_records_excluded": agent_excluded,
            "reasons": ["No explicit human-labeled skill records available"],
            "per_skill": {},
            "activated": False,
        }

    for sid in sorted(by_skill.keys()):
        examples = by_skill[sid]
        pos_count = sum(1 for e in examples if e["y"] == 1)
        neg_count = sum(1 for e in examples if e["y"] == 0)
        if len(examples) < min_human_samples_per_skill:
            reason = f"{sid}: insufficient human samples ({len(examples)} < {min_human_samples_per_skill})"
            rejection_reasons.append(reason)
            per_skill_reports[sid] = {"status": "rejected_insufficient_data", "samples": len(examples), "reason": reason}
            continue
        if pos_count < 2 or neg_count < 2:
            reason = f"{sid}: requires at least 2 positive and 2 negative human labels (got +{pos_count}/-{neg_count})"
            rejection_reasons.append(reason)
            per_skill_reports[sid] = {"status": "rejected_insufficient_class_balance", "samples": len(examples), "reason": reason}
            continue

        train, holdout = _deterministic_stratified_split(sid, examples)
        if len(holdout) < min_holdout_samples_per_skill or len(train) < 4:
            reason = f"{sid}: holdout too small ({len(holdout)} < {min_holdout_samples_per_skill})"
            rejection_reasons.append(reason)
            per_skill_reports[sid] = {"status": "rejected_insufficient_holdout", "samples": len(examples), "reason": reason}
            continue

        scale, bias = _fit_skill_platt_grid(train, smoothing_lambda=smoothing_lambda)
        train_before = _eval_slice(train, scale=1.0, bias=0.0, threshold=select_threshold)
        train_after = _eval_slice(train, scale=scale, bias=bias, threshold=select_threshold)
        hold_before = _eval_slice(holdout, scale=1.0, bias=0.0, threshold=select_threshold)
        hold_after = _eval_slice(holdout, scale=scale, bias=bias, threshold=select_threshold)

        brier_delta = (
            round(hold_before["brier"] - hold_after["brier"], 6)
            if hold_before["brier"] is not None and hold_after["brier"] is not None
            else 0.0
        )
        fp_ok = hold_after["fp"] <= hold_before["fp"]
        recall_ok = (
            hold_before["recall"] is None
            or hold_after["recall"] is None
            or hold_after["recall"] >= hold_before["recall"] - 0.05
        )
        brier_ok = brier_delta >= min_brier_improvement

        if brier_ok and fp_ok and recall_ok:
            accepted_skills[sid] = {
                "scale": scale,
                "bias": bias,
                "smoothing_lambda": smoothing_lambda,
                "train_n": len(train),
                "holdout_n": len(holdout),
                "holdout_brier_before": hold_before["brier"],
                "holdout_brier_after": hold_after["brier"],
                "holdout_brier_improvement": brier_delta,
            }
            per_skill_reports[sid] = {
                "status": "accepted",
                "scale": scale,
                "bias": bias,
                "train_before": train_before,
                "train_after": train_after,
                "holdout_before": hold_before,
                "holdout_after": hold_after,
                "holdout_brier_improvement": brier_delta,
            }
        else:
            why = []
            if not brier_ok:
                why.append(f"holdout_brier_improvement {brier_delta:.6f} < {min_brier_improvement:.6f}")
            if not fp_ok:
                why.append(f"holdout_fp worsened ({hold_before['fp']} -> {hold_after['fp']})")
            if not recall_ok:
                why.append(f"holdout_recall regressed ({hold_before['recall']} -> {hold_after['recall']})")
            reason = f"{sid}: rejected on holdout ({'; '.join(why)})"
            rejection_reasons.append(reason)
            per_skill_reports[sid] = {
                "status": "rejected_holdout_regression",
                "candidate_scale": scale,
                "candidate_bias": bias,
                "holdout_before": hold_before,
                "holdout_after": hold_after,
                "holdout_brier_improvement": brier_delta,
                "reason": reason,
            }

    if not accepted_skills:
        return {
            "schema_version": CALIBRATION_SCHEMA_VERSION,
            "ok": False,
            "status": (
                "rejected_insufficient_data"
                if all("insufficient" in r.get("status", "") for r in per_skill_reports.values())
                else "rejected_holdout_check"
            ),
            "accepted": False,
            "human_records_used": human_records,
            "agent_records_excluded": agent_excluded,
            "reasons": rejection_reasons,
            "per_skill": per_skill_reports,
            "activated": False,
        }

    # Build deterministic content-hashed calibration version ID.
    digest = hashlib.sha256(
        json.dumps(accepted_skills, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:12]
    cal_version = version_label or f"cal-v1-{digest}"
    artifact = {
        "schema_version": CALIBRATION_SCHEMA_VERSION,
        "calibration_version": cal_version,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "label_origin_strict": "human_only",
        "human_records_used": human_records,
        "agent_records_excluded": agent_excluded,
        "select_threshold": select_threshold,
        "smoothing_lambda": smoothing_lambda,
        "skills": accepted_skills,
        "per_skill_evaluation": per_skill_reports,
    }

    artifact_path: str | None = None
    activated = False
    if save:
        if state_dir is None:
            raise RouterValidationError("state_dir is required when save=True")
        cdir = _cal_dir(state_dir)
        cdir.mkdir(parents=True, exist_ok=True)
        with FileLock(cdir / "calibration.lock"):
            art_file = cdir / f"{cal_version}.json"
            atomic_write_json(art_file, artifact)
            active_path = cdir / "active.json"
            history: list[str] = []
            prev_active: str | None = None
            if active_path.is_file():
                try:
                    cur = json.loads(active_path.read_text(encoding="utf-8"))
                    prev_active = cur.get("active_version")
                    history = list(cur.get("history") or [])
                except (OSError, json.JSONDecodeError):
                    prev_active = None
                    history = []
            if prev_active and prev_active != cal_version:
                history.append(prev_active)
            atomic_write_json(
                active_path,
                {
                    "schema_version": CALIBRATION_SCHEMA_VERSION,
                    "active_version": cal_version,
                    "active_path": str(art_file),
                    "history": history,
                    "updated_at": artifact["created_at"],
                },
            )
            artifact_path = str(art_file)
            activated = True

    return {
        "schema_version": CALIBRATION_SCHEMA_VERSION,
        "ok": True,
        "status": "accepted",
        "accepted": True,
        "calibration_version": cal_version,
        "artifact_path": artifact_path,
        "activated": activated,
        "human_records_used": human_records,
        "agent_records_excluded": agent_excluded,
        "accepted_skills": sorted(accepted_skills.keys()),
        "rejected_reasons": rejection_reasons,
        "per_skill": per_skill_reports,
        "artifact": artifact,
    }


def load_calibration_artifact(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise RouterValidationError(f"Calibration artifact not found: {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RouterValidationError(f"Failed to parse calibration artifact {p}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("skills"), dict):
        raise RouterValidationError(f"Invalid calibration artifact schema: {p}")
    for sid, params in data["skills"].items():
        if not isinstance(params, dict):
            raise RouterValidationError(f"Invalid calibration params for {sid!r}")
        for key in ("scale", "bias"):
            val = params.get(key)
            if not isinstance(val, (int, float)) or isinstance(val, bool) or math.isnan(float(val)):
                raise RouterValidationError(f"Invalid calibration {key} for {sid!r}: {val!r}")
    return data


def rollback_calibration(state_dir: str | Path) -> dict[str, Any]:
    """Roll back active opt-in calibration to prior version or uncalibrated-v1."""
    cdir = _cal_dir(state_dir)
    active_path = cdir / "active.json"
    if not active_path.is_file():
        return {
            "ok": True,
            "status": "already_uncalibrated",
            "active_version": UNCALIBRATED_VERSION,
            "rolled_back_from": None,
        }
    with FileLock(cdir / "calibration.lock"):
        cur = json.loads(active_path.read_text(encoding="utf-8"))
        prev = cur.get("active_version")
        history = list(cur.get("history") or [])
        if history:
            restored = history.pop()
            restored_path = cdir / f"{restored}.json"
            if not restored_path.is_file():
                restored = UNCALIBRATED_VERSION
                restored_path_str = None
            else:
                restored_path_str = str(restored_path)
        else:
            restored = UNCALIBRATED_VERSION
            restored_path_str = None

        atomic_write_json(
            active_path,
            {
                "schema_version": CALIBRATION_SCHEMA_VERSION,
                "active_version": restored,
                "active_path": restored_path_str,
                "history": history,
                "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )
        return {
            "ok": True,
            "status": "rolled_back",
            "rolled_back_from": prev,
            "active_version": restored,
            "active_path": restored_path_str,
            "remaining_history": len(history),
        }
