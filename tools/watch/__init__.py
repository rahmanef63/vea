"""Upstream source watcher (stdlib only)."""
from .fixtures import BUILTIN_SCENARIOS, load_builtin_fixture
from .watcher import (
    WATCH_USER_AGENT,
    FixtureFetcher,
    HttpFetcher,
    HttpResponse,
    NetworkError,
    eligible_monitored_sources,
    run_watch,
)

__all__ = [
    "BUILTIN_SCENARIOS",
    "FixtureFetcher",
    "HttpFetcher",
    "HttpResponse",
    "NetworkError",
    "WATCH_USER_AGENT",
    "eligible_monitored_sources",
    "load_builtin_fixture",
    "run_watch",
]
