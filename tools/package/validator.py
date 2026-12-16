"""Agent Skills spec validation using Python standard library only.

Implements a strict, dependency-free YAML frontmatter parser sufficient for
Agent Skills ``SKILL.md`` files: ``---`` delimiters, scalar fields, quoted
strings, comments, and a single level of nested string->string ``metadata``.
"""
from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote

from tools.common.config import load_config

PERMITTED_DIRS = ("references", "scripts", "assets")
PERMITTED_TOP_LEVEL_FILES = ("SKILL.md", "LICENSE", "NOTICE")
ALLOWED_FRONTMATTER_FIELDS_DEFAULT = (
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
)
FORBIDDEN_PATTERNS_DEFAULT = (
    "vea.lock.json",
    "rejected",
    ".git",
    "__pycache__",
    ".env",
)


class FrontmatterError(ValueError):
    """Raised when YAML frontmatter cannot be parsed strictly."""


class SkillValidationError(RuntimeError):
    """Raised when a skill directory fails Agent Skills spec validation."""

    def __init__(self, message: str, report: dict[str, Any] | None = None):
        super().__init__(message)
        self.report = report or {}


def _strip_inline_comment(value: str) -> str:
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(value):
        ch = value[i]
        if quote is not None:
            out.append(ch)
            if quote == '"' and ch == "\\" and i + 1 < len(value):
                out.append(value[i + 1])
                i += 2
                continue
            if ch == quote:
                if quote == "'" and i + 1 < len(value) and value[i + 1] == "'":
                    out.append(value[i + 1])
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "#" and (i == 0 or value[i - 1].isspace()):
            break
        out.append(ch)
        i += 1
    return "".join(out).strip()


def _parse_double_quoted(inner: str, line_no: int) -> str:
    out: list[str] = []
    i = 0
    escapes = {
        '"': '"',
        "\\": "\\",
        "n": "\n",
        "t": "\t",
        "r": "\r",
        "/": "/",
        "0": "\0",
    }
    while i < len(inner):
        ch = inner[i]
        if ch == "\\":
            if i + 1 >= len(inner):
                raise FrontmatterError(f"Line {line_no}: unterminated escape in double-quoted string")
            nxt = inner[i + 1]
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
                continue
            if nxt == "u":
                hex_part = inner[i + 2 : i + 6]
                if len(hex_part) != 4 or not re.fullmatch(r"[0-9A-Fa-f]{4}", hex_part):
                    raise FrontmatterError(f"Line {line_no}: invalid unicode escape")
                out.append(chr(int(hex_part, 16)))
                i += 6
                continue
            raise FrontmatterError(f"Line {line_no}: unsupported escape \\{nxt}")
        out.append(ch)
        i += 1
    return "".join(out)


def _parse_scalar(raw: str, line_no: int) -> Any:
    value = _strip_inline_comment(raw)
    if value == "":
        return None

    if value.startswith('"'):
        if len(value) < 2 or not value.endswith('"'):
            raise FrontmatterError(f"Line {line_no}: unterminated double-quoted string")
        return _parse_double_quoted(value[1:-1], line_no)

    if value.startswith("'"):
        if len(value) < 2 or not value.endswith("'"):
            raise FrontmatterError(f"Line {line_no}: unterminated single-quoted string")
        inner = value[1:-1]
        # A single quote inside a single-quoted scalar is escaped by doubling.
        result: list[str] = []
        i = 0
        while i < len(inner):
            if inner[i] == "'":
                if i + 1 < len(inner) and inner[i + 1] == "'":
                    result.append("'")
                    i += 2
                    continue
                raise FrontmatterError(f"Line {line_no}: unexpected single quote in quoted scalar")
            result.append(inner[i])
            i += 1
        return "".join(result)

    if value in ("{}",):
        return {}
    if value in ("[]",):
        return []
    if value.startswith("{") or value.startswith("["):
        raise FrontmatterError(f"Line {line_no}: flow collections other than empty {{}}/[] are unsupported")

    low = value.lower()
    if low in ("null", "~"):
        return None
    if low == "true":
        return True
    if low == "false":
        return False
    if re.fullmatch(r"[-+]?\d+", value):
        try:
            return int(value)
        except ValueError:
            pass
    if re.fullmatch(r"[-+]?(?:\d+\.\d*|\.\d+)(?:[eE][-+]?\d+)?", value) or re.fullmatch(
        r"[-+]?\d+[eE][-+]?\d+", value
    ):
        try:
            return float(value)
        except ValueError:
            pass
    return value


