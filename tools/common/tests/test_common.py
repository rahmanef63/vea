"""Unit tests for tools.common utilities."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.common.config import load_config, repo_root
from tools.common.io_utils import (
    FileLock,
    LockBusyError,
    atomic_write_json,
    compute_sha256_bytes,
    compute_sha256_file,
    read_json,
)
from tools.common.schemas import validate_case, validate_sources_registry


class TestCommonUtils(unittest.TestCase):
    def test_load_config_ssot(self) -> None:
        cfg = load_config(repo_root())
        self.assertEqual(cfg["project"]["name"], "vea")
        self.assertIn("memory", cfg["fields"])
        self.assertEqual(cfg["eval_gate"]["critical_failures_max"], 0)
        self.assertFalse(cfg["watch"]["schedule_active"])

    def test_atomic_write_and_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "state.json"
            atomic_write_json(p, {"ok": True, "count": 2})
            self.assertEqual(read_json(p), {"ok": True, "count": 2})
            self.assertEqual(compute_sha256_file(p), compute_sha256_bytes(p.read_bytes()))

    def test_file_lock_blocks_second_acquirer(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lp = Path(td) / "run.lock"
            with FileLock(lp):
                second = FileLock(lp)
                with self.assertRaises(LockBusyError):
                    second.acquire()
            # Re-acquiring after release succeeds
            with FileLock(lp):
                self.assertTrue(lp.is_file())

    def test_validate_sources_registry(self) -> None:
        valid = {
            "schema_version": "1.0.0",
            "sources": [
                {
                    "id": "sample-repo",
                    "fields": ["memory"],
                    "canonical_url": "https://github.com/example/sample",
                    "kind": "skill_repo",
                    "author": "example",
                    "origin_family": "sample",
                    "monitored_ref": "main",
                    "monitored_paths": ["SKILL.md"],
                    "revision": "0" * 40,
                    "access_date": "2026-12-16",
                    "license": "MIT",
                    "license_evidence": "https://github.com/example/sample/blob/main/LICENSE",
                    "attribution_required": True,
                    "rights_status": "permitted_adapt",
                }
            ],
        }
        self.assertEqual(validate_sources_registry(valid), [])
        bad = {"sources": [{"id": "BAD_ID", "kind": "unknown"}]}
        self.assertTrue(len(validate_sources_registry(bad)) > 0)

    def test_validate_case_checks_required_fields(self) -> None:
        self.assertTrue(len(validate_case({})) > 0)


if __name__ == "__main__":
    unittest.main()
