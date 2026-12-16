"""Deterministic adaptive multi-label skill router using transparent Bayesian log-odds (stdlib only).

Audit fixes implemented in this module:
- Canonical math.fsum summation & consistent rounded threshold comparison (order/permutation invariant).
- Deterministic correlated-group diminishing-returns damping (gamma^k per correlation_group & sign).
- Explicit AI-evidence reliability attenuation (ai_evidence_weight < 1.0) vs confirmed human answers (1.0).
- Nonpositive net information gain skipping (skip candidate questions with EER - burden <= 0).
- Versioned canonical route_fingerprint (rfp-v1:<sha256>) for privacy-preserving feedback linkage.
- Strictly opt-in verified calibration support keeping metadata priors and raw scores transparent.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shlex
import subprocess
from pathlib import Path
from typing import Any, Callable

from .catalog import RouterValidationError

ROUTER_SCHEMA_VERSION = "1.0.0"
UNCALIBRATED_VERSION = "uncalibrated-v1"
DEFAULT_LOAD_COMMAND_PREFIX = "./bin/vea load"
_SPECIAL_VALUES = ("unknown", "abstain", "skip")
_THRESHOLD_EPS = 1e-12


def format_load_command_prefix(
    script_path: str | Path,
    *,
    cwd: str | Path | None = None,
    platform_name: str | None = None,
    extra_args: list[str] | None = None,
) -> str:
    """Build a runnable cross-platform '<python> <script> [extra...] load' prefix for the current CWD."""
    is_windows = (platform_name if platform_name is not None else os.name) == "nt"
    resolved_script = Path(script_path).resolve()
    resolved_cwd = (Path(cwd) if cwd is not None else Path.cwd()).resolve()
    try:
        display_path = resolved_script.relative_to(resolved_cwd)
    except ValueError:
        display_path = resolved_script

    path_str = str(display_path).replace("/", "\\") if is_windows else display_path.as_posix()
    py_tokens = ["py", "-3"] if is_windows else ["python3"]
    tokens = [*py_tokens, path_str, *(extra_args or []), "load"]
    if is_windows:
        return subprocess.list2cmdline(tokens)
    return " ".join(shlex.quote(tok) for tok in tokens)


def _sigmoid(log_odds: float) -> float:
    if log_odds >= 0.0:
        z = math.exp(-log_odds)
        return 1.0 / (1.0 + z)
    z = math.exp(log_odds)
    return z / (1.0 + z)


def _logit(prob: float) -> float:
    return math.log(prob / (1.0 - prob))


def _canonical_prob(val: float) -> float:
    return round(min(1.0, max(0.0, float(val))), 9)


def binary_entropy(prob: float) -> float:
    """Binary Shannon entropy H(p) in bits."""
    if prob <= 0.0 or prob >= 1.0:
        return 0.0
    return -(prob * math.log2(prob) + (1.0 - prob) * math.log2(1.0 - prob))


def compute_route_fingerprint(
    catalog: dict[str, Any],
    *,
    mode: str,
    calibration_version: str,
    thresholds: dict[str, float],
    merged_evidence: dict[str, dict[str, str]],
) -> str:
    """Compute a stable, versioned SHA-256 fingerprint of canonical routing inputs/config.

    The fingerprint associates post-task feedback with a routing decision without
    storing raw private answers or conversation text in feedback logs.
    """
    payload = {
        "fingerprint_version": "rfp-v1",
        "schema_version": ROUTER_SCHEMA_VERSION,
        "catalog_id": catalog.get("catalog_id", "unknown"),
        "calibration_version": calibration_version,
        "mode": mode,
        "thresholds": {k: round(float(v), 9) for k, v in sorted(thresholds.items())},
        "skills": [
            [s["skill_id"], str(s.get("version", "")), round(float(s["prior"]), 9)]
            for s in sorted(catalog["skills"], key=lambda x: x["skill_id"])
        ],
        "evidence": [
            [qid, merged_evidence[qid]["value"], merged_evidence[qid]["source"]]
            for qid in sorted(merged_evidence.keys())
        ],
    }
    canonical = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return "rfp-v1:" + hashlib.sha256(canonical).hexdigest()


def parse_answer_args(
    raw_answers: list[str] | None,
    *,
    source: str = "human",
) -> tuple[dict[str, dict[str, str]], int]:
    """Parse repeatable id=value CLI arguments with strict duplicate/conflict handling."""
    parsed: dict[str, dict[str, str]] = {}
    duplicates_ignored = 0
    for item in raw_answers or []:
        if not isinstance(item, str) or "=" not in item:
            raise RouterValidationError(
                f"Invalid answer format {item!r}; expected 'question_id=value'"
            )
        qid, val = item.split("=", 1)
        qid = qid.strip()
        val = val.strip()
        if not qid or not val:
            raise RouterValidationError(
                f"Invalid answer {item!r}; both question_id and value must be non-empty"
            )
        canonical_val = "unknown" if val == "abstain" else val
        if qid in parsed:
            if parsed[qid]["value"] == canonical_val:
                duplicates_ignored += 1
                continue
            raise RouterValidationError(
                f"Conflicting duplicate answers for {qid!r}: "
                f"{parsed[qid]['value']!r} vs {canonical_val!r}"
            )
        parsed[qid] = {"value": canonical_val, "source": source}
    return parsed, duplicates_ignored


def _merge_evidence(
    catalog: dict[str, Any],
    human_answers: dict[str, dict[str, str]],
    ai_evidence: dict[str, dict[str, str]],
) -> tuple[dict[str, dict[str, str]], int]:
    """Validate answers against catalog and merge human + AI evidence without duplication."""
    questions_by_id = {q["id"]: q for q in catalog["questions"]}
    merged: dict[str, dict[str, str]] = {}
    overridden_ai = 0

    for source_name, mapping in (("ai", ai_evidence), ("human", human_answers)):
        for qid in sorted(mapping.keys()):
            entry = mapping[qid]
            if qid not in questions_by_id:
                raise RouterValidationError(
                    f"Unknown question id {qid!r}; allowed: {sorted(questions_by_id)}"
                )
            q = questions_by_id[qid]
            val = entry["value"]
            if q.get("kind") == "confirmation" and source_name == "ai":
                raise RouterValidationError(
                    f"Confirmation question {qid!r} cannot be answered via --ai-evidence; "
                    "explicit human --answer is required"
                )
            allowed_vals = {c["value"] for c in q["choices"]} | set(_SPECIAL_VALUES)
            if val not in allowed_vals:
                raise RouterValidationError(
                    f"Invalid value {val!r} for question {qid!r}; "
                    f"allowed: {sorted(allowed_vals)}"
                )
            canonical_val = "unknown" if val == "abstain" else val
            if qid in merged and source_name == "human":
                overridden_ai += 1
            merged[qid] = {"value": canonical_val, "source": source_name}
    return merged, overridden_ai


def _score_skill(
    skill: dict[str, Any],
    questions_by_id: dict[str, dict[str, Any]],
    merged_evidence: dict[str, dict[str, str]],
    *,
    hard_privacy_veto: bool,
    veto_reason: str | None,
    select_threshold: float,
    human_private_confirmed: bool,
    privacy_clearance_required: bool,
    group_damping: float,
    ai_evidence_weight: float,
    skill_calibration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute independent, permutation-invariant Bayesian log-odds score for one skill."""
    prior = float(skill["prior"])
    prior_log_odds = _logit(prior)
    likelihoods = skill.get("likelihoods", {})
    reasons: list[str] = [f"prior={prior:.4f} (log_odds={prior_log_odds:+.4f})"]

    neutral_terms: list[dict[str, Any]] = []
    raw_active: list[dict[str, Any]] = []
    human_positive_evidence = False
    ai_only_positive_evidence = False

    for qid in sorted(merged_evidence.keys()):
        ev = merged_evidence[qid]
        val = ev["value"]
        src = ev["source"]
        if qid not in likelihoods:
            continue
        corr_group = questions_by_id[qid].get("correlation_group") or qid
        if val in ("unknown", "skip"):
            neutral_terms.append(
                {
                    "question_id": qid,
                    "value": val,
                    "source": src,
                    "correlation_group": corr_group,
                    "likelihood_ratio": 1.0,
                    "raw_log_lr": 0.0,
                    "damping_weight": 1.0,
                    "source_weight": 1.0,
                    "log_lr": 0.0,
                    "note": "abstained_or_skipped_neutral",
                }
            )
            continue

        q_liks = likelihoods[qid]
        if val not in q_liks:
            continue
        p_pos = float(q_liks[val]["p_given_pos"])
        p_neg = float(q_liks[val]["p_given_neg"])
        lr = p_pos / p_neg
        raw_log_lr = math.log(lr)
        src_weight = 1.0 if src == "human" else float(ai_evidence_weight)
        raw_active.append(
            {
                "question_id": qid,
                "value": val,
                "source": src,
                "correlation_group": corr_group,
                "p_given_pos": p_pos,
                "p_given_neg": p_neg,
                "likelihood_ratio": lr,
                "raw_log_lr": raw_log_lr,
                "source_weight": src_weight,
                "sign": 1 if raw_log_lr >= 0.0 else -1,
            }
        )
        if raw_log_lr > 0.0:
            if src == "human":
                human_positive_evidence = True
            else:
                ai_only_positive_evidence = True

    # Apply deterministic diminishing-returns damping within each (correlation_group, sign)
    # ordered by descending |raw_log_lr * source_weight|, tie-broken by question_id.
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for item in raw_active:
        key = (item["correlation_group"], item["sign"])
        grouped.setdefault(key, []).append(item)

    weighted_terms: list[dict[str, Any]] = []
    for key in sorted(grouped.keys()):
        bucket = grouped[key]
        bucket.sort(
            key=lambda x: (
                -round(abs(x["raw_log_lr"] * x["source_weight"]), 12),
                x["question_id"],
            )
        )
        for rank, item in enumerate(bucket):
            damping_w = float(group_damping) ** rank
            eff_log_lr = item["raw_log_lr"] * item["source_weight"] * damping_w
            weighted_terms.append(
                {
                    "question_id": item["question_id"],
                    "value": item["value"],
                    "source": item["source"],
                    "correlation_group": item["correlation_group"],
                    "p_given_pos": item["p_given_pos"],
                    "p_given_neg": item["p_given_neg"],
                    "likelihood_ratio": round(item["likelihood_ratio"], 6),
                    "raw_log_lr": round(item["raw_log_lr"], 6),
                    "source_weight": round(item["source_weight"], 6),
                    "damping_weight": round(damping_w, 6),
                    "log_lr": round(eff_log_lr, 6),
                    "_exact_eff_log_lr": eff_log_lr,
                }
            )

    # Canonical order by question_id for deterministic math.fsum and output stability.
    all_terms = sorted(weighted_terms + neutral_terms, key=lambda t: t["question_id"])
    eff_deltas = [float(t.get("_exact_eff_log_lr", 0.0)) for t in all_terms]
    raw_log_odds = math.fsum([prior_log_odds, *eff_deltas])
    raw_posterior = _canonical_prob(_sigmoid(raw_log_odds))

    for t in all_terms:
        t.pop("_exact_eff_log_lr", None)
        if t.get("note") == "abstained_or_skipped_neutral":
            reasons.append(f"{t['question_id']}={t['value']} ({t['source']}): neutral LR=1.0000 (no shift)")
        else:
            reasons.append(
                f"{t['question_id']}={t['value']} ({t['source']}, group={t['correlation_group']}): "
                f"P(+)/P(-)={t['p_given_pos']:.2f}/{t['p_given_neg']:.2f}, "
                f"LR={t['likelihood_ratio']:.3f}, src_w={t['source_weight']:.2f}, "
                f"damp={t['damping_weight']:.2f}, delta_log_odds={t['log_lr']:+.4f}"
            )

    calibrated = False
    final_log_odds = raw_log_odds
    final_score = raw_posterior
    if skill_calibration is not None:
        scale = float(skill_calibration["scale"])
        bias = float(skill_calibration["bias"])
        final_log_odds = math.fsum([scale * raw_log_odds, bias])
        final_score = _canonical_prob(_sigmoid(final_log_odds))
        calibrated = True
        reasons.append(
            f"opt-in calibration applied (scale={scale:.3f}, bias={bias:+.3f}): "
            f"raw_score={raw_posterior:.4f} -> calibrated_score={final_score:.4f}"
        )

    meets_threshold = (final_score + _THRESHOLD_EPS) >= select_threshold
    requires_private = bool(skill.get("requires_private_memory", False))
    vetoed = bool(requires_private and hard_privacy_veto)
    needs_human_confirmation = bool(
        requires_private
        and not vetoed
        and meets_threshold
        and ai_only_positive_evidence
        and not human_positive_evidence
        and not human_private_confirmed
    )
    needs_privacy_clearance = bool(
        requires_private
        and not vetoed
        and meets_threshold
        and privacy_clearance_required
    )
    selected = bool(
        not vetoed
        and not needs_human_confirmation
        and not needs_privacy_clearance
        and meets_threshold
    )

    if vetoed:
        reasons.append(f"HARD VETO applied ({veto_reason}); excluded regardless of score {final_score:.4f}")
    elif needs_human_confirmation:
        reasons.append(
            f"score {final_score:.4f} >= threshold {select_threshold:.2f}, "
            "but positive evidence is AI-supplied only; awaiting explicit human confirmation"
        )
    elif needs_privacy_clearance:
        reasons.append(
            f"withheld: score {final_score:.4f} >= threshold {select_threshold:.2f}, "
            "but explicit human privacy clearance (privacy_veto=no or confirm_private_intent=yes) is required"
        )
    elif selected:
        reasons.append(f"selected: independent score {final_score:.4f} >= threshold {select_threshold:.2f}")
    else:
        reasons.append(f"not selected: independent score {final_score:.4f} < threshold {select_threshold:.2f}")

    return {
        "skill_id": skill["skill_id"],
        "version": skill.get("version"),
        "channel": skill.get("channel"),
        "governance_status": skill.get(
            "governance_status",
            "synthetic_test" if skill.get("synthetic") else "experimental_routing_preview",
        ),
        "governed_eval": bool(skill.get("governed_eval", False)),
        "synthetic": bool(skill.get("synthetic", False)),
        "summary": skill.get("summary", ""),
        "requires_private_memory": requires_private,
        "prior": round(prior, 6),
        "raw_log_odds": round(raw_log_odds, 6),
        "raw_score": round(raw_posterior, 6),
        "log_odds": round(final_log_odds, 6),
        "score": round(final_score, 6),
        "_canonical_score": final_score,
        "calibrated": calibrated,
        "normalized_across_skills": False,
        "score_note": (
            "opt_in_human_calibrated_independent_odds"
            if calibrated
            else "uncalibrated_independent_bayesian_odds"
        ),
        "selected": selected,
        "vetoed": vetoed,
        "veto_reason": veto_reason if vetoed else None,
        "needs_human_confirmation": needs_human_confirmation,
        "needs_privacy_clearance": needs_privacy_clearance,
        "evidence_terms": all_terms,
        "reasons": reasons,
    }


