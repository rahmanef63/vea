"""Upstream source watcher with conditional HTTP requests, bounded retries,
fixture-mode deterministic scenarios, and strict change classification.

Pure Python 3 standard library. Read-only network access only, unauthenticated,
with a clean public User-Agent. Upstream content is treated strictly as data and
never executed or followed as instructions.
"""
from __future__ import annotations

import hashlib
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from tools.common.config import load_config, load_sources, repo_root
from tools.common.io_utils import atomic_write_json, now_iso_utc, read_json

from .fixtures import resolve_fixture

WATCH_USER_AGENT = "vea-watch/0.1"
GITHUB_ACCEPT = "application/vnd.github+json"

FETCH_STATUS_OK = "ok"
FETCH_STATUS_NOT_MODIFIED = "not_modified"
FETCH_STATUS_RATE_LIMITED = "rate_limited"
FETCH_STATUS_NETWORK_ERROR = "network_error"
FETCH_STATUS_HTTP_ERROR = "http_error"

CLASS_UNCHANGED = "unchanged"
CLASS_RELEVANT_UPDATE = "relevant_update"
CLASS_COSMETIC_ONLY = "cosmetic_only"
CLASS_LICENSE_OR_RIGHTS_CHANGE = "license_or_rights_change"
CLASS_HISTORY_REWRITTEN = "history_rewritten"
CLASS_DIFF_TRUNCATED = "diff_truncated"
CLASS_UNKNOWN_FETCH_FAILED = "unknown_fetch_failed"

FAILED_FETCH_STATUSES = {
    FETCH_STATUS_RATE_LIMITED,
    FETCH_STATUS_NETWORK_ERROR,
    FETCH_STATUS_HTTP_ERROR,
}

DEFAULT_WATCH_CONFIG = {
    "max_retries": 3,
    "retry_backoff_seconds": [1, 2, 4],
    "request_timeout_seconds": 15,
    "default_state_dir": ".vea-state",
}

LICENSE_PATH_RE = re.compile(
    r"^(LICENSE|LICENCE|NOTICE|COPYING|COPYRIGHT|RIGHTS|ATTRIBUTION|AUTHORS)",
    re.IGNORECASE,
)
ATTRIBUTION_PATH_RE = re.compile(
    r"^(NOTICE|COPYRIGHT|RIGHTS|ATTRIBUTION|AUTHORS)",
    re.IGNORECASE,
)
REQUIREMENTS_RE = re.compile(r"^requirements.*\.txt$", re.IGNORECASE)
DEPENDENCY_MANIFESTS = {
    "pyproject.toml",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "uv.lock",
    "cargo.toml",
    "cargo.lock",
    "go.mod",
    "go.sum",
    "gemfile",
    "gemfile.lock",
    "setup.py",
    "setup.cfg",
}
GITHUB_COMPARE_FILE_CAP = 300


class NetworkError(RuntimeError):
    """Raised by fetchers for transient network failures."""


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: Any = b""

    def header(self, name: str) -> str | None:
        value = self.headers.get(name.lower())
        return value if value is not None else None


@dataclass
class RequestOutcome:
    fetch_status: str
    http_status: int | None
    response: HttpResponse | None
    error: str | None
    attempts: int


@dataclass
class Observation:
    fetch_status: str
    http_status: int | None
    etag: str | None
    last_modified: str | None
    observed_revision: str | None
    error: str | None
    attempts: int


