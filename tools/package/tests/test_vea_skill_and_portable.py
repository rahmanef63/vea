"""Offline regression tests for portable vea.py launcher, vea.skill ZIP bundle, cross-platform locks, and docs/resources.md."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfoNotFoundError

from tools.common import io_utils
from tools.common.config import load_config
from tools.package.validator import validate_skill_dir
from tools.package.vea_skill import build_vea_skill_bytes, check_vea_skill

REPO_ROOT = Path(__file__).resolve().parents[3]


def _clean_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


class TestVeaSkillAndPortableInstall(unittest.TestCase):
    def test_canonical_vea_skill_source_validates_cleanly(self) -> None:
        cfg = load_config(REPO_ROOT)
        report = validate_skill_dir(REPO_ROOT / "agents" / "vea", spec_config=cfg["skill_spec"])
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["skill_name"], "vea")
        self.assertLessEqual(report["line_count"], 150)

    def test_vea_skill_deterministic_rebuild_and_hygiene(self) -> None:
        b1, m1 = build_vea_skill_bytes(REPO_ROOT)
        b2, m2 = build_vea_skill_bytes(REPO_ROOT)
        self.assertEqual(b1, b2, "vea.skill rebuild must be byte-identical")
        self.assertEqual(m1, m2)

        chk = check_vea_skill(REPO_ROOT)
        self.assertTrue(chk["ok"], chk)

        vea_zip = REPO_ROOT / "vea.skill"
        with zipfile.ZipFile(vea_zip, "r") as zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
            self.assertEqual(names, sorted(names))

            # Strictly ONLY ONE SKILL.md inside archive so non-selected skills are never auto-exposed!
            skill_mds = [n for n in names if n.endswith("SKILL.md")]
            self.assertEqual(skill_mds, ["vea/SKILL.md"])

            # Required top-level bundle files
            for req in (
                "vea/SKILL.md",
                "vea/references/workflow-and-fallback.md",
                "vea/LICENSE",
                "vea/NOTICE",
                "vea/manifest.json",
                "vea/scripts/vea_cli.py",
                "vea/assets/runtime/registry/router.json",
            ):
                self.assertIn(req, names)

            secret_rx = re.compile(
                r"(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY|/home/[a-zA-Z0-9_.-]+)"
            )
            for info in infos:
                self.assertFalse(info.filename.startswith("/"))
                self.assertNotIn("..", Path(info.filename).parts)
                self.assertNotIn("__pycache__", info.filename)
                self.assertNotIn(".vea-state", info.filename)
                self.assertFalse(info.filename.endswith(".pyc"))
                # Reject symlinks
                unix_mode = info.external_attr >> 16
                self.assertNotEqual(stat.S_IFMT(unix_mode), stat.S_IFLNK, f"Symlink found: {info.filename}")
                raw = zf.read(info.filename)
                text = raw.decode("utf-8", errors="replace")
                self.assertIsNone(secret_rx.search(text), f"Forbidden pattern in {info.filename}")

        # Verify skills/memory/SKILL.md remains byte-identical to governed .3 hash
        mem_sha = hashlib.sha256((REPO_ROOT / "skills" / "memory" / "SKILL.md").read_bytes()).hexdigest()
        self.assertTrue(mem_sha.startswith("6064bf258f57a791"))

    def test_extracted_vea_skill_runs_standalone_offline_in_path_with_spaces(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            extract_root = Path(td) / "vea standalone space dir"
            extract_root.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(REPO_ROOT / "vea.skill", "r") as zf:
                zf.extractall(extract_root)

            cli_script = extract_root / "vea" / "scripts" / "vea_cli.py"
            self.assertTrue(cli_script.is_file())
            env = _clean_env()

            # 1. Initial route question from neutral CWD
            p0 = subprocess.run(
                [sys.executable, str(cli_script), "route", "--json"],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            d0 = json.loads(p0.stdout)
            self.assertTrue(d0["ok"])
            self.assertEqual(d0["status"], "ask")
            self.assertEqual(d0["thresholds"]["select_threshold"], 0.55)

            # 2. Multi-skill route -> ready ["code-review", "memory"]
            p1 = subprocess.run(
                [
                    sys.executable,
                    str(cli_script),
                    "route",
                    "--json",
                    "--answer",
                    "needs_code_review=yes",
                    "--answer",
                    "needs_writing_polish=no",
                    "--answer",
                    "needs_prior_context=yes",
                    "--answer",
                    "privacy_veto=no",
                ],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            d1 = json.loads(p1.stdout)
            self.assertEqual(d1["status"], "ready")
            self.assertEqual(d1["selected_ids"], ["code-review", "memory"])

            # 3. Selective load from nested verified blobs (miss -> hit)
            p2 = subprocess.run(
                [
                    sys.executable,
                    str(cli_script),
                    "load",
                    "--skill",
                    "code-review",
                    "--skill",
                    "memory",
                    "--json",
                ],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            d2 = json.loads(p2.stdout)
            self.assertTrue(d2["ok"])
            self.assertEqual([s["skill_id"] for s in d2["skills"]], ["code-review", "memory"])
            self.assertEqual([s["cache_status"] for s in d2["skills"]], ["miss", "miss"])
            self.assertIn("# Code Review", d2["skills"][0]["content"])
            self.assertIn("# Memory", d2["skills"][1]["content"])

            p3 = subprocess.run(
                [
                    sys.executable,
                    str(cli_script),
                    "load",
                    "--skill",
                    "memory",
                    "--ref",
                    "privacy-and-isolation.md",
                    "--json",
                ],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            d3 = json.loads(p3.stdout)
            self.assertTrue(d3["ok"])
            self.assertEqual(d3["skills"][0]["cache_status"], "hit")
            self.assertEqual(len(d3["skills"][0]["loaded_references"]), 1)

            # 4. Feedback record via ephemeral file + delete + summary
            route_tmp = Path(td) / "ephemeral route.json"
            route_tmp.write_text(p1.stdout, encoding="utf-8")
            p4 = subprocess.run(
                [
                    sys.executable,
                    str(cli_script),
                    "feedback",
                    "record",
                    "--task-id",
                    "task-standalone-001",
                    "--completed",
                    "yes",
                    "--label-origin",
                    "human",
                    "--route-json",
                    str(route_tmp),
                    "--helpful",
                    "code-review",
                    "--helpful",
                    "memory",
                    "--irrelevant",
                    "clear-writing",
                ],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            route_tmp.unlink()
            self.assertTrue(json.loads(p4.stdout)["ok"])

            p5 = subprocess.run(
                [sys.executable, str(cli_script), "feedback", "summary"],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            d5 = json.loads(p5.stdout)
            self.assertTrue(d5["ok"])
            self.assertEqual(d5["total_tasks"], 1)

    def test_portable_vea_py_launcher_in_fresh_path_with_spaces_and_no_env_hacks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            checkout_dir = Path(td) / "vea checkout with spaces"
            state_dir = Path(td) / "state with spaces"
            cache_dir = Path(td) / "cache with spaces"
            # Local clone + sparse checkout simulating zero-skills-first install
            subprocess.run(
                ["git", "clone", "--quiet", "--no-checkout", str(REPO_ROOT), str(checkout_dir)],
                check=True,
            )
            # Copy current uncommitted vea.py and router/io_utils if running pre-commit
            subprocess.run(["git", "-C", str(checkout_dir), "sparse-checkout", "init", "--cone"], check=True)
            subprocess.run(
                ["git", "-C", str(checkout_dir), "sparse-checkout", "set", "bin", "registry", "tools"],
                check=True,
            )
            subprocess.run(["git", "-C", str(checkout_dir), "checkout", "--quiet"], check=True)

            # Ensure working-tree vea.py is tested directly even before commit
            (checkout_dir / "vea.py").write_text((REPO_ROOT / "vea.py").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertFalse((checkout_dir / "skills").exists())

            env = _clean_env()
            launcher = checkout_dir / "vea.py"
            p_route = subprocess.run(
                [
                    sys.executable,
                    str(launcher),
                    "route",
                    "--json",
                    "--answer",
                    "needs_code_review=yes",
                    "--answer",
                    "needs_writing_polish=no",
                    "--answer",
                    "needs_prior_context=yes",
                    "--answer",
                    "privacy_veto=no",
                ],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            route_data = json.loads(p_route.stdout)
            self.assertEqual(route_data["status"], "ready")
            self.assertEqual(route_data["selected_ids"], ["code-review", "memory"])

            # Materialize ONLY matched skills
            subprocess.run(
                ["git", "-C", str(checkout_dir), "sparse-checkout", "add", "skills/code-review", "skills/memory"],
                check=True,
            )
            self.assertFalse((checkout_dir / "skills" / "clear-writing").exists())

            p_load = subprocess.run(
                [
                    sys.executable,
                    str(launcher),
                    "load",
                    "--skill",
                    "code-review",
                    "--skill",
                    "memory",
                    "--cache-dir",
                    str(cache_dir),
                    "--json",
                ],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            load_data = json.loads(p_load.stdout)
            self.assertTrue(load_data["ok"])
            self.assertEqual([s["skill_id"] for s in load_data["skills"]], ["code-review", "memory"])

            route_tmp = Path(td) / "route tmp.json"
            route_tmp.write_text(p_route.stdout, encoding="utf-8")
            p_fb = subprocess.run(
                [
                    sys.executable,
                    str(launcher),
                    "feedback",
                    "record",
                    "--state-dir",
                    str(state_dir),
                    "--task-id",
                    "task-spaces-001",
                    "--completed",
                    "yes",
                    "--label-origin",
                    "human",
                    "--route-json",
                    str(route_tmp),
                    "--helpful",
                    "code-review",
                    "--helpful",
                    "memory",
                ],
                cwd=td,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            route_tmp.unlink()
            self.assertTrue(json.loads(p_fb.stdout)["ok"])

    def test_windows_msvcrt_lock_and_zoneinfo_fallbacks(self) -> None:
        fake_msvcrt = types.SimpleNamespace(
            LK_NBLCK=2,
            LK_UNLCK=0,
            locking=mock.Mock(),
        )
        with tempfile.TemporaryDirectory() as td:
            lp = Path(td) / "win.lock"
            with mock.patch.object(io_utils, "fcntl", None), mock.patch.object(io_utils, "msvcrt", fake_msvcrt):
                with io_utils.FileLock(lp):
                    self.assertTrue(lp.is_file())
                self.assertEqual(fake_msvcrt.locking.call_count, 2)

                fake_msvcrt.locking.side_effect = OSError("locked")
                with self.assertRaises(io_utils.LockBusyError):
                    io_utils.FileLock(lp).acquire()

        with mock.patch.object(io_utils, "ZoneInfo", side_effect=ZoneInfoNotFoundError("Asia/Jakarta")):
            tz = io_utils._resolve_jakarta_tz()
            self.assertEqual(tz.utcoffset(dt.datetime(2026, 12, 16)), dt.timedelta(hours=7))

    def test_resources_doc_contains_all_33_entries_commit_links_and_disclaimers(self) -> None:
        text = (REPO_ROOT / "docs" / "resources.md").read_text(encoding="utf-8")
        # 32 matched repos with clickable commit links
        commit_links = re.findall(
            r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/commit/[0-9a-f]{40}",
            text,
        )
        self.assertEqual(len(commit_links), 32)
        self.assertEqual(len(set(commit_links)), 32)
        # Required markers & disclaimers
        for needle in (
            "reference-only",
            "2026-12-16",
            "registry/sources.json",
            "vea.skill",
            "agents/vea/SKILL.md",
            "skills/memory/SKILL.md",
            "Agent Skills *(possible match",
            "Rhea *(possible match",
            "| Claude Man | *Unresolved*",
            "gsd-build/get-shit-done",
            "avoid same-name PyPI",
        ):
            self.assertIn(needle, text)
        # Zero star metrics
        self.assertIsNone(re.search(r"\b\d+[,.]?\d*k?\s+stars\b", text, flags=re.IGNORECASE))


if __name__ == "__main__":
    unittest.main()
