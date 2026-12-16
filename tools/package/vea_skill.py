"""Deterministic builder & verifier for portable `vea.skill` ZIP bundle (Python 3 stdlib only).

Bundle layout (top-level `vea/`):
- `vea/SKILL.md` (the ONLY SKILL.md inside the archive so agent loaders never auto-expose all skills)
- `vea/references/workflow-and-fallback.md`
- `vea/LICENSE`
- `vea/NOTICE`
- `vea/manifest.json`
- `vea/scripts/vea_cli.py` (standalone stdlib launcher for route, load, feedback, calibrate)
- `vea/assets/runtime/registry/router.json`
- `vea/assets/runtime/blobs/<sha256>.blob` (hash-verified skill & reference payloads loaded ONLY on demand)
- `vea/assets/runtime/tools/{common,router}/...` (minimal pure-stdlib runtime modules)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from tools.common.config import load_config, repo_root
from tools.package.validator import validate_skill_dir
from tools.router.catalog import DEFAULT_ROUTER_CATALOG_REL, load_router_catalog

FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
BUNDLE_SCHEMA_VERSION = "1.1.1"
CANONICAL_SOURCE_REL = Path("agents") / "vea"
DEFAULT_OUTPUT_NAME = "vea.skill"

RUNTIME_PYTHON_FILES: tuple[str, ...] = (
    "tools/__init__.py",
    "tools/common/__init__.py",
    "tools/common/config.py",
    "tools/common/io_utils.py",
    "tools/router/__init__.py",
    "tools/router/calibration.py",
    "tools/router/catalog.py",
    "tools/router/engine.py",
    "tools/router/feedback.py",
    "tools/router/loader.py",
)

STANDALONE_CLI_SOURCE = '''#!/usr/bin/env python3
"""Standalone cross-platform VEA CLI bundled inside vea.skill (Python 3.10+ stdlib only)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

BUNDLE_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_ROOT = BUNDLE_ROOT / "assets" / "runtime"
BLOBS_DIR = RUNTIME_ROOT / "blobs"
DEFAULT_STATE_DIR = BUNDLE_ROOT / ".vea-state"

if str(RUNTIME_ROOT) not in sys.path:
    sys.path.insert(0, str(RUNTIME_ROOT))

from tools.router import (  # noqa: E402
    DEFAULT_ROUTER_CATALOG_REL,
    RouterError,
    fit_and_validate_calibration,
    format_load_command_prefix,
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
)


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def _resolve_root(repo_arg: str | None) -> tuple[Path, Path | None]:
    if repo_arg:
        r = Path(repo_arg).resolve()
        if not (r / DEFAULT_ROUTER_CATALOG_REL).is_file():
            raise RouterError(f"Checkout at {r} is missing {DEFAULT_ROUTER_CATALOG_REL}")
        return r, None
    return RUNTIME_ROOT, BLOBS_DIR


def _cmd_route(args: argparse.Namespace) -> int:
    try:
        root, _ = _resolve_root(args.repo)
        catalog = load_router_catalog(root, args.catalog)
        human, human_dups = parse_answer_args(args.answer, source="human")
        ai, ai_dups = parse_answer_args(args.ai_evidence, source="ai")
        calibration = load_calibration_artifact(args.calibration) if args.calibration else None
        is_baseline = args.scoring_policy == "baseline"
        effective_threshold = args.select_threshold
        if is_baseline and effective_threshold is None:
            effective_threshold = float(catalog.get("defaults", {}).get("baseline_select_threshold", 0.65))
        extra_args = ["--repo", args.repo] if args.repo else None
        load_prefix = format_load_command_prefix(Path(__file__).resolve(), extra_args=extra_args)
        if args.interactive:
            res = run_interactive_route(
                catalog,
                initial_human_answers=human,
                initial_ai_evidence=ai,
                mode=args.mode,
                max_questions=args.max_questions,
                calibration=calibration,
                select_threshold_override=effective_threshold,
                group_damping_override=1.0 if is_baseline else None,
                ai_evidence_weight_override=1.0 if is_baseline else None,
                load_command_prefix=load_prefix,
            )
            if args.json:
                _print_json(res)
            else:
                print("")
                print(f"Status: {res[\'status\']} | Selected: {res[\'selected_ids\'] or \'none\'}")
                for entry in res["scores"]:
                    flag = "SELECTED" if entry["selected"] else ("VETOED" if entry["vetoed"] else "not selected")
                    print(f"  - {entry[\'skill_id\']}: score={entry[\'score\']:.4f} ({flag})")
                if res.get("recommended_load_command"):
                    print(f"Next step: {res[\'recommended_load_command\']}")
            return 0
        res = route_skills(
            catalog,
            mode=args.mode,
            human_answers=human,
            ai_evidence=ai,
            max_questions=args.max_questions,
            stop=bool(args.stop),
            duplicates_ignored=human_dups + ai_dups,
            calibration=calibration,
            select_threshold_override=effective_threshold,
            group_damping_override=1.0 if is_baseline else None,
            ai_evidence_weight_override=1.0 if is_baseline else None,
            load_command_prefix=load_prefix,
        )
        _print_json(res)
        return 0
    except RouterError as exc:
        _print_json({"ok": False, "error": str(exc), "error_type": type(exc).__name__})
        return 1


