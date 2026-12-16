"""Unit tests for tools.review (stdlib unittest only)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.common.io_utils import LockBusyError, atomic_write_json, read_json  # noqa: E402
from tools.review.reports import render_report_markdown  # noqa: E402
from tools.review.state import (  # noqa: E402
    ALLOWED_DECISIONS,
    ReviewEngine,
    collect_overdue_deferred,
    evaluate_weekly_schedule_window,
    ingest_watch_results,
    inspect_lock_health,
    load_state,
    make_dedupe_key,
    mark_released,
    record_decision,
    recover_stale_lock,
    save_state,
)


def watch(
    source_id: str = "example-source",
    *,
    fetch_status: str = "ok",
    observed_revision: str | None = "rev-1",
    previous_revision: str | None = None,
    classification: str = "relevant_update",
    techniques: list[str] | None = None,
    **overrides,
) -> dict:
    payload = {
        "source_id": source_id,
        "canonical_url": f"https://example.invalid/{source_id}",
        "monitored_ref": "main",
        "checked_at": "2026-12-16T00:00:00Z",
        "fetch_status": fetch_status,
        "http_status": 200 if fetch_status == "ok" else 304 if fetch_status == "not_modified" else 429,
        "etag": '"abc"',
        "previous_revision": previous_revision,
        "observed_revision": observed_revision,
        "change_classification": classification,
        "changed_files": ["SKILL.md"],
        "license_changed": False,
        "attribution_changed": False,
        "dependency_changed": False,
        "history_rewritten": False,
        "diff_truncated": False,
        "requires_full_review": False,
        "error": None,
        "techniques": techniques if techniques is not None else ["tech-a"],
    }
    payload.update(overrides)
    return payload


def _dead_pid() -> int:
    for candidate in (4_000_000, 3_999_999, 2_000_000, 999_999, 999_998, 650_000):
        try:
            os.kill(candidate, 0)
        except ProcessLookupError:
            return candidate
        except (PermissionError, OSError):
            continue
    return 4_194_303


class ReviewStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self._tmp.name) / ".vea-state"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_unchanged_sources_still_surface_overdue_deferred(self) -> None:
        ingest_watch_results(
            self.state_dir,
            [watch(observed_revision="rev-1", techniques=["tech-defer"])],
        )
        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-defer")
        record_decision(
            self.state_dir,
            key,
            "DEFER",
            reason="Wait for upstream license clarification",
            evidence="rights note",
            next_review_date="2026-12-20",
            reviewer="neon",
        )

        engine = ReviewEngine(self.state_dir)
        report = engine.run_weekly(
            [watch(fetch_status="not_modified", observed_revision=None, previous_revision="rev-1", classification="unchanged")],
            run_date="2026-12-23",
            as_of_date="2026-12-23",
        )

        self.assertEqual(report["counts"]["unchanged"], 1)
        self.assertEqual(report["counts"]["pending"], 0)
        self.assertEqual(report["counts"]["overdue_deferred"], 1)
        self.assertEqual(
            report["overdue_deferred_items"][0]["dedupe_key"],
            key,
        )
        self.assertEqual(report["overdue_deferred_items"][0]["next_review_date"], "2026-12-20")
        self.assertTrue(report["next_actions"])
        self.assertTrue(any("overdue" in action.lower() for action in report["next_actions"]))

    def test_relevant_update_pending_decision_advances_only_last_reviewed(self) -> None:
        self.assertEqual(ALLOWED_DECISIONS, {"ADOPT", "REJECT", "DEFER", "IGNORE"})
        for decision in ("ADOPT", "REJECT", "DEFER", "IGNORE"):
            with self.subTest(decision=decision):
                state_dir = self.state_dir / decision
                summary = ingest_watch_results(
                    state_dir,
                    [watch(observed_revision="rev-1", techniques=["tech-a"])],
                )
                key = make_dedupe_key("example-source", "rev-1", "memory", "tech-a")
                self.assertEqual(summary["new_pending_keys"], [key])
                state = load_state(state_dir)
                source = state["sources"]["example-source"]
                self.assertEqual(source["last_seen"], "rev-1")
                self.assertIsNone(source["last_reviewed"])
                self.assertIsNone(
                    state["adopted_releases"].get("example-source::memory", {}).get("last_adopted")
                ) if decision == "ADOPT" else None

                kwargs = {}
                if decision == "DEFER":
                    kwargs["next_review_date"] = "2026-12-20"
                result = record_decision(
                    state_dir,
                    key,
                    decision,
                    reason=f"{decision} reason",
                    evidence="fixture evidence",
                    reviewer="neon",
                    **kwargs,
                )
                self.assertTrue(result["recorded"])
                state = load_state(state_dir)
                self.assertIn(key, state["decisions"])
                self.assertNotIn(key, state["pending_reviews"])
                source = state["sources"]["example-source"]
                self.assertEqual(source["last_reviewed"], "rev-1")
                self.assertEqual(source["last_seen"], "rev-1")
                self.assertEqual(result["state"]["decisions"][key]["decision"], decision)

                if decision == "ADOPT":
                    proposal = Path(result["proposal_path"])
                    self.assertTrue(proposal.is_file())
                    payload = read_json(proposal)
                    self.assertFalse(payload["published"])
                    self.assertIsNone(payload["last_adopted"])
                    self.assertIn("Never publishes", payload["note"])
                    self.assertIsNone(
                        state["adopted_releases"]["example-source::memory"]["last_adopted"]
                    )
                    self.assertFalse((state_dir / "skills").exists())
                if decision == "DEFER":
                    self.assertIn(key, state["deferred_queue"])
                    self.assertEqual(state["deferred_queue"][key]["next_review_date"], "2026-12-20")
                else:
                    self.assertNotIn(key, state["deferred_queue"])

    def test_defer_requires_valid_next_review_date(self) -> None:
        ingest_watch_results(self.state_dir, [watch(techniques=["tech-d"])])
        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-d")
        with self.assertRaises(ValueError):
            record_decision(self.state_dir, key, "DEFER", reason="later", evidence="x")
        with self.assertRaises(ValueError):
            record_decision(
                self.state_dir,
                key,
                "DEFER",
                reason="later",
                evidence="x",
                next_review_date="next week",
            )
        with self.assertRaises(ValueError):
            record_decision(self.state_dir, key, "MAYBE", reason="bad", evidence="x")
        state = load_state(self.state_dir)
        self.assertIn(key, state["pending_reviews"])
        self.assertNotIn(key, state["decisions"])

    def test_unresolved_change_not_skipped_on_later_unchanged_metadata(self) -> None:
        ingest_watch_results(self.state_dir, [watch(observed_revision="rev-1", techniques=["tech-a"])])
        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-a")

        engine = ReviewEngine(self.state_dir)
        report = engine.run_weekly(
            [
                watch(
                    observed_revision="rev-1",
                    previous_revision="rev-1",
                    classification="unchanged",
                    techniques=["tech-a"],
                )
            ],
            run_date="2026-12-17",
        )
        state = load_state(self.state_dir)
        self.assertIn(key, state["pending_reviews"])
        self.assertIsNone(state["sources"]["example-source"]["last_reviewed"])
        self.assertEqual(state["sources"]["example-source"]["last_seen"], "rev-1")
        self.assertEqual(report["counts"]["pending"], 1)
        self.assertEqual(len(report["pending_items"]), 1)
        self.assertEqual(report["pending_items"][0]["dedupe_key"], key)

    def test_cosmetic_only_auto_ignored_but_license_and_history_triggers_enter_pending(self) -> None:
        summary = ingest_watch_results(
            self.state_dir,
            [watch(source_id="cosmetic-src", observed_revision="c1", classification="cosmetic_only")],
        )
        key = make_dedupe_key("cosmetic-src", "c1", "memory", "tech-a")
        self.assertEqual(summary["new_pending_keys"], [])
        self.assertEqual(summary["auto_ignored_keys"], [key])
        state = load_state(self.state_dir)
        self.assertEqual(state["decisions"][key]["decision"], "IGNORE")
        self.assertEqual(state["sources"]["cosmetic-src"]["last_reviewed"], "c1")

        summary2 = ingest_watch_results(
            self.state_dir,
            [
                watch(
                    source_id="cosmetic-src",
                    observed_revision="c2",
                    classification="cosmetic_only",
                    license_changed=True,
                )
            ],
        )
        key2 = make_dedupe_key("cosmetic-src", "c2", "memory", "tech-a")
        self.assertIn(key2, summary2["new_pending_keys"])

    def test_license_change_history_rewrite_and_truncated_diff_always_pending(self) -> None:
        results = [
            watch(
                source_id="license-src",
                observed_revision="l1",
                classification="license_or_rights_change",
                license_changed=True,
                techniques=["lic-tech"],
            ),
            watch(
                source_id="history-src",
                observed_revision="h1",
                classification="history_rewritten",
                history_rewritten=True,
                techniques=["hist-tech"],
            ),
            watch(
                source_id="truncated-src",
                observed_revision="t1",
                classification="diff_truncated",
                diff_truncated=True,
                techniques=["trunc-tech"],
            ),
            watch(
                source_id="flagged-unchanged-src",
                observed_revision="f1",
                classification="unchanged",
                license_changed=True,
                techniques=["flag-tech"],
            ),
        ]
        summary = ingest_watch_results(self.state_dir, results)
        self.assertEqual(
            set(summary["new_pending_keys"]),
            {
                make_dedupe_key("license-src", "l1", "memory", "lic-tech"),
                make_dedupe_key("history-src", "h1", "memory", "hist-tech"),
                make_dedupe_key("truncated-src", "t1", "memory", "trunc-tech"),
                make_dedupe_key("flagged-unchanged-src", "f1", "memory", "flag-tech"),
            },
        )
        state = load_state(self.state_dir)
        self.assertEqual(len(state["pending_reviews"]), 4)
        for item in state["pending_reviews"].values():
            self.assertEqual(item["status"], "pending")
            self.assertIsNone(item["reviewer"])

    def test_network_failure_and_rate_limit_do_not_advance_last_seen(self) -> None:
        ingest_watch_results(
            self.state_dir,
            [
                watch(
                    source_id="stable-src",
                    observed_revision="rev-1",
                    classification="unchanged",
                )
            ],
        )
        state = load_state(self.state_dir)
        self.assertEqual(state["sources"]["stable-src"]["last_seen"], "rev-1")
        self.assertEqual(state["sources"]["stable-src"]["last_reviewed"], "rev-1")

        engine = ReviewEngine(self.state_dir)
        report = engine.run_weekly(
            [
                watch(
                    source_id="stable-src",
                    fetch_status="network_error",
                    observed_revision="rev-2",
                    classification="unknown_fetch_failed",
                    error="timeout",
                ),
                watch(
                    source_id="rate-src",
                    fetch_status="rate_limited",
                    observed_revision="rev-9",
                    classification="unknown_fetch_failed",
                    error="HTTP 429",
                ),
            ],
            run_date="2026-12-16",
        )
        state = load_state(self.state_dir)
        self.assertEqual(state["sources"]["stable-src"]["last_seen"], "rev-1")
        self.assertEqual(state["sources"]["stable-src"]["last_reviewed"], "rev-1")
        self.assertNotIn("rate-src", state["sources"])
        self.assertIsNone(state["sources"].get("rate-src"))
        self.assertEqual(report["counts"]["failed"], 2)
        self.assertEqual(len(report["failed_sources"]), 2)
        self.assertEqual(
            {item["source_id"] for item in report["failed_sources"]},
            {"stable-src", "rate-src"},
        )

    def test_crash_recovery_stale_tmp_and_corrupt_primary(self) -> None:
        ingest_watch_results(self.state_dir, [watch(observed_revision="rev-1")])
        state_path = self.state_dir / "review-state.json"
        good_state = read_json(state_path)

        stale_tmp = self.state_dir / ".review-state.json.deadbeef.tmp"
        stale_tmp.write_text("{not valid json", encoding="utf-8")

        loaded = load_state(self.state_dir)
        self.assertEqual(loaded["sources"]["example-source"]["last_seen"], "rev-1")
        self.assertFalse(stale_tmp.exists())
        self.assertEqual(read_json(state_path), good_state)

        # Simulate crash after writing a complete temp file but before atomic replace.
        recovery_tmp = self.state_dir / ".review-state.json.cafebabe.tmp"
        good_state["sources"]["example-source"]["last_seen"] = "rev-recovered"
        atomic_write_json(recovery_tmp, good_state)
        state_path.write_text("{corrupt", encoding="utf-8")

        recovered = load_state(self.state_dir)
        self.assertEqual(recovered["sources"]["example-source"]["last_seen"], "rev-recovered")
        self.assertFalse(recovery_tmp.exists())
        self.assertEqual(read_json(state_path)["sources"]["example-source"]["last_seen"], "rev-recovered")

    def test_lock_health_stale_abandoned_metadata_and_active_lock(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        lock_path = self.state_dir / "weekly.lock"

        # Dead PID metadata with no active OS flock is stale even if age is small.
        dead_pid = _dead_pid()
        atomic_write_json(
            lock_path,
            {"pid": dead_pid, "acquired_at": "2026-12-16T00:00:00Z"},
        )
        health = inspect_lock_health(
            self.state_dir,
            lock_stale_seconds=3600,
            now="2026-12-16T00:30:00Z",
        )
        self.assertTrue(health["exists"])
        self.assertFalse(health["active"])
        self.assertTrue(health["stale"])
        self.assertTrue(health["recovery_recommended"])
        self.assertEqual(health["pid"], dead_pid)
        self.assertFalse(health["pid_alive"])
        self.assertEqual(health["reason"], "stale_dead_pid")

        recovered = recover_stale_lock(
            self.state_dir,
            lock_stale_seconds=3600,
            now="2026-12-16T00:30:00Z",
        )
        self.assertTrue(recovered["recovered"])
        self.assertTrue(recovered["removed"])
        self.assertFalse(lock_path.exists())
        self.assertFalse(inspect_lock_health(self.state_dir)["exists"])

        # Alive PID but expired age without active flock is stale.
        atomic_write_json(
            lock_path,
            {"pid": os.getpid(), "acquired_at": "2026-12-16T00:00:00Z"},
        )
        expired = inspect_lock_health(
            self.state_dir,
            lock_stale_seconds=3600,
            now="2026-12-16T02:00:00Z",
        )
        self.assertTrue(expired["pid_alive"])
        self.assertTrue(expired["stale"])
        self.assertEqual(expired["reason"], "stale_expired")
        self.assertGreater(expired["age_seconds"], 3600)

        # Fresh alive metadata with no active flock is not yet considered stale.
        fresh = inspect_lock_health(
            self.state_dir,
            lock_stale_seconds=3600,
            now="2026-12-16T00:30:00Z",
        )
        self.assertFalse(fresh["stale"])
        self.assertEqual(fresh["reason"], "inactive_not_expired")

        # Corrupt/abandoned metadata is stale and recoverable.
        lock_path.write_text("{not-json", encoding="utf-8")
        corrupt = inspect_lock_health(self.state_dir, now="2026-12-16T00:30:00Z")
        self.assertTrue(corrupt["stale"])
        self.assertEqual(corrupt["reason"], "stale_invalid_metadata")
        self.assertTrue(recover_stale_lock(self.state_dir)["removed"])

        # A truly held lock remains active even if its metadata looks old, and
        # still blocks concurrent ReviewEngine acquisition.
        with ReviewEngine(self.state_dir) as engine:
            held = engine.lock_health(
                lock_stale_seconds=1,
                now="2030-01-01T00:00:00Z",
            )
            self.assertTrue(held["exists"])
            self.assertTrue(held["active"])
            self.assertFalse(held["stale"])
            self.assertEqual(held["reason"], "active_lock")
            self.assertEqual(held["pid"], os.getpid())
            self.assertIsNotNone(held["acquired_at"])

            attempt = engine.recover_stale_lock(
                lock_stale_seconds=1,
                now="2030-01-01T00:00:00Z",
            )
            self.assertFalse(attempt["recovered"])
            self.assertEqual(attempt["reason"], "active_lock")
            self.assertTrue(lock_path.exists())
            with self.assertRaises(LockBusyError):
                with ReviewEngine(self.state_dir):
                    pass

    def test_crash_recovery_from_valid_backup_and_tmp_priority(self) -> None:
        ingest_watch_results(self.state_dir, [watch(observed_revision="rev-1")])
        primary = self.state_dir / "review-state.json"
        backup = self.state_dir / "review-state.json.bak"
        self.assertTrue(primary.is_file())
        self.assertTrue(backup.is_file())
        self.assertEqual(
            read_json(backup)["sources"]["example-source"]["last_seen"],
            "rev-1",
        )

        # Corrupt primary + invalid stale tmp + valid backup -> recover from backup.
        primary.write_text("{corrupt", encoding="utf-8")
        stale_tmp = self.state_dir / ".review-state.json.badc0de.tmp"
        stale_tmp.write_text("{also corrupt", encoding="utf-8")
        recovered = load_state(self.state_dir)
        self.assertEqual(
            recovered["sources"]["example-source"]["last_seen"],
            "rev-1",
        )
        self.assertEqual(
            read_json(primary)["sources"]["example-source"]["last_seen"],
            "rev-1",
        )
        self.assertFalse(stale_tmp.exists())

        # A complete tmp file from an interrupted write takes priority over backup.
        good = read_json(primary)
        good["sources"]["example-source"]["last_seen"] = "rev-2"
        recovery_tmp = self.state_dir / ".review-state.json.feedface.tmp"
        atomic_write_json(recovery_tmp, good)
        primary.write_text("{corrupt-again", encoding="utf-8")
        recovered2 = load_state(self.state_dir)
        self.assertEqual(
            recovered2["sources"]["example-source"]["last_seen"],
            "rev-2",
        )
        self.assertEqual(
            read_json(primary)["sources"]["example-source"]["last_seen"],
            "rev-2",
        )
        self.assertEqual(
            read_json(backup)["sources"]["example-source"]["last_seen"],
            "rev-2",
        )
        self.assertFalse(recovery_tmp.exists())

    def test_two_isolated_stateful_replays_adopt_single_proposal(self) -> None:
        state_dir = Path(self._tmp.name) / "isolated-replay-state"
        results = [watch(observed_revision="rev-1", techniques=["tech-a"])]
        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-a")
        decision = {
            "dedupe_key": key,
            "decision": "ADOPT",
            "reason": "Useful technique",
            "evidence": "synthetic fixture evidence",
            "reviewer": "neon",
        }

        # Replay 1 with a fresh engine/state directory.
        report1 = ReviewEngine(state_dir, synthetic_demo=True).run_weekly(
            results,
            run_date="2026-12-16",
            reviewer_decisions=[decision],
        )
        self.assertEqual(report1["counts"]["proposals_created"], 1)
        self.assertEqual(report1["counts"]["pending"], 0)

        # Replay 2 after simulated restart: identical watch payload + ADOPT.
        report2 = ReviewEngine(state_dir, synthetic_demo=True).run_weekly(
            results,
            run_date="2026-12-16",
            reviewer_decisions=[decision],
        )
        self.assertEqual(report2["counts"]["proposals_created"], 0)
        self.assertEqual(report2["counts"]["pending"], 0)
        self.assertEqual(report2["counts"]["decided"], 1)

        state = load_state(state_dir)
        self.assertEqual(len(state["decisions"]), 1)
        self.assertEqual(len(state["pending_reviews"]), 0)
        self.assertEqual(len(state["proposals"]), 1)
        proposals = sorted((state_dir / "proposals").glob("*.json"))
        self.assertEqual(len(proposals), 1)
        payload = read_json(proposals[0])
        self.assertFalse(payload["published"])
        self.assertIsNone(payload["last_adopted"])
        self.assertEqual(payload["dedupe_key"], key)
        self.assertIsNone(
            state["adopted_releases"]["example-source::memory"]["last_adopted"]
        )
        self.assertIsNone(report2["version_state"]["last_adopted"])

    def test_multiple_overdue_deferred_surfaced_sorted_on_unchanged_week(self) -> None:
        results = [
            watch(observed_revision="rev-1", techniques=["tech-late"]),
            watch(observed_revision="rev-1", techniques=["tech-early"]),
        ]
        ingest_watch_results(self.state_dir, results)
        late_key = make_dedupe_key("example-source", "rev-1", "memory", "tech-late")
        early_key = make_dedupe_key("example-source", "rev-1", "memory", "tech-early")
        record_decision(
            self.state_dir,
            late_key,
            "DEFER",
            reason="late review",
            evidence="fixture",
            next_review_date="2026-12-20",
            reviewer="neon",
        )
        record_decision(
            self.state_dir,
            early_key,
            "DEFER",
            reason="early review",
            evidence="fixture",
            next_review_date="2026-12-14",
            reviewer="neon",
        )

        engine = ReviewEngine(self.state_dir)
        report = engine.run_weekly(
            [
                watch(
                    fetch_status="not_modified",
                    observed_revision=None,
                    previous_revision="rev-1",
                    classification="unchanged",
                    techniques=["tech-late", "tech-early"],
                )
            ],
            run_date="2026-12-23",
            as_of_date="2026-12-23",
        )
        self.assertEqual(report["counts"]["unchanged"], 1)
        self.assertEqual(report["counts"]["pending"], 0)
        self.assertEqual(report["counts"]["overdue_deferred"], 2)
        self.assertEqual(
            [item["dedupe_key"] for item in report["overdue_deferred_items"]],
            [early_key, late_key],
        )
        markdown = engine.last_report_paths["markdown"].read_text(encoding="utf-8")
        prompt = engine.last_report_paths["prompt"].read_text(encoding="utf-8")
        self.assertIn(early_key, markdown)
        self.assertIn(late_key, markdown)
        self.assertIn(early_key, prompt)
        self.assertIn(late_key, prompt)
        self.assertIn("2026-12-14", prompt)

    def test_monday_0700_jakarta_schedule_window_and_catch_up_limit(self) -> None:
        before = evaluate_weekly_schedule_window(
            "2026-12-07T07:00:00+07:00",
            "2026-12-14T06:59:59+07:00",
        )
        self.assertFalse(before["due"])
        self.assertEqual(before["missed_runs"], 0)
        self.assertEqual(before["catch_up_runs"], 0)
        self.assertEqual(before["timezone"], "Asia/Jakarta")
        self.assertEqual(before["next_scheduled_run"], "2026-12-14T07:00:00+07:00")

        at_slot = evaluate_weekly_schedule_window(
            "2026-12-07T07:00:00+07:00",
            "2026-12-14T07:00:00+07:00",
        )
        self.assertTrue(at_slot["due"])
        self.assertEqual(at_slot["missed_runs"], 1)
        self.assertEqual(at_slot["catch_up_runs"], 1)
        self.assertFalse(at_slot["catch_up_bounded"])
        self.assertEqual(at_slot["latest_slot"], "2026-12-14T07:00:00+07:00")
        self.assertEqual(at_slot["next_scheduled_run"], "2026-12-21T07:00:00+07:00")

        # UTC timestamp exactly at Monday 07:00 Jakarta is due as well.
        utc_at_slot = evaluate_weekly_schedule_window(
            "2026-12-07T00:00:00Z",
            "2026-12-14T00:00:00Z",
        )
        self.assertTrue(utc_at_slot["due"])
        self.assertEqual(utc_at_slot["missed_runs"], 1)
        self.assertEqual(utc_at_slot["catch_up_runs"], 1)

        missed_one = evaluate_weekly_schedule_window(
            "2026-12-07T07:00:00+07:00",
            "2026-12-15T10:00:00+07:00",
        )
        self.assertTrue(missed_one["due"])
        self.assertEqual(missed_one["missed_runs"], 1)
        self.assertEqual(missed_one["catch_up_runs"], 1)
        self.assertEqual(missed_one["next_scheduled_run"], "2026-12-21T07:00:00+07:00")

        missed_three = evaluate_weekly_schedule_window(
            "2026-11-23T07:00:00+07:00",
            "2026-12-16T09:00:00+07:00",
            timezone="Asia/Jakarta",
            catch_up_limit=1,
        )
        self.assertTrue(missed_three["due"])
        self.assertEqual(missed_three["missed_runs"], 3)
        self.assertEqual(missed_three["catch_up_runs"], 1)
        self.assertTrue(missed_three["catch_up_bounded"])
        self.assertEqual(missed_three["catch_up_limit"], 1)
        self.assertEqual(missed_three["next_scheduled_run"], "2026-12-21T07:00:00+07:00")

        missed_three_limit_two = evaluate_weekly_schedule_window(
            "2026-11-23T07:00:00+07:00",
            "2026-12-16T09:00:00+07:00",
            catch_up_limit=2,
        )
        self.assertEqual(missed_three_limit_two["catch_up_runs"], 2)
        self.assertTrue(missed_three_limit_two["catch_up_bounded"])

        missed_three_limit_five = evaluate_weekly_schedule_window(
            "2026-11-23T07:00:00+07:00",
            "2026-12-16T09:00:00+07:00",
            catch_up_limit=5,
        )
        self.assertEqual(missed_three_limit_five["catch_up_runs"], 3)
        self.assertFalse(missed_three_limit_five["catch_up_bounded"])

        after_catch_up = evaluate_weekly_schedule_window(
            "2026-12-16T09:05:00+07:00",
            "2026-12-16T09:10:00+07:00",
        )
        self.assertFalse(after_catch_up["due"])
        self.assertEqual(after_catch_up["missed_runs"], 0)
        self.assertEqual(after_catch_up["catch_up_runs"], 0)

        with self.assertRaises(ValueError):
            evaluate_weekly_schedule_window(
                "2026-12-07T07:00:00+07:00",
                "2026-12-14T07:00:00+07:00",
                catch_up_limit=-1,
            )

    def test_concurrent_invocation_blocked_by_file_lock(self) -> None:
        with ReviewEngine(self.state_dir) as engine:
            self.assertTrue(engine.lock_path.exists())
            with self.assertRaises(LockBusyError):
                with ReviewEngine(self.state_dir):
                    pass
            # The lock holder can still run weekly in the same engine context.
            report = engine.run_weekly([], run_date="2026-12-16")
            self.assertEqual(report["run_date"], "2026-12-16")
        with ReviewEngine(self.state_dir) as engine:
            report = engine.run_weekly([], run_date="2026-12-17")
            self.assertEqual(report["run_date"], "2026-12-17")

    def test_duplicate_reruns_create_zero_duplicate_pending_or_proposals(self) -> None:
        results = [watch(observed_revision="rev-1", techniques=["tech-a"])]
        engine = ReviewEngine(self.state_dir, synthetic_demo=True)

        # True dry-run must NOT write review-state.json, reports, or proposals.
        dry1 = engine.run_weekly(results, run_date="2026-12-16", dry_run=True)
        dry2 = engine.run_weekly(results, run_date="2026-12-16", dry_run=True)
        self.assertEqual(dry1["counts"]["pending"], 1)
        self.assertEqual(dry2["counts"]["pending"], 1)
        self.assertTrue(dry1["synthetic_demo"])
        self.assertFalse((self.state_dir / "review-state.json").exists())
        self.assertFalse((self.state_dir / "reports").exists())
        self.assertFalse((self.state_dir / "proposals").exists())

        # Persistent reruns must deduplicate pending items and proposals cleanly.
        report1 = engine.run_weekly(results, run_date="2026-12-16", dry_run=False)
        self.assertEqual(report1["counts"]["pending"], 1)
        report2 = engine.run_weekly(results, run_date="2026-12-16", dry_run=False)
        self.assertEqual(report2["counts"]["pending"], 1)
        state = load_state(self.state_dir)
        self.assertEqual(len(state["pending_reviews"]), 1)

        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-a")
        decision = {
            "dedupe_key": key,
            "decision": "ADOPT",
            "reason": "Useful technique",
            "evidence": "fixture evidence",
            "reviewer": "neon",
        }
        report3 = engine.run_weekly(
            results,
            run_date="2026-12-16",
            reviewer_decisions=[decision],
            dry_run=False,
        )
        self.assertEqual(report3["counts"]["proposals_created"], 1)
        self.assertEqual(report3["counts"]["pending"], 0)
        report4 = engine.run_weekly(
            results,
            run_date="2026-12-16",
            reviewer_decisions=[decision],
            dry_run=False,
        )
        self.assertEqual(report4["counts"]["proposals_created"], 0)
        self.assertEqual(report4["counts"]["pending"], 0)
        state = load_state(self.state_dir)
        self.assertEqual(len(state["pending_reviews"]), 0)
        self.assertEqual(len(state["decisions"]), 1)
        proposals = sorted((self.state_dir / "proposals").glob("*.json"))
        self.assertEqual(len(proposals), 1)
        self.assertIsNone(
            load_state(self.state_dir)["adopted_releases"]["example-source::memory"]["last_adopted"]
        )

    def test_rejected_regression_recorded_and_not_reproposed(self) -> None:
        results = [watch(observed_revision="rev-2", classification="relevant_update", techniques=["tech-reg"])]
        ingest_watch_results(self.state_dir, results)
        key = make_dedupe_key("example-source", "rev-2", "memory", "tech-reg")
        result = record_decision(
            self.state_dir,
            key,
            "REJECT",
            reason="Rejected regression: reintroduces stale overwrite behavior",
            evidence="eval MEM-01 regressed",
            reviewer="neon",
        )
        self.assertTrue(result["recorded"])
        summary = ingest_watch_results(self.state_dir, results)
        self.assertEqual(summary["new_pending_keys"], [])
        state = load_state(self.state_dir)
        self.assertNotIn(key, state["pending_reviews"])
        decision = state["decisions"][key]
        self.assertEqual(decision["decision"], "REJECT")
        self.assertIn("regression", decision["reason"].lower())
        self.assertEqual(decision["evidence"], "eval MEM-01 regressed")
        self.assertEqual(state["sources"]["example-source"]["last_reviewed"], "rev-2")

    def test_reviewer_unavailable_leaves_items_queued_without_fabricated_decisions(self) -> None:
        ingest_watch_results(self.state_dir, [watch(observed_revision="rev-1", techniques=["tech-a"])])
        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-a")
        engine = ReviewEngine(self.state_dir)
        report = engine.run_weekly(
            [watch(observed_revision="rev-1", techniques=["tech-a"])],
            run_date="2026-12-16",
            reviewer_available=False,
            reviewer_decisions=[
                {
                    "dedupe_key": key,
                    "decision": "ADOPT",
                    "reason": "should not be applied",
                    "evidence": "none",
                    "reviewer": "neon",
                }
            ],
        )
        state = load_state(self.state_dir)
        self.assertEqual(list(state["pending_reviews"].keys()), [key])
        self.assertEqual(state["decisions"], {})
        self.assertEqual(state["proposals"], {})
        self.assertFalse((self.state_dir / "proposals").exists())
        self.assertEqual(report["counts"]["pending"], 1)
        self.assertEqual(report["counts"]["decided"], 0)
        self.assertIsNone(state["sources"]["example-source"]["last_reviewed"])

        outcome = record_decision(
            self.state_dir,
            key,
            "ADOPT",
            reason="no reviewer",
            evidence="none",
            reviewer=None,
        )
        self.assertFalse(outcome["recorded"])
        state = load_state(self.state_dir)
        self.assertIn(key, state["pending_reviews"])
        self.assertEqual(state["decisions"], {})

    def test_mark_released_advances_last_adopted_only_when_explicit(self) -> None:
        ingest_watch_results(self.state_dir, [watch(observed_revision="rev-1", techniques=["tech-a"])])
        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-a")
        record_decision(
            self.state_dir,
            key,
            "ADOPT",
            reason="adopt",
            evidence="evidence",
            reviewer="neon",
        )
        state = load_state(self.state_dir)
        entry = state["adopted_releases"]["example-source::memory"]
        self.assertIsNone(entry["last_adopted"])

        dry = mark_released(self.state_dir, "example-source", "memory", dry_run=True)
        self.assertFalse(dry["updated"])
        state = load_state(self.state_dir)
        self.assertIsNone(state["adopted_releases"]["example-source::memory"]["last_adopted"])

        released = mark_released(
            self.state_dir,
            "example-source",
            "memory",
            released_at="2026-12-16T08:00:00Z",
            version="0.1.0-experimental.1",
        )
        self.assertTrue(released["updated"])
        state = load_state(self.state_dir)
        self.assertEqual(
            state["adopted_releases"]["example-source::memory"]["last_adopted"],
            "2026-12-16T08:00:00Z",
        )
        report = ReviewEngine(self.state_dir).run_weekly([], run_date="2026-12-16")
        self.assertEqual(report["version_state"]["last_adopted"], "2026-12-16T08:00:00Z")

    def test_weekly_reports_and_neon_prompt_files(self) -> None:
        engine = ReviewEngine(self.state_dir, synthetic_demo=True)
        report = engine.run_weekly(
            [watch(observed_revision="rev-1", techniques=["tech-a"])],
            run_date="2026-12-16",
            as_of_date="2026-12-16",
        )
        expected_keys = {
            "run_date",
            "timezone",
            "synthetic_demo",
            "counts",
            "version_state",
            "pending_items",
            "overdue_deferred_items",
            "failed_sources",
            "next_actions",
        }
        self.assertEqual(set(report.keys()), expected_keys)
        self.assertEqual(report["timezone"], "Asia/Jakarta")
        self.assertTrue(report["synthetic_demo"])
        self.assertEqual(
            set(report["counts"].keys()),
            {
                "checked",
                "unchanged",
                "failed",
                "pending",
                "decided",
                "overdue_deferred",
                "proposals_created",
            },
        )
        self.assertEqual(
            set(report["version_state"].keys()),
            {"field", "current_version", "channel", "published", "last_adopted"},
        )

        json_path = self.state_dir / "reports" / "weekly-2026-12-16.json"
        md_path = self.state_dir / "reports" / "weekly-2026-12-16.md"
        prompt_path = self.state_dir / "reports" / "weekly-2026-12-16-prompt.md"
        self.assertTrue(json_path.is_file())
        self.assertTrue(md_path.is_file())
        self.assertTrue(prompt_path.is_file())
        self.assertEqual(read_json(json_path)["run_date"], "2026-12-16")

        markdown = md_path.read_text(encoding="utf-8")
        self.assertIn("SYNTHETIC DEMO DATA", markdown)
        self.assertIn("synthetic_demo: `true`", markdown)
        pending_key = next(iter(load_state(self.state_dir)["pending_reviews"]))
        self.assertIn(pending_key, markdown)
        prompt = prompt_path.read_text(encoding="utf-8")
        self.assertIn("SYNTHETIC DEMO DATA", prompt)
        self.assertIn("ollama-cloud/deepseek-v4.1-flash:1214", prompt)
        self.assertIn("record_decision", prompt)
        self.assertIn("evals/<field>/cases/", prompt)
        self.assertIn("local-only authorization", prompt.lower())
        self.assertIn(pending_key, prompt)

        non_demo_report = dict(report)
        non_demo_report["synthetic_demo"] = False
        self.assertNotIn("SYNTHETIC DEMO DATA", render_report_markdown(non_demo_report))

    def test_collect_overdue_deferred_boundary(self) -> None:
        ingest_watch_results(self.state_dir, [watch(observed_revision="rev-1", techniques=["tech-a"])])
        key = make_dedupe_key("example-source", "rev-1", "memory", "tech-a")
        record_decision(
            self.state_dir,
            key,
            "DEFER",
            reason="later",
            evidence="fixture",
            next_review_date="2026-12-20",
            reviewer="neon",
        )
        state = load_state(self.state_dir)
        self.assertEqual(collect_overdue_deferred(state, "2026-12-19"), [])
        due = collect_overdue_deferred(state, "2026-12-20")
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0]["dedupe_key"], key)

    def test_newer_revision_supersedes_stale_undecided_pending_preventing_queue_growth(self) -> None:
        engine = ReviewEngine(self.state_dir)
        r1 = engine.run_weekly(
            [watch(observed_revision="rev-1", techniques=["unclassified-relevant_update"])],
            run_date="2026-12-16",
        )
        self.assertEqual(r1["counts"]["pending"], 1)
        # Re-running identical revision keeps exact same key and count 1.
        r1_dup = engine.run_weekly(
            [watch(observed_revision="rev-1", techniques=["unclassified-relevant_update"])],
            run_date="2026-12-16",
        )
        self.assertEqual(r1_dup["counts"]["pending"], 1)
        # Observing a newer revision before rev-1 is decided supersedes rev-1 instead of growing queue to 2.
        r2 = engine.run_weekly(
            [watch(observed_revision="rev-2", techniques=["unclassified-relevant_update"])],
            run_date="2026-12-16",
        )
        self.assertEqual(r2["counts"]["pending"], 1)
        state = load_state(self.state_dir)
        keys = list(state["pending_reviews"].keys())
        self.assertEqual(keys, [make_dedupe_key("example-source", "rev-2", "memory", "unclassified-relevant_update")])
        self.assertEqual(state["pending_reviews"][keys[0]]["superseded_revisions"], ["rev-1"])


if __name__ == "__main__":
    unittest.main()
