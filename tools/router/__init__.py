"""Deterministic adaptive skill router and selective on-demand loader (stdlib only)."""
from __future__ import annotations

from .catalog import (
    DEFAULT_ROUTER_CATALOG_REL,
    RouterError,
    RouterSecurityError,
    RouterValidationError,
    load_router_catalog,
    validate_router_catalog,
)
from .engine import (
    ROUTER_SCHEMA_VERSION,
    binary_entropy,
    expected_entropy_reduction,
    parse_answer_args,
    route_skills,
    run_interactive_route,
)
from .loader import (
    RouterChecksumError,
    SkillCache,
    load_selected_skills,
)

__all__ = [
    "DEFAULT_ROUTER_CATALOG_REL",
    "ROUTER_SCHEMA_VERSION",
    "RouterChecksumError",
    "RouterError",
    "RouterSecurityError",
    "RouterValidationError",
    "SkillCache",
    "binary_entropy",
    "expected_entropy_reduction",
    "load_router_catalog",
    "load_selected_skills",
    "parse_answer_args",
    "route_skills",
    "run_interactive_route",
    "validate_router_catalog",
]