def _parse_simple_yaml(frontmatter_lines: list[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    pending_key: str | None = None
    pending_map: dict[str, Any] | None = None
    pending_indent: int | None = None

    def finalize_pending(default_none: bool = True) -> None:
        nonlocal pending_key, pending_map, pending_indent
        if pending_key is not None and pending_key not in result:
            if pending_map:
                result[pending_key] = pending_map
            elif default_none:
                result[pending_key] = None
        pending_key = None
        pending_map = None
        pending_indent = None

    for offset, raw_line in enumerate(frontmatter_lines):
        line_no = offset + 2  # line 1 is opening ---
        if raw_line.strip() == "" or raw_line.lstrip().startswith("#"):
            continue
        leading = raw_line[: len(raw_line) - len(raw_line.lstrip(" \t"))]
        if "\t" in leading:
            raise FrontmatterError(f"Line {line_no}: tabs are not allowed for YAML indentation")
        indent = len(leading)
        content = raw_line[indent:].rstrip()

        if indent == 0:
            finalize_pending()
            if ":" not in content:
                raise FrontmatterError(f"Line {line_no}: expected 'key: value'")
            key, rest = content.split(":", 1)
            key = key.strip()
            if not key or not re.fullmatch(r"[A-Za-z0-9_.-]+", key):
                raise FrontmatterError(f"Line {line_no}: invalid frontmatter key {key!r}")
            if key in result:
                raise FrontmatterError(f"Line {line_no}: duplicate frontmatter key {key!r}")
            if rest and not rest[0].isspace():
                raise FrontmatterError(f"Line {line_no}: expected whitespace after ':'")
            rest_stripped = rest.strip()
            if rest_stripped == "" or rest_stripped.startswith("#"):
                pending_key = key
                pending_map = {}
                pending_indent = None
                result[key] = None  # replaced below if nested lines follow
                continue
            result[key] = _parse_scalar(rest_stripped, line_no)
            continue

        # Indented line: only valid as one-level metadata map entry.
        if pending_key is None or pending_map is None:
            raise FrontmatterError(f"Line {line_no}: unexpected indentation")
        if pending_indent is None:
            pending_indent = indent
        elif indent != pending_indent:
            raise FrontmatterError(
                f"Line {line_no}: nested mappings deeper than one level are not supported"
            )
        if ":" not in content:
            raise FrontmatterError(f"Line {line_no}: expected 'subkey: value' inside {pending_key}")
        subkey, rest = content.split(":", 1)
        subkey = subkey.strip()
        if not subkey or not re.fullmatch(r"[A-Za-z0-9_.-]+", subkey):
            raise FrontmatterError(f"Line {line_no}: invalid nested key {subkey!r}")
        if subkey in pending_map:
            raise FrontmatterError(f"Line {line_no}: duplicate nested key {subkey!r}")
        if rest and not rest[0].isspace():
            raise FrontmatterError(f"Line {line_no}: expected whitespace after ':'")
        rest_stripped = rest.strip()
        if rest_stripped == "" or rest_stripped.startswith("#"):
            raise FrontmatterError(
                f"Line {line_no}: nested mapping under {pending_key}.{subkey} exceeds one level"
            )
        pending_map[subkey] = _parse_scalar(rest_stripped, line_no)
        result[pending_key] = pending_map

    finalize_pending()
    return result


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter from SKILL.md text.

    Returns ``(frontmatter_dict, body_text)``. Raises FrontmatterError if the
    file does not start with a valid ``---`` delimited YAML mapping.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines or lines[0].strip() != "---":
        raise FrontmatterError("SKILL.md must start with '---' YAML frontmatter delimiter")
    close_index: int | None = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            close_index = i
            break
    if close_index is None:
        raise FrontmatterError("Unterminated YAML frontmatter: missing closing '---'")
    fm_lines = lines[1:close_index]
    data = _parse_simple_yaml(fm_lines)
    body = "\n".join(lines[close_index + 1 :])
    return data, body


# Backwards/alternate name alias.
parse_yaml_frontmatter = parse_frontmatter


def _get_config_and_spec(spec_config: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    cfg = load_config()
    return cfg, spec_config if spec_config is not None else cfg.get("skill_spec", {})


def is_forbidden_relative_path(rel_path: str | os.PathLike[str], patterns: list[str] | None = None) -> bool:
    """Return True if any path component matches a forbidden packaged pattern."""
    rel = str(rel_path).replace("\\", "/")
    parts = [p for p in PurePosixPath(rel).parts if p not in ("", ".", "/")]
    configured = list(patterns) if patterns is not None else list(FORBIDDEN_PATTERNS_DEFAULT)
    for part in parts:
        low = part.lower()
        if low in (".git", "__pycache__", "vea.lock.json"):
            return True
        if "rejected" in low:
            return True
        if low.startswith(".env"):
            return True
        for raw_pat in configured:
            pat = str(raw_pat).strip().lower()
            if not pat:
                continue
            if pat in (".git", "__pycache__", "vea.lock.json"):
                if low == pat:
                    return True
            elif pat == ".env":
                if low.startswith(".env"):
                    return True
            elif any(ch in pat for ch in "*?["):
                if fnmatch.fnmatch(low, pat) or fnmatch.fnmatch(rel.lower(), pat):
                    return True
            elif pat in low:
                return True
    return False


def find_forbidden_files(skill_dir: Path | str, patterns: list[str] | None = None) -> list[str]:
    """Return sorted relative paths of forbidden entries inside skill_dir."""
    root = Path(skill_dir)
    configured = list(patterns) if patterns is not None else list(FORBIDDEN_PATTERNS_DEFAULT)
    found: list[str] = []
    if not root.exists():
        return found
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(dirpath)
        for name in list(dirnames):
            rel = (current / name).relative_to(root).as_posix()
            if is_forbidden_relative_path(rel, configured):
                found.append(rel)
                dirnames.remove(name)
        for name in filenames:
            rel = (current / name).relative_to(root).as_posix()
            if is_forbidden_relative_path(rel, configured):
                found.append(rel)
    return sorted(found)


_MARKDOWN_LINK_RE = re.compile(
    r"!?\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[\"'][^)]*[\"'])?\s*\)"
)
_MD_REF_DEF_RE = re.compile(r"^\s*\[[^\]]+\]:\s*(\S+)\s*$", re.MULTILINE)
_BACKTICK_PATH_RE = re.compile(r"`([^`\n]+)`")


def _extract_relative_links(body: str) -> list[str]:
    links: list[str] = []
    for match in _MARKDOWN_LINK_RE.finditer(body):
        target = match.group(1).strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        links.append(target)
    for match in _MD_REF_DEF_RE.finditer(body):
        links.append(match.group(1).strip())
    for match in _BACKTICK_PATH_RE.finditer(body):
        token = match.group(1).strip()
        if token.endswith("/"):
            continue
        if re.fullmatch(r"(?:references|scripts|assets)/[A-Za-z0-9._/-]+", token):
            links.append(token)
    return links


def _validate_reference_links(
    skill_dir: Path, body: str, errors: list[str]
) -> None:
    root_resolved = skill_dir.resolve()
    seen: set[str] = set()
    for raw_target in _extract_relative_links(body):
        if raw_target in seen:
            continue
        seen.add(raw_target)
        target = raw_target.strip()
        if not target:
            continue
        if target.startswith("#"):
            continue
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
            # http:, https:, mailto:, etc.
            continue
        if target.startswith("//"):
            continue
        clean = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not clean:
            continue
        normalized = clean.replace("\\", "/")
        if normalized.startswith("/"):
            errors.append(f"Reference link must be relative, not absolute: {raw_target}")
            continue
        raw_parts = [p for p in normalized.split("/") if p not in ("", ".")]
        if any(p == ".." for p in raw_parts):
            errors.append(f"Reference link escapes skill directory: {raw_target}")
            continue
        if len(raw_parts) == 0:
            continue
        if len(raw_parts) != 2:
            errors.append(
                f"Reference link must point to a file one level deep under "
                f"references/, scripts/, or assets/: {raw_target}"
            )
            continue
        if raw_parts[0] not in PERMITTED_DIRS:
            errors.append(
                f"Reference link must point inside references/, scripts/, or assets/: {raw_target}"
            )
            continue
        candidate = skill_dir.joinpath(*raw_parts)
        try:
            candidate.resolve().relative_to(root_resolved)
        except ValueError:
            errors.append(f"Reference link escapes skill directory: {raw_target}")
            continue
        if not candidate.is_file():
            errors.append(f"Reference link points to missing file: {raw_target}")


def validate_skill_dir(
    skill_dir: Path | str,
    spec_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate a skill directory against the Agent Skills specification."""
    root = Path(skill_dir)
    cfg, spec = _get_config_and_spec(spec_config)
    errors: list[str] = []
    warnings: list[str] = []

    allowed_fields = spec.get("allowed_frontmatter_fields", list(ALLOWED_FRONTMATTER_FIELDS_DEFAULT))
    forbidden_patterns = spec.get("forbidden_packaged_patterns", list(FORBIDDEN_PATTERNS_DEFAULT))
    max_name = int(spec.get("name_max_length", 64))
    name_regex = spec.get("name_regex", r"^[a-z0-9]+(-[a-z0-9]+)*$")
    desc_min = int(spec.get("description_min_length", 1))
    desc_max = int(spec.get("description_max_length", 1024))
    compat_max = int(spec.get("compatibility_max_length", 500))
    max_lines = int(spec.get("max_skill_md_lines", 500))
    recommended_tokens = int(spec.get("recommended_max_tokens", 5000))

    report: dict[str, Any] = {
        "valid": False,
        "errors": errors,
        "warnings": warnings,
        "skill_name": None,
        "frontmatter": {},
        "line_count": 0,
        "estimated_tokens": 0,
        "files": [],
        "checked_dir": str(root),
    }

    if not root.exists() or not root.is_dir():
        errors.append(f"Skill directory does not exist or is not a directory: {root}")
        return report

    skill_md = root / "SKILL.md"
    if not skill_md.is_file() or skill_md.is_symlink():
        errors.append("SKILL.md is missing from skill directory")
        text = None
    else:
        try:
            text = skill_md.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"SKILL.md cannot be read as UTF-8: {exc}")
            text = None

    frontmatter: dict[str, Any] = {}
    body = ""
    if text is not None:
        line_count = len(text.replace("\r\n", "\n").replace("\r", "\n").splitlines())
        report["line_count"] = line_count
        estimated_tokens = (len(text) + 3) // 4
        report["estimated_tokens"] = estimated_tokens
        if line_count > max_lines:
            errors.append(f"SKILL.md has {line_count} lines; maximum allowed is {max_lines}")
        if estimated_tokens > recommended_tokens:
            warnings.append(
                f"Estimated SKILL.md size ~{estimated_tokens} tokens exceeds recommended "
                f"maximum of {recommended_tokens}"
            )
        try:
            frontmatter, body = parse_frontmatter(text)
        except FrontmatterError as exc:
            errors.append(str(exc))
            frontmatter = {}
            body = ""
        report["frontmatter"] = frontmatter

    if frontmatter or text is not None:
        # Field allow-list.
        for key in frontmatter:
            if key not in allowed_fields:
                errors.append(f"Frontmatter field not allowed by spec: {key}")

        # name
        name_value = frontmatter.get("name")
        if name_value is None:
            errors.append("Frontmatter field 'name' is required")
        elif not isinstance(name_value, str):
            errors.append("Frontmatter field 'name' must be a string")
        else:
            report["skill_name"] = name_value
            if not (1 <= len(name_value) <= max_name):
                errors.append(f"Skill name must be 1..{max_name} characters long")
            if not re.fullmatch(name_regex, name_value):
                errors.append(f"Skill name {name_value!r} does not match regex {name_regex!r}")
            if name_value != root.name:
                errors.append(
                    f"Skill name {name_value!r} must match parent directory name {root.name!r}"
                )

        # description
        description = frontmatter.get("description")
        if description is None:
            errors.append("Frontmatter field 'description' is required")
        elif not isinstance(description, str):
            errors.append("Frontmatter field 'description' must be a string")
        else:
            if len(description) < desc_min or not description.strip():
                errors.append("Frontmatter field 'description' must be non-empty")
            if len(description) > desc_max:
                errors.append(
                    f"Frontmatter field 'description' exceeds {desc_max} characters"
                )

        # compatibility
        if "compatibility" in frontmatter and frontmatter["compatibility"] is not None:
            compat = frontmatter["compatibility"]
            if not isinstance(compat, str):
                errors.append("Frontmatter field 'compatibility' must be a string")
            elif len(compat) > compat_max:
                errors.append(
                    f"Frontmatter field 'compatibility' exceeds {compat_max} characters"
                )

        # license / allowed-tools scalar strings
        for string_field in ("license", "allowed-tools"):
            if string_field in frontmatter and frontmatter[string_field] is not None:
                if not isinstance(frontmatter[string_field], str):
                    errors.append(f"Frontmatter field '{string_field}' must be a string")

        # metadata string->string map
        if "metadata" in frontmatter:
            metadata = frontmatter["metadata"]
            if not isinstance(metadata, dict):
                errors.append("Frontmatter field 'metadata' must be a mapping")
            else:
                for mk, mv in metadata.items():
                    if not isinstance(mk, str):
                        errors.append(f"Metadata key must be a string: {mk!r}")
                    if not isinstance(mv, str):
                        errors.append(
                            f"Metadata value for {mk!r} must be a string, got {type(mv).__name__}"
                        )

        if body:
            _validate_reference_links(root, body, errors)

    # Scan directory tree for forbidden files, symlinks, and non-spec files.
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(dirpath)
        for name in list(dirnames):
            path = current / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                errors.append(f"Symlinks are not allowed inside skill directory: {rel}")
                dirnames.remove(name)
                continue
            if is_forbidden_relative_path(rel, forbidden_patterns):
                errors.append(f"Forbidden file or directory present in skill directory: {rel}")
                dirnames.remove(name)
        for name in filenames:
            path = current / name
            rel = path.relative_to(root).as_posix()
            if is_forbidden_relative_path(rel, forbidden_patterns):
                errors.append(f"Forbidden file present in skill directory: {rel}")
                continue
            if path.is_symlink():
                errors.append(f"Symlinks are not allowed inside skill directory: {rel}")
                continue
            files.append(rel)
    files.sort()
    report["files"] = files

    top_level = {Path(f).parts[0] for f in files}
    for entry in sorted(top_level):
        if entry in PERMITTED_TOP_LEVEL_FILES:
            continue
        if entry in PERMITTED_DIRS:
            continue
        warnings.append(
            f"Top-level entry {entry!r} is not a permitted file ({', '.join(PERMITTED_TOP_LEVEL_FILES)}) "
            f"or directory ({', '.join(PERMITTED_DIRS)}); it will not be packaged"
        )

    report["valid"] = not errors
    return report