def expected_entropy_reduction(
    question: dict[str, Any],
    skills: list[dict[str, Any]],
    current_scores_by_id: dict[str, dict[str, Any]],
    *,
    only_unresolved: bool,
    select_threshold: float,
    reject_threshold: float,
) -> float:
    """Compute exact Expected Entropy Reduction (information gain in bits) for a candidate question."""
    if question.get("kind", "evidence") != "evidence":
        return 0.0
    qid = question["id"]
    gains: list[float] = []

    for skill in sorted(skills, key=lambda x: x["skill_id"]):
        sid = skill["skill_id"]
        score_info = current_scores_by_id[sid]
        if score_info["vetoed"]:
            continue
        p_s = float(score_info.get("_canonical_score", score_info["score"]))
        if only_unresolved and (
            (p_s + _THRESHOLD_EPS) >= select_threshold
            or (p_s - _THRESHOLD_EPS) <= reject_threshold
        ):
            continue
        q_liks = skill.get("likelihoods", {}).get(qid)
        if not q_liks:
            continue

        h_before = binary_entropy(p_s)
        expected_h_terms: list[float] = []
        p_v_terms: list[float] = []
        for choice in question["choices"]:
            val = choice["value"]
            if val not in q_liks:
                continue
            p_pos = float(q_liks[val]["p_given_pos"])
            p_neg = float(q_liks[val]["p_given_neg"])
            p_v = p_s * p_pos + (1.0 - p_s) * p_neg
            if p_v <= 0.0:
                continue
            p_v_terms.append(p_v)
            p_s_given_v = (p_s * p_pos) / p_v
            expected_h_terms.append(p_v * binary_entropy(p_s_given_v))

        total_p_v = math.fsum(p_v_terms)
        if total_p_v > 0.0:
            expected_h_after = math.fsum(expected_h_terms) / total_p_v
            gains.append(max(0.0, h_before - expected_h_after))

    return math.fsum(gains)


