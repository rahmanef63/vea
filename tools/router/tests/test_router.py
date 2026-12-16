"""Comprehensive offline unit & CLI tests for VEA deterministic router and selective loader."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import cli
from tools.router import (
    RouterChecksumError,
    RouterSecurityError,
    RouterValidationError,
    binary_entropy,
    expected_entropy_reduction,
    load_router_catalog,
    load_selected_skills,
    parse_answer_args,
    route_skills,
    run_interactive_route,
    validate_router_catalog,
)

REPO_ROOT = Path(__file__).resolve().parents[3]

NEW_SKILL_SIMPLE_ANSWERS = {
    "needs_debugging": {"value": "no", "source": "human"},
    "needs_requirements": {"value": "no", "source": "human"},
    "needs_codebase_map": {"value": "no", "source": "human"},
    "needs_concise_output": {"value": "no", "source": "human"},
    "needs_ui_audit": {"value": "no", "source": "human"},
}


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _make_synthetic_multi_skill_workspace(tmp_root: Path) -> tuple[Path, dict]:
    """Create a clearly labeled SYNTHETIC 3-skill catalog + local SKILL.md files."""
    skills_content = {
        "memory": "---\nname: memory\ndescription: synthetic memory\n---\n# Synthetic Memory\n",
        "testing": "---\nname: testing\ndescription: synthetic testing\n---\n# Synthetic Testing\n",
        "deployment": "---\nname: deployment\ndescription: synthetic deployment\n---\n# Synthetic Deployment\n",
    }
    shas: dict[str, str] = {}
    for sid, content in skills_content.items():
        sdir = tmp_root / "skills" / sid
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "SKILL.md").write_text(content, encoding="utf-8")
        shas[sid] = _sha256_text(content)

    catalog = {
        "schema_version": "1.0.0",
        "catalog_id": "synthetic-multi-skill-test",
        "synthetic": True,
        "defaults": {
            "select_threshold": 0.65,
            "reject_threshold": 0.20,
            "min_eer_bits": 0.02,
            "simple_max_questions": 4,
            "detailed_max_questions": 6,
            "cache_max_entries": 2,
            "cache_max_bytes": 4096,
        },
        "questions": [
            {
                "id": "needs_prior_context",
                "tier": "simple",
                "kind": "evidence",
                "burden": 0.02,
                "prompt_simple": "Need prior user/project context?",
                "prompt_detailed": "Need prior user/project memory context?",
                "choices": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"},
                ],
            },
            {
                "id": "needs_tests",
                "tier": "simple",
                "kind": "evidence",
                "burden": 0.02,
                "prompt_simple": "Need automated test authoring or debugging?",
                "prompt_detailed": "Need deterministic unit/integration test work?",
                "choices": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"},
                ],
            },
            {
                "id": "needs_deploy",
                "tier": "detailed",
                "kind": "evidence",
                "burden": 0.04,
                "prompt_simple": "Need deployment or release verification?",
                "prompt_detailed": "Need deployment rollout or rollback checks?",
                "choices": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"},
                ],
            },
            {
                "id": "privacy_veto",
                "tier": "simple",
                "kind": "veto",
                "burden": 0.02,
                "prompt_simple": "Forbid private memory?",
                "prompt_detailed": "Apply hard private-memory veto?",
                "choices": [
                    {"value": "no", "label": "No"},
                    {"value": "yes", "label": "Yes"},
                ],
                "veto_values": ["yes"],
            },
            {
                "id": "confirm_private_intent",
                "tier": "simple",
                "kind": "confirmation",
                "burden": 0.01,
                "prompt_simple": "Confirm private memory intent?",
                "prompt_detailed": "Confirm human intent for private memory?",
                "choices": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"},
                ],
                "confirm_values": ["yes"],
                "deny_values": ["no"],
            },
        ],
        "skills": [
            {
                "skill_id": "memory",
                "version": "0.0.1-synthetic",
                "channel": "experimental",
                "synthetic": True,
                "skill_md_path": "skills/memory/SKILL.md",
                "skill_md_sha256": shas["memory"],
                "references": {},
                "summary": "Synthetic memory skill",
                "requires_private_memory": True,
                "prior": 0.25,
                "likelihoods": {
                    "needs_prior_context": {
                        "yes": {"p_given_pos": 0.92, "p_given_neg": 0.12},
                        "no": {"p_given_pos": 0.08, "p_given_neg": 0.88},
                    }
                },
            },
            {
                "skill_id": "testing",
                "version": "0.0.1-synthetic",
                "channel": "experimental",
                "synthetic": True,
                "skill_md_path": "skills/testing/SKILL.md",
                "skill_md_sha256": shas["testing"],
                "references": {},
                "summary": "Synthetic testing skill",
                "requires_private_memory": False,
                "prior": 0.25,
                "likelihoods": {
                    "needs_tests": {
                        "yes": {"p_given_pos": 0.90, "p_given_neg": 0.10},
                        "no": {"p_given_pos": 0.10, "p_given_neg": 0.90},
                    }
                },
            },
            {
                "skill_id": "deployment",
                "version": "0.0.1-synthetic",
                "channel": "experimental",
                "synthetic": True,
                "skill_md_path": "skills/deployment/SKILL.md",
                "skill_md_sha256": shas["deployment"],
                "references": {},
                "summary": "Synthetic deployment skill",
                "requires_private_memory": False,
                "prior": 0.25,
                "likelihoods": {
                    "needs_deploy": {
                        "yes": {"p_given_pos": 0.90, "p_given_neg": 0.10},
                        "no": {"p_given_pos": 0.10, "p_given_neg": 0.90},
                    }
                },
            },
        ],
    }
    cat_path = tmp_root / "router.json"
    cat_path.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    return cat_path, catalog


class TestRouterCatalogAndValidation(unittest.TestCase):
    def test_production_catalog_valid_and_separates_governed_vs_preview_skills(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        self.assertEqual(validate_router_catalog(catalog), [])
        self.assertFalse(catalog["synthetic"])
        by_id = {s["skill_id"]: s for s in catalog["skills"]}
        self.assertEqual(
            sorted(by_id.keys()),
            [
                "clear-writing",
                "code-review",
                "codebase-map",
                "concise-output",
                "debugging",
                "memory",
                "requirements",
                "ui-audit",
            ],
        )
        self.assertEqual(by_id["memory"]["governance_status"], "governed_experimental")
        self.assertTrue(by_id["memory"]["governed_eval"])
        for preview_id in ("clear-writing", "code-review"):
            self.assertEqual(by_id[preview_id]["governance_status"], "experimental_routing_preview")
            self.assertFalse(by_id[preview_id]["governed_eval"])
            self.assertFalse(by_id[preview_id]["requires_private_memory"])
            self.assertFalse(by_id[preview_id]["synthetic"])
        for adapted_id in ("debugging", "requirements", "codebase-map", "concise-output", "ui-audit"):
            self.assertEqual(by_id[adapted_id]["governance_status"], "experimental_adapted")
            self.assertFalse(by_id[adapted_id]["governed_eval"])
            self.assertFalse(by_id[adapted_id]["requires_private_memory"])
            self.assertFalse(by_id[adapted_id]["synthetic"])
            self.assertIn("fallback-guidance.md", by_id[adapted_id]["references"])
            self.assertEqual(by_id[adapted_id]["model_guidance"]["fallback"], "fallback-guidance.md")

    def test_invalid_catalog_rejects_bad_priors_paths_and_reserved_choices(self) -> None:
        catalog = copy.deepcopy(load_router_catalog(REPO_ROOT))
        catalog["skills"][0]["prior"] = 1.0
        catalog["skills"][0]["skill_md_path"] = "../outside/SKILL.md"
        catalog["questions"][0]["choices"].append({"value": "unknown", "label": "bad"})
        errors = validate_router_catalog(catalog)
        self.assertTrue(any("prior" in e for e in errors), errors)
        self.assertTrue(any("traversal" in e or "stay under" in e for e in errors), errors)
        self.assertTrue(any("reserved" in e for e in errors), errors)

    def test_route_indexes_only_metadata_and_never_reads_skill_md_body(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        orig_read_text = Path.read_text
        orig_read_bytes = Path.read_bytes
        touched: list[str] = []

        def spy_text(self_path: Path, *args, **kwargs):
            touched.append(str(self_path))
            return orig_read_text(self_path, *args, **kwargs)

        def spy_bytes(self_path: Path, *args, **kwargs):
            touched.append(str(self_path))
            return orig_read_bytes(self_path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", spy_text), mock.patch.object(
            Path, "read_bytes", spy_bytes
        ):
            res = route_skills(
                catalog,
                human_answers={
                    "needs_prior_context": {"value": "yes", "source": "human"},
                    "needs_code_review": {"value": "no", "source": "human"},
                    "needs_writing_polish": {"value": "no", "source": "human"},
                    "needs_debugging": {"value": "no", "source": "human"},
                    "needs_requirements": {"value": "no", "source": "human"},
                    "needs_codebase_map": {"value": "no", "source": "human"},
                    "needs_concise_output": {"value": "no", "source": "human"},
                    "needs_ui_audit": {"value": "no", "source": "human"},
                    "privacy_veto": {"value": "no", "source": "human"},
                },
            )
        self.assertEqual(res["status"], "ready")
        self.assertEqual(res["selected_ids"], ["memory"])
        self.assertFalse(res["safety"]["skill_bodies_loaded"])
        self.assertFalse(any("SKILL.md" in p or "references" in p for p in touched), touched)


class TestBayesianOddsAndAdaptiveQuestions(unittest.TestCase):
    def test_exact_bayesian_log_odds_math_and_deduplication(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        # Prior = 0.25 -> log_odds = ln(1/3) = -1.098612...
        # needs_prior_context=yes -> LR = 0.92 / 0.12 = 7.666667 -> posterior = 0.71875
        parsed, dups = parse_answer_args(
            [
                "needs_prior_context=yes",
                "needs_prior_context=yes",
                "needs_code_review=no",
                "needs_writing_polish=no",
                "needs_debugging=no",
                "needs_requirements=no",
                "needs_codebase_map=no",
                "needs_concise_output=no",
                "needs_ui_audit=no",
                "privacy_veto=no",
            ],
            source="human",
        )
        self.assertEqual(dups, 1)
        res = route_skills(catalog, human_answers=parsed, duplicates_ignored=dups)
        self.assertEqual(res["status"], "ready")
        self.assertEqual(res["selected_ids"], ["memory"])
        self.assertEqual(res["deduplication"]["identical_duplicates_ignored"], 1)
        mem = next(s for s in res["scores"] if s["skill_id"] == "memory")
        expected_lo = math.log(0.25 / 0.75) + math.log(0.92 / 0.12)
        expected_p = 1.0 / (1.0 + math.exp(-expected_lo))
        self.assertAlmostEqual(mem["score"], expected_p, places=5)
        self.assertAlmostEqual(mem["score"], 0.71875, places=5)
        self.assertFalse(mem["calibrated"])
        self.assertFalse(mem["normalized_across_skills"])

    def test_conflicting_duplicate_answers_rejected(self) -> None:
        with self.assertRaises(RouterValidationError):
            parse_answer_args(["needs_prior_context=yes", "needs_prior_context=no"])

    def test_no_match_for_general_knowledge_preserves_zero_private_flow(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        res = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "no", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
            },
        )
        self.assertEqual(res["status"], "none")
        self.assertEqual(res["selected_ids"], [])
        self.assertIsNone(res["next_question"])
        self.assertIsNone(res["recommended_load_command"])
        for s in res["scores"]:
            self.assertLess(s["score"], 0.05)

    def test_unknown_abstain_and_skip_are_neutral_and_escalate_simple_to_detailed(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        step0 = route_skills(catalog)
        self.assertEqual(step0["status"], "ask")
        self.assertEqual(step0["next_question"]["tier"], "simple")
        self.assertGreater(step0["next_question"]["expected_entropy_reduction_bits"], 0.3)

        # Answering unknown on all 3 simple questions abstains neutrally and escalates to detailed tier.
        step1 = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "unknown", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
            },
        )
        self.assertEqual(step1["status"], "ask")
        mem = next(s for s in step1["scores"] if s["skill_id"] == "memory")
        self.assertAlmostEqual(mem["score"], 0.25, places=6)
        self.assertEqual(step1["next_question"]["tier"], "detailed")
        self.assertEqual(step1["next_question"]["id"], "memory_action")

        # Skipping memory_action moves on to storage_capability without shifting score
        step2 = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "unknown", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
                "memory_action": {"value": "skip", "source": "human"},
            },
            max_questions=14,
        )
        self.assertEqual(step2["status"], "ask")
        mem2 = next(s for s in step2["scores"] if s["skill_id"] == "memory")
        self.assertAlmostEqual(mem2["score"], 0.25, places=6)
        self.assertEqual(step2["next_question"]["id"], "storage_capability")

    def test_hard_privacy_veto_overrides_high_score_independently(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        res = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "yes", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
                "memory_action": {"value": "forget_or_delete", "source": "human"},
                "storage_capability": {"value": "yes", "source": "human"},
                "privacy_veto": {"value": "yes", "source": "human"},
            },
            max_questions=14,
        )
        self.assertEqual(res["status"], "none")
        self.assertEqual(res["selected_ids"], [])
        self.assertEqual(len(res["vetoes_triggered"]), 1)
        mem = next(s for s in res["scores"] if s["skill_id"] == "memory")
        self.assertGreater(mem["score"], 0.90)
        self.assertTrue(mem["vetoed"])
        self.assertFalse(mem["selected"])

    def test_ai_evidence_requires_human_confirmation_for_private_memory(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        # AI evidence alone (discounted by ai_evidence_weight=0.60) can cross threshold with 2 cues
        # and STILL cannot select memory without explicit human confirmation.
        res_ask = route_skills(
            catalog,
            human_answers={
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
            },
            ai_evidence={
                "needs_prior_context": {"value": "yes", "source": "ai"},
                "memory_action": {"value": "forget_or_delete", "source": "ai"},
                "privacy_veto": {"value": "no", "source": "ai"},
            },
            max_questions=14,
        )
        self.assertEqual(res_ask["status"], "ask")
        self.assertEqual(res_ask["next_question"]["id"], "confirm_private_intent")
        self.assertTrue(res_ask["next_question"]["confirmation_required"])
        self.assertEqual(res_ask["selected_ids"], [])

        # Stopping without human confirmation still refuses to select private memory.
        res_stop = route_skills(
            catalog,
            human_answers={
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
            },
            ai_evidence={
                "needs_prior_context": {"value": "yes", "source": "ai"},
                "memory_action": {"value": "forget_or_delete", "source": "ai"},
                "privacy_veto": {"value": "no", "source": "ai"},
            },
            stop=True,
        )
        self.assertEqual(res_stop["status"], "none")
        self.assertEqual(res_stop["selected_ids"], [])

        # AI cannot answer confirm_private_intent.
        with self.assertRaises(RouterValidationError):
            route_skills(
                catalog,
                ai_evidence={"confirm_private_intent": {"value": "yes", "source": "ai"}},
            )

        # Human confirmation unlocks selection cleanly.
        res_confirmed = route_skills(
            catalog,
            human_answers={
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
                "confirm_private_intent": {"value": "yes", "source": "human"},
            },
            ai_evidence={
                "needs_prior_context": {"value": "yes", "source": "ai"},
                "memory_action": {"value": "forget_or_delete", "source": "ai"},
                "privacy_veto": {"value": "no", "source": "ai"},
            },
            max_questions=14,
        )
        self.assertEqual(res_confirmed["status"], "ready")
        self.assertEqual(res_confirmed["selected_ids"], ["memory"])

        # Human denial vetoes private memory.
        res_denied = route_skills(
            catalog,
            human_answers={
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
                "confirm_private_intent": {"value": "no", "source": "human"},
            },
            ai_evidence={
                "needs_prior_context": {"value": "yes", "source": "ai"},
                "memory_action": {"value": "forget_or_delete", "source": "ai"},
                "privacy_veto": {"value": "no", "source": "ai"},
            },
            max_questions=14,
        )
        self.assertEqual(res_denied["status"], "none")
        self.assertEqual(res_denied["selected_ids"], [])
        mem_d = next(s for s in res_denied["scores"] if s["skill_id"] == "memory")
        self.assertTrue(mem_d["vetoed"])

    def test_private_candidate_withheld_without_explicit_human_privacy_clearance(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)

        # 1. --stop without resolving privacy_veto must withhold memory
        res_stop = route_skills(
            catalog,
            human_answers={"needs_prior_context": {"value": "yes", "source": "human"}},
            stop=True,
        )
        self.assertEqual(res_stop["status"], "none")
        self.assertEqual(res_stop["selected_ids"], [])
        self.assertTrue(res_stop["scores"][0]["needs_privacy_clearance"])
        self.assertFalse(res_stop["scores"][0]["selected"])

        # 2. privacy_veto=skip must withhold memory
        res_skip = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "yes", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
                "privacy_veto": {"value": "skip", "source": "human"},
            },
        )
        self.assertEqual(res_skip["status"], "none")
        self.assertEqual(res_skip["selected_ids"], [])
        mem_skip = next(s for s in res_skip["scores"] if s["skill_id"] == "memory")
        self.assertTrue(mem_skip["needs_privacy_clearance"])

        # 3. privacy_veto=unknown (abstain) must withhold memory
        res_unknown = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "yes", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
                "privacy_veto": {"value": "unknown", "source": "human"},
            },
        )
        self.assertEqual(res_unknown["status"], "none")
        self.assertEqual(res_unknown["selected_ids"], [])
        mem_unk = next(s for s in res_unknown["scores"] if s["skill_id"] == "memory")
        self.assertTrue(mem_unk["needs_privacy_clearance"])

        # 4. Budget exhaustion before privacy_veto is answered must withhold memory
        res_budget = route_skills(
            catalog,
            human_answers={"needs_prior_context": {"value": "yes", "source": "human"}},
            max_questions=1,
        )
        self.assertEqual(res_budget["status"], "none")
        self.assertEqual(res_budget["selected_ids"], [])
        self.assertEqual(res_budget["stop_reason"], "question_budget_exhausted")
        mem_bud = next(s for s in res_budget["scores"] if s["skill_id"] == "memory")
        self.assertTrue(mem_bud["needs_privacy_clearance"])

        # 5. --ai-evidence privacy_veto=no NEVER counts as human clearance
        res_ai_veto = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "yes", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
            },
            ai_evidence={"privacy_veto": {"value": "no", "source": "ai"}},
        )
        self.assertEqual(res_ai_veto["status"], "ask")
        self.assertEqual(res_ai_veto["next_question"]["id"], "confirm_private_intent")
        self.assertEqual(res_ai_veto["selected_ids"], [])

        res_ai_veto_stop = route_skills(
            catalog,
            human_answers={"needs_prior_context": {"value": "yes", "source": "human"}},
            ai_evidence={"privacy_veto": {"value": "no", "source": "ai"}},
            stop=True,
        )
        self.assertEqual(res_ai_veto_stop["status"], "none")
        self.assertEqual(res_ai_veto_stop["selected_ids"], [])

        # 6. Hard veto ALWAYS wins even if confirm_private_intent=yes was also given
        res_hard_override = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "yes", "source": "human"},
                "needs_code_review": {"value": "no", "source": "human"},
                "needs_writing_polish": {"value": "no", "source": "human"},
                "needs_debugging": {"value": "no", "source": "human"},
                "needs_requirements": {"value": "no", "source": "human"},
                "needs_codebase_map": {"value": "no", "source": "human"},
                "needs_concise_output": {"value": "no", "source": "human"},
                "needs_ui_audit": {"value": "no", "source": "human"},
                "privacy_veto": {"value": "yes", "source": "human"},
                "confirm_private_intent": {"value": "yes", "source": "human"},
            },
        )
        self.assertEqual(res_hard_override["status"], "none")
        self.assertEqual(res_hard_override["selected_ids"], [])
        mem_ho = next(s for s in res_hard_override["scores"] if s["skill_id"] == "memory")
        self.assertTrue(mem_ho["vetoed"])

        # 7. Non-private skills remain eligible when private skill is withheld
        with tempfile.TemporaryDirectory() as td:
            _, syn_cat = _make_synthetic_multi_skill_workspace(Path(td))
            res_multi_skip = route_skills(
                syn_cat,
                human_answers={
                    "needs_prior_context": {"value": "yes", "source": "human"},
                    "needs_tests": {"value": "yes", "source": "human"},
                    "needs_deploy": {"value": "no", "source": "human"},
                    "privacy_veto": {"value": "skip", "source": "human"},
                },
                max_questions=14,
            )
            self.assertEqual(res_multi_skip["status"], "ready")
            self.assertEqual(res_multi_skip["selected_ids"], ["testing"])

            res_multi_stop = route_skills(
                syn_cat,
                human_answers={
                    "needs_prior_context": {"value": "yes", "source": "human"},
                    "needs_tests": {"value": "yes", "source": "human"},
                },
                stop=True,
            )
            self.assertEqual(res_multi_stop["status"], "ready")
            self.assertEqual(res_multi_stop["selected_ids"], ["testing"])

    def test_human_answer_overrides_ai_evidence_without_double_counting(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        res = route_skills(
            catalog,
            human_answers={
                "needs_prior_context": {"value": "yes", "source": "human"},
                "privacy_veto": {"value": "no", "source": "human"},
            },
            ai_evidence={"needs_prior_context": {"value": "yes", "source": "ai"}},
        )
        self.assertEqual(res["deduplication"]["ai_entries_overridden_by_human"], 1)
        self.assertAlmostEqual(res["scores"][0]["score"], 0.71875, places=5)
        self.assertEqual(len(res["scores"][0]["evidence_terms"]), 1)

    def test_synthetic_multi_skill_independent_selection_and_stable_ties(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, catalog = _make_synthetic_multi_skill_workspace(Path(td))
            res = route_skills(
                catalog,
                human_answers={
                    "needs_prior_context": {"value": "yes", "source": "human"},
                    "needs_tests": {"value": "yes", "source": "human"},
                    "needs_deploy": {"value": "yes", "source": "human"},
                    "privacy_veto": {"value": "no", "source": "human"},
                },
                max_questions=14,
            )
            self.assertEqual(res["status"], "ready")
            self.assertTrue(res["synthetic_catalog"])
            # testing and deployment have identical prior=0.25 and LR=0.90/0.10=9 -> score=0.75 (tie!)
            # Deterministic stable tie-break puts "deployment" before "testing", then "memory" (0.71875).
            self.assertEqual(res["selected_ids"], ["deployment", "testing", "memory"])
            total_score = sum(s["score"] for s in res["scores"])
            self.assertGreater(total_score, 2.0)  # Independent multi-label, never normalized to 1.0!

            # Reversing catalog skill order keeps exact same deterministic tie ordering.
            rev_catalog = copy.deepcopy(catalog)
            rev_catalog["skills"].reverse()
            res_rev = route_skills(
                rev_catalog,
                human_answers={
                    "needs_prior_context": {"value": "yes", "source": "human"},
                    "needs_tests": {"value": "yes", "source": "human"},
                    "needs_deploy": {"value": "yes", "source": "human"},
                    "privacy_veto": {"value": "no", "source": "human"},
                },
                max_questions=14,
            )
            self.assertEqual(res_rev["selected_ids"], ["deployment", "testing", "memory"])

            # Privacy veto blocks only private memory while keeping non-private testing selected.
            res_veto = route_skills(
                catalog,
                human_answers={
                    "needs_prior_context": {"value": "yes", "source": "human"},
                    "needs_tests": {"value": "yes", "source": "human"},
                    "needs_deploy": {"value": "no", "source": "human"},
                    "privacy_veto": {"value": "yes", "source": "human"},
                },
                max_questions=14,
            )
            self.assertEqual(res_veto["status"], "ready")
            self.assertEqual(res_veto["selected_ids"], ["testing"])

    def test_interactive_loop_and_budget_stop(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        # Deterministic EER order: needs_code_review (2=no), needs_writing_polish (bad -> 2=no),
        # needs_prior_context (1=yes), privacy_veto (1=no) -> ready ["memory"]
        inputs = iter(["2", "bad_choice", "2", "1", "1", "2", "2", "2", "2", "2"])
        outputs: list[str] = []
        res = run_interactive_route(
            catalog,
            input_fn=lambda _p: next(inputs),
            output_fn=outputs.append,
        )
        self.assertEqual(res["status"], "ready")
        self.assertEqual(res["selected_ids"], ["memory"])
        self.assertTrue(any("Invalid selection" in line for line in outputs))

        # Test q (stop) immediately
        res_stop = run_interactive_route(
            catalog,
            input_fn=lambda _p: "q",
            output_fn=lambda _s: None,
        )
        self.assertEqual(res_stop["status"], "none")
        self.assertEqual(res_stop["stop_reason"], "user_requested_stop")

        # Test tight budget
        res_budget = route_skills(catalog, max_questions=0)
        self.assertEqual(res_budget["status"], "none")
        self.assertEqual(res_budget["stop_reason"], "question_budget_exhausted")

    def test_binary_entropy_and_eer_sanity(self) -> None:
        self.assertAlmostEqual(binary_entropy(0.5), 1.0, places=6)
        self.assertEqual(binary_entropy(0.0), 0.0)
        self.assertEqual(binary_entropy(1.0), 0.0)
        catalog = load_router_catalog(REPO_ROOT)
        initial = route_skills(catalog, max_questions=0)
        by_id = {s["skill_id"]: s for s in initial["scores"]}
        eer = expected_entropy_reduction(
            catalog["questions"][0],
            catalog["skills"],
            by_id,
            only_unresolved=True,
            select_threshold=0.65,
            reject_threshold=0.20,
        )
        self.assertGreater(eer, 0.3)


class TestSelectiveLoaderAndBoundedCache(unittest.TestCase):
    def test_load_real_memory_miss_then_hit_and_optional_reference(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td) / "cache"
            first = load_selected_skills(catalog, root=REPO_ROOT, skill_ids=["memory"], cache_dir=cache_dir)
            self.assertTrue(first["ok"])
            s1 = first["skills"][0]
            self.assertEqual(s1["cache_status"], "miss")
            self.assertFalse(s1["cache_recovered"])
            self.assertEqual(s1["loaded_references"], [])
            self.assertIn("conflict-and-forgetting.md", s1["available_references"])
            self.assertIn("# Memory", s1["content"])
            self.assertFalse(first["safety"]["permissions_granted"])
            self.assertFalse(first["safety"]["skills_executed"])
            self.assertFalse(first["safety"]["implicit_downloads"])
            self.assertFalse(first["safety"]["conversation_persisted"])

            second = load_selected_skills(catalog, root=REPO_ROOT, skill_ids=["memory"], cache_dir=cache_dir)
            self.assertEqual(second["skills"][0]["cache_status"], "hit")
            self.assertEqual(second["skills"][0]["content"], s1["content"])

            # Verify a verified cache hit NEVER opens or reads the source SKILL.md file.
            orig_read_bytes = Path.read_bytes
            orig_read_text = Path.read_text
            source_reads: list[str] = []

            def spy_bytes(self_path: Path, *args, **kwargs):
                if self_path.name == "SKILL.md":
                    source_reads.append(str(self_path))
                return orig_read_bytes(self_path, *args, **kwargs)

            def spy_text(self_path: Path, *args, **kwargs):
                if self_path.name == "SKILL.md":
                    source_reads.append(str(self_path))
                return orig_read_text(self_path, *args, **kwargs)

            with mock.patch.object(Path, "read_bytes", spy_bytes), mock.patch.object(
                Path, "read_text", spy_text
            ):
                third = load_selected_skills(catalog, root=REPO_ROOT, skill_ids=["memory"], cache_dir=cache_dir)
            self.assertEqual(third["skills"][0]["cache_status"], "hit")
            self.assertEqual(source_reads, [], f"cache hit should not read source SKILL.md: {source_reads}")

            with_ref = load_selected_skills(
                catalog,
                root=REPO_ROOT,
                skill_ids=["memory"],
                include_references=["privacy-and-isolation.md"],
                cache_dir=cache_dir,
            )
            self.assertEqual(len(with_ref["skills"][0]["loaded_references"]), 1)
            self.assertEqual(
                with_ref["skills"][0]["loaded_references"][0]["name"],
                "privacy-and-isolation.md",
            )

    def test_rejects_arbitrary_paths_traversal_and_checksum_tampering(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td) / "cache"
            for bad_id in ("../skills/memory/SKILL.md", "/etc/passwd", "skills/memory/SKILL.md"):
                with self.subTest(bad_id=bad_id):
                    with self.assertRaises(RouterSecurityError):
                        load_selected_skills(catalog, root=REPO_ROOT, skill_ids=[bad_id], cache_dir=cache_dir)

            with self.assertRaises(RouterSecurityError):
                load_selected_skills(
                    catalog,
                    root=REPO_ROOT,
                    skill_ids=["memory"],
                    include_references=["../SKILL.md"],
                    cache_dir=cache_dir,
                )

            # Tampered SKILL.md fails SHA-256 verification cleanly.
            tmp_root = Path(td) / "ws"
            _, syn_cat = _make_synthetic_multi_skill_workspace(tmp_root)
            (tmp_root / "skills" / "testing" / "SKILL.md").write_text("TAMPERED", encoding="utf-8")
            with self.assertRaises(RouterChecksumError):
                load_selected_skills(syn_cat, root=tmp_root, skill_ids=["testing"], cache_dir=cache_dir)

    def test_bounded_lru_eviction_and_corrupt_cache_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td) / "ws"
            cache_dir = Path(td) / "cache"
            _, syn_cat = _make_synthetic_multi_skill_workspace(tmp_root)

            # max_entries=2: load memory, testing, then deployment -> memory evicted!
            r1 = load_selected_skills(syn_cat, root=tmp_root, skill_ids=["memory"], cache_dir=cache_dir, cache_max_entries=2)
            r2 = load_selected_skills(syn_cat, root=tmp_root, skill_ids=["testing"], cache_dir=cache_dir, cache_max_entries=2)
            r3 = load_selected_skills(syn_cat, root=tmp_root, skill_ids=["deployment"], cache_dir=cache_dir, cache_max_entries=2)
            self.assertEqual(r3["cache_stats"]["entries"], 2)
            self.assertEqual(r3["skills"][0]["evicted_shas"], [r1["skills"][0]["sha256"]])
            self.assertFalse((cache_dir / "objects" / f"{r1['skills'][0]['sha256']}.blob").exists())
            self.assertTrue((cache_dir / "objects" / f"{r2['skills'][0]['sha256']}.blob").exists())

            # Corrupt blob on disk -> auto-recovered from trusted local source!
            dep_sha = r3["skills"][0]["sha256"]
            (cache_dir / "objects" / f"{dep_sha}.blob").write_text("CORRUPTED BLOB", encoding="utf-8")
            r_rec_blob = load_selected_skills(syn_cat, root=tmp_root, skill_ids=["deployment"], cache_dir=cache_dir, cache_max_entries=2)
            self.assertEqual(r_rec_blob["skills"][0]["cache_status"], "recovered")
            self.assertTrue(r_rec_blob["skills"][0]["cache_recovered"])
            self.assertIn("# Synthetic Deployment", r_rec_blob["skills"][0]["content"])

            # Corrupt index.json -> auto-recovered cleanly!
            (cache_dir / "index.json").write_text("{not-valid-json", encoding="utf-8")
            r_rec_idx = load_selected_skills(syn_cat, root=tmp_root, skill_ids=["deployment"], cache_dir=cache_dir, cache_max_entries=2)
            self.assertTrue(r_rec_idx["skills"][0]["cache_recovered"])
            self.assertTrue(any("corrupt_index" in msg for msg in r_rec_idx["skills"][0]["recovery_reasons"]))

            # Verify zero conversation state persisted anywhere in cache directory.
            all_cache_text = "\n".join(
                p.read_text(encoding="utf-8", errors="replace")
                for p in cache_dir.rglob("*")
                if p.is_file()
            )
            self.assertNotIn("needs_prior_context", all_cache_text)
            self.assertNotIn("privacy_veto", all_cache_text)

    def test_byte_budget_eviction_and_oversize_entry_bypass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td) / "ws"
            cache_dir = Path(td) / "cache"
            _, syn_cat = _make_synthetic_multi_skill_workspace(tmp_root)
            # Each synthetic SKILL.md is ~74-80 bytes; max_bytes=120 allows at most 1 entry.
            r1 = load_selected_skills(
                syn_cat, root=tmp_root, skill_ids=["memory"], cache_dir=cache_dir, cache_max_entries=10, cache_max_bytes=120
            )
            self.assertTrue(r1["skills"][0]["stored_in_cache"])
            r2 = load_selected_skills(
                syn_cat, root=tmp_root, skill_ids=["testing"], cache_dir=cache_dir, cache_max_entries=10, cache_max_bytes=120
            )
            self.assertEqual(r2["cache_stats"]["entries"], 1)
            self.assertLessEqual(r2["cache_stats"]["total_bytes"], 120)
            self.assertEqual(r2["skills"][0]["evicted_shas"], [r1["skills"][0]["sha256"]])

            # Oversize entry (> max_bytes) still verifies SHA-256 and returns content without caching.
            r3 = load_selected_skills(
                syn_cat, root=tmp_root, skill_ids=["deployment"], cache_dir=cache_dir, cache_max_entries=10, cache_max_bytes=10
            )
            self.assertFalse(r3["skills"][0]["stored_in_cache"])
            self.assertIn("# Synthetic Deployment", r3["skills"][0]["content"])

    def test_detailed_mode_prompts_and_budget(self) -> None:
        catalog = load_router_catalog(REPO_ROOT)
        simple = route_skills(catalog, mode="simple")
        detailed = route_skills(catalog, mode="detailed")
        self.assertEqual(simple["budget"]["max_questions"], 10)
        self.assertEqual(detailed["budget"]["max_questions"], 14)
        self.assertNotEqual(simple["next_question"]["prompt"], detailed["next_question"]["prompt"])


class TestRouterCLIIntegration(unittest.TestCase):
    def _run(self, *argv: str) -> tuple[int, dict]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(list(argv))
        return code, json.loads(buf.getvalue())

    def test_cli_route_and_load_round_trip(self) -> None:
        code, data = self._run(
            "route",
            "--json",
            "--answer",
            "needs_prior_context=yes",
            "--answer",
            "needs_code_review=no",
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
            "--answer",
            "privacy_veto=no",
        )
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "ready")
        self.assertEqual(data["selected_ids"], ["memory"])
        self.assertTrue(data["route_fingerprint"].startswith("rfp-v1:"))

        with tempfile.TemporaryDirectory() as td:
            code2, loaded = self._run("load", "--skill", "memory", "--cache-dir", td)
            self.assertEqual(code2, 0)
            self.assertTrue(loaded["ok"])
            self.assertEqual(loaded["skills"][0]["skill_id"], "memory")

    def test_cli_structured_errors_on_bad_input_and_traversal(self) -> None:
        code1, err1 = self._run("route", "--answer", "needs_prior_context=yes", "--answer", "needs_prior_context=no")
        self.assertEqual(code1, 1)
        self.assertFalse(err1["ok"])
        self.assertEqual(err1["error_type"], "RouterValidationError")

        code2, err2 = self._run("load", "--skill", "../skills/memory/SKILL.md")
        self.assertEqual(code2, 1)
        self.assertFalse(err2["ok"])
        self.assertEqual(err2["error_type"], "RouterSecurityError")


if __name__ == "__main__":
    unittest.main()
