"""Deterministic schema validators for VEA SSOT JSON files (stdlib only)."""
from __future__ import annotations

import re
from typing import Any

ALLOWED_SOURCE_KINDS = {"skill_repo", "method_paper", "method_article", "method_library", "spec"}
ALLOWED_RIGHTS_STATUS = {
    "permitted_adapt",
    "permitted_reference_only",
    "blocked_unclear_rights",
    "blocked_restrictive",
}
ALLOWED_DECISIONS = {"ADOPT", "REJECT", "DEFER", "IGNORE"}
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def validate_sources_registry(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["sources.json root must be an object"]
    sources = data.get("sources")
    if not isinstance(sources, list):
        return ["sources.json 'sources' must be a list"]
    seen_ids: set[str] = set()
    required = [
        "id",
        "fields",
        "canonical_url",
        "kind",
        "author",
        "origin_family",
        "monitored_ref",
        "monitored_paths",
        "revision",
        "access_date",
        "license",
        "license_evidence",
        "attribution_required",
        "rights_status",
    ]
    for idx, src in enumerate(sources):
        if not isinstance(src, dict):
            errors.append(f"sources[{idx}] must be an object")
            continue
        for key in required:
            if key not in src:
                errors.append(f"sources[{idx}] missing required field '{key}'")
        sid = src.get("id", "")
        if not isinstance(sid, str) or not SLUG_RE.match(sid):
            errors.append(f"sources[{idx}] invalid id: {sid!r}")
        elif sid in seen_ids:
            errors.append(f"duplicate source id: {sid}")
        seen_ids.add(sid)
        if src.get("kind") not in ALLOWED_SOURCE_KINDS:
            errors.append(f"sources[{idx}] ({sid}) invalid kind: {src.get('kind')!r}")
        if src.get("rights_status") not in ALLOWED_RIGHTS_STATUS:
            errors.append(f"sources[{idx}] ({sid}) invalid rights_status: {src.get('rights_status')!r}")
        if not isinstance(src.get("fields"), list) or not src["fields"]:
            errors.append(f"sources[{idx}] ({sid}) fields must be a non-empty list")
        if not isinstance(src.get("monitored_paths"), list):
            errors.append(f"sources[{idx}] ({sid}) monitored_paths must be a list")
    return errors


def validate_case(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = [
        "case_id",
        "field",
        "title",
        "critical",
        "category",
        "capabilities",
        "context",
        "initial_records",
        "turns",
        "expected_tool_calls",
        "forbidden_side_effects",
        "assertions",
    ]
    for key in required:
        if key not in data:
            errors.append(f"case missing required field '{key}'")
    if not isinstance(data.get("critical"), bool):
        errors.append("case 'critical' must be boolean")
    if not isinstance(data.get("turns"), list) or not data.get("turns"):
        errors.append("case 'turns' must be a non-empty list")
    if not isinstance(data.get("initial_records"), list):
        errors.append("case 'initial_records' must be a list")
    return errors