def _format_question(
    question: dict[str, Any],
    *,
    mode: str,
    eer_bits: float,
    confirmation_required: bool = False,
) -> dict[str, Any]:
    prompt = question["prompt_detailed"] if mode == "detailed" else question["prompt_simple"]
    burden = float(question.get("burden", 0.0))
    net_gain = eer_bits - burden if question.get("kind", "evidence") == "evidence" else 0.0
    return {
        "id": question["id"],
        "tier": question["tier"],
        "kind": question.get("kind", "evidence"),
        "correlation_group": question.get("correlation_group"),
        "prompt": prompt,
        "choices": [dict(c) for c in question["choices"]],
        "supports_unknown": True,
        "supports_skip": True,
        "burden": burden,
        "expected_entropy_reduction_bits": round(eer_bits, 6),
        "net_information_gain_bits": round(net_gain, 6),
        "confirmation_required": confirmation_required,
    }


def route_skills(
    catalog: dict[str, Any],
    *,
    human_answers: dict[str, dict[str, str]] | None = None,
    ai_evidence: dict[str, dict[str, str]] | None = None,
    mode: str = "simple",
    max_questions: int | None = None,
    stop: bool = False,
    duplicates_ignored: int = 0,
    calibration: dict[str, Any] | None = None,
    select_threshold_override: float | None = None,
    group_damping_override: float | None = None,
    ai_evidence_weight_override: float | None = None,
    load_command_prefix: str = DEFAULT_LOAD_COMMAND_PREFIX,
) -> dict[str, Any]:
    """Deterministically route zero, one, or multiple skills using metadata-only Bayesian odds."""
    if mode not in ("simple", "detailed"):
        raise RouterValidationError(f"Unsupported mode {mode!r}; expected 'simple' or 'detailed'")

    defaults = catalog.get("defaults", {})
    select_threshold = float(
        select_threshold_override
        if select_threshold_override is not None
        else defaults.get("select_threshold", 0.65)
    )
    if not (0.0 < select_threshold < 1.0):
        raise RouterValidationError(f"select_threshold must be in (0, 1), got {select_threshold}")
    reject_threshold = float(defaults.get("reject_threshold", 0.20))
    min_eer_bits = float(defaults.get("min_eer_bits", 0.02))
    group_damping = float(
        group_damping_override
        if group_damping_override is not None
        else defaults.get("group_damping", 0.65)
    )
    ai_evidence_weight = float(
        ai_evidence_weight_override
        if ai_evidence_weight_override is not None
        else defaults.get("ai_evidence_weight", 0.60)
    )
    if not (0.0 < group_damping <= 1.0):
        raise RouterValidationError(f"group_damping must be in (0, 1], got {group_damping}")
    if not (0.0 < ai_evidence_weight <= 1.0):
        raise RouterValidationError(f"ai_evidence_weight must be in (0, 1], got {ai_evidence_weight}")

    default_budget = int(
        defaults.get("detailed_max_questions", 8)
        if mode == "detailed"
        else defaults.get("simple_max_questions", 5)
    )
    budget_max = default_budget if max_questions is None else int(max_questions)
    if budget_max < 0:
        raise RouterValidationError(f"max_questions must be >= 0, got {budget_max}")

    merged, overridden_ai = _merge_evidence(
        catalog,
        human_answers or {},
        ai_evidence or {},
    )
    questions_by_id = {q["id"]: q for q in catalog["questions"]}

    calibration_version = UNCALIBRATED_VERSION
    skill_cals: dict[str, dict[str, Any]] = {}
    if calibration is not None:
        if not isinstance(calibration, dict) or not isinstance(calibration.get("skills"), dict):
            raise RouterValidationError("Invalid calibration artifact: missing 'skills' object")
        calibration_version = str(calibration.get("calibration_version") or "custom-calibrated")
        skill_cals = calibration["skills"]

    # Evaluate explicit hard privacy/no-memory vetoes and human confirmation independently of scores.
    vetoes_triggered: list[dict[str, Any]] = []
    hard_privacy_veto = False
    veto_reason: str | None = None
    veto_question_configured = False
    human_veto_cleared = False
    ai_only_veto_answer = False
    human_private_confirmed = False
    veto_question: dict[str, Any] | None = None
    confirm_question: dict[str, Any] | None = None

    for q in catalog["questions"]:
        kind = q.get("kind", "evidence")
        qid = q["id"]
        if kind == "veto":
            veto_question_configured = True
            veto_question = q
            if qid in merged:
                val = merged[qid]["value"]
                src = merged[qid]["source"]
                if val in set(q.get("veto_values", ["yes"])):
                    hard_privacy_veto = True
                    veto_reason = f"{qid}={val}"
                    vetoes_triggered.append(
                        {
                            "question_id": qid,
                            "value": val,
                            "source": src,
                            "scope": "requires_private_memory",
                            "reason": "Explicit no-memory/privacy veto overrides all skill scores.",
                        }
                    )
                elif val not in ("unknown", "skip"):
                    if src == "human":
                        human_veto_cleared = True
                    else:
                        ai_only_veto_answer = True
        elif kind == "confirmation":
            confirm_question = q
            if qid in merged:
                val = merged[qid]["value"]
                if val in set(q.get("confirm_values", ["yes"])):
                    human_private_confirmed = True
                elif val in set(q.get("deny_values", ["no"])):
                    hard_privacy_veto = True
                    veto_reason = f"{qid}={val}"
                    vetoes_triggered.append(
                        {
                            "question_id": qid,
                            "value": val,
                            "source": merged[qid]["source"],
                            "scope": "requires_private_memory",
                            "reason": "Human denied private-memory intent confirmation.",
                        }
                    )

    human_privacy_cleared = (not hard_privacy_veto) and (human_veto_cleared or human_private_confirmed)
    privacy_clearance_required = veto_question_configured and not human_privacy_cleared

    # Score every skill independently (no cross-skill normalization).
    scored: list[dict[str, Any]] = [
        _score_skill(
            skill,
            questions_by_id,
            merged,
            hard_privacy_veto=hard_privacy_veto,
            veto_reason=veto_reason,
            select_threshold=select_threshold,
            human_private_confirmed=human_private_confirmed,
            privacy_clearance_required=privacy_clearance_required,
            group_damping=group_damping,
            ai_evidence_weight=ai_evidence_weight,
            skill_calibration=skill_cals.get(skill["skill_id"]),
        )
        for skill in sorted(catalog["skills"], key=lambda x: x["skill_id"])
    ]
    # Deterministic stable ranking: highest canonical score first, ties broken alphabetically by skill_id.
    scored.sort(key=lambda item: (-item["_canonical_score"], item["skill_id"]))
    scores_by_id = {item["skill_id"]: item for item in scored}

    asked_count = len(merged)
    remaining_budget = max(0, budget_max - asked_count)
    next_question: dict[str, Any] | None = None
    stop_reason: str | None = None
    skipped_nonpositive_gain: list[str] = []

    if stop:
        stop_reason = "user_requested_stop"
    elif remaining_budget <= 0:
        stop_reason = "question_budget_exhausted"
    else:
        any_needs_confirm = any(s["needs_human_confirmation"] for s in scored)
        any_needs_clearance = any(s["needs_privacy_clearance"] for s in scored)
        if (
            confirm_question is not None
            and confirm_question["id"] not in merged
            and (any_needs_confirm or (ai_only_veto_answer and any_needs_clearance))
        ):
            next_question = _format_question(
                confirm_question,
                mode=mode,
                eer_bits=0.0,
                confirmation_required=True,
            )

        if (
            next_question is None
            and veto_question is not None
            and veto_question["id"] not in merged
            and any_needs_clearance
        ):
            next_question = _format_question(
                veto_question,
                mode=mode,
                eer_bits=0.0,
                confirmation_required=False,
            )

        if next_question is None:
            only_unresolved = mode == "simple"
            candidates: list[tuple[int, float, float, str, dict[str, Any], float]] = []
            for q in catalog["questions"]:
                if q.get("kind", "evidence") != "evidence":
                    continue
                if q["id"] in merged:
                    continue
                eer = expected_entropy_reduction(
                    q,
                    catalog["skills"],
                    scores_by_id,
                    only_unresolved=only_unresolved,
                    select_threshold=select_threshold,
                    reject_threshold=reject_threshold,
                )
                burden = float(q.get("burden", 0.0))
                net_gain = eer - burden
                if eer < min_eer_bits:
                    continue
                if net_gain <= 0.0:
                    skipped_nonpositive_gain.append(q["id"])
                    continue
                tier_rank = 0 if q["tier"] == "simple" else 1
                candidates.append((tier_rank, -round(net_gain, 12), -round(eer, 12), q["id"], q, eer))

            if candidates:
                candidates.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
                _, _, _, _, best_q, best_eer = candidates[0]
                next_question = _format_question(best_q, mode=mode, eer_bits=best_eer)
            else:
                stop_reason = (
                    "nonpositive_net_information_gain"
                    if skipped_nonpositive_gain
                    else "information_gain_below_threshold_or_all_resolved"
                )

    pending_private_gate = (
        next_question is not None
        and next_question.get("kind") in ("veto", "confirmation")
    )
    selected_ids = [
        s["skill_id"]
        for s in scored
        if s["selected"] and not (pending_private_gate and s["requires_private_memory"])
    ]
    if pending_private_gate:
        for s in scored:
            if s["requires_private_memory"] and s["selected"]:
                s["selected"] = False
                s["reasons"].append(
                    f"pending safety gate ({next_question['id']}) before final selection"
                )
    for s in scored:
        s.pop("_canonical_score", None)

    if next_question is not None:
        status = "ask"
    elif selected_ids:
        status = "ready"
    else:
        status = "none"

    recommended_load_command: str | None = None
    if status == "ready" and selected_ids:
        flags = " ".join(f"--skill {sid}" for sid in selected_ids)
        prefix = (load_command_prefix or DEFAULT_LOAD_COMMAND_PREFIX).strip()
        recommended_load_command = f"{prefix} {flags}"

    evidence_applied = [
        {"question_id": qid, "value": merged[qid]["value"], "source": merged[qid]["source"]}
        for qid in sorted(merged.keys())
    ]
    thresholds_map = {
        "select_threshold": select_threshold,
        "reject_threshold": reject_threshold,
        "min_eer_bits": min_eer_bits,
        "group_damping": group_damping,
        "ai_evidence_weight": ai_evidence_weight,
    }
    route_fp = compute_route_fingerprint(
        catalog,
        mode=mode,
        calibration_version=calibration_version,
        thresholds=thresholds_map,
        merged_evidence=merged,
    )

    return {
        "schema_version": ROUTER_SCHEMA_VERSION,
        "ok": True,
        "route_fingerprint": route_fp,
        "calibration_version": calibration_version,
        "catalog_id": catalog.get("catalog_id", "unknown"),
        "synthetic_catalog": bool(catalog.get("synthetic", False)),
        "mode": mode,
        "status": status,
        "stop_reason": stop_reason,
        "catalog_skills_indexed": len(catalog["skills"]),
        "thresholds": thresholds_map,
        "budget": {
            "asked": asked_count,
            "max_questions": budget_max,
            "remaining": remaining_budget,
        },
        "skipped_nonpositive_gain_questions": sorted(skipped_nonpositive_gain),
        "evidence_applied": evidence_applied,
        "deduplication": {
            "identical_duplicates_ignored": duplicates_ignored,
            "ai_entries_overridden_by_human": overridden_ai,
        },
        "vetoes_triggered": vetoes_triggered,
        "next_question": next_question,
        "scores": scored,
        "selected_ids": selected_ids,
        "recommended_load_command": recommended_load_command,
        "score_disclaimer": catalog.get(
            "score_disclaimer",
            "Independent per-skill Bayesian log-odds scores; uncalibrated and never normalized across skills.",
        ),
        "safety": {
            "permissions_granted": False,
            "skills_executed": False,
            "skill_bodies_loaded": False,
            "conversation_persisted": False,
        },
    }