def _cmd_load(args: argparse.Namespace) -> int:
    try:
        root, blob_dir = _resolve_root(args.repo)
        catalog = load_router_catalog(root, args.catalog)
        cache_dir = Path(args.cache_dir) if args.cache_dir else (DEFAULT_STATE_DIR / "skill-cache")
        res = load_selected_skills(
            catalog,
            root=root,
            skill_ids=args.skill,
            include_references=args.ref,
            cache_dir=cache_dir,
            cache_max_entries=args.cache_max_entries,
            cache_max_bytes=args.cache_max_bytes,
            blob_store_dir=blob_dir,
            model_profile=args.model,
        )
        if args.json:
            _print_json(res)
        else:
            for item in res["skills"]:
                print(
                    f"=== SKILL: {item[\'skill_id\']} (sha256={item[\'sha256\'][:12]}..., "
                    f"cache={item[\'cache_status\']}) ==="
                )
                print(item["content"])
                for ref in item["loaded_references"]:
                    print(
                        f"--- REFERENCE: {ref[\'name\']} (sha256={ref[\'sha256\'][:12]}..., "
                        f"cache={ref[\'cache_status\']}) ---"
                    )
                    print(ref["content"])
        return 0
    except RouterError as exc:
        _print_json({"ok": False, "error": str(exc), "error_type": type(exc).__name__})
        return 1


