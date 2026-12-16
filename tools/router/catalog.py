"""Lightweight metadata-only routing catalog loader and validator (stdlib only).

IMPORTANT: Catalog loading strictly reads lightweight routing metadata only.
It NEVER opens or reads full SKILL.md bodies or reference files during routing.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_ROUTER_CATALOG_REL = Path("registry") / "router.json"
_ID_RE = re.compile(r"^[a-z0-9]+(?:[a-z0-9_-]*[a-z0-9])?$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ALLOWED_TIERS = ("simple", "detailed")
_ALLOWED_KINDS = ("evidence", "veto", "confirmation")


class RouterError(Exception):
    """Base error for VEA router and selective skill loader."""


class RouterValidationError(RouterError):
    """Raised when catalog definitions, answers, or CLI inputs fail validation."""


class RouterSecurityError(RouterError):
    """Raised when a path traversal, untrusted path, or disallowed operation is attempted."""


def _is_prob(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and 0.0 < float(val) < 1.0


def _validate_safe_rel_path(rel_path: Any, expected_prefix: str, label: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(rel_path, str) or not rel_path.strip():
        return [f"{label} must be a non-empty relative path string"]
    if "\\" in rel_path or rel_path.startswith("/") or ":" in rel_path.split("/")[0]:
        errors.append(f"{label} must be a safe relative POSIX path, got {rel_path!r}")
        return errors
    parts = Path(rel_path).parts
    if any(p in ("", ".", "..") for p in parts):
        errors.append(f"{label} contains traversal or empty segment: {rel_path!r}")
        return errors
    if expected_prefix and not rel_path.startswith(expected_prefix):
        errors.append(f"{label} must stay under {expected_prefix!r}, got {rel_path!r}")
    return errors


def validate_router_catalog(catalog: Any) -> list[str]:
    """Validate lightweight router catalog schema, probability bounds, and safe relative paths."""
    errors: list[str] = []
    if not isinstance(catalog, dict):
        return ["router catalog must be a JSON object"]

    if not isinstance(catalog.get("schema_version"), str) or not catalog["schema_version"].strip():
        errors.append("catalog missing non-empty schema_version")

    defaults = catalog.get("defaults")
    if not isinstance(defaults, dict):
        errors.append("catalog missing defaults object")
        defaults = {}
    else:
        sel = defaults.get("select_threshold", 0.55)
        base_sel = defaults.get("baseline_select_threshold")
        rej = defaults.get("reject_threshold", 0.20)
        if not _is_prob(sel):
            errors.append(f"defaults.select_threshold must be in (0, 1), got {sel!r}")
        if base_sel is not None and not _is_prob(base_sel):
            errors.append(f"defaults.baseline_select_threshold must be in (0, 1), got {base_sel!r}")
        if not _is_prob(rej):
            errors.append(f"defaults.reject_threshold must be in (0, 1), got {rej!r}")
        if _is_prob(sel) and _is_prob(rej) and float(rej) >= float(sel):
            errors.append("defaults.reject_threshold must be strictly less than select_threshold")
        min_eer = defaults.get("min_eer_bits", 0.02)
        if not isinstance(min_eer, (int, float)) or isinstance(min_eer, bool) or float(min_eer) < 0.0:
            errors.append(f"defaults.min_eer_bits must be >= 0, got {min_eer!r}")
        for weight_key in ("group_damping", "ai_evidence_weight"):
            wval = defaults.get(weight_key)
            if wval is not None and (
                not isinstance(wval, (int, float))
                or isinstance(wval, bool)
                or not (0.0 < float(wval) <= 1.0)
            ):
                errors.append(f"defaults.{weight_key} must be in (0, 1], got {wval!r}")
        for key in ("simple_max_questions", "detailed_max_questions", "cache_max_entries", "cache_max_bytes"):
            val = defaults.get(key)
            if val is not None and (not isinstance(val, int) or isinstance(val, bool) or val < 1):
                errors.append(f"defaults.{key} must be an integer >= 1, got {val!r}")

    questions = catalog.get("questions")
    if not isinstance(questions, list) or not questions:
        errors.append("catalog.questions must be a non-empty list")
        questions = []

    question_map: dict[str, dict[str, Any]] = {}
    for idx, q in enumerate(questions):
        if not isinstance(q, dict):
            errors.append(f"questions[{idx}] must be an object")
            continue
        qid = q.get("id")
        if not isinstance(qid, str) or not _ID_RE.match(qid):
            errors.append(f"questions[{idx}].id invalid: {qid!r}")
            continue
        if qid in question_map:
            errors.append(f"duplicate question id: {qid!r}")
            continue
        question_map[qid] = q

        tier = q.get("tier")
        if tier not in _ALLOWED_TIERS:
            errors.append(f"question {qid!r} tier must be in {_ALLOWED_TIERS}, got {tier!r}")
        kind = q.get("kind", "evidence")
        if kind not in _ALLOWED_KINDS:
            errors.append(f"question {qid!r} kind must be in {_ALLOWED_KINDS}, got {kind!r}")
        burden = q.get("burden", 0.0)
        if not isinstance(burden, (int, float)) or isinstance(burden, bool) or not (0.0 <= float(burden) <= 1.0):
            errors.append(f"question {qid!r} burden must be in [0, 1], got {burden!r}")
        corr_group = q.get("correlation_group")
        if corr_group is not None and (not isinstance(corr_group, str) or not _ID_RE.match(corr_group)):
            errors.append(f"question {qid!r} correlation_group invalid: {corr_group!r}")
        if not isinstance(q.get("prompt_simple"), str) or not q["prompt_simple"].strip():
            errors.append(f"question {qid!r} missing prompt_simple")
        if not isinstance(q.get("prompt_detailed"), str) or not q["prompt_detailed"].strip():
            errors.append(f"question {qid!r} missing prompt_detailed")

        choices = q.get("choices")
        if not isinstance(choices, list) or len(choices) < 2:
            errors.append(f"question {qid!r} must have at least 2 choices")
            continue
        seen_vals: set[str] = set()
        for c_idx, c in enumerate(choices):
            if not isinstance(c, dict):
                errors.append(f"question {qid!r} choices[{c_idx}] must be an object")
                continue
            val = c.get("value")
            if not isinstance(val, str) or not _ID_RE.match(val):
                errors.append(f"question {qid!r} choices[{c_idx}].value invalid: {val!r}")
                continue
            if val in ("unknown", "abstain", "skip", "stop"):
                errors.append(f"question {qid!r} choice value {val!r} is reserved")
            if val in seen_vals:
                errors.append(f"question {qid!r} duplicate choice value {val!r}")
            seen_vals.add(val)

    skills = catalog.get("skills")
    if not isinstance(skills, list) or not skills:
        errors.append("catalog.skills must be a non-empty list")
        skills = []

    seen_skills: set[str] = set()
    for idx, skill in enumerate(skills):
        if not isinstance(skill, dict):
            errors.append(f"skills[{idx}] must be an object")
            continue
        sid = skill.get("skill_id")
        if not isinstance(sid, str) or not _ID_RE.match(sid):
            errors.append(f"skills[{idx}].skill_id invalid: {sid!r}")
            continue
        if sid in seen_skills:
            errors.append(f"duplicate skill_id: {sid!r}")
            continue
        seen_skills.add(sid)

        if not _is_prob(skill.get("prior")):
            errors.append(f"skill {sid!r} prior must be strictly in (0, 1), got {skill.get('prior')!r}")
        if not isinstance(skill.get("requires_private_memory"), bool):
            errors.append(f"skill {sid!r} requires_private_memory must be a bool")

        expected_prefix = f"skills/{sid}/"
        errors.extend(_validate_safe_rel_path(skill.get("skill_md_path"), expected_prefix, f"skill {sid!r}.skill_md_path"))
        if isinstance(skill.get("skill_md_path"), str) and not skill["skill_md_path"].endswith("/SKILL.md"):
            errors.append(f"skill {sid!r}.skill_md_path must point to SKILL.md")
        sha = skill.get("skill_md_sha256")
        if not isinstance(sha, str) or not _SHA256_RE.match(sha):
            errors.append(f"skill {sid!r}.skill_md_sha256 must be a 64-char lowercase hex SHA-256")

        refs = skill.get("references", {})
        if not isinstance(refs, dict):
            errors.append(f"skill {sid!r}.references must be an object")
        else:
            for ref_name, ref_info in refs.items():
                if "/" in ref_name or "\\" in ref_name or ".." in ref_name:
                    errors.append(f"skill {sid!r} invalid reference name {ref_name!r}")
                if not isinstance(ref_info, dict):
                    errors.append(f"skill {sid!r}.references[{ref_name!r}] must be an object")
                    continue
                errors.extend(
                    _validate_safe_rel_path(
                        ref_info.get("path"),
                        f"skills/{sid}/references/",
                        f"skill {sid!r}.references[{ref_name!r}].path",
                    )
                )
                rsha = ref_info.get("sha256")
                if not isinstance(rsha, str) or not _SHA256_RE.match(rsha):
                    errors.append(f"skill {sid!r}.references[{ref_name!r}].sha256 must be valid SHA-256")

        model_guidance = skill.get("model_guidance")
        if model_guidance is not None:
            if not isinstance(model_guidance, dict):
                errors.append(f"skill {sid!r}.model_guidance must be an object")
            else:
                fallback = model_guidance.get("fallback")
                if not isinstance(fallback, str) or not fallback.strip():
                    errors.append(f"skill {sid!r}.model_guidance.fallback must be a non-empty reference name")
                elif refs and fallback not in refs:
                    errors.append(f"skill {sid!r}.model_guidance.fallback references unregistered reference {fallback!r}")
                profiles = model_guidance.get("profiles", {})
                if not isinstance(profiles, dict):
                    errors.append(f"skill {sid!r}.model_guidance.profiles must be an object")
                else:
                    for profile_key, ref_name in profiles.items():
                        if not isinstance(profile_key, str) or not profile_key.strip():
                            errors.append(f"skill {sid!r}.model_guidance profile key must be a non-empty string")
                        if not isinstance(ref_name, str) or not ref_name.strip():
                            errors.append(f"skill {sid!r}.model_guidance[{profile_key!r}] must be a reference name")
                        elif refs and ref_name not in refs:
                            errors.append(
                                f"skill {sid!r}.model_guidance[{profile_key!r}] references unregistered reference {ref_name!r}"
                            )

        likelihoods = skill.get("likelihoods")
        if not isinstance(likelihoods, dict):
            errors.append(f"skill {sid!r}.likelihoods must be an object")
            continue
        for qid, val_map in likelihoods.items():
            if qid not in question_map:
                errors.append(f"skill {sid!r}.likelihoods references unknown question {qid!r}")
                continue
            q = question_map[qid]
            if q.get("kind", "evidence") != "evidence":
                errors.append(f"skill {sid!r}.likelihoods cannot attach odds to non-evidence question {qid!r}")
                continue
            valid_vals = {c["value"] for c in q.get("choices", []) if isinstance(c, dict) and "value" in c}
            if not isinstance(val_map, dict):
                errors.append(f"skill {sid!r}.likelihoods[{qid!r}] must be an object")
                continue
            for val, probs in val_map.items():
                if val not in valid_vals:
                    errors.append(f"skill {sid!r}.likelihoods[{qid!r}] has unknown choice {val!r}")
                    continue
                if not isinstance(probs, dict):
                    errors.append(f"skill {sid!r}.likelihoods[{qid!r}][{val!r}] must be an object")
                    continue
                if not _is_prob(probs.get("p_given_pos")):
                    errors.append(f"skill {sid!r}.{qid}.{val}.p_given_pos must be in (0, 1)")
                if not _is_prob(probs.get("p_given_neg")):
                    errors.append(f"skill {sid!r}.{qid}.{val}.p_given_neg must be in (0, 1)")

    return errors


def load_router_catalog(root: Path, catalog_path: str | Path | None = None) -> dict[str, Any]:
    """Load and strictly validate a lightweight router catalog without reading any SKILL.md."""
    path = Path(catalog_path) if catalog_path is not None else (Path(root) / DEFAULT_ROUTER_CATALOG_REL)
    if not path.is_file():
        raise RouterValidationError(f"Router catalog not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RouterValidationError(f"Failed to parse router catalog {path}: {exc}") from exc
    errors = validate_router_catalog(data)
    if errors:
        raise RouterValidationError("Invalid router catalog: " + "; ".join(errors))
    return data
