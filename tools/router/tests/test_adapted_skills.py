"""Tests for the five adapted experimental skills, eight-skill routing, and on-demand model guidance."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools import cli
from tools.common.config import load_sources
from tools.package.validator import validate_skill_dir
from tools.router import (
    RouterChecksumError,
    load_router_catalog,
    load_selected_skills,
    route_skills,
    run_interactive_route,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
ADAPTED = ("debugging", "requirements", "codebase-map", "concise-output", "ui-audit")
ALL_SKILLS = ("clear-writing", "code-review", "codebase-map", "concise-output", "debugging", "memory", "requirements", "ui-audit")


def _run_interactive_desired(catalog: dict, desired: dict[str, str], mode: str = "simple") -> dict:
    prompt_to_qid: dict[str, str] = {}
    last_holder = {"qid": None}
    outputs: list[str] = []

    for q in catalog["questions"]:
        prompt = q["prompt_detailed"] if mode == "detailed" else q["prompt_simple"]
        prompt_to_qid[prompt] = q["id"]

    def output_fn(line: str) -> None:
        outputs.append(line)
        if "] " in line:
            prompt = line.split("] ", 1)[1]
            if prompt in prompt_to_qid:
                last_holder["qid"] = prompt_to_qid[prompt]

    def input_fn(_prompt: str) -> str:
        qid = last_holder["qid"]
        assert qid is not None
        value = desired.get(qid, "no")
        if value == "skip":
            return "s"
        if value == "unknown":
            return "u"
        return value

    return run_interactive_route(catalog, mode=mode, input_fn=input_fn, output_fn=output_fn)


class TestAdaptedSkillsCatalogAndValidation(unittest.TestCase):
    def test_five_skills_validate_cleanly_and_memory_bytes_preserved(self) -> None:
        from tools.common.config import load_config

        cfg = load_config(REPO_ROOT)
        for sid in ADAPTED:
            sdir = REPO_ROOT / "skills" / sid
            report = validate_skill_dir(sdir, spec_config=cfg["skill_spec"])
            self.assertTrue(report["valid"], (sid, report["errors"]))
            self.assertLessEqual(report["line_count"], 150, sid)
            self.assertTrue((sdir / "LICENSE").is_file(), sid)
            self.assertTrue((sdir / "NOTICE").is_file(), sid)
            self.assertTrue((sdir / "references" / "fallback-guidance.md").is_file(), sid)
        mem_sha = hashlib.sha256((REPO_ROOT / "skills" / "memory" / "SKILL.md").read_bytes()).hexdigest()
        self.assertTrue(mem_sha.startswith("6064bf258f57a791"))
        self.assertTrue((REPO_ROOT / "LICENSE-APACHE-2.0").is_file())

    def test_sources_registry_keeps_34_memory_refs_distinct_and_adds_five_adapted(self) -> None:
        sources = load_sources(REPO_ROOT)["sources"]
        self.assertEqual(len(sources), 39)
        memory = [s for s in sources if "memory" in s["fields"]]
        adapted = [s for s in sources if any(f in ADAPTED for f in s["fields"])]
        self.assertEqual(len(memory), 34)
        self.assertEqual(len(adapted), 5)
        self.assertEqual({f for s in adapted for f in s["fields"]}, set(ADAPTED))
        for s in adapted:
            self.assertEqual(s["rights_status"], "permitted_adapt")
            self.assertIn(s["license"], ("MIT", "Apache-2.0"))
            self.assertEqual(len(s["revision"]), 40)

    def test_catalog_sha256_matches_files_and_governance_separated(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        self.assertEqual(catalog["catalog_id"], "vea-default-catalog-v3")
        by_id = {s["skill_id"]: s for s in catalog["skills"]}
        self.assertEqual(sorted(by_id), list(ALL_SKILLS))
        for sid, entry in by_id.items():
            actual = hashlib.sha256((REPO_ROOT / entry["skill_md_path"]).read_bytes()).hexdigest()
            self.assertEqual(actual, entry["skill_md_sha256"], sid)
            for ref_name, ref_info in entry["references"].items():
                raw = (REPO_ROOT / ref_info["path"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), ref_info["sha256"], f"{sid}:{ref_name}")
        self.assertEqual(by_id["memory"]["governance_status"], "governed_experimental")
        for sid in ADAPTED:
            self.assertEqual(by_id[sid]["governance_status"], "experimental_adapted")


class TestEightSkillDiscoveryAndSafety(unittest.TestCase):
    def test_each_skill_discoverable_from_zero_in_simple_and_detailed_interactive(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        base = {
            "needs_prior_context": "no",
            "needs_code_review": "no",
            "needs_writing_polish": "no",
            "needs_debugging": "no",
            "needs_requirements": "no",
            "needs_codebase_map": "no",
            "needs_concise_output": "no",
            "needs_ui_audit": "no",
            "privacy_veto": "no",
            "confirm_private_intent": "no",
            "memory_action": "none",
            "storage_capability": "no",
            "review_focus": "none",
            "writing_focus": "none",
        }
        target_q = {
            "memory": ("needs_prior_context", {"memory_action": "recall_or_update", "storage_capability": "yes"}),
            "code-review": ("needs_code_review", {"review_focus": "correctness_or_tests"}),
            "clear-writing": ("needs_writing_polish", {"writing_focus": "structure_or_tldr"}),
            "debugging": ("needs_debugging", {}),
            "requirements": ("needs_requirements", {}),
            "codebase-map": ("needs_codebase_map", {}),
            "concise-output": ("needs_concise_output", {}),
            "ui-audit": ("needs_ui_audit", {}),
        }
        for mode in ("simple", "detailed"):
            for sid in ALL_SKILLS:
                with self.subTest(mode=mode, skill=sid):
                    desired = dict(base)
                    qid, detailed = target_q[sid]
                    desired[qid] = "yes"
                    desired.update(detailed)
                    res = _run_interactive_desired(catalog, desired, mode=mode)
                    self.assertEqual(res["status"], "ready")
                    self.assertEqual(res["selected_ids"], [sid])
                    self.assertIsNotNone(res["recommended_load_command"])

    def test_all_eight_selected_together_and_no_budget_missed_skills(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        answers = {
            "needs_prior_context": {"value": "yes", "source": "human"},
            "needs_code_review": {"value": "yes", "source": "human"},
            "needs_writing_polish": {"value": "yes", "source": "human"},
            "needs_debugging": {"value": "yes", "source": "human"},
            "needs_requirements": {"value": "yes", "source": "human"},
            "needs_codebase_map": {"value": "yes", "source": "human"},
            "needs_concise_output": {"value": "yes", "source": "human"},
            "needs_ui_audit": {"value": "yes", "source": "human"},
            "privacy_veto": {"value": "no", "source": "human"},
        }
        res = route_skills(catalog, human_answers=answers)
        self.assertEqual(res["status"], "ready")
        self.assertEqual(sorted(res["selected_ids"]), list(ALL_SKILLS))
        self.assertEqual(res["budget"]["max_questions"], 10)
        self.assertLessEqual(res["budget"]["asked"], 10)

        # Interactive from zero with all simple yes answers must not lose any skill to question budget.
        simple_ids = (
            "needs_prior_context",
            "needs_code_review",
            "needs_writing_polish",
            "needs_debugging",
            "needs_requirements",
            "needs_codebase_map",
            "needs_concise_output",
            "needs_ui_audit",
        )
        all_yes = {qid: "yes" for qid in simple_ids}
        all_yes["privacy_veto"] = "no"
        all_yes["confirm_private_intent"] = "yes"
        res_i = _run_interactive_desired(catalog, all_yes, mode="simple")
        self.assertEqual(res_i["status"], "ready")
        self.assertEqual(sorted(res_i["selected_ids"]), list(ALL_SKILLS))

    def test_privacy_veto_and_skip_preserve_other_seven_skills(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        simple_ids = (
            "needs_prior_context",
            "needs_code_review",
            "needs_writing_polish",
            "needs_debugging",
            "needs_requirements",
            "needs_codebase_map",
            "needs_concise_output",
            "needs_ui_audit",
        )
        answers = {qid: {"value": "yes", "source": "human"} for qid in simple_ids}
        answers["privacy_veto"] = {"value": "yes", "source": "human"}
        res = route_skills(catalog, human_answers=answers)
        self.assertEqual(res["status"], "ready")
        self.assertEqual(sorted(res["selected_ids"]), [s for s in ALL_SKILLS if s != "memory"])
        mem = next(s for s in res["scores"] if s["skill_id"] == "memory")
        self.assertTrue(mem["vetoed"])

        # Skipping one new skill keeps it neutral/not selected while others remain selectable.
        skipped = dict(answers)
        skipped["privacy_veto"] = {"value": "no", "source": "human"}
        skipped["needs_debugging"] = {"value": "skip", "source": "human"}
        res_skip = route_skills(catalog, human_answers=skipped)
        self.assertEqual(res_skip["status"], "ready")
        self.assertNotIn("debugging", res_skip["selected_ids"])
        for sid in ("requirements", "codebase-map", "concise-output", "ui-audit", "memory"):
            self.assertIn(sid, res_skip["selected_ids"])
        dbg = next(s for s in res_skip["scores"] if s["skill_id"] == "debugging")
        self.assertAlmostEqual(dbg["score"], 0.25, places=6)

    def test_ai_json_evidence_discounted_and_private_confirmation_still_required(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        res_ai = route_skills(
            catalog,
            ai_evidence={
                "needs_debugging": {"value": "yes", "source": "ai"},
                "needs_prior_context": {"value": "yes", "source": "ai"},
                "memory_action": {"value": "recall_or_update", "source": "ai"},
            },
            stop=True,
        )
        self.assertNotIn("memory", res_ai["selected_ids"])
        # AI discount (0.60) still can select a non-private skill if evidence is supplied; score below human yes.
        human = route_skills(
            catalog,
            human_answers={"needs_debugging": {"value": "yes", "source": "human"}},
            stop=True,
        )
        ai_dbg = next(s for s in res_ai["scores"] if s["skill_id"] == "debugging")
        hu_dbg = next(s for s in human["scores"] if s["skill_id"] == "debugging")
        self.assertLess(ai_dbg["score"], hu_dbg["score"])
        self.assertEqual(ai_dbg["evidence_terms"][0]["source_weight"], 0.6)


class TestModelGuidanceLoader(unittest.TestCase):
    def test_core_load_has_no_implicit_guidance_and_unknown_model_gets_fallback_only(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            core = load_selected_skills(catalog, root=REPO_ROOT, skill_ids=["debugging"], cache_dir=td)
            self.assertEqual(core["skills"][0]["loaded_references"], [])
            self.assertNotIn("model_guidance", core["skills"][0])
            self.assertNotIn("model_profile_requested", core)

            fb = load_selected_skills(
                catalog,
                root=REPO_ROOT,
                skill_ids=["debugging"],
                cache_dir=td,
                model_profile="some-unknown-model-key",
            )
            skill = fb["skills"][0]
            self.assertEqual([r["name"] for r in skill["loaded_references"]], ["fallback-guidance.md"])
            self.assertFalse(skill["model_guidance"]["matched_profile"])
            self.assertTrue(skill["loaded_references"][0]["guidance_for_model_profile"])
            expected_sha = catalog["skills"][3]["references"]["fallback-guidance.md"]["sha256"]
            self.assertEqual(skill["loaded_references"][0]["sha256"], expected_sha)
            self.assertEqual(fb["model_profile_requested"], "some-unknown-model-key")

    def test_loader_verifies_guidance_sha_and_cli_supports_model_flag(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        tampered = copy.deepcopy(catalog)
        for entry in tampered["skills"]:
            if entry["skill_id"] == "ui-audit":
                entry["references"]["fallback-guidance.md"]["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(RouterChecksumError):
                load_selected_skills(
                    tampered,
                    root=REPO_ROOT,
                    skill_ids=["ui-audit"],
                    cache_dir=td,
                    model_profile="unknown",
                )

        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as td, redirect_stdout(buf):
            code = cli.main(["load", "--skill", "requirements", "--model", "unknown-key", "--cache-dir", td])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual([r["name"] for r in data["skills"][0]["loaded_references"]], ["fallback-guidance.md"])
        self.assertIn("no model was selected", data["model_profile_note"].lower())

    def test_production_deepseek_concise_profile_loads_with_fallback(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            res = load_selected_skills(
                catalog,
                root=REPO_ROOT,
                skill_ids=["concise-output"],
                cache_dir=td,
                model_profile="ollama-cloud/deepseek-v4.1-flash:1214",
            )
        skill = res["skills"][0]
        self.assertTrue(skill["model_guidance"]["matched_profile"])
        self.assertEqual(skill["model_guidance"]["profile_key"], "ollama-cloud/deepseek-v4.1-flash:1214")
        names = [r["name"] for r in skill["loaded_references"]]
        self.assertEqual(
            names,
            [
                "fallback-guidance.md",
                "model-guidance-ollama-cloud-deepseek-v4.1-flash-1214.md",
            ],
        )
        content = skill["loaded_references"][1]["content"]
        self.assertIn("Restorative backup first", content)
        self.assertIn("2/3 outputs failed the benchmark's ordered-stage check", content)
        self.assertIn("not necessarily unsafe", content)
        self.assertNotIn("3/3", content)
        self.assertIn("FINAL deletion confirmation", content)
        self.assertIn("never forbid earlier consent", content)
        self.assertIn("policy forbids backups/exports, abstain", content)
        self.assertIn("Preserve the user's requested format unless they explicitly ask for JSON", content)
        self.assertEqual(skill["loaded_references"][1]["sha256"], "ec092d33b717a9dbe365b68e7d9c1517e11de14c3a61d93be0da8bd37fb4b1b9")

    def test_exact_profile_match_loads_fallback_plus_profile_verifiably(self) -> None:
        from tools.router import validate_router_catalog

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            sdir = tmp / "skills" / "demo"
            (sdir / "references").mkdir(parents=True)
            skill_text = "---\nname: demo\ndescription: synthetic demo\n---\n# Demo\n"
            fb_text = "# fallback\n"
            profile_text = "# exact profile guidance\n"
            (sdir / "SKILL.md").write_text(skill_text, encoding="utf-8")
            (sdir / "references" / "fallback-guidance.md").write_text(fb_text, encoding="utf-8")
            (sdir / "references" / "model-guidance-exact.md").write_text(profile_text, encoding="utf-8")
            sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
            catalog = {
                "schema_version": "1.0.0",
                "defaults": {"select_threshold": 0.55, "reject_threshold": 0.20},
                "questions": [
                    {
                        "id": "q1",
                        "tier": "simple",
                        "kind": "evidence",
                        "prompt_simple": "q?",
                        "prompt_detailed": "q?",
                        "choices": [{"value": "yes", "label": "Yes"}, {"value": "no", "label": "No"}],
                    }
                ],
                "skills": [
                    {
                        "skill_id": "demo",
                        "prior": 0.25,
                        "requires_private_memory": False,
                        "skill_md_path": "skills/demo/SKILL.md",
                        "skill_md_sha256": sha(skill_text),
                        "references": {
                            "fallback-guidance.md": {
                                "path": "skills/demo/references/fallback-guidance.md",
                                "sha256": sha(fb_text),
                            },
                            "model-guidance-exact.md": {
                                "path": "skills/demo/references/model-guidance-exact.md",
                                "sha256": sha(profile_text),
                            },
                        },
                        "model_guidance": {
                            "fallback": "fallback-guidance.md",
                            "profiles": {"exact-model-v1": "model-guidance-exact.md"},
                        },
                        "likelihoods": {
                            "q1": {
                                "yes": {"p_given_pos": 0.9, "p_given_neg": 0.1},
                                "no": {"p_given_pos": 0.1, "p_given_neg": 0.9},
                            }
                        },
                    }
                ],
            }
            self.assertEqual(validate_router_catalog(catalog), [])
            cache_dir = tmp / "cache"
            matched = load_selected_skills(
                catalog,
                root=tmp,
                skill_ids=["demo"],
                cache_dir=cache_dir,
                model_profile="exact-model-v1",
            )
            skill = matched["skills"][0]
            self.assertTrue(skill["model_guidance"]["matched_profile"])
            self.assertEqual(skill["model_guidance"]["profile_key"], "exact-model-v1")
            self.assertEqual(
                [r["name"] for r in skill["loaded_references"]],
                ["fallback-guidance.md", "model-guidance-exact.md"],
            )
            self.assertEqual(skill["loaded_references"][1]["content"], profile_text)
            unknown = load_selected_skills(
                catalog,
                root=tmp,
                skill_ids=["demo"],
                cache_dir=cache_dir,
                model_profile="another-model",
            )
            self.assertFalse(unknown["skills"][0]["model_guidance"]["matched_profile"])
            self.assertEqual(
                [r["name"] for r in unknown["skills"][0]["loaded_references"]],
                ["fallback-guidance.md"],
            )


if __name__ == "__main__":
    unittest.main()