def _cmd_feedback(args: argparse.Namespace) -> int:
    try:
        state_dir = Path(args.state_dir) if args.state_dir else DEFAULT_STATE_DIR
        if args.feedback_cmd == "record":
            completed = args.completed.lower() in ("yes", "true", "1")
            predicted = parse_predicted_args(args.predicted) if args.predicted else None
            res = record_feedback(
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
            _print_json(res)
            return 0
        if args.feedback_cmd == "summary":
            records = load_feedback_records(state_dir)
            res = summarize_feedback(records, label_origin=args.label_origin)
            _print_json(res)
            return 0
        raise RouterError(f"Unknown feedback action: {args.feedback_cmd}")
    except RouterError as exc:
        _print_json({"ok": False, "error": str(exc), "error_type": type(exc).__name__})
        return 1


def _cmd_calibrate(args: argparse.Namespace) -> int:
    try:
        state_dir = Path(args.state_dir) if args.state_dir else DEFAULT_STATE_DIR
        if args.calibrate_cmd == "fit":
            root, _ = _resolve_root(args.repo)
            catalog = load_router_catalog(root, args.catalog)
            records = load_feedback_records(state_dir)
            res = fit_and_validate_calibration(
                records,
                state_dir=state_dir,
                select_threshold=float(catalog["defaults"].get("select_threshold", 0.55)),
                min_human_samples_per_skill=args.min_samples,
                min_holdout_samples_per_skill=args.min_holdout,
                min_brier_improvement=args.min_brier_improvement,
                smoothing_lambda=args.smoothing,
                version_label=args.version_label,
                save=bool(args.activate),
            )
            _print_json(res)
            return 0 if res.get("ok") else 1
        if args.calibrate_cmd == "rollback":
            res = rollback_calibration(state_dir)
            _print_json(res)
            return 0 if res.get("ok") else 1
        raise RouterError(f"Unknown calibrate action: {args.calibrate_cmd}")
    except RouterError as exc:
        _print_json({"ok": False, "error": str(exc), "error_type": type(exc).__name__})
        return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vea_cli.py",
        description="Standalone VEA portable skill router CLI (Python 3.10+ stdlib only)",
    )
    p.add_argument("--repo", default=None, help="Optional path to a full/sparse VEA Git checkout")
    sub = p.add_subparsers(dest="command", required=True)

    p_route = sub.add_parser("route", help="Route task using lightweight metadata only")
    p_route.add_argument("--catalog", default=None)
    p_route.add_argument("--mode", choices=["simple", "detailed"], default="simple")
    p_route.add_argument("--answer", action="append", default=[])
    p_route.add_argument("--ai-evidence", action="append", default=[])
    p_route.add_argument("--max-questions", type=int, default=None)
    p_route.add_argument("--select-threshold", type=float, default=None)
    p_route.add_argument("--scoring-policy", choices=["improved", "baseline"], default="improved")
    p_route.add_argument("--calibration", default=None)
    p_route.add_argument("--stop", action="store_true")
    p_route.add_argument("--interactive", action="store_true")
    p_route.add_argument("--json", action="store_true")
    p_route.set_defaults(func=_cmd_route)

    p_load = sub.add_parser("load", help="Explicitly load selected verified skill(s)")
    p_load.add_argument("--catalog", default=None)
    p_load.add_argument("--skill", action="append", required=True)
    p_load.add_argument("--ref", "--include-reference", dest="ref", action="append", default=[])
    p_load.add_argument("--cache-dir", default=None)
    p_load.add_argument("--cache-max-entries", type=int, default=None)
    p_load.add_argument("--cache-max-bytes", type=int, default=None)
    p_load.add_argument("--model", default=None, help="Optional local model-guidance profile key (never invokes a model)")
    p_load.add_argument("--json", action="store_true")
    p_load.set_defaults(func=_cmd_load)

    p_fb = sub.add_parser("feedback", help="Record or summarize local-only post-task feedback")
    fb_sub = p_fb.add_subparsers(dest="feedback_cmd", required=True)
    p_fb_rec = fb_sub.add_parser("record")
    p_fb_rec.add_argument("--state-dir", default=None)
    p_fb_rec.add_argument("--catalog", default=None)
    p_fb_rec.add_argument("--task-id", required=True)
    p_fb_rec.add_argument("--completed", choices=["yes", "no", "true", "false"], required=True)
    p_fb_rec.add_argument("--label-origin", choices=["human", "agent"], required=True)
    p_fb_rec.add_argument("--route-json", default=None)
    p_fb_rec.add_argument("--route-fingerprint", default=None)
    p_fb_rec.add_argument("--calibration-version", default=None)
    p_fb_rec.add_argument("--selected", action="append", default=[])
    p_fb_rec.add_argument("--predicted", action="append", default=[])
    p_fb_rec.add_argument("--helpful", action="append", default=[])
    p_fb_rec.add_argument("--unhelpful", action="append", default=[])
    p_fb_rec.add_argument("--missed", action="append", default=[])
    p_fb_rec.add_argument("--irrelevant", action="append", default=[])
    p_fb_rec.add_argument("--baseline-tokens", type=int, default=None)
    p_fb_rec.add_argument("--actual-tokens", type=int, default=None)
    p_fb_rec.set_defaults(func=_cmd_feedback)

    p_fb_sum = fb_sub.add_parser("summary")
    p_fb_sum.add_argument("--state-dir", default=None)
    p_fb_sum.add_argument("--label-origin", choices=["all", "human", "agent"], default="all")
    p_fb_sum.set_defaults(func=_cmd_feedback)

    p_cal = sub.add_parser("calibrate", help="Opt-in deterministic calibration from human feedback")
    cal_sub = p_cal.add_subparsers(dest="calibrate_cmd", required=True)
    p_cal_fit = cal_sub.add_parser("fit")
    p_cal_fit.add_argument("--state-dir", default=None)
    p_cal_fit.add_argument("--catalog", default=None)
    p_cal_fit.add_argument("--min-samples", type=int, default=12)
    p_cal_fit.add_argument("--min-holdout", type=int, default=4)
    p_cal_fit.add_argument("--smoothing", type=float, default=1.0)
    p_cal_fit.add_argument("--min-brier-improvement", type=float, default=0.002)
    p_cal_fit.add_argument("--version-label", default="cal-v1")
    p_cal_fit.add_argument("--activate", action="store_true")
    p_cal_fit.set_defaults(func=_cmd_calibrate)

    p_cal_rb = cal_sub.add_parser("rollback")
    p_cal_rb.add_argument("--state-dir", default=None)
    p_cal_rb.set_defaults(func=_cmd_calibrate)

    return p


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 10):
        sys.stderr.write("VEA requires Python 3.10+\\n")
        return 1
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def collect_vea_skill_entries(root: Path) -> tuple[dict[str, tuple[bytes, int]], dict[str, Any]]:
    """Collect and validate all deterministic files to bundle inside vea.skill."""
    cfg = load_config(root)
    src_dir = root / CANONICAL_SOURCE_REL
    val_report = validate_skill_dir(src_dir, spec_config=cfg["skill_spec"])
    if not val_report["valid"]:
        raise ValueError(f"agents/vea validation failed: {val_report['errors']}")
    if val_report.get("skill_name") != "vea":
        raise ValueError(f"Expected skill name 'vea', got {val_report.get('skill_name')!r}")

    catalog = load_router_catalog(root)
    entries: dict[str, tuple[bytes, int]] = {}

    # 1. Canonical skill files (only ONE SKILL.md in the entire archive!)
    skill_md_bytes = (src_dir / "SKILL.md").read_bytes()
    entries["vea/SKILL.md"] = (skill_md_bytes, 0o644)

    ref_dir = src_dir / "references"
    if ref_dir.is_dir():
        for ref_file in sorted(ref_dir.iterdir()):
            if ref_file.is_symlink() or not ref_file.is_file():
                continue
            entries[f"vea/references/{ref_file.name}"] = (ref_file.read_bytes(), 0o644)

    # 2. License & upstream attribution notice
    entries["vea/LICENSE"] = ((root / "LICENSE").read_bytes(), 0o644)
    apache_license = root / "LICENSE-APACHE-2.0"
    if apache_license.is_file():
        entries["vea/LICENSE-APACHE-2.0"] = (apache_license.read_bytes(), 0o644)
    entries["vea/NOTICE"] = ((root / "NOTICE").read_bytes(), 0o644)

    # 3. Standalone cross-platform CLI script
    entries["vea/scripts/vea_cli.py"] = (STANDALONE_CLI_SOURCE.encode("utf-8"), 0o755)

    # 4. Nested minimal Python stdlib runtime + catalog
    catalog_bytes = (root / DEFAULT_ROUTER_CATALOG_REL).read_bytes()
    entries["vea/assets/runtime/registry/router.json"] = (catalog_bytes, 0o644)

    for rel_py in RUNTIME_PYTHON_FILES:
        src_py = root / rel_py
        if src_py.is_symlink() or not src_py.is_file():
            raise FileNotFoundError(f"Missing required runtime module: {rel_py}")
        entries[f"vea/assets/runtime/{rel_py}"] = (src_py.read_bytes(), 0o644)

    # 5. Hash-verified selectable skill & reference blobs (stored as .blob, never SKILL.md)
    bundled_skills: list[dict[str, Any]] = []
    for skill in catalog["skills"]:
        sid = skill["skill_id"]
        skill_file = root / skill["skill_md_path"]
        raw = skill_file.read_bytes()
        actual_sha = _sha256_bytes(raw)
        if actual_sha != skill["skill_md_sha256"]:
            raise ValueError(
                f"SHA-256 mismatch for {sid}: catalog={skill['skill_md_sha256']} actual={actual_sha}"
            )
        entries[f"vea/assets/runtime/blobs/{actual_sha}.blob"] = (raw, 0o644)
        ref_hashes: dict[str, str] = {}
        for ref_name, ref_info in sorted(skill.get("references", {}).items()):
            ref_file = root / ref_info["path"]
            rraw = ref_file.read_bytes()
            rsha = _sha256_bytes(rraw)
            if rsha != ref_info["sha256"]:
                raise ValueError(
                    f"SHA-256 mismatch for {sid} ref {ref_name}: catalog={ref_info['sha256']} actual={rsha}"
                )
            entries[f"vea/assets/runtime/blobs/{rsha}.blob"] = (rraw, 0o644)
            ref_hashes[ref_name] = rsha
        bundled_skills.append(
            {
                "skill_id": sid,
                "version": skill.get("version"),
                "governance_status": skill.get("governance_status"),
                "skill_md_sha256": actual_sha,
                "references": ref_hashes,
                "model_guidance": skill.get("model_guidance", {}),
            }
        )

    # 6. Deterministic manifest
    manifest_files = [
        {
            "path": arcname,
            "sha256": _sha256_bytes(data),
            "size_bytes": len(data),
        }
        for arcname, (data, _) in sorted(entries.items())
    ]
    meta = val_report["frontmatter"].get("metadata", {})
    manifest = {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "skill_name": "vea",
        "version": meta.get("version", "0.1.0-experimental.1"),
        "channel": meta.get("channel", "experimental"),
        "license": val_report["frontmatter"].get("license", "MIT"),
        "source": "https://github.com/rahmanef63/vea",
        "entrypoint": "vea/scripts/vea_cli.py",
        "bundled_selectable_skills": bundled_skills,
        "files": manifest_files,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=False, ensure_ascii=False) + "\n").encode("utf-8")
    entries["vea/manifest.json"] = (manifest_bytes, 0o644)

    return entries, manifest


