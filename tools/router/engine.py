"""Deterministic adaptive multi-label skill router using transparent Bayesian log-odds (stdlib only)."""
from __future__ import annotations

import math
from typing import Any, Callable

from .catalog import RouterValidationError

ROUTER_SCHEMA_VERSION = "1.0.0"
_SPECIAL_VALUES = ("unknown", "abstain", "skip")


def _sigmoid(log_odds: float) -> float:
    if log_odds >= 0.0:
        z = math.exp(-log_odds)
        return 1.0 / (1.0 + z)
    z = math.exp(log_odds)
    return z / (1.0 + z)


def _logit(prob: float) -> float:
    return math.log(prob / (1.0 - prob))


def binary_entropy(prob: float) -> float:
    """Binary Shannon entropy H(p) in bits."""
    if prob <= 0.0 or prob >= 1.0:
        return 0.0
    return -(prob * math.log2(prob) + (1.0 - prob) * math.log2(1.0 - prob))


def parse_answer_args(
    raw_answers: list[str] | None,
    *,
    source: str = "human",
) -> tuple[dict[str, dict[str, str]], int]:
    """Parse repeatable id=value CLI arguments with strict duplicate/conflict handling.

    Identical repeated id=value pairs are deduplicated (zero double-counting).
    Conflicting values for the same id raise RouterValidationError.
    """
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
    """Validate answers against catalog and merge human + AI evidence without duplication.

    If both human and AI supply an answer for the same question_id, the explicit
    human answer overrides the AI observation so no question is counted twice.
    """
    questions_by_id = {q["id"]: q for q in catalog["questions"]}
    merged: dict[str, dict[str, str]] = {}
    overridden_ai = 0

    for source_name, mapping in (("ai", ai_evidence), ("human", human_answers)):
        for qid, entry in mapping.items():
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
    merged_evidence: dict[str, dict[str, str]],
    *,
    hard_privacy_veto: bool,
    veto_reason: str | None,
    select_threshold: float,
    human_private_confirmed: bool,
    privacy_clearance_required: bool,
) -> dict[str, Any]:
    """Compute independent Bayesian log-odds score for one skill."""
    prior = float(skill["prior"])
    log_odds = _logit(prior)
    terms: list[dict[str, Any]] = []
    reasons: list[str] = [f"prior={prior:.4f} (log_odds={log_odds:+.4f})"]
    likelihoods = skill.get("likelihoods", {})
    human_positive_evidence = False
    ai_only_positive_evidence = False

    for qid in sorted(merged_evidence.keys()):
        ev = merged_evidence[qid]
        val = ev["value"]
        src = ev["source"]
        if qid not in likelihoods:
            continue
        if val in ("unknown", "skip"):
            terms.append(
                {
                    "question_id": qid,
                    "value": val,
                    "source": src,
                    "likelihood_ratio": 1.0,
                    "log_lr": 0.0,
                    "note": "abstained_or_skipped_neutral",
                }
            )
            reasons.append(f"{qid}={val} ({src}): neutral LR=1.0000 (no shift)")
            continue

        q_liks = likelihoods[qid]
        if val not in q_liks:
            continue
        p_pos = float(q_liks[val]["p_given_pos"])
        p_neg = float(q_liks[val]["p_given_neg"])
        lr = p_pos / p_neg
        log_lr = math.log(lr)
        log_odds += log_lr
        if log_lr > 0.0:
            if src == "human":
                human_positive_evidence = True
            else:
                ai_only_positive_evidence = True
        terms.append(
            {
                "question_id": qid,
                "value": val,
                "source": src,
                "p_given_pos": p_pos,
                "p_given_neg": p_neg,
                "likelihood_ratio": round(lr, 6),
                "log_lr": round(log_lr, 6),
            }
        )
        reasons.append(
            f"{qid}={val} ({src}): P(+)/P(-)={p_pos:.2f}/{p_neg:.2f}, "
            f"LR={lr:.3f}, delta_log_odds={log_lr:+.4f}"
        )

    posterior = _sigmoid(log_odds)
    requires_private = bool(skill.get("requires_private_memory", False))
    vetoed = bool(requires_private and hard_privacy_veto)
    needs_human_confirmation = bool(
        requires_private
        and not vetoed
        and posterior >= select_threshold
        and ai_only_positive_evidence
        and not human_positive_evidence
        and not human_private_confirmed
    )
    needs_privacy_clearance = bool(
        requires_private
        and not vetoed
        and posterior >= select_threshold
        and privacy_clearance_required
    )
    selected = bool(
        not vetoed
        and not needs_human_confirmation
        and not needs_privacy_clearance
        and posterior >= select_threshold
    )

    if vetoed:
        reasons.append(f"HARD VETO applied ({veto_reason}); excluded regardless of score {posterior:.4f}")
    elif needs_human_confirmation:
        reasons.append(
            f"score {posterior:.4f} >= threshold {select_threshold:.2f}, "
            "but positive evidence is AI-supplied only; awaiting explicit human confirmation"
        )
    elif needs_privacy_clearance:
        reasons.append(
            f"withheld: score {posterior:.4f} >= threshold {select_threshold:.2f}, "
            "but explicit human privacy clearance (privacy_veto=no or confirm_private_intent=yes) is required"
        )
    elif selected:
        reasons.append(f"selected: independent score {posterior:.4f} >= threshold {select_threshold:.2f}")
    else:
        reasons.append(f"not selected: independent score {posterior:.4f} < threshold {select_threshold:.2f}")

    return {
        "skill_id": skill["skill_id"],
        "version": skill.get("version"),
        "channel": skill.get("channel"),
        "synthetic": bool(skill.get("synthetic", False)),
        "summary": skill.get("summary", ""),
        "requires_private_memory": requires_private,
        "prior": round(prior, 6),
        "log_odds": round(log_odds, 6),
        "score": round(posterior, 6),
        "calibrated": False,
        "normalized_across_skills": False,
        "score_note": "uncalibrated_independent_bayesian_odds",
        "selected": selected,
        "vetoed": vetoed,
        "veto_reason": veto_reason if vetoed else None,
        "needs_human_confirmation": needs_human_confirmation,
        "needs_privacy_clearance": needs_privacy_clearance,
        "evidence_terms": terms,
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
    total_eer = 0.0

    for skill in skills:
        sid = skill["skill_id"]
        score_info = current_scores_by_id[sid]
        if score_info["vetoed"]:
            continue
        p_s = float(score_info["score"])
        if only_unresolved and (p_s >= select_threshold or p_s <= reject_threshold):
            continue
        q_liks = skill.get("likelihoods", {}).get(qid)
        if not q_liks:
            continue

        h_before = binary_entropy(p_s)
        expected_h_after = 0.0
        total_p_v = 0.0
        for choice in question["choices"]:
            val = choice["value"]
            if val not in q_liks:
                continue
            p_pos = float(q_liks[val]["p_given_pos"])
            p_neg = float(q_liks[val]["p_given_neg"])
            p_v = p_s * p_pos + (1.0 - p_s) * p_neg
            if p_v <= 0.0:
                continue
            total_p_v += p_v
            p_s_given_v = (p_s * p_pos) / p_v
            expected_h_after += p_v * binary_entropy(p_s_given_v)

        if total_p_v > 0.0:
            # Normalize marginal answer distribution in case likelihoods do not sum strictly to 1
            expected_h_after /= total_p_v
            gain = max(0.0, h_before - expected_h_after)
            total_eer += gain

    return total_eer


def _format_question(
    question: dict[str, Any],
    *,
    mode: str,
    eer_bits: float,
    confirmation_required: bool = False,
) -> dict[str, Any]:
    prompt = question["prompt_detailed"] if mode == "detailed" else question["prompt_simple"]
    return {
        "id": question["id"],
        "tier": question["tier"],
        "kind": question.get("kind", "evidence"),
        "prompt": prompt,
        "choices": [dict(c) for c in question["choices"]],
        "supports_unknown": True,
        "supports_skip": True,
        "burden": float(question.get("burden", 0.0)),
        "expected_entropy_reduction_bits": round(eer_bits, 6),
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
) -> dict[str, Any]:
    """Deterministically route zero, one, or multiple skills using metadata-only Bayesian odds."""
    if mode not in ("simple", "detailed"):
        raise RouterValidationError(f"Unsupported mode {mode!r}; expected 'simple' or 'detailed'")

    defaults = catalog.get("defaults", {})
    select_threshold = float(defaults.get("select_threshold", 0.65))
    reject_threshold = float(defaults.get("reject_threshold", 0.20))
    min_eer_bits = float(defaults.get("min_eer_bits", 0.02))
    default_budget = int(
        defaults.get("detailed_max_questions", 6)
        if mode == "detailed"
        else defaults.get("simple_max_questions", 4)
    )
    budget_max = default_budget if max_questions is None else int(max_questions)
    if budget_max < 0:
        raise RouterValidationError(f"max_questions must be >= 0, got {budget_max}")

    merged, overridden_ai = _merge_evidence(
        catalog,
        human_answers or {},
        ai_evidence or {},
    )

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
            merged,
            hard_privacy_veto=hard_privacy_veto,
            veto_reason=veto_reason,
            select_threshold=select_threshold,
            human_private_confirmed=human_private_confirmed,
            privacy_clearance_required=privacy_clearance_required,
        )
        for skill in catalog["skills"]
    ]
    # Deterministic stable ranking: highest score first, ties broken alphabetically by skill_id.
    scored.sort(key=lambda item: (-round(item["score"], 12), item["skill_id"]))
    scores_by_id = {item["skill_id"]: item for item in scored}

    asked_count = len(merged)
    remaining_budget = max(0, budget_max - asked_count)
    next_question: dict[str, Any] | None = None
    stop_reason: str | None = None

    if stop:
        stop_reason = "user_requested_stop"
    elif remaining_budget <= 0:
        stop_reason = "question_budget_exhausted"
    else:
        # Priority 1: Ask human confirmation if a private candidate relies on AI-only evidence
        # or if privacy_veto was answered only via --ai-evidence without human clearance.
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

        # Priority 2: If a private-memory skill needs explicit human privacy clearance
        # and privacy_veto has not been asked yet, ask it before finalizing selection.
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

        # Priority 3: Adaptive Expected Entropy Reduction (simple-tier first, then detailed-tier).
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
                if eer < min_eer_bits:
                    continue
                burden = float(q.get("burden", 0.0))
                tier_rank = 0 if q["tier"] == "simple" else 1
                net_utility = eer - burden
                candidates.append((tier_rank, -round(net_utility, 12), -round(eer, 12), q["id"], q, eer))

            if candidates:
                candidates.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
                _, _, _, _, best_q, best_eer = candidates[0]
                next_question = _format_question(best_q, mode=mode, eer_bits=best_eer)
            else:
                stop_reason = "information_gain_below_threshold_or_all_resolved"

    # Do not expose private-memory skills in selected_ids while a privacy veto or
    # human confirmation gate is actively pending.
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
    if next_question is not None:
        status = "ask"
    elif selected_ids:
        status = "ready"
    else:
        status = "none"

    recommended_load_command: str | None = None
    if status == "ready" and selected_ids:
        flags = " ".join(f"--skill {sid}" for sid in selected_ids)
        recommended_load_command = f"./bin/vea load {flags}"

    evidence_applied = [
        {"question_id": qid, "value": merged[qid]["value"], "source": merged[qid]["source"]}
        for qid in sorted(merged.keys())
    ]

    return {
        "schema_version": ROUTER_SCHEMA_VERSION,
        "ok": True,
        "catalog_id": catalog.get("catalog_id", "unknown"),
        "synthetic_catalog": bool(catalog.get("synthetic", False)),
        "mode": mode,
        "status": status,
        "stop_reason": stop_reason,
        "catalog_skills_indexed": len(catalog["skills"]),
        "thresholds": {
            "select_threshold": select_threshold,
            "reject_threshold": reject_threshold,
            "min_eer_bits": min_eer_bits,
        },
        "budget": {
            "asked": asked_count,
            "max_questions": budget_max,
            "remaining": remaining_budget,
        },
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
        )
        if result["status"] != "ask" or result["next_question"] is None:
            return result

        q = result["next_question"]
        output_fn("")
        output_fn(f"[{q['tier'].upper()} | EER={q['expected_entropy_reduction_bits']:.3f} bits] {q['prompt']}")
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
