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

    ok = (
        not sources_errors
        and not lock_errors
        and not decision_errors
        and not case_schema_errors
        and freeze_ok
        and bool(skill_report["valid"])
    )
    _print_json(
        {
            "ok": ok,
            "field": field,
            "sources_count": len(sources["sources"]),
            "sources_errors": sources_errors,
            "lock_techniques_count": len(lock.get("adopted_techniques", [])),
            "lock_errors": lock_errors,
            "decisions_count": len(decisions.get("decisions", [])),
            "decision_errors": decision_errors,
            "cases_count": len(case_files),
            "case_schema_errors": case_schema_errors,
            "case_freeze": freeze_report,
            "skill_validation": skill_report,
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

    sub.add_parser("demo", help="Run full offline end-to-end demonstration in a temporary workspace")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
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
        "demo": _cmd_demo,
    }
    try:
        return handlers[args.command](args, root)
    except (InstallError, ChecksumError, PackagingError, PathTraversalError, SkillValidationError, LockBusyError) as exc:
        _print_json({"ok": False, "error_type": type(exc).__name__, "error": str(exc)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
