"""Offline tests for post-task feedback, opt-in calibration, algorithm audit fixes, and real multi-skill discovery."""
from __future__ import annotations

import copy
import io
import itertools
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools import cli
from tools.router import (
    RouterValidationError,
    fit_and_validate_calibration,
    load_calibration_artifact,
    load_feedback_records,
    load_router_catalog,
    load_selected_skills,
    record_feedback,
    rollback_calibration,
    route_skills,
    summarize_feedback,
)
from tools.router.benchmark import run_frozen_benchmark

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestRealMultiSkillDiscoveryAndAuditFixes(unittest.TestCase):
    def test_simple_mode_discovers_both_new_skills_with_zero_hints(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        asked: list[str] = []
        answers: dict[str, dict[str, str]] = {}
        # Simulate a human who wants BOTH clear-writing and code-review, and NO private memory.
        desired = {
            "needs_prior_context": "no",
            "needs_code_review": "yes",
            "needs_writing_polish": "yes",
            "needs_debugging": "no",
            "needs_requirements": "no",
            "needs_codebase_map": "no",
            "needs_concise_output": "no",
            "needs_ui_audit": "no",
        }
        for _ in range(12):
            res = route_skills(catalog, human_answers=answers, mode="simple")
            if res["status"] != "ask":
                break
            qid = res["next_question"]["id"]
            self.assertEqual(res["next_question"]["tier"], "simple")
            asked.append(qid)
            answers[qid] = {"value": desired[qid], "source": "human"}

        self.assertEqual(res["status"], "ready")
        self.assertEqual(res["selected_ids"], ["clear-writing", "code-review"])
        self.assertNotIn("privacy_veto", asked)  # Zero privacy questions when memory not needed!

    def test_real_skill_combinations_only_one_both_neither_and_memory_plus_new(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        cases = [
            (
                "only_clear_writing",
                {"needs_prior_context": "no", "needs_code_review": "no", "needs_writing_polish": "yes"},
                "ready",
                ["clear-writing"],
            ),
            (
                "only_code_review",
                {"needs_prior_context": "no", "needs_code_review": "yes", "needs_writing_polish": "no"},
                "ready",
                ["code-review"],
            ),
            (
                "both_new_skills",
                {"needs_prior_context": "no", "needs_code_review": "yes", "needs_writing_polish": "yes"},
                "ready",
                ["clear-writing", "code-review"],
            ),
            (
                "neither_skill",
                {"needs_prior_context": "no", "needs_code_review": "no", "needs_writing_polish": "no"},
                "none",
                [],
            ),
            (
                "memory_plus_code_review",
                {
                    "needs_prior_context": "yes",
                    "needs_code_review": "yes",
                    "needs_writing_polish": "no",
                    "privacy_veto": "no",
                },
                "ready",
                ["code-review", "memory"],
            ),
            (
                "memory_vetoed_keeps_clear_writing",
                {
                    "needs_prior_context": "yes",
                    "needs_code_review": "no",
                    "needs_writing_polish": "yes",
                    "privacy_veto": "yes",
                },
                "ready",
                ["clear-writing"],
            ),
        ]
        for label, ans_map, exp_status, exp_sel in cases:
            with self.subTest(case=label):
                full_ans = {
                    "needs_debugging": "no",
                    "needs_requirements": "no",
                    "needs_codebase_map": "no",
                    "needs_concise_output": "no",
                    "needs_ui_audit": "no",
                }
                full_ans.update(ans_map)
                h = {k: {"value": v, "source": "human"} for k, v in full_ans.items()}
                res = route_skills(catalog, human_answers=h)
                self.assertEqual(res["status"], exp_status)
                self.assertEqual(res["selected_ids"], exp_sel)

    def test_load_and_cache_all_three_real_skills_with_verified_sha256(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            res = load_selected_skills(
                catalog,
                root=REPO_ROOT,
                skill_ids=["clear-writing", "code-review", "memory"],
                cache_dir=td,
            )
            self.assertTrue(res["ok"])
            self.assertEqual([s["skill_id"] for s in res["skills"]], ["clear-writing", "code-review", "memory"])
            self.assertEqual(res["skills"][0]["governance_status"], "experimental_routing_preview")
            self.assertEqual(res["skills"][1]["governance_status"], "experimental_routing_preview")
            self.assertEqual(res["skills"][2]["governance_status"], "governed_experimental")
            self.assertIn("# Clear Writing", res["skills"][0]["content"])
            self.assertIn("# Code Review", res["skills"][1]["content"])
            self.assertIn("# Memory", res["skills"][2]["content"])

            res2 = load_selected_skills(
                catalog,
                root=REPO_ROOT,
                skill_ids=["clear-writing", "code-review"],
                cache_dir=td,
            )
            self.assertTrue(all(s["cache_status"] == "hit" for s in res2["skills"]))

    def test_permutation_invariance_across_all_answer_orders(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        items = [
            ("needs_prior_context", "yes"),
            ("memory_action", "forget_or_delete"),
            ("storage_capability", "yes"),
            ("needs_code_review", "yes"),
        ]
        baseline = None
        for perm in itertools.permutations(items):
            h = {k: {"value": v, "source": "human"} for k, v in perm}
            res = route_skills(catalog, human_answers=h, stop=True)
            sig = (
                res["route_fingerprint"],
                res["selected_ids"],
                [(s["skill_id"], s["log_odds"], s["score"]) for s in res["scores"]],
            )
            if baseline is None:
                baseline = sig
            else:
                self.assertEqual(sig, baseline, f"Order sensitivity detected on {perm}")

    def test_correlated_evidence_damping_and_ai_reliability_discount(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        h_corr = {
            "needs_prior_context": {"value": "yes", "source": "human"},
            "memory_action": {"value": "forget_or_delete", "source": "human"},
            "storage_capability": {"value": "yes", "source": "human"},
            "privacy_veto": {"value": "no", "source": "human"},
        }
        undamped = route_skills(catalog, human_answers=h_corr, stop=True, group_damping_override=1.0)
        damped = route_skills(catalog, human_answers=h_corr, stop=True, group_damping_override=0.65)
        u_mem = next(s for s in undamped["scores"] if s["skill_id"] == "memory")
        d_mem = next(s for s in damped["scores"] if s["skill_id"] == "memory")
        self.assertLess(d_mem["log_odds"], u_mem["log_odds"])
        self.assertLess(d_mem["score"], u_mem["score"])

        # AI evidence is attenuated by ai_evidence_weight (0.60) vs human (1.0).
        h_one = route_skills(
            catalog,
            human_answers={"needs_code_review": {"value": "yes", "source": "human"}},
            stop=True,
        )
        a_one = route_skills(
            catalog,
            ai_evidence={"needs_code_review": {"value": "yes", "source": "ai"}},
            stop=True,
        )
        hc = next(s for s in h_one["scores"] if s["skill_id"] == "code-review")
        ac = next(s for s in a_one["scores"] if s["skill_id"] == "code-review")
        self.assertLess(ac["score"], hc["score"])
        self.assertAlmostEqual(ac["evidence_terms"][0]["source_weight"], 0.60, places=6)

    def test_skips_questions_with_nonpositive_net_information_gain(self) -> None:
        catalog = copy.deepcopy(load_router_catalog(REPO_ROOT))
        # Set burden=0.50 on all simple evidence questions (> ~0.41 EER) so net gain <= 0!
        for q in catalog["questions"]:
            if q.get("kind") == "evidence":
                q["burden"] = 0.50
        res = route_skills(catalog, mode="simple")
        self.assertEqual(res["status"], "none")
        self.assertIsNone(res["next_question"])
        self.assertEqual(res["stop_reason"], "nonpositive_net_information_gain")
        self.assertTrue(len(res["skipped_nonpositive_gain_questions"]) >= 3)


class TestFeedbackAndOptInCalibration(unittest.TestCase):
    def test_feedback_record_dedupe_privacy_and_summary_metrics(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td) / "state"
            route_path = Path(td) / "route.json"
            route_out = route_skills(
                catalog,
                human_answers={
                    "needs_prior_context": {"value": "yes", "source": "human"},
                    "needs_code_review": {"value": "yes", "source": "human"},
                    "needs_writing_polish": {"value": "no", "source": "human"},
                    "privacy_veto": {"value": "no", "source": "human"},
                },
            )
            route_path.write_text(json.dumps(route_out), encoding="utf-8")

            r1 = record_feedback(
                state_dir=state_dir,
                task_id="task-2026-001",
                completed=True,
                label_origin="human",
                route_json_path=route_path,
                helpful=["memory"],
                unhelpful=["code-review"],
                irrelevant=["clear-writing"],
                baseline_tokens=12000,
                actual_tokens=10000,
            )
            self.assertEqual(r1["status"], "recorded")
            self.assertFalse(r1["weights_modified"])

            # Identical repeat task_id deduplicates atomically.
            r1_dup = record_feedback(
                state_dir=state_dir,
                task_id="task-2026-001",
                completed=True,
                label_origin="human",
                route_json_path=route_path,
                helpful=["memory"],
                unhelpful=["code-review"],
                irrelevant=["clear-writing"],
                baseline_tokens=12000,
                actual_tokens=10000,
            )
            self.assertTrue(r1_dup["deduplicated"])
            self.assertEqual(r1_dup["total_records"], 1)

            # Conflicting repeat task_id is rejected (no silent overwrite).
            with self.assertRaises(RouterValidationError):
                record_feedback(
                    state_dir=state_dir,
                    task_id="task-2026-001",
                    completed=False,
                    label_origin="human",
                    route_json_path=route_path,
                    helpful=["memory"],
                )

            # Reject prompt-like task_id with spaces and reject secret-like strings.
            with self.assertRaises(RouterValidationError):
                record_feedback(
                    state_dir=state_dir,
                    task_id="summarize my secret prompt",
                    completed=True,
                    label_origin="human",
                    route_json_path=route_path,
                    helpful=["memory"],
                )
            with self.assertRaises(RouterValidationError):
                record_feedback(
                    state_dir=state_dir,
                    task_id="gh" + "p_" + "1234567890abcdef1234567890",
                    completed=True,
                    label_origin="human",
                    route_json_path=route_path,
                    helpful=["memory"],
                )

            # Verify zero raw answers or prompts are stored on disk!
            raw_disk = (state_dir / "feedback" / "records.json").read_text(encoding="utf-8")
            self.assertNotIn("needs_prior_context", raw_disk)
            self.assertNotIn("privacy_veto", raw_disk)
            self.assertNotIn("evidence_applied", raw_disk)

            # Summary produces exact metrics and safe nulls for undefined ratios.
            summary = summarize_feedback(load_feedback_records(state_dir))
            self.assertEqual(summary["total_tasks"], 1)
            self.assertEqual(summary["per_skill"]["memory"]["precision"], 1.0)
            self.assertEqual(summary["per_skill"]["memory"]["recall"], 1.0)
            self.assertEqual(summary["per_skill"]["code-review"]["precision"], 0.0)
            self.assertIsNone(summary["per_skill"]["code-review"]["recall"])  # 0 / (0 + 0) -> None!
            self.assertIsNone(summary["per_skill"]["clear-writing"]["precision"])
            self.assertEqual(summary["tokens"]["median_delta_tokens"], -2000.0)

            # Empty summary handles 0 records safely with None (no ZeroDivisionError).
            empty_sum = summarize_feedback([], label_origin="agent")
            self.assertEqual(empty_sum["total_tasks"], 0)
            self.assertIsNone(empty_sum["completion_rate"])
            self.assertIsNone(empty_sum["overall_brier_score"])

    def test_opt_in_calibration_excludes_agent_accepts_good_fit_rejects_bad_and_rolls_back(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td) / "state"
            # 1. Agent-only labels must be rejected for calibration.
            agent_recs = [
                {
                    "task_id": f"ag-{i:03d}",
                    "label_origin": "agent",
                    "predicted_scores": {"code-review": 0.90 if i % 2 == 0 else 0.10},
                    "predicted_raw_log_odds": {"code-review": 2.2 if i % 2 == 0 else -2.2},
                    "helpful": ["code-review"] if i % 2 == 0 else [],
                    "unhelpful": [],
                    "missed": [],
                    "irrelevant": [] if i % 2 == 0 else ["code-review"],
                }
                for i in range(20)
            ]
            rej_agent = fit_and_validate_calibration(agent_recs, state_dir=state_dir, save=True)
            self.assertFalse(rej_agent["accepted"])
            self.assertEqual(rej_agent["status"], "rejected_insufficient_data")
            self.assertEqual(rej_agent["agent_records_excluded"], 20)

            # 2. Systematically overconfident human-labeled dataset (raw log-odds too extreme / shifted)
            # -> calibration genuinely improves held-out Brier and reduces FP, so it is ACCEPTED!
            human_recs = []
            for i in range(30):
                is_pos = i % 3 == 0  # 10 positive, 20 negative
                # Raw model is biased too high (+1.8 on positives, +0.9 on half of negatives -> high FP!)
                if is_pos:
                    rlo = 2.4
                elif i % 2 == 0:
                    rlo = 0.85  # false positive at raw threshold 0.65 (sigmoid(0.85)=0.70)
                else:
                    rlo = -1.2
                p = 1.0 / (1.0 + math.exp(-rlo))
                selected = p >= 0.65
                human_recs.append(
                    {
                        "task_id": f"hum-{i:03d}",
                        "label_origin": "human",
                        "predicted_scores": {"code-review": round(p, 6)},
                        "predicted_raw_log_odds": {"code-review": rlo},
                        "helpful": ["code-review"] if (is_pos and selected) else [],
                        "unhelpful": ["code-review"] if (not is_pos and selected) else [],
                        "missed": ["code-review"] if (is_pos and not selected) else [],
                        "irrelevant": ["code-review"] if (not is_pos and not selected) else [],
                    }
                )
            acc = fit_and_validate_calibration(human_recs, state_dir=state_dir, save=True)
            self.assertTrue(acc["accepted"], acc)
            self.assertTrue(acc["activated"])
            self.assertEqual(acc["accepted_skills"], ["code-review"])
            self.assertGreater(acc["per_skill"]["code-review"]["holdout_brier_improvement"], 0.01)

            # Opt-in routing with saved calibration preserves raw_score and prior transparently.
            catalog = load_router_catalog(REPO_ROOT)
            cal_art = load_calibration_artifact(acc["artifact_path"])
            routed = route_skills(
                catalog,
                human_answers={"needs_code_review": {"value": "yes", "source": "human"}},
                stop=True,
                calibration=cal_art,
            )
            cr = next(s for s in routed["scores"] if s["skill_id"] == "code-review")
            self.assertTrue(cr["calibrated"])
            self.assertEqual(cr["prior"], 0.25)
            self.assertNotEqual(cr["raw_score"], cr["score"])

            # Rollback restores cleanly to uncalibrated-v1.
            rb = rollback_calibration(state_dir)
            self.assertTrue(rb["ok"])
            self.assertEqual(rb["active_version"], "uncalibrated-v1")

    def test_frozen_synthetic_benchmark_improves_out_of_sample_brier(self) -> None:
        report = run_frozen_benchmark(REPO_ROOT)
        self.assertTrue(report["synthetic"])
        self.assertEqual(report["holdout_cases"], 90)
        b_base = report["baseline_main_57d47b8_holdout"]["brier"]
        b_imp = report["improved_uncalibrated_holdout"]["brier"]
        self.assertEqual(b_base, 0.137402)
        self.assertEqual(b_imp, 0.121994)
        self.assertEqual(report["train_only_threshold_policy"]["selected_threshold"], 0.55)
        self.assertEqual(report["train_guarded_policy_holdout"]["false_positives"], 33)
        self.assertEqual(report["blind_seed_verification"]["baseline_formula_blind"]["brier"], 0.128742)
        self.assertEqual(report["blind_seed_verification"]["train_guarded_policy_blind"]["brier"], 0.111836)
        self.assertGreater(report["brier_improvement_improved_vs_baseline"]["ci95_low"], 0.0)

    def test_cli_default_threshold_055_baseline_065_and_ai_confirmation(self) -> None:
        def run_cli(*argv: str) -> tuple[int, dict]:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(list(argv))
            return code, json.loads(buf.getvalue())

        c_def, d_def = run_cli("route", "--json")
        self.assertEqual(c_def, 0)
        self.assertEqual(d_def["thresholds"]["select_threshold"], 0.55)
        self.assertEqual(d_def["thresholds"]["group_damping"], 0.65)
        self.assertEqual(d_def["thresholds"]["ai_evidence_weight"], 0.60)

        c_base, d_base = run_cli("route", "--json", "--scoring-policy", "baseline")
        self.assertEqual(c_base, 0)
        self.assertEqual(d_base["thresholds"]["select_threshold"], 0.65)
        self.assertEqual(d_base["thresholds"]["group_damping"], 1.0)
        self.assertEqual(d_base["thresholds"]["ai_evidence_weight"], 1.0)

        # AI-only evidence for memory under default 0.55 still requires human confirmation!
        c_ai, d_ai = run_cli(
            "route",
            "--json",
            "--answer",
            "needs_code_review=no",
            "--answer",
            "needs_writing_polish=no",
            "--ai-evidence",
            "needs_prior_context=yes",
            "--ai-evidence",
            "memory_action=forget_or_delete",
        )
        self.assertEqual(c_ai, 0)
        self.assertEqual(d_ai["status"], "ask")
        self.assertEqual(d_ai["next_question"]["id"], "confirm_private_intent")
        self.assertTrue(d_ai["next_question"]["confirmation_required"])
        self.assertEqual(d_ai["selected_ids"], [])

        # Even if AI also supplies privacy_veto=no, it NEVER counts as human clearance
        c_ai2, d_ai2 = run_cli(
            "route",
            "--json",
            "--max-questions",
            "6",
            "--answer",
            "needs_code_review=no",
            "--answer",
            "needs_writing_polish=no",
            "--ai-evidence",
            "needs_prior_context=yes",
            "--ai-evidence",
            "memory_action=forget_or_delete",
            "--ai-evidence",
            "privacy_veto=no",
        )
        self.assertEqual(c_ai2, 0)
        self.assertEqual(d_ai2["status"], "ask")
        self.assertEqual(d_ai2["next_question"]["id"], "confirm_private_intent")
        self.assertTrue(d_ai2["next_question"]["confirmation_required"])
        self.assertEqual(d_ai2["selected_ids"], [])

    def test_cli_feedback_and_calibrate_round_trip(self) -> None:
        def run_cli(*argv: str) -> tuple[int, dict]:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(list(argv))
            return code, json.loads(buf.getvalue())

        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td) / "state"
            route_file = Path(td) / "route.json"
            c_r, route_data = run_cli(
                "route",
                "--json",
                "--answer",
                "needs_prior_context=no",
                "--answer",
                "needs_code_review=yes",
                "--answer",
                "needs_writing_polish=no",
                "--answer",
                "needs_debugging=no",
                "--answer",
                "needs_requirements=no",
                "--answer",
                "needs_codebase_map=no",
                "--answer",
                "needs_concise_output=no",
                "--answer",
                "needs_ui_audit=no",
            )
            self.assertEqual(c_r, 0)
            route_file.write_text(json.dumps(route_data), encoding="utf-8")

            c_fb, fb_data = run_cli(
                "feedback",
                "record",
                "--task-id",
                "cli-task-001",
                "--completed",
                "yes",
                "--label-origin",
                "human",
                "--route-json",
                str(route_file),
                "--helpful",
                "code-review",
                "--irrelevant",
                "memory",
                "--irrelevant",
                "clear-writing",
                "--baseline-tokens",
                "8000",
                "--actual-tokens",
                "6500",
                "--state-dir",
                str(state_dir),
            )
            self.assertEqual(c_fb, 0)
            self.assertEqual(fb_data["status"], "recorded")

            c_sum, sum_data = run_cli("feedback", "summary", "--state-dir", str(state_dir))
            self.assertEqual(c_sum, 0)
            self.assertEqual(sum_data["total_tasks"], 1)
            self.assertEqual(sum_data["per_skill"]["code-review"]["precision"], 1.0)

            # Too few samples -> calibrate fit exits 1 with rejected_insufficient_data
            c_cal, cal_data = run_cli("calibrate", "fit", "--state-dir", str(state_dir))
            self.assertEqual(c_cal, 1)
            self.assertEqual(cal_data["status"], "rejected_insufficient_data")

            c_rb, rb_data = run_cli("calibrate", "rollback", "--state-dir", str(state_dir))
            self.assertEqual(c_rb, 0)
            self.assertEqual(rb_data["active_version"], "uncalibrated-v1")


if __name__ == "__main__":
    unittest.main()