def run_interactive_route(
    catalog: dict[str, Any],
    *,
    initial_human_answers: dict[str, dict[str, str]] | None = None,
    initial_ai_evidence: dict[str, dict[str, str]] | None = None,
    mode: str = "simple",
    max_questions: int | None = None,
    calibration: dict[str, Any] | None = None,
    select_threshold_override: float | None = None,
    group_damping_override: float | None = None,
    ai_evidence_weight_override: float | None = None,
    load_command_prefix: str = DEFAULT_LOAD_COMMAND_PREFIX,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Run an interactive human terminal loop until ready, none, or stop."""
    human_answers = {k: dict(v) for k, v in (initial_human_answers or {}).items()}
    ai_evidence = {k: dict(v) for k, v in (initial_ai_evidence or {}).items()}
    stop = False

    while True:
        result = route_skills(
            catalog,
            human_answers=human_answers,
            ai_evidence=ai_evidence,
            mode=mode,
            max_questions=max_questions,
            stop=stop,
            calibration=calibration,
            select_threshold_override=select_threshold_override,
            group_damping_override=group_damping_override,
            ai_evidence_weight_override=ai_evidence_weight_override,
            load_command_prefix=load_command_prefix,
        )
        if result["status"] != "ask" or result["next_question"] is None:
            return result

        q = result["next_question"]
        output_fn("")
        output_fn(
            f"[{q['tier'].upper()} | EER={q['expected_entropy_reduction_bits']:.3f} bits] {q['prompt']}"
        )
        choices = q["choices"]
        for idx, ch in enumerate(choices, start=1):
            output_fn(f"  {idx}. {ch['value']} — {ch['label']}")
        output_fn("  u. unknown (abstain, neutral LR=1.0)")
        output_fn("  s. skip")
        output_fn("  q. stop routing now")

        try:
            raw = input_fn("Select choice (number, value, u/s/q): ").strip()
        except EOFError:
            stop = True
            continue

        lowered = raw.lower()
        if lowered in ("q", "quit", "stop"):
            stop = True
            continue
        if lowered in ("u", "unknown", "abstain"):
            human_answers[q["id"]] = {"value": "unknown", "source": "human"}
            continue
        if lowered in ("s", "skip"):
            human_answers[q["id"]] = {"value": "skip", "source": "human"}
            continue

        selected_val: str | None = None
        if lowered.isdigit():
            num = int(lowered)
            if 1 <= num <= len(choices):
                selected_val = choices[num - 1]["value"]
        else:
            for ch in choices:
                if lowered == ch["value"].lower():
                    selected_val = ch["value"]
                    break

        if selected_val is None:
            output_fn(f"Invalid selection {raw!r}; please pick a listed number, choice value, u, s, or q.")
            continue
        human_answers[q["id"]] = {"value": selected_val, "source": "human"}
