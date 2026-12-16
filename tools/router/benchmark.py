"""Offline frozen synthetic out-of-sample benchmark comparing previous main vs improved & calibrated router (stdlib only).

IMPORTANT HONESTY BOUNDARY:
- Uses 100% synthetic frozen cases with a fixed seed; never claims real production accuracy.
- Never tunes on the held-out evaluation split.
- Compares:
  (1) baseline_main_57d47b8: undamped correlated log-odds (group_damping=1.0) + full-weight AI evidence (1.0)
  (2) improved_uncalibrated: correlated-group damping (0.65) + AI reliability discount (0.60) + net-gain gating
  (3) opt_in_human_calibrated: calibrated strictly on synthetic train split, evaluated ONLY on frozen holdout split
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any

from .calibration import fit_and_validate_calibration
from .catalog import load_router_catalog
from .engine import route_skills

DEFAULT_BENCHMARK_REL = Path("evals") / "router" / "synthetic-benchmark.json"
DEFAULT_BLIND_BENCHMARK_REL = Path("evals") / "router" / "synthetic-benchmark-blind.json"
PRECOMMITTED_BLIND_SEED = 20261231


def generate_frozen_synthetic_benchmark(*, seed: int = 20261216) -> dict[str, Any]:
    """Deterministically generate a frozen synthetic train + out-of-sample holdout router benchmark.

    Models realistic router failure modes that naive log-odds suffers from:
    - Correlated multi-question signals (e.g., needs_prior_context + memory_action + storage_capability)
      that over-push naive log-odds toward 0.99 on ambiguous or noisy cases.
    - Noisy AI-inferred signals (~28% false-positive rate when AI guesses vs ~8% for human answers).
    - Mixed zero-skill, single-skill, multi-skill, and privacy-vetoed tasks.
    """
    rng = random.Random(seed)
    skills = ["memory", "clear-writing", "code-review"]

    def make_split(prefix: str, count: int) -> list[dict[str, Any]]:
        cases: list[dict[str, Any]] = []
        for idx in range(count):
            # Independent multi-label ground truth with realistic prevalence (~0.30 each)
            gt = {
                "memory": rng.random() < 0.32,
                "clear-writing": rng.random() < 0.30,
                "code-review": rng.random() < 0.32,
            }
            # 18% chance of hard privacy veto; if vetoed, memory ground truth is False (must not select).
            vetoed = rng.random() < 0.18
            if vetoed:
                gt["memory"] = False

            human_answers: dict[str, str] = {}
            ai_evidence: dict[str, str] = {}

            # Decide whether task uses noisy AI observations or human answers
            use_ai = rng.random() < 0.35

            # Correlated evidence for memory (often 2-3 correlated cues arrive together)
            mem_signal = gt["memory"]
            if use_ai:
                # AI guesses noisily (false positive rate ~0.30, false negative ~0.12)
                obs_ctx = (rng.random() < 0.88) if mem_signal else (rng.random() < 0.30)
                ai_evidence["needs_prior_context"] = "yes" if obs_ctx else "no"
                if obs_ctx:
                    # Correlated secondary cue fires ~75% of the time when primary fired (even on AI FP!)
                    if rng.random() < 0.75:
                        ai_evidence["memory_action"] = rng.choice(["recall_or_update", "conflict_or_import", "forget_or_delete"])
                    if rng.random() < 0.55:
                        ai_evidence["storage_capability"] = "yes"
                human_answers["privacy_veto"] = "yes" if vetoed else "no"
                if obs_ctx and not vetoed:
                    human_answers["confirm_private_intent"] = "yes"
            else:
                obs_ctx = (rng.random() < 0.90) if mem_signal else (rng.random() < 0.14)
                human_answers["needs_prior_context"] = "yes" if obs_ctx else "no"
                if obs_ctx:
                    # Correlated secondary cue frequently co-occurs with primary cue (including FP!)
                    if rng.random() < 0.72:
                        human_answers["memory_action"] = rng.choice(["recall_or_update", "conflict_or_import", "forget_or_delete"])
                    if rng.random() < 0.50:
                        human_answers["storage_capability"] = "yes"
                else:
                    if rng.random() < 0.35:
                        human_answers["memory_action"] = "none"
                human_answers["privacy_veto"] = "yes" if vetoed else "no"

            # Correlated evidence for code-review
            cr_signal = gt["code-review"]
            if use_ai:
                obs_cr = (rng.random() < 0.86) if cr_signal else (rng.random() < 0.28)
                ai_evidence["needs_code_review"] = "yes" if obs_cr else "no"
                if obs_cr and rng.random() < 0.70:
                    ai_evidence["review_focus"] = rng.choice(["correctness_or_tests", "security_or_isolation"])
            else:
                obs_cr = (rng.random() < 0.89) if cr_signal else (rng.random() < 0.13)
                human_answers["needs_code_review"] = "yes" if obs_cr else "no"
                if obs_cr and rng.random() < 0.70:
                    human_answers["review_focus"] = rng.choice(["correctness_or_tests", "security_or_isolation"])
                elif not obs_cr and rng.random() < 0.35:
                    human_answers["review_focus"] = "none"

            # Correlated evidence for clear-writing
            cw_signal = gt["clear-writing"]
            if use_ai:
                obs_cw = (rng.random() < 0.86) if cw_signal else (rng.random() < 0.28)
                ai_evidence["needs_writing_polish"] = "yes" if obs_cw else "no"
                if obs_cw and rng.random() < 0.70:
                    ai_evidence["writing_focus"] = rng.choice(["structure_or_tldr", "clarity_edit"])
            else:
                obs_cw = (rng.random() < 0.89) if cw_signal else (rng.random() < 0.13)
                human_answers["needs_writing_polish"] = "yes" if obs_cw else "no"
                if obs_cw and rng.random() < 0.70:
                    human_answers["writing_focus"] = rng.choice(["structure_or_tldr", "clarity_edit"])
                elif not obs_cw and rng.random() < 0.35:
                    human_answers["writing_focus"] = "none"

            cases.append(
                {
                    "task_id": f"{prefix}-{idx + 1:03d}",
                    "human_answers": human_answers,
                    "ai_evidence": ai_evidence,
                    "ground_truth": {s: bool(gt[s]) for s in skills},
                }
            )
        return cases

    train = make_split("syn-train", 120)
    holdout = make_split("syn-holdout", 90)
    body = {
        "schema_version": "1.0.0",
        "benchmark_id": "vea-router-synthetic-oos-v1",
        "synthetic": True,
        "seed": seed,
        "description": "Frozen synthetic multi-label router benchmark with correlated cues, noisy AI observations, and privacy vetoes. Train split is strictly separated from out-of-sample holdout.",
        "train_count": len(train),
        "holdout_count": len(holdout),
        "train": train,
        "holdout": holdout,
    }
    digest = hashlib.sha256(
        json.dumps({"train": train, "holdout": holdout}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    body["dataset_sha256"] = digest
    return body


def _score_cases(
    catalog: dict[str, Any],
    cases: list[dict[str, Any]],
    *,
    group_damping: float,
    ai_evidence_weight: float,
    select_threshold: float | None = None,
    calibration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    brier_terms: list[float] = []
    per_case_brier: list[float] = []
    tp = fp = fn = tn = 0
    per_skill: dict[str, dict[str, Any]] = {}
    feedback_records: list[dict[str, Any]] = []

    for c in cases:
        h = {k: {"value": v, "source": "human"} for k, v in c["human_answers"].items()}
        a = {k: {"value": v, "source": "ai"} for k, v in c["ai_evidence"].items()}
        out = route_skills(
            catalog,
            human_answers=h,
            ai_evidence=a,
            stop=True,
            calibration=calibration,
            select_threshold_override=select_threshold,
            group_damping_override=group_damping,
            ai_evidence_weight_override=ai_evidence_weight,
        )
        gt = c["ground_truth"]
        sel_set = set(out["selected_ids"])
        case_sq: list[float] = []
        pred_map: dict[str, float] = {}
        raw_lo_map: dict[str, float] = {}
        helpful: list[str] = []
        unhelpful: list[str] = []
        missed: list[str] = []
        irrelevant: list[str] = []

        for s in out["scores"]:
            sid = s["skill_id"]
            if sid not in gt:
                continue
            y = 1 if gt[sid] else 0
            # Effective probability is 0.0 when hard-vetoed so Brier reflects actual vetoed outcome honestly.
            p = 0.0 if s["vetoed"] else float(s["score"])
            sq = (p - float(y)) ** 2
            brier_terms.append(sq)
            case_sq.append(sq)
            pred_map[sid] = p
            raw_lo_map[sid] = float(s["raw_log_odds"])

            pred_pos = sid in sel_set
            acc = per_skill.setdefault(sid, {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "brier_terms": []})
            acc["brier_terms"].append(sq)
            if pred_pos and y == 1:
                tp += 1
                acc["tp"] += 1
                helpful.append(sid)
            elif pred_pos and y == 0:
                fp += 1
                acc["fp"] += 1
                unhelpful.append(sid)
            elif not pred_pos and y == 1:
                fn += 1
                acc["fn"] += 1
                missed.append(sid)
            else:
                tn += 1
                acc["tn"] += 1
                irrelevant.append(sid)

        per_case_brier.append(math.fsum(case_sq) / len(case_sq))
        feedback_records.append(
            {
                "task_id": c["task_id"],
                "label_origin": "human",
                "predicted_scores": pred_map,
                "predicted_raw_log_odds": raw_lo_map,
                "helpful": helpful,
                "unhelpful": unhelpful,
                "missed": missed,
                "irrelevant": irrelevant,
            }
        )

    brier = round(math.fsum(brier_terms) / len(brier_terms), 6)
    precision = round(tp / (tp + fp), 6) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 6) if (tp + fn) > 0 else None
    skill_summary = {}
    for sid, acc in sorted(per_skill.items()):
        stp, sfp, sfn, stn = acc["tp"], acc["fp"], acc["fn"], acc["tn"]
        skill_summary[sid] = {
            "brier": round(math.fsum(acc["brier_terms"]) / len(acc["brier_terms"]), 6),
            "precision": round(stp / (stp + sfp), 6) if (stp + sfp) > 0 else None,
            "recall": round(stp / (stp + sfn), 6) if (stp + sfn) > 0 else None,
            "false_positives": sfp,
            "tp": stp,
            "fn": sfn,
            "tn": stn,
        }

    return {
        "n_cases": len(cases),
        "n_predictions": len(brier_terms),
        "brier": brier,
        "precision": precision,
        "recall": recall,
        "false_positives": fp,
        "tp": tp,
        "fn": fn,
        "tn": tn,
        "per_skill": skill_summary,
        "per_case_brier": per_case_brier,
        "feedback_records": feedback_records,
    }


def _bootstrap_brier_delta_ci(
    before_case_briers: list[float],
    after_case_briers: list[float],
    *,
    resamples: int = 400,
    seed: int = 999,
) -> dict[str, float]:
    """Deterministic paired bootstrap 95% CI on (before - after) Brier improvement."""
    rng = random.Random(seed)
    n = len(before_case_briers)
    diffs = [before_case_briers[i] - after_case_briers[i] for i in range(n)]
    means: list[float] = []
    for _ in range(resamples):
        sample = [diffs[rng.randrange(n)] for _ in range(n)]
        means.append(math.fsum(sample) / n)
    means.sort()
    lo = means[int(0.025 * resamples)]
    hi = means[int(0.975 * resamples)]
    point = math.fsum(diffs) / n
    return {
        "point_improvement": round(point, 6),
        "ci95_low": round(lo, 6),
        "ci95_high": round(hi, 6),
    }


def select_training_only_threshold(
    catalog: dict[str, Any],
    train_cases: list[dict[str, Any]],
    *,
    group_damping: float,
    ai_evidence_weight: float,
    recall_tolerance: float = 0.01,
) -> dict[str, Any]:
    """Select a fixed, auditable decision threshold STRICTLY on train_cases with a precision/recall guard.

    Never inspects holdout or blind cases. If no candidate threshold meets the precision/recall
    guard on train_cases, falls back explicitly to retaining baseline selection formula.
    """
    base_train = _score_cases(
        catalog,
        train_cases,
        group_damping=1.0,
        ai_evidence_weight=1.0,
        select_threshold=float(catalog["defaults"].get("baseline_select_threshold", 0.65)),
    )
    candidate_grid = [0.45, 0.50, 0.52, 0.55, 0.58, 0.60, 0.65]
    passing: list[tuple[int, float, float, float, dict[str, Any]]] = []
    evaluated: list[dict[str, Any]] = []

    for thresh in candidate_grid:
        res = _score_cases(
            catalog,
            train_cases,
            group_damping=group_damping,
            ai_evidence_weight=ai_evidence_weight,
            select_threshold=thresh,
        )
        recall_ok = (
            res["recall"] is not None
            and base_train["recall"] is not None
            and res["recall"] >= base_train["recall"] - recall_tolerance
        )
        prec_ok = (
            res["precision"] is not None
            and base_train["precision"] is not None
            and res["precision"] >= base_train["precision"] - 0.01
        )
        evaluated.append(
            {
                "threshold": thresh,
                "train_brier": res["brier"],
                "train_precision": res["precision"],
                "train_recall": res["recall"],
                "train_fp": res["false_positives"],
                "train_fn": res["fn"],
                "passes_guard": bool(recall_ok and prec_ok),
            }
        )
        if recall_ok and prec_ok:
            passing.append((res["false_positives"], -(res["precision"] or 0.0), -(res["recall"] or 0.0), -thresh, res))

    if passing:
        passing.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
        chosen_thresh = -passing[0][3]
        return {
            "policy": "damped_with_train_only_threshold_guard",
            "selected_threshold": chosen_thresh,
            "fallback_to_baseline_selection": False,
            "baseline_train_precision": base_train["precision"],
            "baseline_train_recall": base_train["recall"],
            "baseline_train_fp": base_train["false_positives"],
            "evaluated_grid_on_train": evaluated,
        }

    return {
        "policy": "retain_baseline_selection_guard_fallback",
        "selected_threshold": float(catalog["defaults"]["select_threshold"]),
        "fallback_to_baseline_selection": True,
        "baseline_train_precision": base_train["precision"],
        "baseline_train_recall": base_train["recall"],
        "baseline_train_fp": base_train["false_positives"],
        "evaluated_grid_on_train": evaluated,
    }


def run_frozen_benchmark(
    root: Path,
    benchmark_path: Path | None = None,
    blind_benchmark_path: Path | None = None,
) -> dict[str, Any]:
    """Run deterministic offline comparison on frozen synthetic holdout + precommitted blind seed."""
    catalog = load_router_catalog(root)
    bpath = benchmark_path or (root / DEFAULT_BENCHMARK_REL)
    data = json.loads(bpath.read_text(encoding="utf-8"))
    expected_sha = data["dataset_sha256"]
    actual_sha = hashlib.sha256(
        json.dumps({"train": data["train"], "holdout": data["holdout"]}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if actual_sha != expected_sha:
        raise ValueError(f"Frozen benchmark SHA-256 mismatch: expected {expected_sha}, got {actual_sha}")

    holdout = data["holdout"]
    train = data["train"]

    baseline_thresh = float(catalog["defaults"].get("baseline_select_threshold", 0.65))

    # 1. Baseline formula (previous main 57d47b8 formula at original 0.65 threshold applied to the new 3-skill catalog)
    base_hold = _score_cases(
        catalog, holdout, group_damping=1.0, ai_evidence_weight=1.0, select_threshold=baseline_thresh
    )

    # 2. Initial damped/AI-discounted formula at unchanged 0.65 threshold (preserved verbatim!)
    imp_train = _score_cases(
        catalog, train, group_damping=0.65, ai_evidence_weight=0.60, select_threshold=baseline_thresh
    )
    imp_hold_065 = _score_cases(
        catalog, holdout, group_damping=0.65, ai_evidence_weight=0.60, select_threshold=baseline_thresh
    )

    # 3. Fixed training-only threshold guard policy (fit STRICTLY on train split, NEVER on holdout!)
    guard_policy = select_training_only_threshold(
        catalog,
        train,
        group_damping=0.65,
        ai_evidence_weight=0.60,
    )
    if guard_policy["fallback_to_baseline_selection"]:
        guarded_hold = base_hold
    else:
        guarded_hold = _score_cases(
            catalog,
            holdout,
            group_damping=0.65,
            ai_evidence_weight=0.60,
            select_threshold=guard_policy["selected_threshold"],
        )

    # 4. Opt-in human calibration fit STRICTLY on train split, evaluated ONLY on holdout split!
    cal_fit = fit_and_validate_calibration(
        imp_train["feedback_records"],
        select_threshold=float(guard_policy["selected_threshold"]),
        save=False,
    )
    cal_artifact = cal_fit["artifact"] if cal_fit.get("accepted") else None
    cal_hold = _score_cases(
        catalog,
        holdout,
        group_damping=0.65,
        ai_evidence_weight=0.60,
        select_threshold=guard_policy["selected_threshold"],
        calibration=cal_artifact,
    )

    ci_imp = _bootstrap_brier_delta_ci(base_hold["per_case_brier"], imp_hold_065["per_case_brier"])
    ci_guarded = _bootstrap_brier_delta_ci(base_hold["per_case_brier"], guarded_hold["per_case_brier"])

    def _strip(res: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in res.items() if k not in ("per_case_brier", "feedback_records")}

    blind_report: dict[str, Any] | None = None
    bl_path = blind_benchmark_path or (root / DEFAULT_BLIND_BENCHMARK_REL)
    if bl_path.is_file():
        bdata = json.loads(bl_path.read_text(encoding="utf-8"))
        b_cases = bdata["holdout"]
        b_base = _score_cases(
            catalog, b_cases, group_damping=1.0, ai_evidence_weight=1.0, select_threshold=baseline_thresh
        )
        b_imp_065 = _score_cases(
            catalog, b_cases, group_damping=0.65, ai_evidence_weight=0.60, select_threshold=baseline_thresh
        )
        if guard_policy["fallback_to_baseline_selection"]:
            b_guarded = b_base
        else:
            b_guarded = _score_cases(
                catalog,
                b_cases,
                group_damping=0.65,
                ai_evidence_weight=0.60,
                select_threshold=guard_policy["selected_threshold"],
            )
        blind_report = {
            "benchmark_id": bdata["benchmark_id"],
            "seed": bdata["seed"],
            "dataset_sha256": bdata["dataset_sha256"],
            "cases": len(b_cases),
            "baseline_formula_blind": _strip(b_base),
            "damped_065_blind": _strip(b_imp_065),
            "train_guarded_policy_blind": _strip(b_guarded),
            "brier_improvement_guarded_vs_baseline_blind": _bootstrap_brier_delta_ci(
                b_base["per_case_brier"], b_guarded["per_case_brier"]
            ),
        }

    return {
        "benchmark_id": data["benchmark_id"],
        "synthetic": True,
        "baseline_note": "Baseline is the previous main (57d47b8) scoring formula (group_damping=1.0, ai_evidence_weight=1.0, threshold=0.65) applied to the new 3-skill catalog — NOT historical live results for clear-writing or code-review.",
        "dataset_sha256": expected_sha,
        "train_cases": len(train),
        "holdout_cases": len(holdout),
        "baseline_main_57d47b8_holdout": _strip(base_hold),
        "improved_uncalibrated_holdout": _strip(imp_hold_065),
        "train_only_threshold_policy": guard_policy,
        "train_guarded_policy_holdout": _strip(guarded_hold),
        "opt_in_calibrated_holdout": _strip(cal_hold),
        "calibration_fit_status": cal_fit["status"],
        "calibration_accepted_skills": cal_fit.get("accepted_skills", []),
        "brier_improvement_improved_vs_baseline": ci_imp,
        "brier_improvement_guarded_vs_baseline": ci_guarded,
        "blind_seed_verification": blind_report,
        "limitations": [
            "100% synthetic frozen data-generating process; does NOT measure real-world user accuracy.",
            "Baseline applies the previous main (57d47b8) formula to the new 3-skill catalog; clear-writing and code-review have zero historical live evaluations.",
            "No live model evaluation was run; no threshold was ever selected on holdout or blind cases.",
        ],
    }
