"""Integration tests for the unified ./bin/vea CLI."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.common.config import repo_root


ROOT = repo_root()
BIN_VEA = ROOT / "bin" / "vea"


def _run_cli(*args: str) -> tuple[int, dict]:
    proc = subprocess.run(
        [str(BIN_VEA), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    payload = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return proc.returncode, payload


class TestCLIIntegration(unittest.TestCase):
    def test_validate_command(self) -> None:
        code, data = _run_cli("validate")
        self.assertEqual(code, 0, data)
        self.assertTrue(data["ok"])
        self.assertEqual(data["sources_count"], 34)
        self.assertEqual(data["cases_count"], 12)
        self.assertTrue(data["skill_validation"]["valid"])

    def test_demo_command_end_to_end(self) -> None:
        code, data = _run_cli("demo")
        self.assertEqual(code, 0, data)
        self.assertTrue(data["ok"])
        self.assertTrue(data["synthetic_demo"])
        self.assertTrue(data["package_deterministic_sha256_match"])
        self.assertTrue(data["clean_install_ok"])
        self.assertEqual(data["rollback_restored_version"], "0.1.0-experimental.1")
        self.assertTrue(data["stable_skill_unchanged"])

    def test_weekly_two_consecutive_dry_runs_no_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            c1, d1 = _run_cli("weekly", "--fixtures", "relevant_update", "--state-dir", td, "--date", "2026-12-16", "--dry-run")
            c2, d2 = _run_cli("weekly", "--fixtures", "relevant_update", "--state-dir", td, "--date", "2026-12-16", "--dry-run")
            self.assertEqual(c1, 0, d1)
            self.assertEqual(c2, 0, d2)
            self.assertEqual(d1["report_counts"]["pending"], d2["report_counts"]["pending"])
            self.assertEqual(d2["report_counts"]["proposals_created"], 0)
            self.assertFalse(d2["published"])

    def test_package_install_rollback_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dist = Path(td) / "dist"
            target = Path(td) / "installed"
            c1, p1 = _run_cli("package", "--version", "0.1.0-experimental.1", "--output-dir", str(dist))
            self.assertEqual(c1, 0, p1)
            cv, vc = _run_cli("install", "--package", p1["package_path"], "--channel", "experimental", "--verify-clean")
            self.assertEqual(cv, 0, vc)
            self.assertTrue(vc["ok"])
            ci1, _ = _run_cli("install", "--package", p1["package_path"], "--target", str(target), "--channel", "experimental")
            self.assertEqual(ci1, 0)
            c2, p2 = _run_cli("package", "--version", "0.1.0-experimental.2", "--output-dir", str(dist))
            self.assertEqual(c2, 0, p2)
            ci2, _ = _run_cli("install", "--package", p2["package_path"], "--target", str(target), "--channel", "experimental")
            self.assertEqual(ci2, 0)
            crb, rb = _run_cli("rollback", "--target", str(target))
            self.assertEqual(crb, 0, rb)
            self.assertEqual(rb["restored_version"], "0.1.0-experimental.1")


if __name__ == "__main__":
    unittest.main()
