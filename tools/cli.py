"""Unified VEA command-line interface (Python 3 standard library only)."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from tools.common.config import load_config, load_decisions, load_lock, load_sources, repo_root
from tools.common.io_utils import LockBusyError, atomic_write_json, compute_sha256_file
from tools.common.schemas import validate_case, validate_sources_registry
from tools.eval import runner as eval_runner
from tools.eval.scorer import verify_case_freeze
from tools.package.bundler import ChecksumError, PackagingError, build_package
from tools.package.installer import InstallError, PathTraversalError, install_package, rollback_install, verify_clean_install
from tools.package.validator import SkillValidationError, validate_skill_dir
from tools.review.state import ReviewEngine, record_decision
from tools.router import (
    DEFAULT_LOAD_COMMAND_PREFIX,
    DEFAULT_ROUTER_CATALOG_REL,
    RouterChecksumError,
    RouterError,
    RouterSecurityError,
    RouterValidationError,
    fit_and_validate_calibration,
    load_calibration_artifact,
    load_feedback_records,
    load_router_catalog,
    load_selected_skills,
    parse_answer_args,
    parse_predicted_args,
    record_feedback,
    rollback_calibration,
    route_skills,
    run_interactive_route,
    summarize_feedback,
    validate_router_catalog,
)
from tools.watch.fixtures import BUILTIN_SCENARIOS
from tools.watch.watcher import run_watch


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def _cmd_validate(args: argparse.Namespace, root: Path) -> int:
    cfg = load_config(root)
    field = args.field
    if field not in cfg["fields"]:
        _print_json({"ok": False, "error": f"Unknown field: {field}"})
        return 1
    field_cfg = cfg["fields"][field]

    sources = load_sources(root)
    sources_errors = validate_sources_registry(sources)

    lock = load_lock(field, root)
    decisions = load_decisions(field, root)
    source_ids = {s["id"] for s in sources["sources"]}
    lock_errors: list[str] = []
    for t in lock.get("adopted_techniques", []):
        if t.get("source_id") not in source_ids:
            lock_errors.append(f"lock technique {t.get('technique_id')} references unknown source {t.get('source_id')}")

    decision_errors: list[str] = []
    for d in decisions.get("decisions", []):
        if d.get("source_id") not in source_ids:
            decision_errors.append(f"decision {d.get('technique_id')} references unknown source {d.get('source_id')}")
        if d.get("decision") == "DEFER" and not d.get("next_review_date"):
            decision_errors.append(f"deferred decision {d.get('technique_id')} missing next_review_date")

    cases_dir = root / field_cfg["cases_dir"]
    case_files = sorted(cases_dir.glob("MEM-*.json"))
    case_schema_errors: list[str] = []
    for cf in case_files:
        errs = validate_case(json.loads(cf.read_text(encoding="utf-8")))
        for e in errs:
            case_schema_errors.append(f"{cf.name}: {e}")
    freeze_report = verify_case_freeze(cases_dir)
    freeze_ok = bool(freeze_report.get("valid", freeze_report.get("ok", False)))

    skill_dir = root / field_cfg["skill_dir"]
    skill_report = validate_skill_dir(skill_dir, spec_config=cfg["skill_spec"])

    router_catalog_path = root / DEFAULT_ROUTER_CATALOG_REL
    router_catalog_errors: list[str] = []
    if router_catalog_path.is_file():
        try:
            router_data = json.loads(router_catalog_path.read_text(encoding="utf-8"))
            router_catalog_errors = validate_router_catalog(router_data)
        except (OSError, json.JSONDecodeError) as exc:
            router_catalog_errors = [f"Failed to parse {DEFAULT_ROUTER_CATALOG_REL}: {exc}"]

    ok = (
        not sources_errors
        and not lock_errors
        and not decision_errors
        and not case_schema_errors
        and freeze_ok
        and bool(skill_report["valid"])
        and not router_catalog_errors
    )
    memory_sources_count = sum(
        1 for s in sources["sources"] if isinstance(s, dict) and "memory" in (s.get("fields") or [])
    )
    adapted_skill_sources_count = sum(
        1
        for s in sources["sources"]
        if isinstance(s, dict) and any(f in {"debugging", "requirements", "codebase-map", "concise-output", "ui-audit"} for f in (s.get("fields") or []))
    )
    _print_json(
        {
            "ok": ok,
            "field": field,
            "sources_count": len(sources["sources"]),
            "memory_sources_count": memory_sources_count,
            "adapted_skill_sources_count": adapted_skill_sources_count,
            "sources_errors": sources_errors,
            "lock_techniques_count": len(lock.get("adopted_techniques", [])),
            "lock_errors": lock_errors,
            "decisions_count": len(decisions.get("decisions", [])),
            "decision_errors": decision_errors,
            "cases_count": len(case_files),
            "case_schema_errors": case_schema_errors,
            "case_freeze": freeze_report,
            "skill_validation": skill_report,
            "router_catalog_errors": router_catalog_errors,
        }
    )
    return 0 if ok else 1


def _cmd_watch(args: argparse.Namespace, root: Path) -> int:
    state_dir = Path(args.state_dir) if args.state_dir else root / ".vea-state"
    source_ids = [s.strip() for s in args.source_ids.split(",") if s.strip()] if args.source_ids else None
    result = run_watch(
        root=root,
        state_dir=state_dir,
        fixtures_path=args.fixtures if not args.live else None,
        live=bool(args.live),
        source_ids=source_ids,
        max_sources=args.max_sources,
    )
    if args.output:
        atomic_write_json(Path(args.output), result)
    _print_json(result)
    return 0


def _cmd_review(args: argparse.Namespace, root: Path) -> int:
    state_dir = Path(args.state_dir) if args.state_dir else root / ".vea-state"
    if args.decide:
        res = record_decision(
            state_dir=state_dir,
            dedupe_key=args.dedupe_key,
            decision=args.decide,
            reason=args.reason or "",
            evidence=args.evidence or "",
            next_review_date=args.next_review_date,
            reviewer=args.reviewer,
            field=args.field,
            dry_run=bool(args.dry_run),
        )
        _print_json(res)
        return 0

    watch_results: list[dict[str, Any]] = []
    if args.watch_file:
        raw = json.loads(Path(args.watch_file).read_text(encoding="utf-8"))
        watch_results = raw["results"] if isinstance(raw, dict) and "results" in raw else raw

    engine = ReviewEngine(state_dir=state_dir, field=args.field, skill=args.field)
    summary = engine.run_weekly(
        watch_results=watch_results,
        run_date=args.date,
        as_of_date=args.date,
        synthetic_demo=bool(args.synthetic_demo),
        reviewer_available=not bool(args.reviewer_unavailable),
        dry_run=bool(args.dry_run),
    )
    _print_json(summary)
    return 0


def _cmd_weekly(args: argparse.Namespace, root: Path) -> int:
    state_dir = Path(args.state_dir) if args.state_dir else root / ".vea-state"
    source_ids = [s.strip() for s in args.source_ids.split(",") if s.strip()] if args.source_ids else None
    use_live = bool(args.live)
    fixture_arg = None if use_live else (args.fixtures or "unchanged")

    watch_out = run_watch(
        root=root,
        state_dir=state_dir,
        fixtures_path=fixture_arg,
        live=use_live,
        source_ids=source_ids,
        max_sources=args.max_sources,
        dry_run=bool(args.dry_run),
    )
    engine = ReviewEngine(state_dir=state_dir, field=args.field, skill=args.field)
    report = engine.run_weekly(
        watch_results=watch_out["results"],
        run_date=args.date,
        as_of_date=args.date,
        synthetic_demo=not use_live,
        reviewer_available=not bool(args.reviewer_unavailable),
        dry_run=bool(args.dry_run),
    )
    run_date = report["run_date"]
    reports_dir = state_dir / "reports"
    report_files = (
        {}
        if args.dry_run
        else {
            "json": str(reports_dir / f"weekly-{run_date}.json"),
            "markdown": str(reports_dir / f"weekly-{run_date}.md"),
            "prompt": str(reports_dir / f"weekly-{run_date}-prompt.md"),
        }
    )
    payload = {
        "mode": "live_read_only" if use_live else f"offline_fixture:{fixture_arg}",
        "dry_run": bool(args.dry_run),
        "published": False,
        "watch_counts": watch_out["counts"],
        "report_counts": report["counts"],
        "version_state": report["version_state"],
        "report_files": report_files,
    }
    _print_json(payload)
    return 0


def _cmd_eval(args: argparse.Namespace, root: Path) -> int:
    cfg = load_config(root)
    field_cfg = cfg["fields"][args.field]
    cases_dir = root / field_cfg["cases_dir"]
    skill_dir = root / field_cfg["skill_dir"]

    if args.mode == "deterministic":
        out = eval_runner.run_deterministic_fixtures(cases_dir)
    elif args.mode == "replay":
        if not args.trace:
            _print_json({"ok": False, "error": "--trace is required for --mode replay"})
            return 2
        out = eval_runner.run_replay(args.trace, cases_dir)
    elif args.mode == "rescore":
        if not args.saved_run:
            _print_json({"ok": False, "error": "--saved-run is required for --mode rescore"})
            return 2
        out = eval_runner.rescore_saved_run(args.saved_run, cases_dir)
    elif args.mode == "live":
        arms = [a.strip() for a in args.arms.split(",") if a.strip()] if args.arms else cfg["eval_gate"]["arms"]
        case_ids = [c.strip() for c in args.cases.split(",") if c.strip()] if args.cases else None
        model = args.model or cfg["eval_gate"]["default_model"]
        out = eval_runner.run_live_eval(
            cases_dir=cases_dir,
            skill_path=skill_dir,
            arms=arms,
            repetitions=args.repetitions,
            model=model,
            case_ids=case_ids,
            max_steps=args.max_steps,
            timeout_s=args.timeout,
            max_infra_retries=args.max_infra_retries,
            cycle_id=args.cycle_id,
            output_path=args.output,
            checkpoint_path=args.checkpoint,
            resume=not args.no_resume,
        )
    else:
        _print_json({"ok": False, "error": f"Unsupported mode: {args.mode}"})
        return 2

    if args.output:
        atomic_write_json(Path(args.output), out)
    _print_json(out)
    return 0


def _cmd_package(args: argparse.Namespace, root: Path) -> int:
    cfg = load_config(root)
    field_cfg = cfg["fields"][args.field]
    skill_dir = root / field_cfg["skill_dir"]
    version = args.version or field_cfg["current_version"]
    channel = args.channel or field_cfg["channel"]
    dist_dir = Path(args.output_dir) if args.output_dir else root / cfg["packaging"]["dist_dir"]
    out = build_package(
        skill_dir=skill_dir,
        version=version,
        channel=channel,
        dist_dir=dist_dir,
        published=False,
        spec_config=cfg["skill_spec"],
    )
    _print_json(out)
    return 0


def _cmd_install(args: argparse.Namespace, root: Path) -> int:
    cfg = load_config(root)
    if args.verify_clean:
        out = verify_clean_install(
            args.package,
            verify_checksum=not args.no_verify_checksum,
            expected_channel=args.channel,
            spec_config=cfg["skill_spec"],
        )
        _print_json(out)
        return 0 if out.get("ok") else 1
    if not args.target:
        _print_json({"ok": False, "error": "--target is required unless --verify-clean is set"})
        return 2
    out = install_package(
        package_path=args.package,
        target_dir=Path(args.target),
        verify_checksum=not args.no_verify_checksum,
        expected_channel=args.channel,
        allow_reinstall=bool(args.allow_reinstall),
        spec_config=cfg["skill_spec"],
    )
    _print_json(out)
    return 0 if out.get("ok") else 1


def _cmd_rollback(args: argparse.Namespace, root: Path) -> int:
    out = rollback_install(target_dir=Path(args.target), skill_name=args.field)
    _print_json(out)
    return 0 if out.get("ok") else 1


def _cmd_route(args: argparse.Namespace, root: Path) -> int:
    catalog = load_router_catalog(root, catalog_path=args.catalog)
    human_answers, human_dups = parse_answer_args(args.answer, source="human")
    ai_evidence, ai_dups = parse_answer_args(args.ai_evidence, source="ai")
    calibration = load_calibration_artifact(args.calibration) if args.calibration else None
    load_prefix = getattr(args, "_load_command_prefix", DEFAULT_LOAD_COMMAND_PREFIX)

    effective_threshold = args.select_threshold
    if effective_threshold is None and args.scoring_policy == "baseline":
        effective_threshold = float(catalog["defaults"].get("baseline_select_threshold", 0.65))

    if args.interactive:
        result = run_interactive_route(
            catalog,
            initial_human_answers=human_answers,
            initial_ai_evidence=ai_evidence,
            mode=args.mode,
            max_questions=args.max_questions,
            calibration=calibration,
            select_threshold_override=effective_threshold,
            group_damping_override=1.0 if args.scoring_policy == "baseline" else None,
            ai_evidence_weight_override=1.0 if args.scoring_policy == "baseline" else None,
            load_command_prefix=load_prefix,
        )
        if args.json:
            _print_json(result)
        else:
            print("")
            print(f"Status: {result['status']} | Selected: {result['selected_ids'] or 'none'}")
            for entry in result["scores"]:
                flag = "SELECTED" if entry["selected"] else ("VETOED" if entry["vetoed"] else "not selected")
                print(f"  - {entry['skill_id']}: score={entry['score']:.4f} ({flag})")
                for reason in entry["reasons"]:
                    print(f"      * {reason}")
            if result["recommended_load_command"]:
                print(f"Next step: {result['recommended_load_command']}")
        return 0

    result = route_skills(
        catalog,
        human_answers=human_answers,
        ai_evidence=ai_evidence,
        mode=args.mode,
        max_questions=args.max_questions,
        stop=bool(args.stop),
        duplicates_ignored=human_dups + ai_dups,
        calibration=calibration,
        select_threshold_override=effective_threshold,
        group_damping_override=1.0 if args.scoring_policy == "baseline" else None,
        ai_evidence_weight_override=1.0 if args.scoring_policy == "baseline" else None,
        load_command_prefix=load_prefix,
    )
    _print_json(result)
    return 0


def _cmd_feedback(args: argparse.Namespace, root: Path) -> int:
    state_dir = Path(args.state_dir) if args.state_dir else root / ".vea-state"
    if args.feedback_action == "record":
        completed = args.completed == "yes"
        predicted = parse_predicted_args(args.predicted) if args.predicted else None
        out = record_feedback(
            state_dir=state_dir,
            task_id=args.task_id,
            completed=completed,
            label_origin=args.label_origin,
            route_json_path=args.route_json,
            route_fingerprint=args.route_fingerprint,
            calibration_version=args.calibration_version,
            selected_ids=args.selected,
            predicted_scores=predicted,
            helpful=args.helpful,
            unhelpful=args.unhelpful,
            missed=args.missed,
            irrelevant=args.irrelevant,
            baseline_tokens=args.baseline_tokens,
            actual_tokens=args.actual_tokens,
        )
        _print_json(out)
        return 0
    if args.feedback_action == "summary":
        records = load_feedback_records(state_dir)
        out = summarize_feedback(records, label_origin=args.label_origin)
        _print_json(out)
        return 0
    _print_json({"ok": False, "error": f"Unknown feedback action: {args.feedback_action}"})
    return 2


def _cmd_calibrate(args: argparse.Namespace, root: Path) -> int:
    state_dir = Path(args.state_dir) if args.state_dir else root / ".vea-state"
    if args.calibrate_action == "fit":
        catalog = load_router_catalog(root, catalog_path=args.catalog)
        records = load_feedback_records(state_dir)
        out = fit_and_validate_calibration(
            records,
            state_dir=state_dir,
            select_threshold=float(catalog["defaults"].get("select_threshold", 0.65)),
            min_human_samples_per_skill=args.min_samples,
            min_holdout_samples_per_skill=args.min_holdout,
            min_brier_improvement=args.min_brier_improvement,
            smoothing_lambda=args.smoothing,
            version_label=args.version_label,
            save=bool(args.activate),
        )
        _print_json(out)
        return 0 if out.get("ok") else 1
    if args.calibrate_action == "rollback":
        out = rollback_calibration(state_dir)
        _print_json(out)
        return 0
    _print_json({"ok": False, "error": f"Unknown calibrate action: {args.calibrate_action}"})
    return 2


def _cmd_load(args: argparse.Namespace, root: Path) -> int:
    catalog = load_router_catalog(root, catalog_path=args.catalog)
    result = load_selected_skills(
        catalog,
        root=root,
        skill_ids=args.skill,
        include_references=args.include_reference,
        cache_dir=args.cache_dir,
        cache_max_entries=args.cache_max_entries,
        cache_max_bytes=args.cache_max_bytes,
        model_profile=args.model,
    )
    _print_json(result)
    return 0


def _cmd_demo(args: argparse.Namespace, root: Path) -> int:
    """Self-contained offline end-to-end demonstration (synthetic, zero external network)."""
    cfg = load_config(root)
    field_cfg = cfg["fields"]["memory"]
    cases_dir = root / field_cfg["cases_dir"]
    skill_dir = root / field_cfg["skill_dir"]
    skill_md_sha_before = compute_sha256_file(skill_dir / "SKILL.md")

    with tempfile.TemporaryDirectory(prefix="vea-demo-") as td:
        tmp = Path(td)
        state_dir = tmp / "state"
        dist_dir = tmp / "dist"
        install_dir = tmp / "installed"

        # 1. Validate skill & frozen cases
        skill_val = validate_skill_dir(skill_dir, spec_config=cfg["skill_spec"])
        freeze_val = verify_case_freeze(cases_dir)

        # 2. Deterministic fixture evaluation + replay
        det_out = eval_runner.run_deterministic_fixtures(cases_dir)
        sample_trace = tmp / "sample-trace.json"
        first_pos = det_out["positive"][0]
        _, sample_resp = eval_runner._positive_fixture(first_pos["case_id"])
        atomic_write_json(
            sample_trace,
            {
                "case_id": first_pos["case_id"],
                "response": sample_resp,
                "trace": first_pos["trace"],
                "final_store_records": first_pos["final_store_records"],
            },
        )
        replay_out = eval_runner.run_replay(sample_trace, cases_dir)

        # 3. Two consecutive offline weekly dry runs (proving zero duplicate pending/proposals)
        watch1 = run_watch(root=root, state_dir=state_dir, fixtures_path="relevant_update", live=False)
        engine = ReviewEngine(state_dir=state_dir, field="memory", skill="memory")
        weekly1 = engine.run_weekly(watch_results=watch1["results"], run_date="2026-12-16", synthetic_demo=True, dry_run=True)
        watch2 = run_watch(root=root, state_dir=state_dir, fixtures_path="relevant_update", live=False)
        weekly2 = engine.run_weekly(watch_results=watch2["results"], run_date="2026-12-16", synthetic_demo=True, dry_run=True)

        # 4. Deterministic packaging + clean install + upgrade + rollback
        pkg1 = build_package(skill_dir, version="0.1.0-experimental.1", channel="experimental", dist_dir=dist_dir, spec_config=cfg["skill_spec"])
        pkg1_repeat = build_package(skill_dir, version="0.1.0-experimental.1", channel="experimental", dist_dir=dist_dir, spec_config=cfg["skill_spec"])
        clean_check = verify_clean_install(pkg1["package_path"], expected_channel="experimental", spec_config=cfg["skill_spec"])

        inst1 = install_package(pkg1["package_path"], target_dir=install_dir, expected_channel="experimental", spec_config=cfg["skill_spec"])
        pkg2 = build_package(skill_dir, version="0.1.0-experimental.2", channel="experimental", dist_dir=dist_dir, spec_config=cfg["skill_spec"])
        inst2 = install_package(pkg2["package_path"], target_dir=install_dir, expected_channel="experimental", spec_config=cfg["skill_spec"])
        rb = rollback_install(target_dir=install_dir, skill_name="memory")

        skill_md_sha_after = compute_sha256_file(skill_dir / "SKILL.md")

        summary = {
            "synthetic_demo": True,
            "ok": (
                skill_val["valid"]
                and bool(freeze_val.get("valid", freeze_val.get("ok", False)))
                and det_out["all_positive_passed"]
                and det_out["all_negatives_caught"]
                and replay_out["deterministic"]
                and pkg1["package_sha256"] == pkg1_repeat["package_sha256"]
                and clean_check["ok"]
                and inst1["ok"]
                and inst2["ok"]
                and rb["ok"]
                and skill_md_sha_before == skill_md_sha_after
                and weekly1["counts"]["pending"] == weekly2["counts"]["pending"]
                and weekly2["counts"]["proposals_created"] == 0
            ),
            "skill_validation_ok": skill_val["valid"],
            "case_freeze_ok": bool(freeze_val.get("valid", freeze_val.get("ok", False))),
            "deterministic_positive_passed": det_out["summary"]["passed_count"],
            "deterministic_negative_caught": sum(1 for n in det_out["negative"] if n["caught"]),
            "replay_deterministic": replay_out["deterministic"],
            "weekly_run1_counts": weekly1["counts"],
            "weekly_run2_counts": weekly2["counts"],
            "package_deterministic_sha256_match": pkg1["package_sha256"] == pkg1_repeat["package_sha256"],
            "package_sha256": pkg1["package_sha256"],
            "clean_install_ok": clean_check["ok"],
            "rollback_restored_version": rb.get("restored_version"),
            "stable_skill_unchanged": skill_md_sha_before == skill_md_sha_after,
            "published": False,
        }
        _print_json(summary)
        return 0 if summary["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vea", description="VEA (Verify. Evolve. Adapt.) local CLI")
    sub = p.add_subparsers(dest="command", required=True)

    pv = sub.add_parser("validate", help="Validate registry, frozen cases, and Agent Skills spec")
    pv.add_argument("--field", default="memory")

    pw = sub.add_parser("watch", help="Check upstream sources (offline fixtures or live read-only)")
    pw.add_argument("--fixtures", default="unchanged", help=f"Fixture path or builtin ({', '.join(sorted(BUILTIN_SCENARIOS))})")
    pw.add_argument("--live", action="store_true", help="Perform live read-only public HTTPS checks")
    pw.add_argument("--source-ids", default=None, help="Comma-separated source IDs")
    pw.add_argument("--max-sources", type=int, default=None)
    pw.add_argument("--state-dir", default=None)
    pw.add_argument("--output", default=None)

    pr = sub.add_parser("review", help="Ingest watch results, record decisions, and write reports")
    pr.add_argument("--field", default="memory")
    pr.add_argument("--state-dir", default=None)
    pr.add_argument("--watch-file", default=None)
    pr.add_argument("--date", default=None)
    pr.add_argument("--synthetic-demo", action="store_true")
    pr.add_argument("--reviewer-unavailable", action="store_true")
    pr.add_argument("--dry-run", action="store_true")
    pr.add_argument("--decide", choices=["ADOPT", "REJECT", "DEFER", "IGNORE"], default=None)
    pr.add_argument("--dedupe-key", default=None)
    pr.add_argument("--reason", default="")
    pr.add_argument("--evidence", default="")
    pr.add_argument("--next-review-date", default=None)
    pr.add_argument("--reviewer", default="neon")

    pwk = sub.add_parser("weekly", help="Run single-run-locked weekly watch + review + report pipeline")
    pwk.add_argument("--field", default="memory")
    pwk.add_argument("--fixtures", default=None, help="Offline fixture scenario or JSON path (default: unchanged when not --live)")
    pwk.add_argument("--live", action="store_true", help="Live read-only public source check")
    pwk.add_argument("--source-ids", default=None)
    pwk.add_argument("--max-sources", type=int, default=None)
    pwk.add_argument("--state-dir", default=None)
    pwk.add_argument("--date", default=None)
    pwk.add_argument("--reviewer-unavailable", action="store_true")
    pwk.add_argument("--dry-run", action="store_true")

    pe = sub.add_parser("eval", help="Run deterministic fixtures, replay, rescore, or live behavioral evaluation")
    pe.add_argument("--field", default="memory")
    pe.add_argument("--mode", choices=["deterministic", "replay", "rescore", "live"], default="deterministic")
    pe.add_argument("--trace", default=None, help="Trace JSON path for --mode replay")
    pe.add_argument("--saved-run", default=None, help="Saved run JSON path for --mode rescore")
    pe.add_argument("--arms", default=None, help="Comma-separated arms for --mode live")
    pe.add_argument("--cases", default=None, help="Comma-separated case IDs (e.g. MEM-01,MEM-04,MEM-06)")
    pe.add_argument("--repetitions", type=int, default=1)
    pe.add_argument("--model", default=None)
    pe.add_argument("--max-steps", type=int, default=8)
    pe.add_argument("--timeout", type=float, default=120.0)
    pe.add_argument("--max-infra-retries", type=int, default=2)
    pe.add_argument("--cycle-id", default=None)
    pe.add_argument("--checkpoint", default=None)
    pe.add_argument("--no-resume", action="store_true")
    pe.add_argument("--output", default=None)

    pp = sub.add_parser("package", help="Build deterministic skill archive, checksum, and manifest")
    pp.add_argument("--field", default="memory")
    pp.add_argument("--version", default=None)
    pp.add_argument("--channel", default=None)
    pp.add_argument("--output-dir", default=None)

    pi = sub.add_parser("install", help="Install packaged skill cleanly with checksum validation")
    pi.add_argument("--package", required=True)
    pi.add_argument("--target", default=None)
    pi.add_argument("--channel", default=None)
    pi.add_argument("--allow-reinstall", action="store_true")
    pi.add_argument("--no-verify-checksum", action="store_true")
    pi.add_argument("--verify-clean", action="store_true")

    prb = sub.add_parser("rollback", help="Roll back an installed skill to its previous verified version")
    prb.add_argument("--target", required=True)
    prb.add_argument("--field", default="memory")

    prt = sub.add_parser("route", help="Deterministically route zero, one, or multiple skills via adaptive questions")
    prt.add_argument("--json", action="store_true", help="Emit machine-readable versioned JSON (default when non-interactive)")
    prt.add_argument("--mode", choices=["simple", "detailed"], default="simple")
    prt.add_argument("--answer", action="append", default=[], help="Human answer as question_id=value (repeatable; supports unknown/skip)")
    prt.add_argument("--ai-evidence", action="append", default=[], help="AI-inferred evidence as question_id=value (repeatable; requires human confirmation for private skills)")
    prt.add_argument("--max-questions", type=int, default=None, help="Override maximum question budget")
    prt.add_argument("--stop", action="store_true", help="Stop asking immediately and finalize current selection")
    prt.add_argument("--interactive", action="store_true", help="Run interactive terminal prompt loop for humans")
    prt.add_argument("--catalog", default=None, help="Optional routing catalog JSON path (defaults to registry/router.json)")
    prt.add_argument("--calibration", default=None, help="Optional opt-in verified calibration JSON artifact path")
    prt.add_argument("--scoring-policy", choices=["damped", "baseline"], default="damped", help="Scoring formula: damped (default) or baseline (previous main formula)")
    prt.add_argument("--select-threshold", type=float, default=None, help="Optional explicit decision threshold override in (0, 1)")

    pfb = sub.add_parser("feedback", help="Record explicit local-only post-task feedback and compute deterministic summaries")
    fb_sub = pfb.add_subparsers(dest="feedback_action", required=True)
    pfb_rec = fb_sub.add_parser("record", help="Record one privacy-safe local post-task feedback entry")
    pfb_rec.add_argument("--task-id", required=True, help="Opaque unique task identifier (no prompts or secrets)")
    pfb_rec.add_argument("--completed", choices=["yes", "no"], required=True)
    pfb_rec.add_argument("--label-origin", choices=["human", "agent"], required=True)
    pfb_rec.add_argument("--route-json", default=None, help="Validated route JSON file (extracts fingerprint & predicted scores only)")
    pfb_rec.add_argument("--route-fingerprint", default=None, help="Route fingerprint rfp-v1:<64-hex> if not using --route-json")
    pfb_rec.add_argument("--calibration-version", default="uncalibrated-v1")
    pfb_rec.add_argument("--selected", action="append", default=[], help="Selected skill_id (when not using --route-json)")
    pfb_rec.add_argument("--predicted", action="append", default=[], help="Predicted score as skill_id=score (when not using --route-json)")
    pfb_rec.add_argument("--helpful", action="append", default=[], help="Selected skill_id that helped (repeatable)")
    pfb_rec.add_argument("--unhelpful", action="append", default=[], help="Selected skill_id that was unhelpful (repeatable)")
    pfb_rec.add_argument("--missed", action="append", default=[], help="Unselected skill_id that was missed (repeatable)")
    pfb_rec.add_argument("--irrelevant", action="append", default=[], help="Unselected skill_id rightly omitted (repeatable)")
    pfb_rec.add_argument("--baseline-tokens", type=int, default=None, help="Optional baseline token count (>= 0)")
    pfb_rec.add_argument("--actual-tokens", type=int, default=None, help="Optional actual token count (>= 0)")
    pfb_rec.add_argument("--state-dir", default=None)

    pfb_sum = fb_sub.add_parser("summary", help="Deterministically aggregate local feedback metrics (read-only)")
    pfb_sum.add_argument("--label-origin", choices=["all", "human", "agent"], default="all")
    pfb_sum.add_argument("--state-dir", default=None)

    pcal = sub.add_parser("calibrate", help="Opt-in deterministic calibration from explicit human labels with holdout gate and rollback")
    cal_sub = pcal.add_subparsers(dest="calibrate_action", required=True)
    pcal_fit = cal_sub.add_parser("fit", help="Fit and holdout-verify opt-in calibration from human labels only")
    pcal_fit.add_argument("--catalog", default=None)
    pcal_fit.add_argument("--state-dir", default=None)
    pcal_fit.add_argument("--min-samples", type=int, default=12)
    pcal_fit.add_argument("--min-holdout", type=int, default=4)
    pcal_fit.add_argument("--min-brier-improvement", type=float, default=0.005)
    pcal_fit.add_argument("--smoothing", type=float, default=0.015)
    pcal_fit.add_argument("--version-label", default=None)
    pcal_fit.add_argument("--activate", action="store_true", help="Persist and activate versioned artifact if holdout check passes")

    pcal_rb = cal_sub.add_parser("rollback", help="Roll back active opt-in calibration to prior version or uncalibrated-v1")
    pcal_rb.add_argument("--state-dir", default=None)

    pld = sub.add_parser("load", help="Explicitly load selected local SKILL.md on demand via SHA-256 verified bounded cache")
    pld.add_argument("--skill", action="append", required=True, help="Registered skill_id to load (repeatable)")
    pld.add_argument("--include-reference", action="append", default=[], help="Optional registered reference filename to load on demand (repeatable)")
    pld.add_argument("--catalog", default=None, help="Optional routing catalog JSON path (defaults to registry/router.json)")
    pld.add_argument("--cache-dir", default=None, help="Local content-addressed cache directory (defaults to .vea-state/skill-cache)")
    pld.add_argument("--cache-max-entries", type=int, default=None, help="Maximum cached entries before deterministic LRU eviction")
    pld.add_argument("--cache-max-bytes", type=int, default=None, help="Maximum total cached bytes before deterministic LRU eviction")
    pld.add_argument("--model", default=None, help="Optional local model-guidance profile key (never selects or switches a model; unknown keys use fallback checklist)")
    pld.add_argument("--json", action="store_true", help="Emit machine-readable JSON (default)")

    sub.add_parser("demo", help="Run full offline end-to-end demonstration in a temporary workspace")
    return p


def main(argv: list[str] | None = None, *, load_command_prefix: str = DEFAULT_LOAD_COMMAND_PREFIX) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args._load_command_prefix = load_command_prefix
    root = repo_root()
    handlers = {
        "validate": _cmd_validate,
        "watch": _cmd_watch,
        "review": _cmd_review,
        "weekly": _cmd_weekly,
        "eval": _cmd_eval,
        "package": _cmd_package,
        "install": _cmd_install,
        "rollback": _cmd_rollback,
        "route": _cmd_route,
        "feedback": _cmd_feedback,
        "calibrate": _cmd_calibrate,
        "load": _cmd_load,
        "demo": _cmd_demo,
    }
    try:
        return handlers[args.command](args, root)
    except (
        InstallError,
        ChecksumError,
        PackagingError,
        PathTraversalError,
        SkillValidationError,
        LockBusyError,
        RouterError,
        RouterValidationError,
        RouterSecurityError,
        RouterChecksumError,
    ) as exc:
        _print_json({"ok": False, "error_type": type(exc).__name__, "error": str(exc)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
