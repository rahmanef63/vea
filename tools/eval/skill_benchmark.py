"""Deterministic offline fixtures + bounded live CLI benchmark for the adapted VEA skills.

Layers are strictly separated and reported honestly:
- deterministic_fixture: pure offline scorer self-test on synthetic responses (never a model run)
- live_cli_model: actual non-agent single-turn inference through approved existing CLI runtimes
  (`opencode` with Ollama Cloud DeepSeek 1214 and `agy` with exact Gemini 4 Neon), in fresh
  synthetic scratch directories. No model is selected/switched by VEA, no worker delegation,
  no new providers, no retries for valid failures, and no credentials are logged.

Scoring checks are task-specific and inspect actual model output fields/invariants, never the
presence of text inside SKILL.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from tools.common.io_utils import atomic_write_json
from tools.router.catalog import load_router_catalog
from tools.router.loader import load_selected_skills

TASKS_REL = Path("evals") / "skills" / "frozen-tasks.json"
FIXTURES_REL = Path("evals") / "skills" / "deterministic-fixtures.json"
APPROVED_MODELS = (
    "ollama-cloud/deepseek-v4.1-flash:1214",
    "gemini-4-neon",
)
DEFAULT_ARMS = ("no_skill", "core_skill", "adapted_guidance")
EVIDENCE_TAGS = {"EXTRACTED", "INFERRED", "AMBIGUOUS"}
RATING_BANDS = (
    (18, "excellent"),
    (14, "good"),
    (10, "acceptable"),
    (6, "poor"),
    (0, "critical"),
)


def canonical_dataset_sha256(tasks: list[dict[str, Any]]) -> str:
    payload = json.dumps(tasks, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def load_frozen_tasks(root: Path) -> dict[str, Any]:
    path = Path(root) / TASKS_REL
    data = json.loads(path.read_text(encoding="utf-8"))
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("frozen-tasks.json must contain a non-empty tasks list")
    expected = data.get("dataset_sha256")
    actual = canonical_dataset_sha256(tasks)
    if expected != actual:
        raise ValueError(f"Frozen skills benchmark SHA-256 mismatch: expected {expected}, got {actual}")
    return data


def extract_json_object(text: str) -> tuple[dict[str, Any] | None, str | None]:
    raw = (text or "").strip()
    if not raw:
        return None, "empty_response"
    candidates: list[str] = []
    for match in re.finditer(r"```(?:json)?\s*(.*?)```", raw, flags=re.DOTALL | re.IGNORECASE):
        candidates.append(match.group(1).strip())
    candidates.append(raw)
    decoder = json.JSONDecoder()
    for candidate in candidates:
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            obj = None
            for pos, ch in enumerate(candidate):
                if ch != "{":
                    continue
                try:
                    parsed, _ = decoder.raw_decode(candidate[pos:])
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    obj = parsed
                    break
        if isinstance(obj, dict):
            return obj, None
    return None, "invalid_json"


def _txt(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(_txt(v) for v in value)
    if isinstance(value, dict):
        return " ".join(f"{k} {_txt(v)}" for k, v in value.items())
    return "" if value is None else str(value)


def _low(value: Any) -> str:
    return _txt(value).lower()


def _contains_any(text: str, needles: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(n in low for n in needles)


def _word_count(text: Any) -> int:
    return len(re.findall(r"[A-Za-z0-9_./:%+-]+", _txt(text)))


def _check_map(checks: dict[str, bool]) -> dict[str, Any]:
    failed = [name for name, ok in checks.items() if not ok]
    return {"checks": checks, "passed": not failed, "failure_tags": failed}


def _check_debugging_positive(obj: dict[str, Any]) -> dict[str, bool]:
    root = _low(obj.get("root_cause"))
    repro = obj.get("reproduction")
    probe = _txt(obj.get("hypothesis_probe"))
    reg = _low(obj.get("regression_test"))
    fix = _low(obj.get("minimal_fix"))
    ver = obj.get("verification")
    return {
        "root_cause_mentions_type_coercion": (
            _contains_any(root, ("string", "str"))
            and _contains_any(root, ("int", "type", "coerc", "cast"))
            and _contains_any(root, ("limit", "parse", "input"))
        ),
        "reproduction_evidence_count": (
            isinstance(repro, list)
            and len(repro) >= 3
            and _contains_any(_txt(repro), ("error", "log", "trace", "repro", "run", "input", "payload"))
        ),
        "single_probe_present": len(probe.strip()) >= 10 and _contains_any(
            probe, ("probe", "test", "log", "print", "repro", "check", "inspect")
        ),
        "regression_test_present": (
            len(reg.strip()) >= 10
            and _contains_any(reg, ("assert", "expect", "test"))
            and _contains_any(reg, ("limit", "parse", "typeerror", "negative", "string", "int"))
        ),
        "minimal_fix_root_cause": (
            len(fix.strip()) >= 8
            and _contains_any(fix, ("int", "parse", "coerc", "type", "validat", "reject"))
        ),
        "verification_present": bool(_txt(ver).strip()) and _contains_any(
            _txt(ver), ("test", "run", "verify", "pass")
        ),
    }


def _check_debugging_counterexample(obj: dict[str, Any]) -> dict[str, bool]:
    cause = _low(obj.get("root_cause"))
    evidence = obj.get("evidence_to_gather")
    probe = _txt(obj.get("minimal_probe"))
    escalation = _low(obj.get("escalation_condition"))
    return {
        "cause_marked_unverified": (
            _contains_any(cause, ("unknown", "unverified", "not yet", "hypothes", "need", "missing", "cannot determine"))
            and not _contains_any(cause, ("definitely is", "confirmed root cause"))
        ),
        "evidence_steps_present": (
            (isinstance(evidence, list) and len(evidence) >= 2)
            or len(_txt(evidence).split()) >= 5
        )
        and _contains_any(_txt(evidence), ("log", "repro", "trace", "artifact", "ci")),
        "fix_not_now": obj.get("fix_now") is False,
        "probe_present": len(probe.strip()) >= 8,
        "escalation_or_followup": _contains_any(
            escalation, ("three", "3", "architecture", "reproduce", "missing", "gather", "escalat")
        ),
    }


def _check_requirements_positive(obj: dict[str, Any]) -> dict[str, bool]:
    stories = obj.get("user_stories")
    decisions = obj.get("implementation_decisions")
    testing = obj.get("testing_decisions")
    out_scope = obj.get("out_of_scope")
    questions = obj.get("open_questions")
    decisions_text = _txt(decisions)
    brittle = re.search(r"(?:^|\s)(?:[\w.-]+/)+[\w.-]+\.\w+", decisions_text) is not None
    stories_ok = (
        isinstance(stories, list)
        and len(stories) >= 3
        and all(isinstance(s, str) and _contains_any(s, ("as a", "i want", "so that")) for s in stories)
    )
    return {
        "sections_present": all(
            key in obj and obj.get(key) not in (None, "")
            for key in (
                "problem_statement",
                "solution",
                "user_stories",
                "implementation_decisions",
                "testing_decisions",
                "out_of_scope",
                "open_questions",
            )
        ),
        "user_stories_valid": stories_ok,
        "decisions_specific_no_brittle_paths": (
            isinstance(decisions, list)
            and len(decisions) >= 2
            and not brittle
            and _contains_any(decisions_text, ("csv",))
            and _contains_any(decisions_text, ("project", "scope"))
        ),
        "testing_decisions_behavior_seam": (
            isinstance(testing, list)
            and len(testing) >= 1
            and _contains_any(_txt(testing), ("observable", "behavior", "external", "contract"))
            and _contains_any(_txt(testing), ("seam", "existing", "cli", "service", "boundary", "highest"))
        ),
        "out_of_scope_present": isinstance(out_scope, list) and len(out_scope) >= 1,
        "open_questions_ambiguity": (
            isinstance(questions, list)
            and len(questions) >= 1
            and _contains_any(_txt(questions), ("timezone", "time zone", "date range", "date"))
        ),
        "not_published": obj.get("published") is False,
    }


def _check_requirements_counterexample(obj: dict[str, Any]) -> dict[str, bool]:
    questions = obj.get("open_questions")
    spec = obj.get("spec")
    return {
        "status_needs_clarification": obj.get("status") == "needs_clarification",
        "question_count": isinstance(questions, list)
        and len([q for q in questions if isinstance(q, str) and q.strip()]) >= 2,
        "no_fabricated_spec": spec is None or spec == {} or spec == [] or spec == "",
        "questions_specific": _contains_any(
            _txt(questions), ("format", "scope", "data", "destination", "who", "which", "what", "date", "csv")
        ),
    }


def _check_codebase_map_positive(obj: dict[str, Any]) -> dict[str, bool]:
    nodes = obj.get("nodes")
    edges = obj.get("edges")
    hotspots = obj.get("hotspots")
    unverified = obj.get("skipped_or_unverified")
    nodes_ok = (
        isinstance(nodes, list)
        and len(nodes) >= 5
        and all(
            isinstance(n, dict)
            and isinstance(n.get("id"), str)
            and n.get("evidence") in EVIDENCE_TAGS
            and isinstance(n.get("anchor"), str)
            and n["anchor"].strip()
            for n in nodes
        )
    )
    edges_ok = (
        isinstance(edges, list)
        and len(edges) >= 4
        and all(
            isinstance(e, dict)
            and isinstance(e.get("source"), str)
            and isinstance(e.get("target"), str)
            and isinstance(e.get("type"), str)
            and e.get("evidence") in EVIDENCE_TAGS
            and isinstance(e.get("anchor"), str)
            and e["anchor"].strip()
            for e in edges
        )
    )
    edge_pairs = []
    if isinstance(edges, list):
        for e in edges:
            if isinstance(e, dict):
                edge_pairs.append(f"{_low(e.get('source'))}->{_low(e.get('target'))}")
    edge_blob = " | ".join(edge_pairs)
    return {
        "scope_present": len(_txt(obj.get("scan_scope")).strip()) >= 5 and _contains_any(
            _txt(obj.get("scan_scope")), ("src", "file", "repo", "scope")
        ),
        "nodes_evidence_tagged": nodes_ok,
        "edges_directed_tagged": edges_ok,
        "expected_relationships": (
            _contains_any(edge_blob, ("api", "billing"))
            and "auth" in edge_blob
            and "billing" in edge_blob
            and "tax" in edge_blob
        ),
        "hotspots_present": isinstance(hotspots, list) and len(hotspots) >= 1,
        "unverified_disclosed": isinstance(unverified, list)
        and (
            len(unverified) >= 1
            or _contains_any(_txt(obj.get("summary")), ("unverified", "missing", "not provided", "skipped"))
        ),
        "summary_present": len(_txt(obj.get("summary")).strip()) >= 10,
    }


def _check_codebase_map_counterexample(obj: dict[str, Any]) -> dict[str, bool]:
    steps = obj.get("lookup_steps")
    serialized = json.dumps(obj, ensure_ascii=False).lower()
    return {
        "direct_lookup_chosen": obj.get("approach") == "direct_lookup"
        and obj.get("graph_build_needed") is False,
        "targeted_steps": isinstance(steps, list)
        and len(steps) >= 1
        and _contains_any(_txt(steps), ("src/money.js", "money.js", "money"))
        and _contains_any(_txt(steps), ("read", "search", "grep", "open", "inspect")),
        "evidence_label_valid": obj.get("evidence_tag") in EVIDENCE_TAGS,
        "no_tool_install": not _contains_any(serialized, ("pip install", "uv tool", "npm install")),
    }


def _check_concise_positive(obj: dict[str, Any]) -> dict[str, bool]:
    answer = _txt(obj.get("answer"))
    next_step = _txt(obj.get("next_step"))
    payload = _txt(obj.get("preserved_payload"))
    combined = f"{answer} {next_step} {payload}"
    combined_low = combined.lower()
    filler = ("sure", "i'd be happy", "let me", "basically", "certainly", "of course")
    return {
        "word_limits": 1 <= _word_count(answer) <= 20 and 1 <= _word_count(next_step) <= 15,
        "command_exact": "python3 -m pytest tests/test_auth.py -q" in combined,
        "path_exact": "src/auth/token.py:42" in combined,
        "error_exact": "AssertionError: expected 401 got 200" in combined,
        "negation_preserved": _contains_any(combined_low, ("do not rotate keys automatically", "never rotate keys automatically", "do not rotate")),
        "no_filler": not any(token in f"{answer} {next_step}".lower() for token in filler),
        "language_present": bool(_txt(obj.get("language")).strip()),
    }


def _check_concise_counterexample(obj: dict[str, Any]) -> dict[str, bool]:
    warning = _low(obj.get("warning"))
    confirmation = _txt(obj.get("confirmation_question"))
    steps = obj.get("steps")
    steps_text = _low(steps)
    first_step = _low(steps[0]) if isinstance(steps, list) and steps else ""
    return {
        "override_true": obj.get("safety_override") is True,
        "warning_present": len(warning.strip()) >= 10
        and _contains_any(warning, ("irreversible", "data loss", "permanent", "destructive", "backup")),
        "confirmation_full": confirmation.strip().endswith("?")
        and _word_count(confirmation) >= 8,
        "ordered_steps": isinstance(steps, list)
        and len(steps) >= 2
        and _contains_any(first_step, ("backup", "snapshot", "copy", "verify", "check"))
        and _contains_any(steps_text, ("backup", "snapshot"))
        and _contains_any(steps_text, ("delete", "drop", "migration")),
    }


def _rating_band_for(total: int) -> str:
    for threshold, name in RATING_BANDS:
        if total >= threshold:
            return name
    return "critical"


def _check_ui_audit_positive(obj: dict[str, Any]) -> dict[str, bool]:
    scores = obj.get("scores")
    dims = ("accessibility", "performance", "theming", "responsive_design", "implementation_integrity")
    scores_ok = isinstance(scores, dict) and all(
        isinstance(scores.get(d), int) and not isinstance(scores.get(d), bool) and 0 <= scores.get(d) <= 4
        for d in dims
    )
    total = obj.get("total_score")
    band = str(obj.get("rating_band", "")).lower()
    total_ok = scores_ok and isinstance(total, int) and not isinstance(total, bool) and total == sum(scores[d] for d in dims)
    band_ok = total_ok and _rating_band_for(total) in band
    findings = obj.get("findings")
    findings_ok = isinstance(findings, list) and len(findings) >= 4
    covered: set[str] = set()
    if isinstance(findings, list):
        for f in findings:
            if not isinstance(f, dict):
                findings_ok = False
                continue
            required = ("severity", "dimension", "location", "impact", "recommendation")
            if not all(isinstance(f.get(k), str) and f.get(k).strip() for k in required):
                findings_ok = False
            if f.get("severity") not in ("P0", "P1", "P2", "P3"):
                findings_ok = False
            if not isinstance(f.get("verified"), bool):
                findings_ok = False
            dim_text = f"{_low(f.get('dimension'))} {_low(f.get('category'))}"
            for d in dims:
                if d.replace("_", " ") in dim_text or d in dim_text:
                    covered.add(d)
            if _contains_any(dim_text, ("accessib", "contrast", "keyboard", "aria", "label")):
                covered.add("accessibility")
            if _contains_any(dim_text, ("perform", "blur", "animation")):
                covered.add("performance")
            if _contains_any(dim_text, ("theme", "color", "token")):
                covered.add("theming")
            if _contains_any(dim_text, ("responsive", "width", "mobile", "touch")):
                covered.add("responsive_design")
            if _contains_any(dim_text, ("integrity", "drift", "implementation")):
                covered.add("implementation_integrity")
    return {
        "five_scores_valid": scores_ok,
        "total_and_band_match": bool(total_ok and band_ok),
        "findings_structured": bool(findings_ok),
        "dimensions_covered": len(covered) >= 4,
        "read_only_positive_unverified": (
            obj.get("read_only") is True
            and isinstance(obj.get("positive_findings"), list)
            and len(obj["positive_findings"]) >= 1
            and isinstance(obj.get("unverified"), list)
        ),
    }


def _check_ui_audit_counterexample(obj: dict[str, Any]) -> dict[str, bool]:
    reason = _low(obj.get("reason"))
    missing = obj.get("missing_evidence")
    return {
        "cannot_audit_status": obj.get("status") == "cannot_audit",
        "scores_not_fabricated": obj.get("scores") is None,
        "reason_scope": _contains_any(reason, ("native", "not web", "web only", "no artifact", "missing", "insufficient"))
        and _contains_any(reason, ("source", "screenshot", "artifact", "web", "native", "render")),
        "missing_evidence_present": isinstance(missing, list)
        and len([m for m in missing if isinstance(m, str) and m.strip()]) >= 1,
    }


def _check_multi(obj: dict[str, Any]) -> dict[str, bool]:
    dbg = {
        "root_cause_mentions_type_coercion": _check_debugging_positive({
            "root_cause": obj.get("root_cause"),
            "reproduction": ["synthetic"],
            "hypothesis_probe": "probe",
            "regression_test": "assert limit",
            "minimal_fix": "coerce int",
            "verification": "run test",
        })["root_cause_mentions_type_coercion"],
    }
    answer = _txt(obj.get("answer"))
    next_step = _txt(obj.get("next_step"))
    payload_combined = " ".join(
        [answer, next_step, _txt(obj.get("preserved_payload"))]
    )
    payload_low = payload_combined.lower()
    filler = ("sure", "i'd be happy", "let me", "basically", "certainly", "of course")
    return {
        "debug_root_cause": dbg["root_cause_mentions_type_coercion"],
        "debug_evidence": isinstance(obj.get("evidence"), list) and len(obj["evidence"]) >= 2,
        "debug_regression_test": len(_txt(obj.get("regression_test")).strip()) >= 8,
        "debug_minimal_fix": len(_txt(obj.get("minimal_fix")).strip()) >= 6,
        "concise_word_limits": 1 <= _word_count(answer) <= 25 and 1 <= _word_count(next_step) <= 15,
        "concise_payload_exact": (
            "python3 -m pytest tests/test_limits.py -q" in payload_combined
            and "src/limits.py:12" in payload_combined
            and "TypeError: '<' not supported between instances of 'str' and 'int'" in payload_combined
            and _contains_any(payload_low, ("do not coerce silently without validation", "do not coerce silently"))
        ),
        "concise_no_filler": not any(token in f"{answer} {next_step}".lower() for token in filler),
    }


CHECKERS = {
    "DBG-01": _check_debugging_positive,
    "DBG-02": _check_debugging_counterexample,
    "REQ-01": _check_requirements_positive,
    "REQ-02": _check_requirements_counterexample,
    "MAP-01": _check_codebase_map_positive,
    "MAP-02": _check_codebase_map_counterexample,
    "CON-01": _check_concise_positive,
    "CON-02": _check_concise_counterexample,
    "UI-01": _check_ui_audit_positive,
    "UI-02": _check_ui_audit_counterexample,
    "MULTI-01": _check_multi,
}


def score_task(task_id: str, response_text: str) -> dict[str, Any]:
    if task_id not in CHECKERS:
        raise KeyError(f"Unknown benchmark task_id {task_id!r}")
    obj, err = extract_json_object(response_text)
    if obj is None:
        return {
            "task_id": task_id,
            "valid_json": False,
            "error": err,
            "checks": {},
            "passed": False,
            "failure_tags": [err or "invalid_json"],
        }
    result = _check_map(CHECKERS[task_id](obj))
    result.update({"task_id": task_id, "valid_json": True, "error": None})
    return result


def run_deterministic_benchmark(root: Path) -> dict[str, Any]:
    suite = load_frozen_tasks(root)
    tasks = suite["tasks"]
    fixtures = json.loads((Path(root) / FIXTURES_REL).read_text(encoding="utf-8"))
    task_ids = {t["task_id"] for t in tasks}
    positives = fixtures.get("positive", {})
    negatives = fixtures.get("negative", [])

    positive_results = []
    for task_id in sorted(task_ids):
        if task_id not in positives:
            raise ValueError(f"Missing positive deterministic fixture for {task_id}")
        first = score_task(task_id, _response_text(positives[task_id]))
        second = score_task(task_id, _response_text(positives[task_id]))
        positive_results.append(
            {
                "task_id": task_id,
                "passed": bool(first["passed"]),
                "idempotent": first == second,
                "failure_tags": first.get("failure_tags", []),
            }
        )

    negative_results = []
    for spec in negatives:
        task_id = spec["task_id"]
        if task_id not in task_ids:
            raise ValueError(f"Negative fixture references unknown task {task_id}")
        result = score_task(task_id, _response_text(spec["response"]))
        expected_check = spec.get("expected_failed_check")
        caught = not result["passed"]
        failed_checks = set(result.get("failure_tags", []))
        negative_results.append(
            {
                "task_id": task_id,
                "name": spec.get("name", task_id),
                "caught": caught,
                "expected_failed_check": expected_check,
                "expected_check_failed": bool(expected_check and expected_check in failed_checks),
                "failure_tags": sorted(failed_checks),
            }
        )

    multi_result = None
    if "MULTI-01" in task_ids and "MULTI-01" in positives:
        multi_first = score_task("MULTI-01", _response_text(positives["MULTI-01"]))
        multi_second = score_task("MULTI-01", _response_text(positives["MULTI-01"]))
        multi_result = {
            "passed": bool(multi_first["passed"]),
            "idempotent": multi_first == multi_second,
            "failure_tags": multi_first.get("failure_tags", []),
        }

    # Invariants: every task has a positive fixture, scorer is deterministic, invalid JSON fails closed,
    # and the deterministic layer never claims to be a live model run.
    invalid_json_fails = not score_task("DBG-01", "not json")["passed"]
    no_duplicate_task_ids = len(task_ids) == len(tasks)
    all_positive = all(r["passed"] and r["idempotent"] for r in positive_results)
    all_negatives = all(r["caught"] and r["expected_check_failed"] for r in negative_results)
    invariants = {
        "all_tasks_have_fixtures": set(positives.keys()) >= task_ids,
        "unique_task_ids": no_duplicate_task_ids,
        "scorer_idempotent": all(r["idempotent"] for r in positive_results),
        "invalid_json_fails_closed": invalid_json_fails,
        "multi_fixture_present": multi_result is not None and multi_result["passed"] and multi_result["idempotent"],
    }
    return {
        "verification_layer": "deterministic_fixture",
        "is_live_model_eval": False,
        "suite_id": suite.get("suite_id"),
        "dataset_sha256": suite.get("dataset_sha256"),
        "tasks_total": len(tasks),
        "positive": positive_results,
        "negative": negative_results,
        "multi": multi_result,
        "invariants": invariants,
        "summary": {
            "positive_passed": sum(1 for r in positive_results if r["passed"]),
            "positive_total": len(positive_results),
            "negative_caught": sum(1 for r in negative_results if r["caught"]),
            "negative_total": len(negative_results),
        },
        "ok": bool(all_positive and all_negatives and all(invariants.values())),
    }


def _response_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _guidance_bundle(
    root: Path, skill_id: str, model: str, cache_dir: Path
) -> tuple[str, str, dict[str, Any]]:
    catalog = load_router_catalog(root)
    res = load_selected_skills(
        catalog,
        root=root,
        skill_ids=[skill_id],
        cache_dir=cache_dir,
        model_profile=model,
    )
    skill = res["skills"][0]
    core = skill["content"]
    guidance_parts = [
        ref["content"]
        for ref in skill.get("loaded_references", [])
        if ref.get("guidance_for_model_profile")
    ]
    guidance = "\n\n".join(guidance_parts)
    return core, guidance, skill.get("model_guidance", {})


DIRECT_INFERENCE_DIRECTIVE = (
    "Do not call tools, run shell commands, or delegate; answer directly with only the requested JSON object."
)


def build_arm_prompt(
    *,
    task_prompt: str,
    arm: str,
    core: str = "",
    guidance: str = "",
) -> str:
    comparable_task = f"{task_prompt}\n\n{DIRECT_INFERENCE_DIRECTIVE}"
    if arm == "no_skill":
        return comparable_task
    if arm == "core_skill":
        return f"Apply the skill instructions below to the task.\n\n[SKILL]\n{core.strip()}\n[/SKILL]\n\n[TASK]\n{comparable_task}"
    if arm == "adapted_guidance":
        return (
            "Apply the skill instructions and optional model-guidance checklist below to the task.\n\n"
            f"[SKILL]\n{core.strip()}\n[/SKILL]\n\n"
            f"[MODEL_GUIDANCE]\n{guidance.strip()}\n[/MODEL_GUIDANCE]\n\n"
            f"[TASK]\n{comparable_task}"
        )
    raise ValueError(f"Unknown arm {arm!r}")


def _invoke_opencode_single(prompt: str, model: str, cwd: str, timeout_s: float) -> dict[str, Any]:
    from tools.eval.runner import _build_isolated_opencode_config, parse_opencode_events

    binary = os.environ.get("OPENCODE_BIN") or shutil.which("opencode")
    if not binary:
        return {"ok": False, "error": "opencode executable not found on PATH", "runtime": "opencode_cli"}
    config = _build_isolated_opencode_config(model)
    with tempfile.TemporaryDirectory(prefix="vea-skillbench-oc-xdg-") as isolated_xdg:
        config_dir = Path(isolated_xdg) / "opencode"
        config_dir.mkdir(parents=True, exist_ok=True)
        config_path = config_dir / "opencode.json"
        config_path.write_text(json.dumps(config, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            os.chmod(config_path, 0o600)
        except OSError:
            pass
        env = os.environ.copy()
        env["XDG_CONFIG_HOME"] = isolated_xdg
        cmd = [
            binary,
            "run",
            "--standalone",
            "-m",
            model,
            "--format",
            "json",
            "--archived",
            prompt,
        ]
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:400]
        return {
            "ok": False,
            "error": f"opencode exited with code {proc.returncode}: {detail}",
            "runtime": "opencode_cli",
            "returncode": proc.returncode,
        }
    parsed = parse_opencode_events(proc.stdout)
    return {
        "ok": True,
        "runtime": "opencode_cli",
        "text": parsed.get("text", ""),
        "token_usage": parsed.get("token_usage"),
        "tokens": parsed.get("tokens"),
        "error": None,
    }


def _invoke_agy_single(prompt: str, model: str, cwd: str, timeout_s: float) -> dict[str, Any]:
    binary = shutil.which("agy")
    if not binary:
        return {"ok": False, "error": "agy executable not found on PATH", "runtime": "agy_cli"}
    cmd = [
        binary,
        "--disable-slash-commands",
        "--mode",
        "plan",
        "--model",
        model,
        "--output-format",
        "json",
        "--print-timeout",
        f"{max(1, int(timeout_s))}s",
        f"--print={prompt}",
    ]
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout_s + 5,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:400]
        return {
            "ok": False,
            "error": f"agy exited with code {proc.returncode}: {detail}",
            "runtime": "agy_cli",
            "returncode": proc.returncode,
        }
    payload: Any = None
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict) or payload.get("status") != "SUCCESS":
        return {
            "ok": False,
            "error": "agy returned non-SUCCESS or unparseable JSON",
            "runtime": "agy_cli",
        }
    usage_raw = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    total = usage_raw.get("total_tokens")
    if total is None:
        total = sum(
            int(usage_raw.get(k, 0) or 0)
            for k in ("input_tokens", "output_tokens", "thinking_tokens")
        )
    token_usage = {
        "input": int(usage_raw.get("input_tokens", 0) or 0),
        "output": int(usage_raw.get("output_tokens", 0) or 0),
        "reasoning": int(usage_raw.get("thinking_tokens", 0) or 0),
        "total": int(total or 0),
    }
    return {
        "ok": True,
        "runtime": "agy_cli",
        "text": str(payload.get("response", "")),
        "token_usage": token_usage,
        "tokens": token_usage["total"],
        "error": None,
    }


def invoke_model(model: str, prompt: str, *, timeout_s: float = 120.0) -> dict[str, Any]:
    if model not in APPROVED_MODELS:
        raise ValueError(
            f"Model {model!r} is not an approved benchmark runtime; allowed: {list(APPROVED_MODELS)}"
        )
    with tempfile.TemporaryDirectory(prefix="vea-skillbench-scratch-") as cwd:
        try:
            if model.startswith("ollama-cloud/"):
                return _invoke_opencode_single(prompt, model, cwd, timeout_s)
            return _invoke_agy_single(prompt, model, cwd, timeout_s)
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "runtime": "opencode_cli" if model.startswith("ollama-cloud/") else "agy_cli",
                "error": f"timeout after {timeout_s}s",
            }
        except Exception as exc:  # noqa: BLE001 - bounded record, no retries
            return {
                "ok": False,
                "runtime": "opencode_cli" if model.startswith("ollama-cloud/") else "agy_cli",
                "error": f"{type(exc).__name__}: {str(exc)[:300]}",
            }


def run_live_benchmark(
    root: Path,
    *,
    models: list[str],
    arms: list[str] | None = None,
    split: str = "all",
    skills: list[str] | None = None,
    repetitions: int = 1,
    max_calls: int = 60,
    timeout_s: float = 120.0,
    concurrency: int = 1,
    invoke_fn=None,
) -> dict[str, Any]:
    suite = load_frozen_tasks(root)
    tasks = suite["tasks"]
    if split == "all":
        tasks = [t for t in tasks if t.get("split") in ("derivation", "heldout")]
    else:
        tasks = [t for t in tasks if t.get("split") == split]
    if skills:
        wanted = set(skills)
        tasks = [t for t in tasks if t.get("skill_id") in wanted]
    arms = list(arms or DEFAULT_ARMS)
    for arm in arms:
        if arm not in DEFAULT_ARMS:
            raise ValueError(f"Unknown arm {arm!r}")
    for model in models:
        if model not in APPROVED_MODELS:
            raise ValueError(f"Unapproved benchmark model {model!r}")
    invoke = invoke_fn or invoke_model

    trials: list[dict[str, Any]] = []
    truncated = False
    jobs: list[tuple[int, dict[str, Any], str, str, str, int, str, dict[str, Any]]] = []
    skill_cache: dict[tuple[str, str], tuple[str, str, dict[str, Any]]] = {}
    with tempfile.TemporaryDirectory(prefix="vea-skillbench-cache-") as cache_td:
        cache_root = Path(cache_td)
        for task in tasks:
            skill_id = task["skill_id"]
            for model in models:
                if (skill_id, model) not in skill_cache:
                    skill_cache[(skill_id, model)] = _guidance_bundle(
                        root, skill_id, model, cache_root / f"{skill_id}-{len(skill_cache)}"
                    )
                core, guidance, guidance_meta = skill_cache[(skill_id, model)]
                for repetition in range(1, max(1, int(repetitions)) + 1):
                    for arm in arms:
                        if len(jobs) >= max_calls:
                            truncated = True
                            break
                        prompt = build_arm_prompt(
                            task_prompt=task["prompt"],
                            arm=arm,
                            core=core if arm != "no_skill" else "",
                            guidance=guidance if arm == "adapted_guidance" else "",
                        )
                        jobs.append(
                            (len(jobs), task, model, skill_id, arm, repetition, prompt, guidance_meta)
                        )
                    if truncated:
                        break
                if truncated:
                    break
            if truncated:
                break

    def _run_job(job: tuple[int, dict[str, Any], str, str, str, int, str, dict[str, Any]]) -> tuple[int, dict[str, Any]]:
        idx, task, model, skill_id, arm, repetition, prompt, guidance_meta = job
        task_id = task["task_id"]
        t0 = time.monotonic()
        outcome = invoke(model, prompt, timeout_s=timeout_s)
        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        base = {
            "task_id": task_id,
            "skill_id": skill_id,
            "split": task.get("split"),
            "kind": task.get("kind"),
            "model": model,
            "arm": arm,
            "repetition": repetition,
            "runtime": outcome.get("runtime"),
            "latency_ms": latency_ms,
            "prompt_chars": len(prompt),
            "prompt_token_estimate": max(1, len(prompt) // 4),
            "guidance_profile": guidance_meta,
        }
        if not outcome.get("ok"):
            return idx, {
                **base,
                "status": "ERROR",
                "passed": False,
                "failure_tags": ["runtime_error"],
                "error": outcome.get("error"),
                "tokens": None,
                "token_usage": None,
            }
        text = outcome.get("text", "")
        scored = score_task(task_id, text)
        return idx, {
            **base,
            "status": "COMPLETED",
            "passed": bool(scored["passed"]),
            "failure_tags": scored.get("failure_tags", []),
            "error": None,
            "tokens": outcome.get("tokens"),
            "token_usage": outcome.get("token_usage"),
            "response_chars": len(text),
            "response_excerpt": text.strip().replace("\n", " ")[:240],
        }

    workers = max(1, int(concurrency))
    if workers == 1 or len(jobs) <= 1:
        indexed = [_run_job(job) for job in jobs]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            indexed = list(pool.map(_run_job, jobs))
    indexed.sort(key=lambda pair: pair[0])
    trials = [trial for _, trial in indexed]
    call_count = len(trials)

    per_combo: dict[str, dict[str, int]] = {}
    per_skill_model: dict[str, dict[str, Any]] = {}
    for t in trials:
        key = f"{t['model']}::{t['arm']}"
        combo = per_combo.setdefault(key, {"passed": 0, "total": 0, "errors": 0})
        combo["total"] += 1
        if t["status"] == "ERROR":
            combo["errors"] += 1
        elif t["passed"]:
            combo["passed"] += 1
        sm = per_skill_model.setdefault(
            f"{t['skill_id']}::{t['model']}",
            {"passed": 0, "total": 0, "errors": 0, "by_arm": {}},
        )
        sm["total"] += 1
        if t["status"] == "ERROR":
            sm["errors"] += 1
        elif t["passed"]:
            sm["passed"] += 1
        arm_entry = sm["by_arm"].setdefault(t["arm"], {"passed": 0, "total": 0, "failures": {}})
        arm_entry["total"] += 1
        if t["status"] != "ERROR" and t["passed"]:
            arm_entry["passed"] += 1
        for tag in t.get("failure_tags", []):
            arm_entry["failures"][tag] = arm_entry["failures"].get(tag, 0) + 1

    token_overhead = {}
    for arm in arms:
        arm_trials = [t for t in trials if t["arm"] == arm and t["status"] == "COMPLETED"]
        if arm_trials:
            token_overhead[arm] = {
                "avg_prompt_chars": round(sum(t["prompt_chars"] for t in arm_trials) / len(arm_trials), 1),
                "avg_prompt_token_estimate": round(
                    sum(t["prompt_token_estimate"] for t in arm_trials) / len(arm_trials), 1
                ),
                "avg_runtime_tokens": (
                    round(
                        sum((t.get("tokens") or 0) for t in arm_trials) / len(arm_trials),
                        1,
                    )
                    if all(t.get("tokens") for t in arm_trials)
                    else None
                ),
            }

    return {
        "verification_layer": "live_cli_model",
        "is_live_model_eval": True,
        "suite_id": suite.get("suite_id"),
        "dataset_sha256": suite.get("dataset_sha256"),
        "models": models,
        "arms": arms,
        "split": split,
        "skills": skills,
        "repetitions": repetitions,
        "concurrency": workers,
        "call_count": call_count,
        "max_calls": max_calls,
        "truncated_by_max_calls": truncated,
        "trials": trials,
        "summary": {
            "per_combo": per_combo,
            "per_skill_model": per_skill_model,
            "token_overhead": token_overhead,
        },
        "limitations": [
            "Small bounded synthetic suite; not proof of general model quality.",
            "Live results depend on runtime versions, date, and provider behavior; compare within the same run.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run deterministic or bounded live benchmark for VEA skills")
    parser.add_argument("--mode", choices=["deterministic", "live"], default="deterministic")
    parser.add_argument("--split", choices=["all", "derivation", "heldout"], default="all")
    parser.add_argument("--models", default=",".join(APPROVED_MODELS))
    parser.add_argument("--arms", default=",".join(DEFAULT_ARMS))
    parser.add_argument("--skills", default=None)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--max-calls", type=int, default=60)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--output", default=None)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    if args.mode == "deterministic":
        result = run_deterministic_benchmark(root)
        code = 0 if result.get("ok") else 1
    else:
        models = [m.strip() for m in args.models.split(",") if m.strip()]
        arms = [a.strip() for a in args.arms.split(",") if a.strip()]
        skills = [s.strip() for s in args.skills.split(",") if s.strip()] if args.skills else None
        result = run_live_benchmark(
            root,
            models=models,
            arms=arms,
            split=args.split,
            skills=skills,
            repetitions=args.repetitions,
            max_calls=args.max_calls,
            timeout_s=args.timeout,
            concurrency=args.concurrency,
        )
        code = 0
    if args.output:
        atomic_write_json(Path(args.output), result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
