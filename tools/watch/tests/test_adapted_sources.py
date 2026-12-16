"""Offline changed/unchanged/failure fixture tests for the five adapted-skill upstream sources."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from tools import cli
from tools.common.config import load_sources
from tools.review.state import ReviewEngine, load_state
from tools.watch.watcher import NetworkError, run_watch

REPO_ROOT = Path(__file__).resolve().parents[3]
ADAPTED_FIELDS = ("debugging", "requirements", "codebase-map", "concise-output", "ui-audit")
FAST_CONFIG = {
    "watch": {
        "max_retries": 1,
        "retry_backoff_seconds": [0, 0],
        "request_timeout_seconds": 1,
        "default_state_dir": ".vea-state",
    }
}


def _fetch_url(source: dict) -> str:
    parts = source["canonical_url"].rstrip("/").split("/")
    owner, repo = parts[-2], parts[-1]
    return (
        f"https://api.github.com/repos/{quote(owner, safe='')}/"
        f"{quote(repo, safe='')}/commits/{quote(source['monitored_ref'], safe='/')}"
    )


def _compare_url(source: dict, old: str, new: str) -> str:
    parts = source["canonical_url"].rstrip("/").split("/")
    owner, repo = parts[-2], parts[-1]
    return (
        f"https://api.github.com/repos/{quote(owner, safe='')}/"
        f"{quote(repo, safe='')}/compare/{quote(old, safe='')}...{quote(new, safe='')}"
    )


class TestAdaptedSourcesWatchAndReview(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="vea-adapted-watch-")
        self.addCleanup(self._tmp.cleanup)
        self.state_dir = Path(self._tmp.name) / "state"
        registry = load_sources(REPO_ROOT)["sources"]
        self.sources = [s for s in registry if any(f in ADAPTED_FIELDS for f in s["fields"])]
        self.assertEqual(len(self.sources), 5)
        self.assertEqual({s["fields"][0] for s in self.sources}, set(ADAPTED_FIELDS))
        self.by_url = {_fetch_url(s): s for s in self.sources}

    def test_unchanged_changed_failure_fixtures_and_skill_routing(self) -> None:
        # 1) Unchanged pass: every head matches pinned revision.
        def unchanged_handler(method, url, headers, timeout):
            source = self.by_url[url]
            return {"status": 200, "headers": {"ETag": f'"etag-{source["id"]}"'}, "body": {"sha": source["revision"]}}

        out_unchanged = run_watch(
            root=REPO_ROOT,
            sources=self.sources,
            config=FAST_CONFIG,
            state_dir=self.state_dir / "unchanged",
            fetcher=unchanged_handler,
            live=True,
            sleep_fn=lambda _d: None,
            clock=lambda: "2026-12-16T10:00:00Z",
        )
        self.assertEqual(out_unchanged["counts"]["checked"], 5)
        self.assertEqual(out_unchanged["counts"]["unchanged"], 5)
        self.assertEqual(out_unchanged["counts"]["relevant_update"], 0)
        self.assertEqual(out_unchanged["counts"]["failed"], 0)

        # 2) Changed pass: all five move to a new SHA and modify a monitored file.
        new_sha = "c" * 40
        changed_calls: list[str] = []

        def changed_handler(method, url, headers, timeout):
            changed_calls.append(url)
            if url in self.by_url:
                return {"status": 200, "headers": {"ETag": '"changed-etag"'}, "body": {"sha": new_sha}}
            for source in self.sources:
                if url == _compare_url(source, source["revision"], new_sha):
                    return {
                        "status": 200,
                        "headers": {"Content-Type": "application/json"},
                        "body": {
                            "status": "ahead",
                            "ahead_by": 1,
                            "behind_by": 0,
                            "files": [{"filename": source["monitored_paths"][0], "status": "modified"}],
                        },
                    }
            raise AssertionError(f"Unexpected URL {url}")

        changed_state = self.state_dir / "changed"
        out_changed = run_watch(
            root=REPO_ROOT,
            sources=self.sources,
            config=FAST_CONFIG,
            state_dir=changed_state,
            fetcher=changed_handler,
            live=True,
            sleep_fn=lambda _d: None,
            clock=lambda: "2026-12-16T10:05:00Z",
        )
        self.assertEqual(out_changed["counts"]["checked"], 5)
        self.assertEqual(out_changed["counts"]["relevant_update"], 5)
        self.assertEqual(out_changed["counts"]["failed"], 0)
        self.assertTrue(all(r["change_classification"] == "relevant_update" for r in out_changed["results"]))
        self.assertEqual(len(changed_calls), 10)  # 5 commit checks + 5 compare checks

        # Weekly review with default --field memory still routes pending items to each source's correct skill.
        engine = ReviewEngine(state_dir=changed_state, field="memory", skill="memory")
        report = engine.run_weekly(
            watch_results=out_changed["results"],
            run_date="2026-12-16",
            as_of_date="2026-12-16",
            synthetic_demo=True,
        )
        self.assertEqual(report["counts"]["pending"], 5)
        self.assertEqual(report["counts"]["proposals_created"], 0)
        state = load_state(changed_state, field="memory")
        pending_skills = {item["skill"] for item in state["pending_reviews"].values()}
        self.assertEqual(pending_skills, set(ADAPTED_FIELDS))
        for item in state["pending_reviews"].values():
            source = next(s for s in self.sources if s["id"] == item["source_id"])
            self.assertEqual(item["skill"], source["fields"][0])
            self.assertEqual(item["revision"], new_sha)
            self.assertIn(item["skill"], item["dedupe_key"].split("::"))
        self.assertEqual(state["proposals"], {})
        self.assertFalse(any((changed_state / "proposals").glob("*.json")))
        self.assertIs(report["version_state"]["published"], False)
        self.assertIsNone(report["version_state"]["last_adopted"])

        # 3) Failure pass: network error + 429 must not advance last_seen or create pending items.
        fail_state = self.state_dir / "failed"
        failing_ids = {self.sources[0]["id"], self.sources[1]["id"]}

        def failing_handler(method, url, headers, timeout):
            source = self.by_url[url]
            if source["id"] == self.sources[0]["id"]:
                raise NetworkError("simulated offline for adapted skill source")
            if source["id"] == self.sources[1]["id"]:
                return {"status": 429, "headers": {"Retry-After": "60"}, "body": {"message": "rate limited"}}
            return {"status": 200, "headers": {"ETag": f'"etag-{source["id"]}"'}, "body": {"sha": source["revision"]}}

        out_failed = run_watch(
            root=REPO_ROOT,
            sources=self.sources,
            config=FAST_CONFIG,
            state_dir=fail_state,
            fetcher=failing_handler,
            live=True,
            sleep_fn=lambda _d: None,
            clock=lambda: "2026-12-16T10:10:00Z",
        )
        self.assertEqual(out_failed["counts"]["checked"], 5)
        self.assertEqual(out_failed["counts"]["failed"], 2)
        self.assertEqual(out_failed["counts"]["unchanged"], 3)
        failed_results = [r for r in out_failed["results"] if r["source_id"] in failing_ids]
        self.assertEqual({r["fetch_status"] for r in failed_results}, {"network_error", "rate_limited"})
        self.assertTrue(all(r["change_classification"] == "unknown_fetch_failed" for r in failed_results))
        failed_engine = ReviewEngine(state_dir=fail_state, field="memory", skill="memory")
        failed_report = failed_engine.run_weekly(
            watch_results=out_failed["results"],
            run_date="2026-12-16",
            as_of_date="2026-12-16",
            synthetic_demo=True,
        )
        self.assertEqual(failed_report["counts"]["pending"], 0)
        failed_state_data = load_state(fail_state, field="memory")
        for sid in failing_ids:
            self.assertIsNone(failed_state_data["sources"].get(sid, {}).get("last_seen", None))
        # Successful unchanged sources advance last_seen to their pinned revision.
        for source in self.sources[2:]:
            self.assertEqual(failed_state_data["sources"][source["id"]]["last_seen"], source["revision"])

    def test_graphify_regression_tracks_live_default_branch_v8(self) -> None:
        graphify = next(s for s in self.sources if s["id"] == "graphify-codebase-map")
        self.assertEqual(graphify["monitored_ref"], "v8")
        self.assertEqual(graphify["revision"], "27692ddcecec0e183315329e8f418a7c1ff62244")
        requested: list[str] = []

        def graphify_handler(method, url, headers, timeout):
            requested.append(url)
            if url == _fetch_url(graphify):
                return {
                    "status": 200,
                    "headers": {"ETag": '"graphify-v8-etag"'},
                    "body": {"sha": graphify["revision"]},
                }
            raise AssertionError(f"Unexpected URL {url}")

        out = run_watch(
            root=REPO_ROOT,
            sources=[graphify],
            config=FAST_CONFIG,
            state_dir=self.state_dir / "graphify-v8",
            fetcher=graphify_handler,
            live=True,
            sleep_fn=lambda _d: None,
            clock=lambda: "2026-12-16T10:20:32Z",
        )
        self.assertEqual(requested, [_fetch_url(graphify)])
        self.assertTrue(requested[0].endswith("/commits/v8"))
        self.assertEqual(out["counts"]["checked"], 1)
        self.assertEqual(out["counts"]["unchanged"], 1)
        self.assertEqual(out["counts"]["history_rewritten"], 0)
        self.assertEqual(out["results"][0]["monitored_ref"], "v8")
        self.assertFalse(out["results"][0]["history_rewritten"])

    def test_scheduled_weekly_cli_with_field_memory_does_not_filter_adapted_sources(self) -> None:
        captured: dict = {}

        def fake_watch(**kwargs):
            captured.update(kwargs)
            return {"results": [], "counts": {"checked": 0, "unchanged": 0, "failed": 0}}

        class FakeEngine:
            def __init__(self, *args, **kwargs):
                pass

            def run_weekly(self, **kwargs):
                return {
                    "run_date": kwargs.get("run_date") or "2026-12-16",
                    "counts": {"checked": 0, "unchanged": 0, "failed": 0, "pending": 0, "decided": 0, "overdue_deferred": 0, "proposals_created": 0},
                    "version_state": {"field": "memory"},
                }

        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(cli, "run_watch", side_effect=fake_watch), mock.patch.object(cli, "ReviewEngine", FakeEngine), redirect_stdout(buf):
                code = cli.main(["weekly", "--live", "--field", "memory", "--dry-run", "--state-dir", td])
        self.assertEqual(code, 0)
        self.assertIs(captured["live"], True)
        self.assertIsNone(captured["source_ids"])
        self.assertIsNone(captured["max_sources"])
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["mode"], "live_read_only")
        self.assertIs(payload["published"], False)


if __name__ == "__main__":
    unittest.main()