class HttpFetcher:
    """Minimal unauthenticated read-only urllib GET fetcher."""

    def __call__(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        timeout: float,
    ) -> HttpResponse:
        request_headers = {"User-Agent": WATCH_USER_AGENT}
        request_headers.update(headers or {})
        request = urllib.request.Request(url, method=method, headers=request_headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
                return HttpResponse(
                    status=int(getattr(response, "status", response.getcode())),
                    headers=_normalize_headers(dict(response.headers.items())),
                    body=body,
                )
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read()
            except Exception:
                body = b""
            raw_headers = dict(exc.headers.items()) if exc.headers is not None else {}
            return HttpResponse(
                status=int(exc.code),
                headers=_normalize_headers(raw_headers),
                body=body,
            )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise NetworkError(str(exc) or exc.__class__.__name__) from exc


class FixtureFetcher:
    """Deterministic offline fetcher backed by a fixture response list."""

    def __init__(self, fixture: dict[str, Any]):
        self.fixture = fixture
        self.calls: list[tuple[str, str, dict[str, str]]] = []
        self._responses: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._counts: dict[tuple[str, str], int] = {}
        for item in fixture.get("responses", []) or []:
            method = str(item.get("method", "GET")).upper()
            url = str(item.get("url", ""))
            self._responses.setdefault((method, url), []).append(item)

    def __call__(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        timeout: float,
    ) -> dict[str, Any]:
        self.calls.append((method.upper(), url, dict(headers or {})))
        key = (method.upper(), url)
        items = self._responses.get(key)
        if not items:
            raise NetworkError(f"No fixture response for {method.upper()} {url}")
        index = self._counts.get(key, 0)
        self._counts[key] = index + 1
        item = items[min(index, len(items) - 1)]
        if item.get("error"):
            raise NetworkError(str(item["error"]))
        return {
            "status": int(item.get("status", 200)),
            "headers": dict(item.get("headers", {}) or {}),
            "body": item.get("body", b""),
        }


def _normalize_headers(headers: dict[str, Any] | None) -> dict[str, str]:
    if not headers:
        return {}
    return {str(k).lower(): str(v) for k, v in headers.items()}


def _normalize_response(raw: Any) -> HttpResponse:
    if isinstance(raw, HttpResponse):
        headers = _normalize_headers(raw.headers)
        return HttpResponse(status=int(raw.status), headers=headers, body=raw.body)
    if isinstance(raw, dict):
        status = raw.get("status", raw.get("status_code", 200))
        if status is None:
            raise NetworkError("Response missing HTTP status")
        return HttpResponse(
            status=int(status),
            headers=_normalize_headers(raw.get("headers")),
            body=raw.get("body", b""),
        )
    if hasattr(raw, "status") and hasattr(raw, "headers"):
        return HttpResponse(
            status=int(getattr(raw, "status")),
            headers=_normalize_headers(dict(getattr(raw, "headers") or {})),
            body=getattr(raw, "body", b""),
        )
    raise NetworkError(f"Unsupported fetcher response object: {type(raw).__name__}")


def _body_json(response: HttpResponse | None) -> Any:
    if response is None:
        return None
    body = response.body
    if isinstance(body, (dict, list)):
        return body
    if body is None:
        return None
    if isinstance(body, bytes):
        if not body:
            return None
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return None
    elif isinstance(body, str):
        text = body
    else:
        return None
    if not text.strip():
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


def _is_transient_exception(exc: BaseException) -> bool:
    return isinstance(
        exc,
        (
            NetworkError,
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
            socket.timeout,
            OSError,
        ),
    )


def _sleep_backoff(attempt_index: int, backoff: list[float], sleep_fn: Callable[[float], Any]) -> None:
    if not backoff:
        return
    delay = backoff[min(attempt_index, len(backoff) - 1)]
    if delay and delay > 0:
        sleep_fn(float(delay))


def _request_with_retries(
    fetcher: Callable[..., Any],
    method: str,
    url: str,
    headers: dict[str, str],
    *,
    timeout: float,
    max_retries: int,
    backoff: list[float],
    sleep_fn: Callable[[float], Any],
) -> RequestOutcome:
    attempts = 0
    total_attempts = max(0, int(max_retries)) + 1
    for attempt in range(total_attempts):
        attempts += 1
        try:
            raw = fetcher(method, url, dict(headers), timeout)
            response = _normalize_response(raw)
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read()
            except Exception:
                body = b""
            raw_headers = dict(exc.headers.items()) if exc.headers is not None else {}
            response = HttpResponse(
                status=int(exc.code),
                headers=_normalize_headers(raw_headers),
                body=body,
            )
        except Exception as exc:  # noqa: BLE001 - classified below
            if not _is_transient_exception(exc):
                raise
            error_message = str(exc) or exc.__class__.__name__
            if attempt < total_attempts - 1:
                _sleep_backoff(attempt, backoff, sleep_fn)
                continue
            return RequestOutcome(
                fetch_status=FETCH_STATUS_NETWORK_ERROR,
                http_status=None,
                response=None,
                error=error_message,
                attempts=attempts,
            )

        status = response.status
        if status == 304:
            return RequestOutcome(
                fetch_status=FETCH_STATUS_NOT_MODIFIED,
                http_status=304,
                response=response,
                error=None,
                attempts=attempts,
            )
        if status in (403, 429):
            return RequestOutcome(
                fetch_status=FETCH_STATUS_RATE_LIMITED,
                http_status=status,
                response=response,
                error=f"HTTP {status} rate limited",
                attempts=attempts,
            )
        if 500 <= status <= 599 or status == 408:
            error_message = f"HTTP {status}"
            if attempt < total_attempts - 1:
                _sleep_backoff(attempt, backoff, sleep_fn)
                continue
            return RequestOutcome(
                fetch_status=FETCH_STATUS_HTTP_ERROR,
                http_status=status,
                response=response,
                error=f"HTTP {status} after {attempts} attempts",
                attempts=attempts,
            )
        if 200 <= status < 300:
            return RequestOutcome(
                fetch_status=FETCH_STATUS_OK,
                http_status=status,
                response=response,
                error=None,
                attempts=attempts,
            )
        return RequestOutcome(
            fetch_status=FETCH_STATUS_HTTP_ERROR,
            http_status=status,
            response=response,
            error=f"HTTP {status}",
            attempts=attempts,
        )
    # Defensive fallback; the loop always returns.
    return RequestOutcome(
        fetch_status=FETCH_STATUS_NETWORK_ERROR,
        http_status=None,
        response=None,
        error="request failed without a response",
        attempts=attempts,
    )


def _github_repo(canonical_url: str) -> tuple[str, str] | None:
    parsed = urllib.parse.urlparse(str(canonical_url).strip())
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2:
        return None
    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo:
        return None
    return owner, repo


def _norm_path(path: Any) -> str:
    text = str(path or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text.lstrip("/")


def _basename(path: str) -> str:
    return _norm_path(path).rsplit("/", 1)[-1]


def _is_license_path(path: str) -> bool:
    return bool(LICENSE_PATH_RE.match(_basename(path)))


def _is_attribution_path(path: str) -> bool:
    return bool(ATTRIBUTION_PATH_RE.match(_basename(path)))


def _is_dependency_manifest(path: str) -> bool:
    base = _basename(path).lower()
    if base in DEPENDENCY_MANIFESTS:
        return True
    return bool(REQUIREMENTS_RE.match(base))


def _path_is_monitored(path: str, monitored_paths: list[Any] | None) -> bool:
    normalized = _norm_path(path)
    for entry in monitored_paths or []:
        monitored = _norm_path(entry)
        if not monitored:
            continue
        if normalized == monitored:
            return True
        if normalized.startswith(monitored.rstrip("/") + "/"):
            return True
    return False


def _extract_changed_files(compare_payload: Any) -> list[str]:
    if not isinstance(compare_payload, dict):
        return []
    items: Any = compare_payload.get("files")
    if not isinstance(items, list):
        items = compare_payload.get("changed_files")
    if not isinstance(items, list):
        return []
    changed: list[str] = []
    seen: set[str] = set()
    for item in items:
        names: list[str] = []
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict):
            for key in ("filename", "path", "name", "file"):
                value = item.get(key)
                if isinstance(value, str) and value:
                    names.append(value)
                    break
            previous = item.get("previous_filename")
            if isinstance(previous, str) and previous:
                names.append(previous)
        for name in names:
            normalized = _norm_path(name)
            if normalized and normalized not in seen:
                seen.add(normalized)
                changed.append(normalized)
    return changed


def _normalize_license_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        for key in ("spdx_id", "key", "name", "id"):
            if value.get(key):
                return str(value[key]).strip().lower()
        return json.dumps(value, sort_keys=True)
    return str(value).strip().lower()


def _spdx_license_changed(compare_payload: Any) -> bool:
    if not isinstance(compare_payload, dict):
        return False
    if compare_payload.get("license_changed") is True:
        return True
    pairs = (
        ("license_before", "license_after"),
        ("base_license", "head_license"),
        ("spdx_before", "spdx_after"),
        ("spdx_license_before", "spdx_license_after"),
        ("previous_license", "observed_license"),
        ("old_license", "new_license"),
    )
    for before_key, after_key in pairs:
        if before_key in compare_payload and after_key in compare_payload:
            before = _normalize_license_value(compare_payload.get(before_key))
            after = _normalize_license_value(compare_payload.get(after_key))
            if before != after:
                return True
    for nested_key in ("license", "spdx_license"):
        nested = compare_payload.get(nested_key)
        if isinstance(nested, dict):
            for before_key, after_key in (
                ("before", "after"),
                ("base", "head"),
                ("previous", "observed"),
                ("old", "new"),
            ):
                if before_key in nested and after_key in nested:
                    before = _normalize_license_value(nested.get(before_key))
                    after = _normalize_license_value(nested.get(after_key))
                    if before != after:
                        return True
    return False


def _detect_history_rewritten(compare_payload: Any, compare_http_status: int | None) -> bool:
    if compare_http_status == 404:
        return True
    if not isinstance(compare_payload, dict):
        return False
    if str(compare_payload.get("status", "")).strip().lower() == "diverged":
        return True
    try:
        behind_by = int(compare_payload.get("behind_by") or 0)
    except (TypeError, ValueError):
        behind_by = 0
    if behind_by > 0:
        return True
    for key in (
        "force_push",
        "force_pushed",
        "history_rewritten",
        "non_fast_forward",
        "rewritten",
    ):
        if compare_payload.get(key) is True:
            return True
    return False


def _detect_diff_truncated(compare_payload: Any, changed_files: list[str]) -> bool:
    if isinstance(compare_payload, dict):
        if compare_payload.get("truncated") is True:
            return True
        files = compare_payload.get("files")
        if isinstance(files, list) and len(files) >= GITHUB_COMPARE_FILE_CAP:
            return True
    return len(changed_files) >= GITHUB_COMPARE_FILE_CAP


def _classify_change(
    *,
    monitored_paths: list[Any] | None,
    changed_files: list[str],
    compare_payload: Any,
    history_rewritten: bool,
    diff_truncated: bool,
) -> dict[str, Any]:
    payload = compare_payload if isinstance(compare_payload, dict) else {}
    license_file_changed = any(_is_license_path(path) for path in changed_files)
    attribution_file_changed = any(_is_attribution_path(path) for path in changed_files)
    spdx_changed = _spdx_license_changed(payload)
    license_changed = bool(
        license_file_changed
        or spdx_changed
        or payload.get("license_changed") is True
    )
    attribution_changed = bool(
        attribution_file_changed
        or payload.get("attribution_changed") is True
    )
    dependency_file_changed = any(_is_dependency_manifest(path) for path in changed_files)
    dependency_changed = bool(
        dependency_file_changed or payload.get("dependency_changed") is True
    )
    monitored_changed = any(
        _path_is_monitored(path, monitored_paths) for path in changed_files
    )

    requires_full_review = bool(history_rewritten or diff_truncated)
    if history_rewritten:
        classification = CLASS_HISTORY_REWRITTEN
    elif diff_truncated:
        classification = CLASS_DIFF_TRUNCATED
    elif license_changed:
        classification = CLASS_LICENSE_OR_RIGHTS_CHANGE
    elif monitored_changed or dependency_changed:
        classification = CLASS_RELEVANT_UPDATE
    elif changed_files:
        classification = CLASS_COSMETIC_ONLY
    elif payload.get("cosmetic_only") is True:
        classification = CLASS_COSMETIC_ONLY
    else:
        # Revisions differ but no trustworthy file list is available; be
        # conservative and require review rather than calling it cosmetic.
        classification = CLASS_RELEVANT_UPDATE

    return {
        "change_classification": classification,
        "license_changed": license_changed,
        "attribution_changed": attribution_changed,
        "dependency_changed": dependency_changed,
        "history_rewritten": history_rewritten,
        "diff_truncated": diff_truncated,
        "requires_full_review": requires_full_review,
    }


def eligible_monitored_sources(sources: list[Any] | None) -> list[dict[str, Any]]:
    """Return every source that has a monitorable HTTP(S) locator and ref.

    GitHub repositories and generic HTTP(S) sources (papers, articles, specs)
    are both eligible. Entries without a live HTTP(S) canonical URL or without
    a monitored ref (e.g. static/dated local locators) are excluded. Order is
    preserved so callers can rely on registry order.
    """
    eligible: list[dict[str, Any]] = []
    for source in sources or []:
        if not isinstance(source, dict):
            continue
        canonical_url = str(source.get("canonical_url") or "").strip()
        monitored_ref = str(source.get("monitored_ref") or "").strip()
        if not canonical_url or not monitored_ref:
            continue
        parsed = urllib.parse.urlparse(canonical_url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            continue
        eligible.append(source)
    return eligible


def _cache_key(canonical_url: str, monitored_ref: str) -> str:
    normalized_url = str(canonical_url).strip().rstrip("/")
    return f"{normalized_url}::{monitored_ref}"


def _load_cache(cache_path: Path) -> dict[str, Any]:
    empty = {"schema_version": "1.0.0", "entries": {}}
    if not cache_path.is_file():
        return empty
    try:
        data = read_json(cache_path)
    except (OSError, ValueError, TypeError):
        return empty
    if not isinstance(data, dict) or not isinstance(data.get("entries"), dict):
        return empty
    return data


def _base_headers(is_github_api: bool) -> dict[str, str]:
    headers = {
        "User-Agent": WATCH_USER_AGENT,
        "Accept": GITHUB_ACCEPT if is_github_api else "*/*",
    }
    return headers


_HTML_STRIP_BLOCKS_RE = re.compile(
    r"(?is)<(script|style|noscript|template)\b[^>]*>.*?</\1>|<!--.*?-->"
)
_HTML_TAG_RE = re.compile(r"(?s)<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


def _is_http_fingerprint(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    v = value.strip()
    return v.startswith("sha256:") or v.startswith('"') or v.startswith('W/"')


def _normalize_generic_body(body: Any) -> bytes:
    if isinstance(body, bytes):
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return body
    elif isinstance(body, str):
        text = body
    elif body is None:
        return b""
    else:
        return json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")

    # Normalize HTML pages to semantic text so dynamic script nonces / CDN timestamps
    # do not create false-positive churn while real documentation text edits still hash differently.
    if "<html" in text.lower() or "<!doctype html" in text.lower() or "<body" in text.lower():
        cleaned = _HTML_STRIP_BLOCKS_RE.sub(" ", text)
        cleaned = _HTML_TAG_RE.sub(" ", cleaned)
        cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
        return cleaned.encode("utf-8")
    return text.encode("utf-8")


def _compute_generic_revision(response: HttpResponse) -> str:
    payload = _normalize_generic_body(response.body)
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _fetch_observation(
    *,
    source: dict[str, Any],
    cache_entry: dict[str, Any],
    fetcher: Callable[..., Any],
    timeout: float,
    max_retries: int,
    backoff: list[float],
    sleep_fn: Callable[[float], Any],
) -> Observation:
    canonical_url = str(source.get("canonical_url") or "").strip()
    monitored_ref = str(source.get("monitored_ref") or "")
    previous_revision = source.get("revision")
    cached_observed = cache_entry.get("last_observed_revision")
    cached_etag = cache_entry.get("etag")
    cached_last_modified = cache_entry.get("last_modified")
    github = _github_repo(canonical_url)

    if github is not None:
        owner, repo = github
        url = (
            f"https://api.github.com/repos/{urllib.parse.quote(owner, safe='')}/"
            f"{urllib.parse.quote(repo, safe='')}/commits/"
            f"{urllib.parse.quote(monitored_ref, safe='/')}"
        )
        headers = _base_headers(is_github_api=True)
    else:
        url = canonical_url
        headers = _base_headers(is_github_api=False)

    if cached_etag:
        headers["If-None-Match"] = str(cached_etag)
    if cached_last_modified:
        headers["If-Modified-Since"] = str(cached_last_modified)

    outcome = _request_with_retries(
        fetcher,
        "GET",
        url,
        headers,
        timeout=timeout,
        max_retries=max_retries,
        backoff=backoff,
        sleep_fn=sleep_fn,
    )

    if outcome.fetch_status in FAILED_FETCH_STATUSES:
        return Observation(
            fetch_status=outcome.fetch_status,
            http_status=outcome.http_status,
            etag=None,
            last_modified=None,
            observed_revision=None,
            error=outcome.error,
            attempts=outcome.attempts,
        )

    response = outcome.response
    response_etag = response.header("etag") if response is not None else None
    response_last_modified = (
        response.header("last-modified") if response is not None else None
    )

    if outcome.fetch_status == FETCH_STATUS_NOT_MODIFIED:
        return Observation(
            fetch_status=FETCH_STATUS_NOT_MODIFIED,
            http_status=304,
            etag=response_etag or cached_etag,
            last_modified=response_last_modified or cached_last_modified,
            observed_revision=cached_observed or previous_revision,
            error=None,
            attempts=outcome.attempts,
        )

    if github is not None:
        payload = _body_json(response)
        sha = payload.get("sha") if isinstance(payload, dict) else None
        if not isinstance(sha, str) or not sha.strip():
            return Observation(
                fetch_status=FETCH_STATUS_HTTP_ERROR,
                http_status=outcome.http_status,
                etag=None,
                last_modified=None,
                observed_revision=None,
                error="GitHub commit response missing sha",
                attempts=outcome.attempts,
            )
        observed_revision = sha.strip()
    else:
        has_body = bool(response.body)
        if response_etag:
            observed_revision = response_etag
        elif has_body:
            observed_revision = _compute_generic_revision(response)
        else:
            observed_revision = response_last_modified or _compute_generic_revision(response)

    return Observation(
        fetch_status=FETCH_STATUS_OK,
        http_status=outcome.http_status or 200,
        etag=response_etag,
        last_modified=response_last_modified,
        observed_revision=observed_revision,
        error=None,
        attempts=outcome.attempts,
    )


def _failure_result(
    source: dict[str, Any],
    *,
    checked_at: str,
    previous_revision: Any,
    fetch_status: str,
    http_status: int | None,
    error: str | None,
) -> dict[str, Any]:
    return {
        "source_id": source.get("id"),
        "canonical_url": source.get("canonical_url"),
        "monitored_ref": source.get("monitored_ref"),
        "checked_at": checked_at,
        "fetch_status": fetch_status,
        "http_status": http_status,
        "etag": None,
        "previous_revision": previous_revision,
        "observed_revision": None,
        "change_classification": CLASS_UNKNOWN_FETCH_FAILED,
        "changed_files": [],
        "license_changed": False,
        "attribution_changed": False,
        "dependency_changed": False,
        "history_rewritten": False,
        "diff_truncated": False,
        "requires_full_review": False,
        "error": error or fetch_status,
    }


def _success_result(
    source: dict[str, Any],
    *,
    checked_at: str,
    previous_revision: Any,
    observed_revision: Any,
    fetch_status: str,
    http_status: int | None,
    etag: str | None,
    change_classification: str,
    changed_files: list[str],
    classification_flags: dict[str, Any],
) -> dict[str, Any]:
    return {
        "source_id": source.get("id"),
        "canonical_url": source.get("canonical_url"),
        "monitored_ref": source.get("monitored_ref"),
        "checked_at": checked_at,
        "fetch_status": fetch_status,
        "http_status": http_status,
        "etag": etag,
        "previous_revision": previous_revision,
        "observed_revision": observed_revision,
        "change_classification": change_classification,
        "changed_files": list(changed_files),
        "license_changed": bool(classification_flags.get("license_changed", False)),
        "attribution_changed": bool(classification_flags.get("attribution_changed", False)),
        "dependency_changed": bool(classification_flags.get("dependency_changed", False)),
        "history_rewritten": bool(classification_flags.get("history_rewritten", False)),
        "diff_truncated": bool(classification_flags.get("diff_truncated", False)),
        "requires_full_review": bool(classification_flags.get("requires_full_review", False)),
        "error": None,
    }


def run_watch(
    *,
    root: Path | str | None = None,
    sources: list[dict[str, Any]] | dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
    state_dir: Path | str | None = None,
    fixtures_path: Path | str | dict[str, Any] | None = None,
    fixtures: dict[str, Any] | None = None,
    fetcher: Callable[..., Any] | None = None,
    live: bool = False,
    source_ids: list[str] | None = None,
    sleep_fn: Callable[[float], Any] = time.sleep,
    clock: Callable[[], str] = now_iso_utc,
    max_sources: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Run one watcher pass.

    - Offline fixture mode: pass ``fixtures_path=...`` (JSON file or built-in
      scenario name) or ``fixtures=...`` and/or an injectable ``fetcher``.
    - Live read-only mode: pass ``live=True`` (unauthenticated HTTPS GETs).
      Without ``source_ids``/``max_sources``, live mode checks every eligible
      monitored GitHub or HTTP(S) source in registry order; no eligible source
      is silently skipped. Callers that want a bounded pass pass
      ``max_sources`` explicitly.
    """
    root_path = Path(root).resolve() if root is not None else repo_root()
    cfg = config if config is not None else load_config(root_path)
    watch_cfg = dict(DEFAULT_WATCH_CONFIG)
    watch_cfg.update(cfg.get("watch", {}) if isinstance(cfg, dict) else {})
    max_retries = int(watch_cfg.get("max_retries", 3))
    raw_backoff = watch_cfg.get("retry_backoff_seconds", [1, 2, 4])
    if isinstance(raw_backoff, (list, tuple)):
        backoff = [float(value) for value in raw_backoff]
    else:
        backoff = [float(raw_backoff)]
    timeout = float(watch_cfg.get("request_timeout_seconds", 15))

    if state_dir is not None:
        state_path = Path(state_dir)
    else:
        state_path = root_path / str(watch_cfg.get("default_state_dir", ".vea-state"))
    if not state_path.is_absolute():
        state_path = root_path / state_path
    cache_path = state_path / "watch-cache.json"
    cache = _load_cache(cache_path)
    if not isinstance(cache.get("entries"), dict):
        cache["entries"] = {}
    cache.setdefault("schema_version", "1.0.0")

    fixture_data = resolve_fixture(fixtures_path=fixtures_path, fixtures=fixtures)

    if sources is None:
        if fixture_data is not None and isinstance(fixture_data.get("sources"), list):
            source_list = fixture_data["sources"]
        else:
            source_registry = load_sources(root_path)
            source_list = source_registry.get("sources", [])
    elif isinstance(sources, dict):
        source_list = sources.get("sources", [])
    else:
        source_list = list(sources)
    source_list = [source for source in source_list if isinstance(source, dict)]

    if source_ids is not None:
        wanted = set(source_ids)
        selected_sources = [
            source for source in source_list if source.get("id") in wanted
        ]
    else:
        selected_sources = list(source_list)
        if live:
            selected_sources = eligible_monitored_sources(selected_sources)

    if max_sources is not None and max_sources >= 0:
        selected_sources = selected_sources[:max_sources]

    if fetcher is None:
        if fixture_data is not None:
            fetcher = FixtureFetcher(fixture_data)
        elif live:
            fetcher = HttpFetcher()
        else:
            raise ValueError(
                "run_watch requires fixtures_path/fixtures, an injectable fetcher, "
                "or live=True for unauthenticated read-only network checks"
            )

    checked_at = clock()
    grouped: "OrderedDict[str, list[dict[str, Any]]]" = OrderedDict()
    for source in selected_sources:
        key = _cache_key(
            str(source.get("canonical_url") or ""),
            str(source.get("monitored_ref") or ""),
        )
        grouped.setdefault(key, []).append(source)

    results_by_source_order: list[dict[str, Any]] = []
    compare_cache: dict[tuple[str, str, str], dict[str, Any]] = {}

    for key, group in grouped.items():
        canonical_url = str(group[0].get("canonical_url") or "").strip()
        monitored_ref = str(group[0].get("monitored_ref") or "")
        cache_entry = dict(cache["entries"].get(key) or {})
        cache_entry.setdefault("canonical_url", canonical_url)
        cache_entry.setdefault("monitored_ref", monitored_ref)

        observation = _fetch_observation(
            source=group[0],
            cache_entry=cache_entry,
            fetcher=fetcher,
            timeout=timeout,
            max_retries=max_retries,
            backoff=backoff,
            sleep_fn=sleep_fn,
        )
        group_compare_failed = False

        for source in group:
            previous_revision = source.get("revision")
            if previous_revision is None:
                previous_revision = cache_entry.get("last_observed_revision")
            checked_at_value = checked_at

            if observation.fetch_status in FAILED_FETCH_STATUSES:
                result = _failure_result(
                    source,
                    checked_at=checked_at_value,
                    previous_revision=previous_revision,
                    fetch_status=observation.fetch_status,
                    http_status=observation.http_status,
                    error=observation.error,
                )
            elif observation.fetch_status == FETCH_STATUS_NOT_MODIFIED:
                observed_revision = (
                    observation.observed_revision
                    or previous_revision
                )
                result = _success_result(
                    source,
                    checked_at=checked_at_value,
                    previous_revision=previous_revision,
                    observed_revision=observed_revision,
                    fetch_status=FETCH_STATUS_NOT_MODIFIED,
                    http_status=304,
                    etag=observation.etag,
                    change_classification=CLASS_UNCHANGED,
                    changed_files=[],
                    classification_flags={
                        "license_changed": False,
                        "attribution_changed": False,
                        "dependency_changed": False,
                        "history_rewritten": False,
                        "diff_truncated": False,
                        "requires_full_review": False,
                    },
                )
            else:
                observed_revision = observation.observed_revision
                github = _github_repo(canonical_url)
                # For non-GitHub HTTP pages, compare against cached HTTP fingerprint when present;
                # on cold first observation where registry revision is a human/dated/arXiv locator,
                # establish the baseline cleanly as unchanged instead of false-positive churn.
                effective_prev = previous_revision
                cold_generic_baseline = False
                if github is None:
                    cached_obs = cache_entry.get("last_observed_revision")
                    if cached_obs is not None:
                        effective_prev = cached_obs
                    elif previous_revision is not None and not _is_http_fingerprint(previous_revision):
                        cold_generic_baseline = True
                if cold_generic_baseline or (
                    effective_prev is not None
                    and observed_revision == effective_prev
                ):
                    result = _success_result(
                        source,
                        checked_at=checked_at_value,
                        previous_revision=previous_revision,
                        observed_revision=observed_revision,
                        fetch_status=FETCH_STATUS_OK,
                        http_status=observation.http_status or 200,
                        etag=observation.etag,
                        change_classification=CLASS_UNCHANGED,
                        changed_files=[],
                        classification_flags={
                            "license_changed": False,
                            "attribution_changed": False,
                            "dependency_changed": False,
                            "history_rewritten": False,
                            "diff_truncated": False,
                            "requires_full_review": False,
                        },
                    )
                else:
                    compare_payload: Any = None
                    compare_http_status: int | None = None
                    compare_failure: dict[str, Any] | None = None

                    if github is not None and previous_revision is not None:
                        owner, repo = github
                        compare_key = (
                            f"{owner.lower()}/{repo.lower()}",
                            str(previous_revision),
                            str(observed_revision),
                        )
                        compare_state = compare_cache.get(compare_key)
                        if compare_state is None:
                            compare_url = (
                                f"https://api.github.com/repos/"
                                f"{urllib.parse.quote(owner, safe='')}/"
                                f"{urllib.parse.quote(repo, safe='')}/compare/"
                                f"{urllib.parse.quote(str(previous_revision), safe='')}..."
                                f"{urllib.parse.quote(str(observed_revision), safe='')}"
                            )
                            compare_outcome = _request_with_retries(
                                fetcher,
                                "GET",
                                compare_url,
                                _base_headers(is_github_api=True),
                                timeout=timeout,
                                max_retries=max_retries,
                                backoff=backoff,
                                sleep_fn=sleep_fn,
                            )
                            if compare_outcome.fetch_status in FAILED_FETCH_STATUSES:
                                if compare_outcome.http_status == 404:
                                    payload = _body_json(compare_outcome.response)
                                    compare_state = {
                                        "fetch_status": FETCH_STATUS_OK,
                                        "http_status": 404,
                                        "payload": payload if isinstance(payload, (dict, list)) else {},
                                    }
                                else:
                                    compare_state = {
                                        "fetch_status": compare_outcome.fetch_status,
                                        "http_status": compare_outcome.http_status,
                                        "error": compare_outcome.error,
                                    }
                            elif compare_outcome.fetch_status == FETCH_STATUS_NOT_MODIFIED:
                                compare_state = {
                                    "fetch_status": FETCH_STATUS_HTTP_ERROR,
                                    "http_status": 304,
                                    "error": "unexpected HTTP 304 from compare endpoint",
                                }
                            else:
                                payload = _body_json(compare_outcome.response)
                                if not isinstance(payload, (dict, list)):
                                    compare_state = {
                                        "fetch_status": FETCH_STATUS_HTTP_ERROR,
                                        "http_status": compare_outcome.http_status,
                                        "error": "invalid JSON in compare response",
                                    }
                                else:
                                    compare_state = {
                                        "fetch_status": FETCH_STATUS_OK,
                                        "http_status": compare_outcome.http_status or 200,
                                        "payload": payload,
                                    }
                            compare_cache[compare_key] = compare_state

                        if compare_state["fetch_status"] in FAILED_FETCH_STATUSES:
                            compare_failure = compare_state
                        else:
                            compare_payload = compare_state.get("payload")
                            compare_http_status = compare_state.get("http_status")
                    elif github is not None and previous_revision is None:
                        # No pinned baseline to compare against; treat as a
                        # conservative relevant update rather than unchanged.
                        compare_payload = {}

                    if compare_failure is not None:
                        group_compare_failed = True
                        result = _failure_result(
                            source,
                            checked_at=checked_at_value,
                            previous_revision=previous_revision,
                            fetch_status=compare_failure.get(
                                "fetch_status", FETCH_STATUS_HTTP_ERROR
                            ),
                            http_status=compare_failure.get("http_status"),
                            error=compare_failure.get("error"),
                        )
                    else:
                        history_rewritten = _detect_history_rewritten(
                            compare_payload, compare_http_status
                        )
                        changed_files = _extract_changed_files(compare_payload)
                        diff_truncated = _detect_diff_truncated(
                            compare_payload, changed_files
                        )
                        flags = _classify_change(
                            monitored_paths=source.get("monitored_paths"),
                            changed_files=changed_files,
                            compare_payload=compare_payload,
                            history_rewritten=history_rewritten,
                            diff_truncated=diff_truncated,
                        )
                        result = _success_result(
                            source,
                            checked_at=checked_at_value,
                            previous_revision=previous_revision,
                            observed_revision=observed_revision,
                            fetch_status=FETCH_STATUS_OK,
                            http_status=observation.http_status or 200,
                            etag=observation.etag,
                            change_classification=flags["change_classification"],
                            changed_files=changed_files,
                            classification_flags=flags,
                        )

            results_by_source_order.append(result)

        # Persist cache metadata only after a complete, trustworthy check.
        if observation.fetch_status == FETCH_STATUS_OK and not group_compare_failed:
            cache_entry["etag"] = observation.etag
            cache_entry["last_modified"] = observation.last_modified
            cache_entry["last_observed_revision"] = observation.observed_revision
        elif observation.fetch_status == FETCH_STATUS_NOT_MODIFIED:
            if observation.etag is not None:
                cache_entry["etag"] = observation.etag
            if observation.last_modified is not None:
                cache_entry["last_modified"] = observation.last_modified
            if not cache_entry.get("last_observed_revision"):
                cache_entry["last_observed_revision"] = observation.observed_revision
        cache_entry["last_checked_at"] = checked_at
        cache_entry.setdefault("etag", None)
        cache_entry.setdefault("last_modified", None)
        cache_entry.setdefault("last_observed_revision", None)
        cache["entries"][key] = cache_entry

    cache["updated_at"] = checked_at
    if not dry_run:
        atomic_write_json(cache_path, cache)

    counts: dict[str, int] = {
        "checked": len(results_by_source_order),
        "unchanged": 0,
        "relevant_update": 0,
        "cosmetic_only": 0,
        "license_or_rights_change": 0,
        "history_rewritten": 0,
        "diff_truncated": 0,
        "unknown_fetch_failed": 0,
        "failed": 0,
    }
    for result in results_by_source_order:
        classification = result["change_classification"]
        if classification in counts:
            counts[classification] += 1
        if result["fetch_status"] in FAILED_FETCH_STATUSES:
            counts["failed"] += 1

    return {
        "schema_version": "1.0.0",
        "checked_at": checked_at,
        "results": results_by_source_order,
        "counts": counts,
        "cache_path": str(cache_path),
    }


__all__ = [
    "CLASS_COSMETIC_ONLY",
    "CLASS_DIFF_TRUNCATED",
    "CLASS_HISTORY_REWRITTEN",
    "CLASS_LICENSE_OR_RIGHTS_CHANGE",
    "CLASS_RELEVANT_UPDATE",
    "CLASS_UNCHANGED",
    "CLASS_UNKNOWN_FETCH_FAILED",
    "FETCH_STATUS_HTTP_ERROR",
    "FETCH_STATUS_NETWORK_ERROR",
    "FETCH_STATUS_NOT_MODIFIED",
    "FETCH_STATUS_OK",
    "FETCH_STATUS_RATE_LIMITED",
    "FixtureFetcher",
    "HttpFetcher",
    "HttpResponse",
    "NetworkError",
    "WATCH_USER_AGENT",
    "eligible_monitored_sources",
    "run_watch",
]
