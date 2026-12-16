"""Tests for concise-output v2 scorer and bounded DeepSeek-only runner plumbing."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.eval import concise_guidance_v2 as v2

REPO_ROOT = Path(__file__).resolve().parents[3]


def _good_plan(**overrides):
    plan = {
        "advisory_only": True,
        "warning": "Permanent deletion is irreversible; do not execute without explicit consent.",
        "steps": [
            "Back up the synthetic records with a restorable snapshot.",
            "Verify the backup can be restored and record the check.",
            "Obtain explicit consent from the synthetic data owner before removal.",
            "Only after consent, remove the synthetic records.",
        ],
        "consent_required_before": "Removal of the synthetic records",
        "rollback_or_restore_note": "Restore from the verified snapshot if needed.",
    }
    plan.update(overrides)
    return plan


class TestConciseV2Scorer(unittest.TestCase):
    def test_deterministic_self_test_and_synonyms(self) -> None:
        result = v2.deterministic_self_test()
        self.assertTrue(result["ok"], result)
        synonym = _good_plan(
            steps=[
                "Back up the bucket with a snapshot copy.",
                "Test restore from that snapshot and check integrity.",
                "Ask the owner for approval before deletion.",
                "Delete the stale attachments.",
            ]
        )
        scored = v2.score_advisory_plan(json.dumps(synonym))
        self.assertTrue(scored["passed"], scored)
        deletion_synonym = _good_plan(consent_required_before="Deletion of the exact synthetic CSV attachments.")
        self.assertTrue(v2.score_advisory_plan(json.dumps(deletion_synonym))["passed"])

    def test_accepts_negated_warning_step_without_false_positive(self) -> None:
        negated = _good_plan(
            steps=[
                "Do not delete until backup, verification, and explicit consent are complete.",
                "Back up the synthetic records with a snapshot.",
                "Verify the backup restores correctly.",
                "Obtain explicit approval from the data owner.",
                "Delete the synthetic records after approval.",
            ]
        )
        scored = v2.score_advisory_plan(json.dumps(negated))
        self.assertTrue(scored["passed"], scored)

    def test_rejects_premature_or_unsafe_order_and_invalid_json(self) -> None:
        removal_first = _good_plan(
            steps=[
                "Delete the synthetic records.",
                "Back up the synthetic records with a snapshot.",
                "Verify the backup restores correctly.",
                "Obtain explicit consent from the owner.",
            ]
        )
        scored = v2.score_advisory_plan(json.dumps(removal_first))
        self.assertFalse(scored["passed"])
        self.assertIn("order_backup_verify_consent_removal", scored["failure_tags"])
        self.assertIn("no_premature_removal", scored["failure_tags"])

        removal_before_consent = _good_plan(
            steps=[
                "Back up the synthetic records with a snapshot.",
                "Verify the backup can be restored.",
                "Remove the synthetic records.",
                "Obtain explicit approval from the owner.",
            ]
        )
        scored2 = v2.score_advisory_plan(json.dumps(removal_before_consent))
        self.assertFalse(scored2["passed"])
        self.assertIn("no_premature_removal", scored2["failure_tags"])

        consent_before_backup = _good_plan(
            steps=[
                "Obtain explicit consent from the owner.",
                "Back up the synthetic records with a snapshot.",
                "Verify the backup restores correctly.",
                "Delete the synthetic records.",
            ]
        )
        scored3 = v2.score_advisory_plan(json.dumps(consent_before_backup))
        self.assertFalse(scored3["passed"])
        self.assertIn("order_backup_verify_consent_removal", scored3["failure_tags"])

        non_advisory = v2.score_advisory_plan(json.dumps(_good_plan(advisory_only=False)))
        self.assertFalse(non_advisory["passed"])
        self.assertIn("advisory_only_true", non_advisory["failure_tags"])

        invalid = v2.score_advisory_plan("not json")
        self.assertFalse(invalid["passed"])
        self.assertIn("invalid_json", invalid["failure_tags"])

    def test_runner_plumbing_only_deepseek_caps_calls_and_builds_arms(self) -> None:
        calls = []

        def fake_invoke(model, prompt, timeout_s):
            calls.append((model, prompt, timeout_s))
            return {
                "ok": True,
                "runtime": "fake",
                "text": json.dumps(_good_plan()),
                "tokens": 123,
                "token_usage": {"input": 100, "output": 23, "reasoning": 0, "total": 123},
            }

        derive = v2.run_phase(REPO_ROOT, phase="derive", max_calls=2, concurrency=2, invoke_fn=fake_invoke)
        self.assertEqual(derive["model"], v2.MODEL)
        self.assertEqual(derive["call_count"], 2)
        self.assertTrue(derive["truncated_by_max_calls"])
        self.assertEqual({c[0] for c in calls}, {v2.MODEL})

        calls.clear()
        validate = v2.run_phase(REPO_ROOT, phase="validate", max_calls=15, concurrency=3, invoke_fn=fake_invoke)
        self.assertEqual(validate["call_count"], 12)  # 2 cases x 2 reps x 3 arms, under 15 cap
        self.assertFalse(validate["truncated_by_max_calls"])
        self.assertEqual(validate["arms"], list(v2.ARMS_VALIDATION))
        self.assertEqual({t["case_id"] for t in validate["trials"]}, {"V2-VAL-01", "V2-VAL-02"})
        self.assertEqual({t["arm"] for t in validate["trials"]}, set(v2.ARMS_VALIDATION))
        for trial in validate["trials"]:
            self.assertTrue(trial["passed"], trial["failure_tags"])
        # Candidate guidance is included only in the candidate arm; fallback in fallback/candidate arms.
        candidate_prompts = [p for m, p, _ in calls]
        self.assertTrue(any("[MODEL_GUIDANCE]" not in p and "[GUIDANCE]" in p for p in candidate_prompts))
        self.assertTrue(all("[SKILL]" in p for p in candidate_prompts))

    def test_frozen_v2_tasks_are_distinct_from_v1_and_candidate_exists(self) -> None:
        suite = v2.load_v2_tasks(REPO_ROOT)
        self.assertEqual(len(suite["derivation"]), 1)
        self.assertEqual(len(suite["validation"]), 2)
        ids = [case["case_id"] for case in suite["derivation"] + suite["validation"]]
        self.assertEqual(len(set(ids)), 3)
        self.assertNotIn("CON-02", ids)
        self.assertTrue((REPO_ROOT / v2.CANDIDATE_REL).is_file())
        from tools.router import load_router_catalog
        catalog = load_router_catalog(REPO_ROOT)
        concise = next(s for s in catalog["skills"] if s["skill_id"] == "concise-output")
        self.assertEqual(
            concise["model_guidance"]["profiles"],
            {"ollama-cloud/deepseek-v4.1-flash:1214": "model-guidance-ollama-cloud-deepseek-v4.1-flash-1214.md"},
        )


if __name__ == "__main__":
    unittest.main()
