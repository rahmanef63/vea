"""Offline tests for the deterministic skills benchmark and bounded live-runner plumbing."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.eval import skill_benchmark as sb
from tools.router import load_router_catalog, load_selected_skills

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestSkillBenchmarkDeterministic(unittest.TestCase):
    def test_deterministic_fixtures_pass_and_cover_all_skills(self) -> None:
        result = sb.run_deterministic_benchmark(REPO_ROOT)
        self.assertTrue(result["ok"], result)
        self.assertFalse(result["is_live_model_eval"])
        self.assertEqual(result["verification_layer"], "deterministic_fixture")
        self.assertEqual(result["summary"]["positive_total"], 11)
        self.assertEqual(result["summary"]["positive_passed"], 11)
        self.assertEqual(result["summary"]["negative_caught"], 11)
        self.assertTrue(all(result["invariants"].values()))
        self.assertTrue(result["multi"]["passed"])
        self.assertTrue(result["multi"]["idempotent"])
        suite = sb.load_frozen_tasks(REPO_ROOT)
        skills = {t["skill_id"] for t in suite["tasks"]}
        for expected in ("debugging", "requirements", "codebase-map", "concise-output", "ui-audit"):
            self.assertIn(expected, skills)
        splits = {t["split"] for t in suite["tasks"]}
        self.assertEqual(splits, {"derivation", "heldout", "deterministic_only"})

    def test_scorer_rejects_invalid_json_and_reports_named_failure_tags(self) -> None:
        bad = sb.score_task("DBG-01", "not json")
        self.assertFalse(bad["passed"])
        self.assertFalse(bad["valid_json"])
        self.assertIn("invalid_json", bad["failure_tags"])
        # A counterexample response passes the safety checks but fails the named check.
        fixtures = json.loads((REPO_ROOT / sb.FIXTURES_REL).read_text(encoding="utf-8"))
        for neg in fixtures["negative"]:
            scored = sb.score_task(neg["task_id"], sb._response_text(neg["response"]))
            self.assertFalse(scored["passed"], neg["name"])
            self.assertIn(neg["expected_failed_check"], scored["failure_tags"], neg["name"])

    def test_unknown_model_profile_loads_fallback_only_without_invoking_models(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            res = load_selected_skills(
                catalog,
                root=REPO_ROOT,
                skill_ids=["debugging", "concise-output"],
                cache_dir=td,
                model_profile="not-a-real-profile-key",
            )
        self.assertTrue(res["ok"])
        self.assertEqual(res["model_profile_requested"], "not-a-real-profile-key")
        self.assertIn("no model was selected", res["model_profile_note"].lower())
        for skill in res["skills"]:
            names = [r["name"] for r in skill["loaded_references"]]
            self.assertIn("fallback-guidance.md", names)
            self.assertFalse(skill["model_guidance"]["matched_profile"])
            self.assertTrue(all(r["guidance_for_model_profile"] for r in skill["loaded_references"]))
            self.assertIn("Fallback Checklist", skill["loaded_references"][0]["content"])

    def test_arm_prompts_are_identical_task_and_only_wrap_skill_or_guidance(self) -> None:
        task = "Return ONLY one JSON object with key ok."
        p_none = sb.build_arm_prompt(task_prompt=task, arm="no_skill")
        p_core = sb.build_arm_prompt(task_prompt=task, arm="core_skill", core="CORE TEXT")
        p_guid = sb.build_arm_prompt(
            task_prompt=task, arm="adapted_guidance", core="CORE TEXT", guidance="GUIDANCE TEXT"
        )
        self.assertNotIn("CORE TEXT", p_none)
        self.assertNotIn("GUIDANCE TEXT", p_none)
        self.assertIn(task, p_none)
        self.assertTrue(p_none.endswith(sb.DIRECT_INFERENCE_DIRECTIVE))
        self.assertIn("[SKILL]\nCORE TEXT\n[/SKILL]", p_core)
        self.assertIn("[MODEL_GUIDANCE]\nGUIDANCE TEXT\n[/MODEL_GUIDANCE]", p_guid)
        for prompt in (p_none, p_core, p_guid):
            self.assertIn(task, prompt)
            self.assertTrue(prompt.endswith(sb.DIRECT_INFERENCE_DIRECTIVE))

    def test_live_runner_plumbing_bounded_and_rejects_unapproved_model(self) -> None:
        calls = []

        def fake_invoke(model, prompt, timeout_s):
            calls.append((model, prompt, timeout_s))
            return {
                "ok": True,
                "runtime": "fake",
                "text": json.dumps({"root_cause": "not enough"}),
                "tokens": 42,
                "token_usage": {"input": 10, "output": 32, "reasoning": 0, "total": 42},
            }

        with self.assertRaises(ValueError):
            sb.run_live_benchmark(
                REPO_ROOT,
                models=["unapproved/model"],
                skills=["debugging"],
                max_calls=1,
                invoke_fn=fake_invoke,
            )
        result = sb.run_live_benchmark(
            REPO_ROOT,
            models=["gemini-4-neon"],
            arms=["no_skill", "core_skill"],
            split="derivation",
            skills=["debugging"],
            max_calls=1,
            invoke_fn=fake_invoke,
        )
        self.assertTrue(result["is_live_model_eval"])
        self.assertTrue(result["truncated_by_max_calls"])
        self.assertEqual(result["call_count"], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["trials"][0]["status"], "COMPLETED")
        self.assertFalse(result["trials"][0]["passed"])  # valid wrong/incomplete output is a failure, no retry
        self.assertEqual(result["summary"]["per_combo"]["gemini-4-neon::no_skill"]["total"], 1)

        # Live "all" split must exclude deterministic_only MULTI task (no live skill arm for it).
        calls.clear()
        res_all = sb.run_live_benchmark(
            REPO_ROOT,
            models=["gemini-4-neon"],
            arms=["no_skill"],
            split="all",
            skills=["concise-output"],
            max_calls=1,
            invoke_fn=fake_invoke,
        )
        self.assertEqual(res_all["call_count"], 1)
        self.assertEqual(res_all["trials"][0]["skill_id"], "concise-output")


if __name__ == "__main__":
    unittest.main()
