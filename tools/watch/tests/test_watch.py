"""Deterministic offline tests for the VEA upstream source watcher."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.watch.fixtures import (  # noqa: E402
    API_BASE,
    COMMIT_URL,
    COMPARE_URL,
    DEFAULT_CANONICAL_URL,
    ETAG_VALUE,
    LAST_MODIFIED_VALUE,
    NEW_SHA,
    OLD_SHA,
    load_builtin_fixture,
    make_fixture_source,
)
from tools.common.config import load_sources  # noqa: E402
from tools.watch.watcher import (  # noqa: E402
    WATCH_USER_AGENT,
    NetworkError,
    eligible_monitored_sources,
    run_watch,
)

FAST_CONFIG = {
    "watch": {
        "max_retries": 3,
        "retry_backoff_seconds": [0.1, 0.2, 0.4],
        "request_timeout_seconds": 5,
        "default_state_dir": ".vea-state",
    }
}

CLOCK_1 = "2026-12-16T00:00:00Z"
CLOCK_2 = "2026-12-16T01:00:00Z"

CONTRACT_RESULT_KEYS = {
    "source_id",
    "canonical_url",
    "monitored_ref",
    "checked_at",
    "fetch_status",
    "http_status",
    "etag",
    "previous_revision",
    "observed_revision",
    "change_classification",
    "changed_files",
    "license_changed",
    "attribution_changed",
    "dependency_changed",
    "history_rewritten",
    "diff_truncated",
    "requires_full_review",
    "error",
}


class RecordingFetcher:
    """Injectable fetcher that records calls and delegates to a handler."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def __call__(self, method, url, headers, timeout):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers or {}),
                "timeout": timeout,
            }
        )
        return self.handler(method, url, headers, timeout)


def commit_response(sha, headers=None, status=200):
    return {
        "status": status,
        "headers": headers if headers is not None else {"ETag": ETAG_VALUE, "Last-Modified": LAST_MODIFIED_VALUE},
        "body": {"sha": sha},
    }


def compare_response(files=None, **overrides):
    body = {
        "status": "ahead",
        "ahead_by": 1,
        "behind_by": 0,
        "files": [{"filename": name, "status": "modified"} for name in (files or [])],
    }
    body.update(overrides)
    return {"status": 200, "headers": {"Content-Type": "application/json"}, "body": body}


class WatchTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="vea-watch-test-")
        self.addCleanup(self._tmp.cleanup)
        self.state_dir = Path(self._tmp.name) / "state"
        self.sleeps = []

    def sleep_fn(self, seconds):
        self.sleeps.append(seconds)

    def run_fixture(self, name, *, fetcher=None, sources=None, state_dir=None, clock=lambda: CLOCK_1, config=None, **kwargs):
        fixture = load_builtin_fixture(name)
        return run_watch(
            root=REPO_ROOT,
            sources=sources if sources is not None else fixture["sources"],
            config=config or FAST_CONFIG,
            state_dir=state_dir or self.state_dir,
            fixtures=fixture,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=clock,
            **kwargs,
        )

    def run_custom(self, *, files=None, compare_overrides=None, source_overrides=None, fetcher=None, state_dir=None, clock=lambda: CLOCK_1, config=None, observed_sha=NEW_SHA, commit_headers=None, commit_status=200):
        source = make_fixture_source(**(source_overrides or {}))
        compare = compare_response(files=files, **(compare_overrides or {}))
        if fetcher is None:
            calls = {"commit": 0, "compare": 0}

            def handler(method, url, headers, timeout):
                if url == COMMIT_URL:
                    calls["commit"] += 1
                    return commit_response(observed_sha, headers=commit_headers, status=commit_status)
                if url == COMPARE_URL:
                    calls["compare"] += 1
                    return compare
                raise AssertionError(f"Unexpected URL: {url}")

            fetcher = RecordingFetcher(handler)
        fixture = {
            "name": "custom",
            "sources": [source],
            "responses": [
                {"method": "GET", "url": COMMIT_URL, "status": commit_status, "headers": commit_headers or {"ETag": ETAG_VALUE}, "body": {"sha": observed_sha}},
                {"method": "GET", "url": COMPARE_URL, **compare},
            ],
        }
        return run_watch(
            root=REPO_ROOT,
            sources=[source],
            config=config or FAST_CONFIG,
            state_dir=state_dir or self.state_dir,
            fixtures=fixture,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=clock,
        )

    # ------------------------------------------------------------------
    # Core contract + built-in scenarios
    # ------------------------------------------------------------------
    def test_result_contract_keys_and_unchanged_scenario(self):
        output = self.run_fixture("unchanged")
        self.assertEqual(output["schema_version"], "1.0.0")
        self.assertEqual(output["checked_at"], CLOCK_1)
        self.assertEqual(len(output["results"]), 1)
        result = output["results"][0]
        self.assertEqual(set(result.keys()), CONTRACT_RESULT_KEYS)
        self.assertEqual(result["source_id"], "fixture-source")
        self.assertEqual(result["canonical_url"], DEFAULT_CANONICAL_URL)
        self.assertEqual(result["monitored_ref"], "main")
        self.assertEqual(result["checked_at"], CLOCK_1)
        self.assertEqual(result["fetch_status"], "ok")
        self.assertEqual(result["http_status"], 200)
        self.assertEqual(result["etag"], ETAG_VALUE)
        self.assertEqual(result["previous_revision"], OLD_SHA)
        self.assertEqual(result["observed_revision"], OLD_SHA)
        self.assertEqual(result["change_classification"], "unchanged")
        self.assertEqual(result["changed_files"], [])
        self.assertFalse(result["license_changed"])
        self.assertFalse(result["attribution_changed"])
        self.assertFalse(result["dependency_changed"])
        self.assertFalse(result["history_rewritten"])
        self.assertFalse(result["diff_truncated"])
        self.assertFalse(result["requires_full_review"])
        self.assertIsNone(result["error"])
        self.assertEqual(self.sleeps, [])
        self.assertEqual(output["counts"]["checked"], 1)
        self.assertEqual(output["counts"]["unchanged"], 1)
        self.assertEqual(output["counts"]["failed"], 0)

    def test_relevant_update_fixture(self):
        output = self.run_fixture("relevant_update")
        result = output["results"][0]
        self.assertEqual(result["fetch_status"], "ok")
        self.assertEqual(result["http_status"], 200)
        self.assertEqual(result["previous_revision"], OLD_SHA)
        self.assertEqual(result["observed_revision"], NEW_SHA)
        self.assertEqual(result["change_classification"], "relevant_update")
        self.assertEqual(result["changed_files"], ["SKILL.md"])
        self.assertFalse(result["license_changed"])
        self.assertFalse(result["dependency_changed"])
        self.assertFalse(result["history_rewritten"])
        self.assertFalse(result["diff_truncated"])
        self.assertFalse(result["requires_full_review"])
        self.assertIsNone(result["error"])

    def test_cosmetic_only_fixture(self):
        output = self.run_fixture("cosmetic_only")
        result = output["results"][0]
        self.assertEqual(result["change_classification"], "cosmetic_only")
        self.assertEqual(result["changed_files"], ["docs/typo.md"])
        self.assertFalse(result["license_changed"])
        self.assertFalse(result["dependency_changed"])
        self.assertFalse(result["requires_full_review"])
        self.assertEqual(output["counts"]["cosmetic_only"], 1)

    def test_license_change_fixture(self):
        output = self.run_fixture("license_change")
        result = output["results"][0]
        self.assertEqual(result["change_classification"], "license_or_rights_change")
        self.assertEqual(result["changed_files"], ["LICENSE"])
        self.assertTrue(result["license_changed"])
        self.assertFalse(result["attribution_changed"])
        self.assertFalse(result["requires_full_review"])
        self.assertEqual(output["counts"]["license_or_rights_change"], 1)

    def test_network_error_fixture_is_failed_not_unchanged(self):
        output = self.run_fixture("network_error")
        result = output["results"][0]
        self.assertEqual(result["fetch_status"], "network_error")
        self.assertIsNone(result["http_status"])
        self.assertIsNone(result["observed_revision"])
        self.assertEqual(result["previous_revision"], OLD_SHA)
        self.assertEqual(result["change_classification"], "unknown_fetch_failed")
        self.assertIsNotNone(result["error"])
        self.assertFalse(result["requires_full_review"])
        self.assertEqual(len(self.sleeps), 3)  # max_retries=3
        self.assertEqual(self.sleeps, [0.1, 0.2, 0.4])
        self.assertEqual(output["counts"]["failed"], 1)
        self.assertEqual(output["counts"]["unchanged"], 0)

    def test_rate_limit_429_fixture(self):
        output = self.run_fixture("rate_limited_429")
        result = output["results"][0]
        self.assertEqual(result["fetch_status"], "rate_limited")
        self.assertEqual(result["http_status"], 429)
        self.assertEqual(result["change_classification"], "unknown_fetch_failed")
        self.assertIn("429", result["error"])
        self.assertIsNone(result["observed_revision"])
        self.assertEqual(self.sleeps, [])  # no retry on rate limit
        self.assertEqual(output["counts"]["failed"], 1)

    def test_rate_limit_403_fixture_and_single_attempt(self):
        output = self.run_fixture("rate_limited_403")
        result = output["results"][0]
        self.assertEqual(result["fetch_status"], "rate_limited")
        self.assertEqual(result["http_status"], 403)
        self.assertEqual(result["change_classification"], "unknown_fetch_failed")
        self.assertIsNone(result["observed_revision"])

        def handler(method, url, headers, timeout):
            return {"status": 403, "headers": {"X-RateLimit-Remaining": "0"}, "body": {"message": "rate limit"}}

        fetcher = RecordingFetcher(handler)
        output2 = self.run_fixture("rate_limited_403", fetcher=fetcher, state_dir=Path(self._tmp.name) / "state2")
        self.assertEqual(output2["results"][0]["fetch_status"], "rate_limited")
        self.assertEqual(len(fetcher.calls), 1)
        self.assertEqual(self.sleeps, [])

    def test_history_rewritten_fixture_compare_404(self):
        output = self.run_fixture("history_rewritten")
        result = output["results"][0]
        self.assertEqual(result["fetch_status"], "ok")
        self.assertEqual(result["http_status"], 200)
        self.assertEqual(result["observed_revision"], NEW_SHA)
        self.assertEqual(result["change_classification"], "history_rewritten")
        self.assertTrue(result["history_rewritten"])
        self.assertTrue(result["requires_full_review"])
        self.assertFalse(result["diff_truncated"])
        self.assertIsNone(result["error"])
        self.assertEqual(output["counts"]["history_rewritten"], 1)

    def test_history_rewritten_diverged_behind_by_and_force_push_flags(self):
        for overrides in (
            {"status": "diverged", "ahead_by": 0, "behind_by": 2},
            {"status": "ahead", "ahead_by": 1, "behind_by": 1},
            {"force_push": True},
            {"force_pushed": True},
            {"history_rewritten": True},
        ):
            with self.subTest(overrides=overrides):
                output = self.run_custom(files=["README.md"], compare_overrides=overrides)
                result = output["results"][0]
                self.assertEqual(result["change_classification"], "history_rewritten")
                self.assertTrue(result["history_rewritten"])
                self.assertTrue(result["requires_full_review"])

    def test_diff_truncated_fixture(self):
        output = self.run_fixture("diff_truncated")
        result = output["results"][0]
        self.assertEqual(result["change_classification"], "diff_truncated")
        self.assertTrue(result["diff_truncated"])
        self.assertTrue(result["requires_full_review"])
        self.assertFalse(result["history_rewritten"])
        self.assertIn("SKILL.md", result["changed_files"])
        self.assertEqual(output["counts"]["diff_truncated"], 1)

    def test_diff_truncated_at_300_files_without_flag(self):
        many_files = [f"docs/file-{i}.txt" for i in range(300)]
        output = self.run_custom(files=many_files)
        result = output["results"][0]
        self.assertEqual(result["change_classification"], "diff_truncated")
        self.assertTrue(result["diff_truncated"])
        self.assertTrue(result["requires_full_review"])
        self.assertEqual(len(result["changed_files"]), 300)

    # ------------------------------------------------------------------
    # Classification edge cases
    # ------------------------------------------------------------------
    def test_license_notice_copying_and_spdx_metadata_changes(self):
        for filename, expect_attribution in (
            ("LICENSE", False),
            ("LICENSE.md", False),
            ("COPYING", False),
            ("NOTICE", True),
            ("docs/NOTICE.txt", True),
        ):
            with self.subTest(filename=filename):
                output = self.run_custom(files=[filename])
                result = output["results"][0]
                self.assertEqual(result["change_classification"], "license_or_rights_change")
                self.assertTrue(result["license_changed"])
                self.assertEqual(result["attribution_changed"], expect_attribution)

        for payload_overrides in (
            {"license_before": "MIT", "license_after": "Apache-2.0"},
            {"base_license": "MIT", "head_license": "UNKNOWN"},
            {"spdx_before": "MIT", "spdx_after": "BSD-3-Clause"},
            {"license": {"before": "MIT", "after": "Apache-2.0"}},
            {"license_changed": True},
        ):
            with self.subTest(payload_overrides=payload_overrides):
                output = self.run_custom(files=[], compare_overrides=payload_overrides)
                result = output["results"][0]
                self.assertEqual(result["change_classification"], "license_or_rights_change")
                self.assertTrue(result["license_changed"])
                self.assertEqual(result["changed_files"], [])

    def test_dependency_manifest_changes_are_relevant_even_outside_monitored_paths(self):
        for filename in ("pyproject.toml", "package.json", "requirements.txt", "requirements-dev.txt"):
            with self.subTest(filename=filename):
                output = self.run_custom(files=[filename], source_overrides={"monitored_paths": ["SKILL.md", "LICENSE"]})
                result = output["results"][0]
                self.assertEqual(result["change_classification"], "relevant_update")
                self.assertTrue(result["dependency_changed"])
                self.assertFalse(result["license_changed"])
                self.assertEqual(result["changed_files"], [filename])

    def test_unmonitored_non_license_non_dependency_file_is_cosmetic(self):
        output = self.run_custom(files=["README.md"], source_overrides={"monitored_paths": ["SKILL.md", "LICENSE"]})
        result = output["results"][0]
        self.assertEqual(result["change_classification"], "cosmetic_only")
        self.assertEqual(result["changed_files"], ["README.md"])
        self.assertFalse(result["dependency_changed"])
        self.assertFalse(result["requires_full_review"])

    # ------------------------------------------------------------------
    # Deduplication, headers, conditional requests
    # ------------------------------------------------------------------
    def test_unique_ref_deduplication_single_fetch_per_run(self):
        source_a = make_fixture_source("source-a")
        source_b = make_fixture_source("source-b", fields=["memory", "other"])
        source_c = make_fixture_source("source-c", canonical_url=DEFAULT_CANONICAL_URL + "/")

        def handler(method, url, headers, timeout):
            if url == COMMIT_URL:
                return commit_response(NEW_SHA)
            if url == COMPARE_URL:
                return compare_response(files=["SKILL.md"])
            raise AssertionError(f"Unexpected URL: {url}")

        fetcher = RecordingFetcher(handler)
        output = run_watch(
            root=REPO_ROOT,
            sources=[source_a, source_b, source_c],
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(sum(1 for call in fetcher.calls if call["url"] == COMMIT_URL), 1)
        self.assertEqual(sum(1 for call in fetcher.calls if call["url"] == COMPARE_URL), 1)
        self.assertEqual(len(fetcher.calls), 2)
        self.assertEqual(len(output["results"]), 3)
        for result in output["results"]:
            self.assertEqual(result["change_classification"], "relevant_update")
            self.assertEqual(result["observed_revision"], NEW_SHA)

    def test_public_user_agent_and_no_credentials_headers(self):
        output = self.run_custom(files=["SKILL.md"])
        self.assertEqual(output["results"][0]["change_classification"], "relevant_update")

        def handler(method, url, headers, timeout):
            if url == COMMIT_URL:
                return commit_response(NEW_SHA)
            if url == COMPARE_URL:
                return compare_response(files=["SKILL.md"])
            raise AssertionError(f"Unexpected URL: {url}")

        fetcher = RecordingFetcher(handler)
        run_watch(
            root=REPO_ROOT,
            sources=[make_fixture_source()],
            config=FAST_CONFIG,
            state_dir=Path(self._tmp.name) / "header-state",
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(len(fetcher.calls), 2)
        for call in fetcher.calls:
            self.assertEqual(call["method"], "GET")
            self.assertEqual(call["timeout"], 5.0)
            headers_lower = {key.lower(): value for key, value in call["headers"].items()}
            self.assertEqual(headers_lower.get("user-agent"), WATCH_USER_AGENT)
            self.assertEqual(WATCH_USER_AGENT, "vea-watch/0.1")
            self.assertEqual(headers_lower.get("accept"), "application/vnd.github+json")
            for forbidden in ("authorization", "proxy-authorization", "cookie", "x-api-key"):
                self.assertNotIn(forbidden, headers_lower)

    def test_conditional_if_none_match_returns_304_without_compare_or_retry(self):
        first_handler_calls = []

        def first_handler(method, url, headers, timeout):
            first_handler_calls.append((method, url, dict(headers)))
            if url == COMMIT_URL:
                return commit_response(NEW_SHA, headers={"ETag": '"v1"', "Last-Modified": LAST_MODIFIED_VALUE})
            if url == COMPARE_URL:
                return compare_response(files=["SKILL.md"])
            raise AssertionError(url)

        first = self.run_fixture(
            "relevant_update",
            fetcher=RecordingFetcher(first_handler),
            state_dir=self.state_dir,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(first["results"][0]["change_classification"], "relevant_update")
        cache_path = self.state_dir / "watch-cache.json"
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        entry = cache["entries"][f"{DEFAULT_CANONICAL_URL}::main"]
        self.assertEqual(entry["etag"], '"v1"')
        self.assertEqual(entry["last_modified"], LAST_MODIFIED_VALUE)
        self.assertEqual(entry["last_observed_revision"], NEW_SHA)

        second_calls = []

        def second_handler(method, url, headers, timeout):
            second_calls.append((method, url, dict(headers)))
            self.assertEqual(url, COMMIT_URL)
            self.assertEqual(headers.get("If-None-Match"), '"v1"')
            self.assertEqual(headers.get("If-Modified-Since"), LAST_MODIFIED_VALUE)
            return {"status": 304, "headers": {"ETag": '"v1"'}, "body": b""}

        second = self.run_fixture(
            "relevant_update",
            fetcher=RecordingFetcher(second_handler),
            state_dir=self.state_dir,
            clock=lambda: CLOCK_2,
        )
        self.assertEqual(len(second_calls), 1)  # no compare call on 304
        result = second["results"][0]
        self.assertEqual(result["fetch_status"], "not_modified")
        self.assertEqual(result["http_status"], 304)
        self.assertEqual(result["change_classification"], "unchanged")
        self.assertEqual(result["observed_revision"], NEW_SHA)
        self.assertEqual(result["previous_revision"], OLD_SHA)
        self.assertEqual(result["etag"], '"v1"')
        self.assertEqual(result["changed_files"], [])
        self.assertIsNone(result["error"])
        self.assertEqual(self.sleeps, [])
        cache2 = json.loads(cache_path.read_text(encoding="utf-8"))
        entry2 = cache2["entries"][f"{DEFAULT_CANONICAL_URL}::main"]
        self.assertEqual(entry2["last_checked_at"], CLOCK_2)
        self.assertEqual(entry2["last_observed_revision"], NEW_SHA)

    def test_conditional_if_modified_since_only_cache(self):
        def first_handler(method, url, headers, timeout):
            if url == COMMIT_URL:
                return commit_response(OLD_SHA, headers={"Last-Modified": LAST_MODIFIED_VALUE})
            raise AssertionError(url)

        first = self.run_fixture(
            "unchanged",
            fetcher=RecordingFetcher(first_handler),
            state_dir=self.state_dir,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(first["results"][0]["change_classification"], "unchanged")

        def second_handler(method, url, headers, timeout):
            self.assertEqual(url, COMMIT_URL)
            self.assertEqual(headers.get("If-Modified-Since"), LAST_MODIFIED_VALUE)
            self.assertNotIn("If-None-Match", headers)
            return {"status": 304, "headers": {"Last-Modified": LAST_MODIFIED_VALUE}, "body": b""}

        second = self.run_fixture(
            "unchanged",
            fetcher=RecordingFetcher(second_handler),
            state_dir=self.state_dir,
            clock=lambda: CLOCK_2,
        )
        result = second["results"][0]
        self.assertEqual(result["fetch_status"], "not_modified")
        self.assertEqual(result["change_classification"], "unchanged")

    # ------------------------------------------------------------------
    # Bounded retries and backoff
    # ------------------------------------------------------------------
    def test_bounded_retries_recover_on_transient_network_errors(self):
        attempts = {"count": 0}

        def handler(method, url, headers, timeout):
            attempts["count"] += 1
            if attempts["count"] <= 2:
                raise NetworkError("temporary reset")
            self.assertEqual(url, COMMIT_URL)
            return commit_response(OLD_SHA)

        fetcher = RecordingFetcher(handler)
        output = self.run_fixture("unchanged", fetcher=fetcher)
        result = output["results"][0]
        self.assertEqual(attempts["count"], 3)
        self.assertEqual(self.sleeps, [0.1, 0.2])
        self.assertEqual(result["fetch_status"], "ok")
        self.assertEqual(result["change_classification"], "unchanged")

    def test_bounded_retries_recover_from_5xx(self):
        calls = {"count": 0}

        def handler(method, url, headers, timeout):
            calls["count"] += 1
            if calls["count"] == 1:
                return {"status": 503, "headers": {}, "body": {"message": "unavailable"}}
            self.assertEqual(url, COMMIT_URL)
            return commit_response(OLD_SHA)

        fetcher = RecordingFetcher(handler)
        output = self.run_fixture("unchanged", fetcher=fetcher)
        result = output["results"][0]
        self.assertEqual(calls["count"], 2)
        self.assertEqual(self.sleeps, [0.1])
        self.assertEqual(result["fetch_status"], "ok")

    def test_retries_exhausted_network_error_is_bounded(self):
        calls = {"count": 0}

        def handler(method, url, headers, timeout):
            calls["count"] += 1
            raise NetworkError("connection refused")

        fetcher = RecordingFetcher(handler)
        output = self.run_fixture("unchanged", fetcher=fetcher)
        result = output["results"][0]
        self.assertEqual(calls["count"], 4)  # 1 initial + max_retries=3
        self.assertEqual(self.sleeps, [0.1, 0.2, 0.4])
        self.assertEqual(result["fetch_status"], "network_error")
        self.assertEqual(result["change_classification"], "unknown_fetch_failed")
        self.assertIsNone(result["observed_revision"])
        self.assertNotEqual(result["change_classification"], "unchanged")

    def test_retries_exhausted_5xx_is_bounded_http_error(self):
        calls = {"count": 0}

        def handler(method, url, headers, timeout):
            calls["count"] += 1
            return {"status": 500, "headers": {}, "body": {"message": "server error"}}

        fetcher = RecordingFetcher(handler)
        output = self.run_fixture("unchanged", fetcher=fetcher)
        result = output["results"][0]
        self.assertEqual(calls["count"], 4)
        self.assertEqual(self.sleeps, [0.1, 0.2, 0.4])
        self.assertEqual(result["fetch_status"], "http_error")
        self.assertEqual(result["http_status"], 500)
        self.assertEqual(result["change_classification"], "unknown_fetch_failed")
        self.assertIsNone(result["observed_revision"])
        self.assertIn("500", result["error"])

    # ------------------------------------------------------------------
    # Atomic cache persistence
    # ------------------------------------------------------------------
    def test_cache_persisted_atomically_with_required_fields(self):
        output = self.run_fixture("unchanged")
        cache_path = Path(output["cache_path"])
        self.assertEqual(cache_path, self.state_dir / "watch-cache.json")
        self.assertTrue(cache_path.is_file())
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        self.assertEqual(cache["schema_version"], "1.0.0")
        self.assertEqual(cache["updated_at"], CLOCK_1)
        key = f"{DEFAULT_CANONICAL_URL}::main"
        self.assertIn(key, cache["entries"])
        entry = cache["entries"][key]
        self.assertEqual(entry["etag"], ETAG_VALUE)
        self.assertEqual(entry["last_modified"], LAST_MODIFIED_VALUE)
        self.assertEqual(entry["last_checked_at"], CLOCK_1)
        self.assertEqual(entry["last_observed_revision"], OLD_SHA)
        # Atomic write must not leave temp files behind.
        self.assertEqual(list(self.state_dir.glob(".watch-cache.json.*")), [])

    def test_failed_fetch_preserves_prior_cache_metadata(self):
        first = self.run_fixture("relevant_update", state_dir=self.state_dir, clock=lambda: CLOCK_1)
        self.assertEqual(first["results"][0]["change_classification"], "relevant_update")
        cache_path = self.state_dir / "watch-cache.json"
        entry1 = json.loads(cache_path.read_text(encoding="utf-8"))["entries"][f"{DEFAULT_CANONICAL_URL}::main"]
        self.assertEqual(entry1["last_observed_revision"], NEW_SHA)

        def failing_handler(method, url, headers, timeout):
            raise NetworkError("offline")

        second = self.run_fixture(
            "relevant_update",
            fetcher=RecordingFetcher(failing_handler),
            state_dir=self.state_dir,
            clock=lambda: CLOCK_2,
        )
        self.assertEqual(second["results"][0]["change_classification"], "unknown_fetch_failed")
        entry2 = json.loads(cache_path.read_text(encoding="utf-8"))["entries"][f"{DEFAULT_CANONICAL_URL}::main"]
        self.assertEqual(entry2["etag"], entry1["etag"])
        self.assertEqual(entry2["last_modified"], entry1["last_modified"])
        self.assertEqual(entry2["last_observed_revision"], NEW_SHA)
        self.assertEqual(entry2["last_checked_at"], CLOCK_2)

    def test_malformed_cache_recovers_gracefully(self):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state_dir / "watch-cache.json").write_text("{not valid json", encoding="utf-8")
        output = self.run_fixture("unchanged")
        self.assertEqual(output["results"][0]["change_classification"], "unchanged")
        cache = json.loads((self.state_dir / "watch-cache.json").read_text(encoding="utf-8"))
        self.assertIn(f"{DEFAULT_CANONICAL_URL}::main", cache["entries"])

    # ------------------------------------------------------------------
    # Fixture loading and mode selection
    # ------------------------------------------------------------------
    def test_fixtures_path_loads_json_file_without_explicit_sources(self):
        fixture = load_builtin_fixture("relevant_update")
        fixture_path = Path(self._tmp.name) / "fixture.json"
        fixture_path.write_text(json.dumps(fixture), encoding="utf-8")
        output = run_watch(
            root=REPO_ROOT,
            fixtures_path=fixture_path,
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(len(output["results"]), 1)
        self.assertEqual(output["results"][0]["change_classification"], "relevant_update")

    def test_fixtures_path_accepts_builtin_scenario_name(self):
        output = run_watch(
            root=REPO_ROOT,
            fixtures_path="cosmetic_only",
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(output["results"][0]["change_classification"], "cosmetic_only")

    def test_source_ids_filters_sources(self):
        fixture = load_builtin_fixture("relevant_update")
        sources = [
            make_fixture_source("source-a"),
            make_fixture_source("source-b"),
        ]
        output = run_watch(
            root=REPO_ROOT,
            sources=sources,
            source_ids=["source-b"],
            fixtures=fixture,
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(len(output["results"]), 1)
        self.assertEqual(output["results"][0]["source_id"], "source-b")

    def test_offline_mode_requires_fixture_or_fetcher(self):
        with self.assertRaises(ValueError):
            run_watch(
                root=REPO_ROOT,
                sources=[make_fixture_source()],
                config=FAST_CONFIG,
                state_dir=self.state_dir,
                sleep_fn=self.sleep_fn,
                clock=lambda: CLOCK_1,
            )

    # ------------------------------------------------------------------
    # Registry-wide coverage, partial-failure isolation, dry-run
    # ------------------------------------------------------------------
    def test_full_registry_coverage_all_eligible_sources_visited_once(self):
        registry = load_sources(REPO_ROOT)
        sources = registry["sources"]
        self.assertEqual(len(sources), 39)

        eligible = eligible_monitored_sources(sources)
        self.assertEqual(len(eligible), 39)
        self.assertEqual(
            [source["id"] for source in eligible],
            [source["id"] for source in sources],
        )
        # Static/dated non-HTTP locators are not eligible.
        self.assertEqual(
            eligible_monitored_sources(
                [
                    {"id": "static", "canonical_url": "local://archive/2026-12-16", "monitored_ref": "2026-12-16"},
                    {"id": "dated", "canonical_url": "2026-12-16", "monitored_ref": "dated"},
                    {"id": "http", "canonical_url": "https://example.invalid/x", "monitored_ref": "live"},
                ]
            ),
            [{"id": "http", "canonical_url": "https://example.invalid/x", "monitored_ref": "live"}],
        )

        expected_urls = {}
        for source in sources:
            url = source["canonical_url"].strip()
            parsed_github = url.rstrip("/").split("/")
            if parsed_github[2].lower() in ("github.com", "www.github.com"):
                owner, repo = parsed_github[3], parsed_github[4]
                fetch_url = (
                    f"https://api.github.com/repos/{quote(owner, safe='')}/"
                    f"{quote(repo, safe='')}/commits/"
                    f"{quote(source['monitored_ref'], safe='/')}"
                )
            else:
                fetch_url = url
            expected_urls[fetch_url] = source

        unique_keys = {
            (source["canonical_url"].strip().rstrip("/"), source["monitored_ref"])
            for source in sources
        }
        self.assertEqual(len(unique_keys), 39)

        def handler(method, url, headers, timeout):
            self.assertEqual(method, "GET")
            source = expected_urls[url]
            if url.startswith("https://api.github.com/"):
                return commit_response(source["revision"], headers={"ETag": f'"etag-{source["id"]}"'})
            return {
                "status": 200,
                "headers": {"ETag": f'"etag-{source["id"]}"', "Last-Modified": LAST_MODIFIED_VALUE},
                "body": b"offline synthetic body",
            }

        fetcher = RecordingFetcher(handler)
        output = run_watch(
            root=REPO_ROOT,
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            live=True,
            max_sources=None,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(len(output["results"]), 39)
        self.assertEqual(
            [result["source_id"] for result in output["results"]],
            [source["id"] for source in sources],
        )
        self.assertEqual(len(fetcher.calls), 39)
        call_counts = Counter(call["url"] for call in fetcher.calls)
        self.assertEqual(set(call_counts), set(expected_urls))
        self.assertTrue(all(count == 1 for count in call_counts.values()))
        self.assertEqual(output["counts"]["checked"], 39)
        self.assertEqual(output["counts"]["failed"], 0)

        cache = json.loads((self.state_dir / "watch-cache.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cache["entries"]), 39)

    def test_mixed_partial_failure_rate_limit_and_304_isolated(self):
        sources = [
            make_fixture_source(
                "source-a",
                canonical_url="https://example.invalid/source-a",
                monitored_ref="live",
                revision='"etag-a"',
                monitored_paths=["https://example.invalid/source-a"],
            ),
            make_fixture_source(
                "source-b",
                canonical_url="https://example.invalid/source-b",
                monitored_ref="live",
                revision='"etag-b"',
                monitored_paths=["https://example.invalid/source-b"],
            ),
            make_fixture_source(
                "source-c",
                canonical_url="https://example.invalid/source-c",
                monitored_ref="live",
                revision='"etag-c"',
                monitored_paths=["https://example.invalid/source-c"],
            ),
        ]
        etags = {
            "https://example.invalid/source-a": '"etag-a"',
            "https://example.invalid/source-b": '"etag-b"',
            "https://example.invalid/source-c": '"etag-c"',
        }

        def initial_handler(method, url, headers, timeout):
            return {
                "status": 200,
                "headers": {"ETag": etags[url], "Last-Modified": LAST_MODIFIED_VALUE},
                "body": b"initial",
            }

        first = run_watch(
            root=REPO_ROOT,
            sources=sources,
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=RecordingFetcher(initial_handler),
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(first["counts"]["checked"], 3)
        cache_path = self.state_dir / "watch-cache.json"
        cache1 = json.loads(cache_path.read_text(encoding="utf-8"))

        def mixed_handler(method, url, headers, timeout):
            if url == "https://example.invalid/source-a":
                raise NetworkError("source A offline")
            if url == "https://example.invalid/source-b":
                return {
                    "status": 429,
                    "headers": {"Retry-After": "60"},
                    "body": {"message": "rate limit"},
                }
            if url == "https://example.invalid/source-c":
                self.assertEqual(headers.get("If-None-Match"), '"etag-c"')
                return {"status": 304, "headers": {"ETag": '"etag-c"'}, "body": b""}
            raise AssertionError(f"Unexpected URL: {url}")

        fetcher = RecordingFetcher(mixed_handler)
        second = run_watch(
            root=REPO_ROOT,
            sources=sources,
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_2,
        )
        results = {result["source_id"]: result for result in second["results"]}
        self.assertEqual(results["source-a"]["fetch_status"], "network_error")
        self.assertEqual(results["source-a"]["change_classification"], "unknown_fetch_failed")
        self.assertEqual(results["source-b"]["fetch_status"], "rate_limited")
        self.assertEqual(results["source-b"]["http_status"], 429)
        self.assertEqual(results["source-b"]["change_classification"], "unknown_fetch_failed")
        self.assertEqual(results["source-c"]["fetch_status"], "not_modified")
        self.assertEqual(results["source-c"]["http_status"], 304)
        self.assertEqual(results["source-c"]["change_classification"], "unchanged")
        self.assertEqual(results["source-c"]["observed_revision"], '"etag-c"')
        self.assertEqual(second["counts"]["checked"], 3)
        self.assertEqual(second["counts"]["failed"], 2)
        self.assertEqual(second["counts"]["unchanged"], 1)
        self.assertEqual(self.sleeps, [0.1, 0.2, 0.4])  # only source A retries

        cache2 = json.loads(cache_path.read_text(encoding="utf-8"))
        key_a = "https://example.invalid/source-a::live"
        key_b = "https://example.invalid/source-b::live"
        key_c = "https://example.invalid/source-c::live"
        for key in (key_a, key_b):
            self.assertEqual(cache2["entries"][key]["etag"], cache1["entries"][key]["etag"])
            self.assertEqual(
                cache2["entries"][key]["last_modified"],
                cache1["entries"][key]["last_modified"],
            )
            self.assertEqual(
                cache2["entries"][key]["last_observed_revision"],
                cache1["entries"][key]["last_observed_revision"],
            )
            self.assertEqual(cache2["entries"][key]["last_checked_at"], CLOCK_2)
        self.assertEqual(cache2["entries"][key_c]["etag"], '"etag-c"')
        self.assertEqual(cache2["entries"][key_c]["last_observed_revision"], '"etag-c"')
        self.assertEqual(cache2["entries"][key_c]["last_checked_at"], CLOCK_2)

    def test_dry_run_never_creates_or_modifies_cache_on_mixed_run(self):
        sources = [
            make_fixture_source(
                "source-a",
                canonical_url="https://example.invalid/dry-a",
                monitored_ref="live",
                revision='"etag-a"',
                monitored_paths=["https://example.invalid/dry-a"],
            ),
            make_fixture_source(
                "source-b",
                canonical_url="https://example.invalid/dry-b",
                monitored_ref="live",
                revision='"etag-b"',
                monitored_paths=["https://example.invalid/dry-b"],
            ),
        ]

        def mixed_handler(method, url, headers, timeout):
            if url.endswith("dry-a"):
                raise NetworkError("offline")
            return {"status": 429, "headers": {}, "body": {"message": "rate limit"}}

        fresh_state = Path(self._tmp.name) / "dry-fresh-state"
        output = run_watch(
            root=REPO_ROOT,
            sources=sources,
            config=FAST_CONFIG,
            state_dir=fresh_state,
            fetcher=RecordingFetcher(mixed_handler),
            dry_run=True,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(output["counts"]["failed"], 2)
        self.assertFalse((fresh_state / "watch-cache.json").exists())
        self.assertFalse(fresh_state.exists())

        # Existing cache file must remain byte-identical under dry_run.
        def ok_handler(method, url, headers, timeout):
            return {"status": 200, "headers": {"ETag": f'"etag-{url[-1]}"'}, "body": b"ok"}

        run_watch(
            root=REPO_ROOT,
            sources=sources,
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=RecordingFetcher(ok_handler),
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        cache_path = self.state_dir / "watch-cache.json"
        before = cache_path.read_bytes()
        output2 = run_watch(
            root=REPO_ROOT,
            sources=sources,
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=RecordingFetcher(mixed_handler),
            dry_run=True,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_2,
        )
        self.assertEqual(output2["counts"]["failed"], 2)
        self.assertEqual(cache_path.read_bytes(), before)

    def test_generic_non_github_source_conditional_304(self):
        source = make_fixture_source(
            "article-source",
            canonical_url="https://example.invalid/memory-article",
            monitored_ref="live",
            revision='"etag-1"',
            monitored_paths=["https://example.invalid/memory-article"],
        )

        def handler(method, url, headers, timeout):
            self.assertEqual(url, "https://example.invalid/memory-article")
            if headers.get("If-None-Match") == '"etag-1"':
                return {"status": 304, "headers": {"ETag": '"etag-1"'}, "body": b""}
            return {"status": 200, "headers": {"ETag": '"etag-1"'}, "body": b"article body"}

        fetcher = RecordingFetcher(handler)
        first = run_watch(
            root=REPO_ROOT,
            sources=[source],
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(first["results"][0]["change_classification"], "unchanged")
        second = run_watch(
            root=REPO_ROOT,
            sources=[source],
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_2,
        )
        self.assertEqual(second["results"][0]["fetch_status"], "not_modified")
        self.assertEqual(second["results"][0]["http_status"], 304)
        self.assertEqual(second["results"][0]["change_classification"], "unchanged")

    def test_generic_html_cold_baseline_and_dynamic_nonce_no_false_churn(self) -> None:
        source = make_fixture_source(
            "dynamic-html-spec",
            canonical_url="https://example.invalid/memory-spec",
            monitored_ref="live",
            revision="2026-12-16",
            monitored_paths=["https://example.invalid/memory-spec"],
        )
        calls = {"count": 0}

        def handler(method, url, headers, timeout):
            calls["count"] += 1
            if calls["count"] == 1:
                body = (
                    b"<html><head><script nonce='n1'>window.__BUILD='a'</script></head>"
                    b"<body><h1>Memory Spec</h1><p>Stable rule text.</p></body></html>"
                )
                return {"status": 200, "headers": {"Last-Modified": "Wed, 16 Dec 2026 07:00:00 GMT"}, "body": body}
            if calls["count"] == 2:
                # Same visible text, different script nonce and volatile Last-Modified header.
                body = (
                    b"<html><head><script nonce='n2'>window.__BUILD='b'</script></head>"
                    b"<body><h1>Memory Spec</h1><p>Stable rule text.</p></body></html>"
                )
                return {"status": 200, "headers": {"Last-Modified": "Wed, 16 Dec 2026 08:00:00 GMT"}, "body": body}
            # Real visible content change on third fetch.
            body = (
                b"<html><head><script nonce='n3'>window.__BUILD='c'</script></head>"
                b"<body><h1>Memory Spec</h1><p>Updated rule text v2.</p></body></html>"
            )
            return {"status": 200, "headers": {"Last-Modified": "Wed, 16 Dec 2026 09:00:00 GMT"}, "body": body}

        fetcher = RecordingFetcher(handler)
        first = run_watch(
            root=REPO_ROOT,
            sources=[source],
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_1,
        )
        self.assertEqual(first["results"][0]["change_classification"], "unchanged")

        second = run_watch(
            root=REPO_ROOT,
            sources=[source],
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: CLOCK_2,
        )
        self.assertEqual(second["results"][0]["change_classification"], "unchanged")
        self.assertEqual(
            first["results"][0]["observed_revision"],
            second["results"][0]["observed_revision"],
        )

        third = run_watch(
            root=REPO_ROOT,
            sources=[source],
            config=FAST_CONFIG,
            state_dir=self.state_dir,
            fetcher=fetcher,
            sleep_fn=self.sleep_fn,
            clock=lambda: "2026-12-16T09:00:00Z",
        )
        self.assertEqual(third["results"][0]["change_classification"], "relevant_update")
        self.assertNotEqual(
            second["results"][0]["observed_revision"],
            third["results"][0]["observed_revision"],
        )


if __name__ == "__main__":
    unittest.main()
