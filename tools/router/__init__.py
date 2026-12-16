"""Deterministic adaptive skill router, selective loader, feedback & opt-in calibration (stdlib only)."""
from __future__ import annotations

from .calibration import (
    CALIBRATION_SCHEMA_VERSION,
    fit_and_validate_calibration,
    load_calibration_artifact,
    rollback_calibration,
)
from .catalog import (
    DEFAULT_ROUTER_CATALOG_REL,
    RouterError,
    RouterSecurityError,
    RouterValidationError,
    load_router_catalog,
    validate_router_catalog,
)
from .engine import (
    DEFAULT_LOAD_COMMAND_PREFIX,
    ROUTER_SCHEMA_VERSION,
    UNCALIBRATED_VERSION,
    binary_entropy,
    compute_route_fingerprint,
    expected_entropy_reduction,
    format_load_command_prefix,
    parse_answer_args,
    route_skills,
    run_interactive_route,
)
from .feedback import (
    FEEDBACK_SCHEMA_VERSION,
    extract_route_metadata,
    load_feedback_records,
    parse_predicted_args,
    record_feedback,
    summarize_feedback,
)
from .loader import (
    RouterChecksumError,
    SkillCache,
    load_selected_skills,
)

__all__ = [
    "CALIBRATION_SCHEMA_VERSION",
    "DEFAULT_LOAD_COMMAND_PREFIX",
    "DEFAULT_ROUTER_CATALOG_REL",
    "FEEDBACK_SCHEMA_VERSION",
    "ROUTER_SCHEMA_VERSION",
    "UNCALIBRATED_VERSION",
    "RouterChecksumError",
    "RouterError",
    "RouterSecurityError",
    "RouterValidationError",
    "SkillCache",
    "binary_entropy",
    "compute_route_fingerprint",
    "expected_entropy_reduction",
    "extract_route_metadata",
    "fit_and_validate_calibration",
    "format_load_command_prefix",
    "load_calibration_artifact",
    "load_feedback_records",
    "load_router_catalog",
    "load_selected_skills",
    "parse_answer_args",
    "parse_predicted_args",
    "record_feedback",
    "rollback_calibration",
    "route_skills",
    "run_interactive_route",
    "summarize_feedback",
    "validate_router_catalog",
]
