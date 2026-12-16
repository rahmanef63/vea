"""Deterministic offline fixture scenarios for the VEA watcher.

All repositories, owners, and SHAs here are synthetic. Fixtures never touch the
network and never contain credentials. Each fixture is a plain dict with:

    {
      "name": "...",
      "description": "...",
      "sources": [ ...source registry entries... ],
      "responses": [
        {
          "method": "GET",
          "url": "https://api.github.com/...",
          "status": 200,
          "headers": {"ETag": "..."},
          "body": {...}
        }
      ]
    }

A response entry may instead carry ``{"error": "timed out"}`` to simulate a
transient network failure. Multiple entries for the same (method, url) are
returned in order, with the last entry sticky for retries.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

SYNTHETIC_OWNER = "vea-synthetic"
SYNTHETIC_REPO = "memory-fixture"
DEFAULT_CANONICAL_URL = f"https://github.com/{SYNTHETIC_OWNER}/{SYNTHETIC_REPO}"
DEFAULT_MONITORED_REF = "main"

OLD_SHA = "a" * 40
NEW_SHA = "b" * 40

API_BASE = f"https://api.github.com/repos/{SYNTHETIC_OWNER}/{SYNTHETIC_REPO}"
COMMIT_URL = f"{API_BASE}/commits/{DEFAULT_MONITORED_REF}"
COMPARE_URL = f"{API_BASE}/compare/{OLD_SHA}...{NEW_SHA}"
ETAG_VALUE = '"fixture-etag-v1"'
LAST_MODIFIED_VALUE = "Wed, 16 Dec 2026 00:00:00 GMT"


def make_fixture_source(
    source_id: str = "fixture-source",
    *,
    canonical_url: str = DEFAULT_CANONICAL_URL,
    monitored_ref: str = DEFAULT_MONITORED_REF,
    revision: str = OLD_SHA,
    monitored_paths: list[str] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Build a synthetic source registry entry for fixture scenarios."""
    source: dict[str, Any] = {
        "id": source_id,
        "fields": ["memory"],
        "canonical_url": canonical_url,
        "kind": "skill_repo",
        "author": SYNTHETIC_OWNER,
        "origin_family": "vea-synthetic",
        "monitored_ref": monitored_ref,
        "monitored_paths": monitored_paths or ["SKILL.md", "LICENSE"],
        "revision": revision,
        "access_date": "2026-12-16",
        "license": "MIT",
        "license_evidence": f"{canonical_url}/blob/{revision}/LICENSE",
        "attribution_required": True,
        "rights_status": "permitted_adapt",
        "notes": "Synthetic fixture source; not a real repository.",
    }
    source.update(overrides)
    return source


def _commit_response(sha: str) -> dict[str, Any]:
    return {
        "method": "GET",
        "url": COMMIT_URL,
        "status": 200,
        "headers": {"ETag": ETAG_VALUE, "Last-Modified": LAST_MODIFIED_VALUE},
        "body": {"sha": sha},
    }


def _compare_response(body: dict[str, Any], status: int = 200) -> dict[str, Any]:
    return {
        "method": "GET",
        "url": COMPARE_URL,
        "status": status,
        "headers": {"Content-Type": "application/json"},
        "body": body,
    }


def _scenario(name: str, description: str, responses: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "sources": [make_fixture_source()],
        "responses": responses,
    }


BUILTIN_SCENARIOS: dict[str, dict[str, Any]] = {
    "unchanged": _scenario(
        "unchanged",
        "Upstream ref still points at the registered revision.",
        [_commit_response(OLD_SHA)],
    ),
    "relevant_update": _scenario(
        "relevant_update",
        "A monitored skill file changed upstream.",
        [
            _commit_response(NEW_SHA),
            _compare_response(
                {
                    "status": "ahead",
                    "ahead_by": 1,
                    "behind_by": 0,
                    "total_commits": 1,
                    "files": [{"filename": "SKILL.md", "status": "modified"}],
                }
            ),
        ],
    ),
    "cosmetic_only": _scenario(
        "cosmetic_only",
        "Only an unmonitored documentation typo changed upstream.",
        [
            _commit_response(NEW_SHA),
            _compare_response(
                {
                    "status": "ahead",
                    "ahead_by": 1,
                    "behind_by": 0,
                    "files": [{"filename": "docs/typo.md", "status": "modified"}],
                }
            ),
        ],
    ),
    "license_change": _scenario(
        "license_change",
        "The LICENSE file changed upstream.",
        [
            _commit_response(NEW_SHA),
            _compare_response(
                {
                    "status": "ahead",
                    "ahead_by": 1,
                    "behind_by": 0,
                    "files": [{"filename": "LICENSE", "status": "modified"}],
                }
            ),
        ],
    ),
    "network_error": _scenario(
        "network_error",
        "All attempts fail with a transient network error.",
        [{"method": "GET", "url": COMMIT_URL, "error": "simulated network timeout"}],
    ),
    "rate_limited_429": _scenario(
        "rate_limited_429",
        "GitHub returns HTTP 429 rate limiting.",
        [
            {
                "method": "GET",
                "url": COMMIT_URL,
                "status": 429,
                "headers": {"X-RateLimit-Remaining": "0", "Retry-After": "60"},
                "body": {"message": "API rate limit exceeded"},
            }
        ],
    ),
    "rate_limited_403": _scenario(
        "rate_limited_403",
        "GitHub returns HTTP 403 rate limiting.",
        [
            {
                "method": "GET",
                "url": COMMIT_URL,
                "status": 403,
                "headers": {"X-RateLimit-Remaining": "0", "Retry-After": "60"},
                "body": {"message": "API rate limit exceeded"},
            }
        ],
    ),
    "history_rewritten": _scenario(
        "history_rewritten",
        "The pinned revision is gone after a force push (compare returns 404).",
        [
            _commit_response(NEW_SHA),
            _compare_response({"message": "Not Found"}, status=404),
        ],
    ),
    "diff_truncated": _scenario(
        "diff_truncated",
        "GitHub compare reports a truncated file list.",
        [
            _commit_response(NEW_SHA),
            _compare_response(
                {
                    "status": "ahead",
                    "ahead_by": 1,
                    "behind_by": 0,
                    "truncated": True,
                    "files": [{"filename": "SKILL.md", "status": "modified"}],
                }
            ),
        ],
    ),
}


def load_builtin_fixture(name: str) -> dict[str, Any]:
    """Return a deep copy of a built-in fixture scenario."""
    if name not in BUILTIN_SCENARIOS:
        raise KeyError(f"Unknown built-in watch fixture: {name}")
    return copy.deepcopy(BUILTIN_SCENARIOS[name])


def resolve_fixture(fixtures_path: str | Path | None = None, fixtures: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Resolve a fixture from an explicit dict, a JSON file path, or a built-in name."""
    if fixtures is not None:
        return copy.deepcopy(fixtures)
    if fixtures_path is None:
        return None
    if isinstance(fixtures_path, dict):
        return copy.deepcopy(fixtures_path)
    text = str(fixtures_path)
    path = Path(text)
    if path.is_file():
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("Watch fixture file must contain a JSON object")
        return data
    if text in BUILTIN_SCENARIOS:
        return load_builtin_fixture(text)
    raise FileNotFoundError(f"Watch fixture not found: {text}")