def build_vea_skill_bytes(root: Path) -> tuple[bytes, dict[str, Any]]:
    """Build deterministic ZIP bytes for vea.skill in memory."""
    entries, manifest = collect_vea_skill_entries(root)
    with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as buf:
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for arcname in sorted(entries):
                data, mode = entries[arcname]
                zi = zipfile.ZipInfo(filename=arcname, date_time=FIXED_ZIP_TIME)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.create_system = 3  # Unix
                zi.external_attr = (0o100000 | mode) << 16
                zf.writestr(zi, data)
        buf.seek(0)
        zip_bytes = buf.read()
    return zip_bytes, manifest


def write_vea_skill(root: Path, output_path: Path | None = None) -> dict[str, Any]:
    out = output_path or (root / DEFAULT_OUTPUT_NAME)
    zip_bytes, manifest = build_vea_skill_bytes(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(zip_bytes)
    return {
        "ok": True,
        "output": str(out),
        "sha256": _sha256_bytes(zip_bytes),
        "size_bytes": len(zip_bytes),
        "entry_count": len(manifest["files"]) + 1,
        "bundled_skills": [s["skill_id"] for s in manifest["bundled_selectable_skills"]],
    }


def check_vea_skill(root: Path, target_path: Path | None = None) -> dict[str, Any]:
    target = target_path or (root / DEFAULT_OUTPUT_NAME)
    expected_bytes, manifest = build_vea_skill_bytes(root)
    expected_sha = _sha256_bytes(expected_bytes)
    if not target.is_file():
        return {"ok": False, "error": f"Missing {target}", "expected_sha256": expected_sha}
    actual_bytes = target.read_bytes()
    actual_sha = _sha256_bytes(actual_bytes)
    return {
        "ok": actual_bytes == expected_bytes,
        "target": str(target),
        "actual_sha256": actual_sha,
        "expected_sha256": expected_sha,
        "size_bytes": len(actual_bytes),
        "entry_count": len(manifest["files"]) + 1,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or check deterministic vea.skill ZIP bundle")
    parser.add_argument("--output", default=None, help="Output path (default: <repo>/vea.skill)")
    parser.add_argument("--check", action="store_true", help="Verify committed vea.skill matches deterministic rebuild")
    args = parser.parse_args(argv)
    root = repo_root()
    out = Path(args.output) if args.output else (root / DEFAULT_OUTPUT_NAME)
    if args.check:
        res = check_vea_skill(root, out)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1
    res = write_vea_skill(root, out)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
