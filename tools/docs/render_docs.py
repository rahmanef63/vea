"""Reproducible pure-stdlib generator for VEA's light/dark custom SVG diagrams and standalone offline HTML guide.

Usage:
  python3 tools/docs/render_docs.py            # Regenerate docs/assets/diagrams/*.svg and docs/vea-guide.html
  python3 tools/docs/render_docs.py --check    # Verify zero drift against committed artifacts (exit 1 on diff)

Design invariants:
- Pure Python 3 standard library only; zero CDN, zero external network assets.
- All SVGs use safe explicit viewBox dimensions, generous padding, wrapped short lines (zero text overflow),
  high-contrast light & dark palettes, and zero embedded scripts.
- docs/vea-guide.html renders canonical Markdown sources directly with real keyboard-accessible ARIA tabs,
  inline light/dark SVGs, responsive mobile/desktop CSS (390px and 1366px), and works completely offline
  when downloaded as a single HTML file without any repository files.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DIAGRAMS_DIR = REPO_ROOT / "docs" / "assets" / "diagrams"
HTML_OUT = REPO_ROOT / "docs" / "vea-guide.html"

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "panel": "#f8fafc",
        "card": "#ffffff",
        "border": "#cbd5e1",
        "ink": "#0f172a",
        "muted": "#475569",
        "accent": "#2563eb",
        "accent_bg": "#eff6ff",
        "accent_border": "#93c5fd",
        "good": "#047857",
        "good_bg": "#ecfdf5",
        "good_border": "#6ee7b7",
        "warn": "#b45309",
        "warn_bg": "#fffbeb",
        "warn_border": "#fcd34d",
        "danger": "#be123c",
        "danger_bg": "#fff1f2",
        "danger_border": "#fda4af",
        "arrow": "#475569",
    },
    "dark": {
        "bg": "#0f172a",
        "panel": "#111827",
        "card": "#1e293b",
        "border": "#475569",
        "ink": "#f1f5f9",
        "muted": "#cbd5e1",
        "accent": "#60a5fa",
        "accent_bg": "#172554",
        "accent_border": "#3b82f6",
        "good": "#34d399",
        "good_bg": "#064e3b",
        "good_border": "#10b981",
        "warn": "#fbbf24",
        "warn_bg": "#451a03",
        "warn_border": "#d97706",
        "danger": "#fb7185",
        "danger_bg": "#4c0519",
        "danger_border": "#f43f5e",
        "arrow": "#94a3b8",
    },
}

FONT_STACK = "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif"
MONO_STACK = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _svg_open(width: int, height: int, title: str, t: dict[str, str]) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{_esc(title)}">',
        "  <defs>",
        f'    <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        f'      <path d="M 0 1 L 10 5 L 0 9 z" fill="{t["arrow"]}"/>',
        "    </marker>",
        "  </defs>",
        f'  <rect x="0" y="0" width="{width}" height="{height}" rx="12" fill="{t["panel"]}" stroke="{t["border"]}" stroke-width="1.5"/>',
        f'  <text x="28" y="36" font-family="{FONT_STACK}" font-size="18" font-weight="700" fill="{t["ink"]}">{_esc(title)}</text>',
    ]


def _box(
    x: int,
    y: int,
    w: int,
    h: int,
    heading: str,
    lines: list[str],
    t: dict[str, str],
    tone: str = "card",
) -> list[str]:
    if tone == "accent":
        fill, stroke, hcol = t["accent_bg"], t["accent_border"], t["accent"]
    elif tone == "good":
        fill, stroke, hcol = t["good_bg"], t["good_border"], t["good"]
    elif tone == "warn":
        fill, stroke, hcol = t["warn_bg"], t["warn_border"], t["warn"]
    elif tone == "danger":
        fill, stroke, hcol = t["danger_bg"], t["danger_border"], t["danger"]
    else:
        fill, stroke, hcol = t["card"], t["border"], t["ink"]

    out = [
        f'  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>',
        f'  <text x="{x + 14}" y="{y + 24}" font-family="{FONT_STACK}" font-size="13.5" font-weight="700" fill="{hcol}">{_esc(heading)}</text>',
    ]
    cy = y + 44
    for line in lines:
        out.append(
            f'  <text x="{x + 14}" y="{cy}" font-family="{FONT_STACK}" font-size="12" fill="{t["muted"]}">{_esc(line)}</text>'
        )
        cy += 17
    return out


def _arrow(x1: int, y1: int, x2: int, y2: int, t: dict[str, str], label: str = "", lx: int | None = None, ly: int | None = None) -> list[str]:
    out = [
        f'  <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{t["arrow"]}" stroke-width="1.8" marker-end="url(#arr)"/>'
    ]
    if label:
        tx = lx if lx is not None else (x1 + x2) // 2
        ty = ly if ly is not None else (y1 + y2) // 2 - 6
        out.append(
            f'  <text x="{tx}" y="{ty}" text-anchor="middle" font-family="{FONT_STACK}" font-size="11.5" font-weight="600" fill="{t["muted"]}">{_esc(label)}</text>'
        )
    return out


def _poly_arrow(points: list[tuple[int, int]], t: dict[str, str], label: str = "", lx: int = 0, ly: int = 0) -> list[str]:
    pts = " ".join(f"{x},{y}" for x, y in points)
    out = [
        f'  <polyline points="{pts}" fill="none" stroke="{t["arrow"]}" stroke-width="1.8" marker-end="url(#arr)"/>'
    ]
    if label:
        out.append(
            f'  <text x="{lx}" y="{ly}" text-anchor="middle" font-family="{FONT_STACK}" font-size="11.5" font-weight="600" fill="{t["muted"]}">{_esc(label)}</text>'
        )
    return out


def render_diagram_01(t: dict[str, str]) -> str:
    w, h = 960, 315
    s = _svg_open(w, h, "1. Two-Phase Human & AI Routing + Selective On-Demand Loading", t)
    s += _box(24, 64, 184, 100, "Human / AI Caller", ["Runs ./bin/vea route", "Supplies --answer or", "--ai-evidence flags"], t, "accent")
    s += _box(262, 64, 198, 100, "Phase 1: Route", ["Reads router.json only", "NEVER reads SKILL.md", "Emits route_fingerprint"], t, "card")
    s += _box(522, 64, 186, 100, "Phase 2: Load", ["./bin/vea load --skill", "Trusted catalog IDs", "No implicit downloads"], t, "good")
    s += _box(764, 64, 172, 100, "Bounded Cache", ["SHA-256 blobs", "Atomic LRU evict", "Zero chat stored"], t, "card")

    s += _arrow(208, 114, 262, 114, t, "JSON", 235, 104)
    s += _arrow(460, 114, 522, 114, t, "selected", 491, 104)
    s += _arrow(708, 114, 764, 114, t, "verify", 736, 104)

    s += _box(24, 196, 436, 90, "Safety Guarantees on Every Route Call", ["permissions_granted: false | skills_executed: false", "skill_bodies_loaded: false | conversation_persisted: false", "Works on sparse checkout with zero skills/ on disk"], t, "warn")
    s += _box(522, 196, 414, 90, "Post-Task Feedback Loop (Local Only)", ["./bin/vea feedback record --task-id ... --route-json ...", "Links via route_fingerprint only (zero raw answers)", "Zero telemetry; weights never change silently"], t, "accent")
    s.append("</svg>")
    return "\n".join(s) + "\n"


def render_diagram_02(t: dict[str, str]) -> str:
    w, h = 960, 330
    s = _svg_open(w, h, "2. Adaptive Simple-to-Detailed Question Loop (Expected Entropy Reduction)", t)
    s += _box(28, 62, 200, 92, "Validate & Deduplicate", ["Parse human & AI flags", "Reject conflicting values", "Canonical math.fsum"], t, "accent")
    s += _box(268, 62, 205, 92, "Score Independently", ["Bayesian odds per skill", "Correlated damping: 0.65", "AI discount weight: 0.60"], t, "card")
    s += _box(513, 62, 205, 92, "Check Safety Gates", ["AI private -> confirm gate", "Unresolved private -> veto", "Hard veto blocks always"], t, "warn")
    s += _box(758, 62, 174, 92, "Compute EER(q)", ["Simple tier first", "Skip EER - burden <= 0", "Escalate to detailed"], t, "card")

    s += _arrow(228, 108, 268, 108, t)
    s += _arrow(473, 108, 513, 108, t)
    s += _arrow(718, 108, 758, 108, t)

    s += _box(28, 198, 285, 104, "Status: ask", ["Returns next_question + choices", "Supports unknown (LR=1.0), skip", "Stops cleanly on --stop or budget"], t, "accent")
    s += _box(345, 198, 280, 104, "Status: ready", ["One or more skills >= threshold", "Private skills cleared by human", "Emits recommended_load_command"], t, "good")
    s += _box(657, 198, 275, 104, "Status: none", ["Zero skills selected (load nothing)", "General-knowledge tasks exit fast", "Vetoed/uncleared private withheld"], t, "danger")

    s += _poly_arrow([(845, 154), (845, 176), (170, 176), (170, 198)], t, "Gain > 0 & budget left", 500, 170)
    s += _arrow(485, 176, 485, 198, t)
    s += _arrow(795, 176, 795, 198, t)
    s.append("</svg>")
    return "\n".join(s) + "\n"


def render_diagram_03(t: dict[str, str]) -> str:
    w, h = 960, 315
    s = _svg_open(w, h, "3. Router State Machine & Explicit Human Privacy Clearance", t)
    s += _box(28, 118, 155, 86, "INIT", ["Validate catalog", "Dedupe inputs"], t, "card")
    s += _box(225, 118, 175, 86, "ASK", ["Next high-EER Q", "unknown / skip OK"], t, "accent")
    s += _box(448, 58, 225, 92, "PRIVACY / CONFIRM GATE", ["Needs human veto=no", "OR human confirm=yes", "--ai-evidence never clears"], t, "warn")
    s += _box(448, 184, 225, 92, "HARD VETOED", ["privacy_veto=yes or deny", "Blocks private skills", "Non-private stays eligible"], t, "danger")
    s += _box(728, 58, 204, 92, "READY", ["selected_ids non-empty", "Sorted by (-score, id)", "Explicit load next"], t, "good")
    s += _box(728, 184, 204, 92, "NONE", ["selected_ids = []", "Withheld on stop/skip", "Zero skills loaded"], t, "card")

    s += _arrow(183, 161, 225, 161, t)
    s += _arrow(400, 136, 448, 104, t, "private", 418, 106)
    s += _arrow(400, 184, 448, 224, t, "veto", 418, 220)
    s += _arrow(673, 104, 728, 104, t, "cleared", 700, 94)
    s += _arrow(673, 134, 728, 208, t, "stop/skip", 704, 158)
    s += _arrow(673, 230, 728, 230, t, "0 left", 700, 220)
    s.append("</svg>")
    return "\n".join(s) + "\n"


def render_diagram_04(t: dict[str, str]) -> str:
    w, h = 960, 310
    s = _svg_open(w, h, "4. Independent Multi-Label Bayesian Odds, Damping & Hard Veto", t)
    s += _box(28, 66, 185, 96, "Transparent Prior", ["Per-skill p0 in (0, 1)", "logit(p0)=ln(p0/(1-p0))", "Never normalized"], t, "card")
    s += _box(250, 66, 220, 96, "Correlated & AI Weights", ["Same group: gamma^k (0.65)", "AI evidence: 0.60x weight", "Human answer: 1.00x weight"], t, "accent")
    s += _box(506, 66, 205, 96, "Canonical Sigmoid", ["math.fsum(prior, deltas)", "Opt-in human calibration", "raw_score stays visible"], t, "card")
    s += _box(748, 66, 184, 96, "Independent Decision", [">= 0.55 (base 0.65)", "AND human cleared", "AND not hard-vetoed"], t, "good")

    s += _arrow(213, 114, 250, 114, t)
    s += _arrow(470, 114, 506, 114, t)
    s += _arrow(711, 114, 748, 114, t)

    s += _box(28, 194, 442, 86, "Multi-Label Independence (8 Real Skills)", ["memory (governed): 0.7188 | code-review (preview): 0.7500", "clear-writing: 0.0357 -> selected: [code-review, memory]", "Sum > 1.0 is normal (independent binary odds)"], t, "good")
    s += _box(506, 194, 426, 86, "Hard Privacy Veto Independence", ["privacy_veto=yes blocks memory even at score 0.93+", "Non-private code-review & clear-writing stay unaffected", "Baseline (0.65) available via --scoring-policy baseline"], t, "danger")
    s.append("</svg>")
    return "\n".join(s) + "\n"


def render_diagram_05(t: dict[str, str]) -> str:
    w, h = 960, 315
    s = _svg_open(w, h, "5. Selective Loader, Bounded SHA-256 Cache & Corrupt Recovery", t)
    s += _box(28, 66, 195, 96, "./bin/vea load", ["Trusted skill_id only", "Rejects ../ or /abs paths", "Zero network downloads"], t, "accent")
    s += _box(262, 66, 205, 96, "FileLock + index.json", ["Checks cache index schema", "Corrupt JSON -> auto reset", "Zero conversation data"], t, "card")
    s += _box(506, 66, 205, 96, "Blob SHA-256 Check", ["objects/<sha256>.blob", "Hit: returns without", "reopening source SKILL.md"], t, "good")
    s += _box(748, 66, 184, 96, "Bounded LRU Evict", ["Enforces max_entries", "Enforces max_bytes", "Atomic writes only"], t, "card")

    s += _arrow(223, 114, 262, 114, t)
    s += _arrow(467, 114, 506, 114, t)
    s += _arrow(711, 114, 748, 114, t)

    s += _box(28, 198, 440, 88, "Miss or Corrupt Blob Recovery Path", ["Reads local trusted skills/<id>/SKILL.md & verifies SHA", "Source hash mismatch -> fails closed (ChecksumError)", "Verified -> atomic rewrite (status=miss or recovered)"], t, "warn")
    s += _box(506, 198, 426, 88, "Zero-Skills-First Minimal Sparse Checkout", ["1. git sparse-checkout set bin registry tools (0 skills)", "2. ./bin/vea route --json -> metadata-only selection", "3. If selected: sparse-checkout add skills/<id> & load"], t, "accent")
    s.append("</svg>")
    return "\n".join(s) + "\n"


def render_diagram_06(t: dict[str, str]) -> str:
    w, h = 960, 315
    s = _svg_open(w, h, "6. Post-Task Feedback, Opt-In Calibration & Weekly Evolution", t)
    s += _box(28, 66, 200, 96, "Post-Task Feedback", ["./bin/vea feedback record", "Opaque task_id + rfp-v1", "No prompts or raw answers"], t, "accent")
    s += _box(268, 66, 205, 96, "Deterministic Summary", ["./bin/vea feedback summary", "Brier, prec, recall, F1", "Safe null on 0 counts"], t, "card")
    s += _box(513, 66, 205, 96, "Opt-In Calibration", ["./bin/vea calibrate fit", "Human labels ONLY (>=12)", "Held-out gate + rollback"], t, "warn")
    s += _box(758, 66, 174, 96, "Explicit Use Only", ["--calibration <path>", "Rejects bad/small fits", "Never mutates silently"], t, "good")

    s += _arrow(228, 114, 268, 114, t)
    s += _arrow(473, 114, 513, 114, t)
    s += _arrow(718, 114, 758, 114, t)

    s += _box(28, 198, 904, 88, "Monitored Upstream Weekly Lifecycle (Memory + Adapted Skills)", ["39 monitored sources (34 Memory refs + 5 adapted skills) -> tools/watch -> tools/review (dedupe + supersede)", "Local weekly reports only (~/.local/state/vea/reports/) -> human review -> separated evals -> package & rollback", "8 local skills: memory governed byte-identical; 2 previews; 5 adapted experimental with source routing"], t, "card")
    s.append("</svg>")
    return "\n".join(s) + "\n"


DIAGRAM_SPECS = [
    ("01-two-phase", render_diagram_01),
    ("02-adaptive-loop", render_diagram_02),
    ("03-state-machine", render_diagram_03),
    ("04-bayesian-odds", render_diagram_04),
    ("05-selective-cache", render_diagram_05),
    ("06-feedback-lifecycle", render_diagram_06),
]


def generate_all_svgs() -> dict[str, str]:
    out: dict[str, str] = {}
    for base, fn in DIAGRAM_SPECS:
        for theme_name, palette in THEMES.items():
            out[f"{base}-{theme_name}.svg"] = fn(palette)
    return out


# ----------------------------------------------------------------------
# Minimal stdlib Markdown -> HTML renderer for standalone offline guide
# ----------------------------------------------------------------------
TAB_DOCS: list[tuple[str, str, Path]] = [
    ("overview", "Full Guide & Quick Start", REPO_ROOT / "docs" / "guide.md"),
    ("walkthrough", "CLI Walkthrough", REPO_ROOT / "docs" / "router-walkthrough.md"),
    ("feedback", "Feedback & Calibration", REPO_ROOT / "docs" / "feedback-and-calibration.md"),
    ("catalog", "Skill Catalog", REPO_ROOT / "docs" / "skill-catalog.md"),
    ("resources", "Resources", REPO_ROOT / "docs" / "resources.md"),
    ("math", "Probability Math", REPO_ROOT / "docs" / "probability-math.md"),
    ("cache", "Caching & Sparse Checkout", REPO_ROOT / "docs" / "caching-and-loading.md"),
    ("weekly", "Weekly Lifecycle", REPO_ROOT / "docs" / "weekly-lifecycle.md"),
    ("guidance", "Model Guidance & Five-Skill Audit", REPO_ROOT / "docs" / "model-guidance.md"),
    ("extending", "Extending VEA", REPO_ROOT / "docs" / "extending-vea.md"),
    ("mcp", "Future MCP", REPO_ROOT / "docs" / "future-mcp.md"),
]

LINK_TO_TAB: dict[str, str] = {
    "README.md": "overview",
    "../README.md": "overview",
    "docs/guide.md": "overview",
    "guide.md": "overview",
    "docs/router-walkthrough.md": "walkthrough",
    "router-walkthrough.md": "walkthrough",
    "docs/feedback-and-calibration.md": "feedback",
    "feedback-and-calibration.md": "feedback",
    "docs/skill-catalog.md": "catalog",
    "skill-catalog.md": "catalog",
    "docs/resources.md": "resources",
    "resources.md": "resources",
    "docs/probability-math.md": "math",
    "probability-math.md": "math",
    "docs/caching-and-loading.md": "cache",
    "caching-and-loading.md": "cache",
    "docs/weekly-lifecycle.md": "weekly",
    "weekly-lifecycle.md": "weekly",
    "docs/model-guidance.md": "guidance",
    "model-guidance.md": "guidance",
    "docs/upstream-five-audit.md": "guidance",
    "upstream-five-audit.md": "guidance",
    "docs/extending-vea.md": "extending",
    "extending-vea.md": "extending",
    "docs/future-mcp.md": "mcp",
    "future-mcp.md": "mcp",
}


def _slug(text: str) -> str:
    s = re.sub(r"`([^`]*)`", r"\1", text.strip().lower())
    s = re.sub(r"[^\w\s-]", "", s)
    return re.sub(r"\s+", "-", s)


def _inline_md(text: str) -> str:
    # Protect inline code first.
    code_tokens: list[str] = []

    def stash_code(m: re.Match[str]) -> str:
        code_tokens.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00CODE{len(code_tokens) - 1}\x00"

    work = re.sub(r"`([^`]+)`", stash_code, text)
    work = html.escape(work)
    work = work.replace("&lt;br&gt;", "<br>").replace("&lt;br/&gt;", "<br>").replace("&lt;br /&gt;", "<br>")
    work = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", work)
    work = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", work)

    def repl_link(m: re.Match[str]) -> str:
        label, href = m.group(1), m.group(2)
        base_href = href.split("#", 1)[0]
        if base_href in LINK_TO_TAB:
            tab_id = LINK_TO_TAB[base_href]
            return f'<a href="#tab-{tab_id}" data-tab-link="{tab_id}">{label}</a>'
        if href.startswith("#"):
            return f'<a href="{href}">{label}</a>'
        if href.startswith(("http://", "https://")):
            return f'<a href="{href}" rel="noopener noreferrer">{label}</a>'
        return f"<code>{label}</code>"

    work = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", repl_link, work)
    for idx, tok in enumerate(code_tokens):
        work = work.replace(f"\x00CODE{idx}\x00", tok)
    return work


def _render_picture_inline(block: str, svgs: dict[str, str]) -> str:
    m_light = re.search(r'src="(?:docs/)?assets/diagrams/([^"]+)"', block)
    if not m_light:
        return ""
    light_name = m_light.group(1)
    dark_name = light_name.replace("-light.svg", "-dark.svg")
    light_svg = svgs.get(light_name, "")
    dark_svg = svgs.get(dark_name, light_svg)
    return (
        '<div class="diagram-frame">'
        f'<div class="svg-light">{light_svg}</div>'
        f'<div class="svg-dark">{dark_svg}</div>'
        "</div>"
    )


def markdown_to_html(md_text: str, svgs: dict[str, str]) -> str:
    lines = md_text.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Skip raw HTML anchor lines like <a id="..."></a>
        m_anc = re.match(r'^<a\s+id="([^"]+)"></a>$', stripped)
        if m_anc:
            out.append(f'<div id="{html.escape(m_anc.group(1))}"></div>')
            i += 1
            continue

        # Inline <picture> SVG blocks for 100% standalone offline rendering
        if stripped.startswith("<picture>"):
            pic_lines = [line]
            i += 1
            while i < n and "</picture>" not in lines[i]:
                pic_lines.append(lines[i])
                i += 1
            if i < n:
                pic_lines.append(lines[i])
                i += 1
            out.append(_render_picture_inline("\n".join(pic_lines), svgs))
            continue

        # Pass through safe <details> / </details> / <summary> blocks
        if stripped.startswith("<details") or stripped == "</details>" or stripped.startswith("<summary>"):
            out.append(stripped)
            i += 1
            continue

        # Fenced code blocks
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            code_html = html.escape("\n".join(code_lines))
            cls = f' class="lang-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{code_html}</code></pre>")
            continue

        # Horizontal rule
        if stripped == "---":
            out.append("<hr>")
            i += 1
            continue

        # Headings
        m_h = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m_h:
            lvl = len(m_h.group(1))
            text = m_h.group(2).strip()
            out.append(f'<h{lvl} id="{_slug(text)}">{_inline_md(text)}</h{lvl}>')
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                bq_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{_inline_md(' '.join(bq_lines))}</p></blockquote>")
            continue

        # Tables
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            tbl = ['<div class="table-wrap"><table><thead><tr>']
            tbl.extend(f"<th>{_inline_md(c)}</th>" for c in header_cells)
            tbl.append("</tr></thead><tbody>")
            for r in rows:
                tbl.append("<tr>" + "".join(f"<td>{_inline_md(c)}</td>" for c in r) + "</tr>")
            tbl.append("</tbody></table></div>")
            out.append("".join(tbl))
            continue

        # Unordered or ordered lists
        if re.match(r"^[-*]\s+", stripped) or re.match(r"^\d+\.\s+", stripped):
            is_ol = bool(re.match(r"^\d+\.\s+", stripped))
            tag = "ol" if is_ol else "ul"
            items: list[str] = []
            while i < n:
                st = lines[i].strip()
                m_it = re.match(r"^\d+\.\s+(.*)$", st) if is_ol else re.match(r"^[-*]\s+(.*)$", st)
                if not m_it:
                    break
                items.append(f"<li>{_inline_md(m_it.group(1))}</li>")
                i += 1
            out.append(f"<{tag}>" + "".join(items) + f"</{tag}>")
            continue

        # Paragraph
        para_lines: list[str] = []
        while i < n:
            st = lines[i].strip()
            if (
                not st
                or st.startswith(("#", "```", ">", "|", "<details", "</details>", "<summary>", "<picture>", "<a "))
                or st == "---"
                or re.match(r"^[-*]\s+", st)
                or re.match(r"^\d+\.\s+", st)
            ):
                break
            para_lines.append(st)
            i += 1
        out.append(f"<p>{_inline_md(' '.join(para_lines))}</p>")

    return "\n".join(out)


def render_standalone_html(svgs: dict[str, str]) -> str:
    tabs_buttons: list[str] = []
    tab_panels: list[str] = []

    for idx, (tab_id, title, path) in enumerate(TAB_DOCS):
        selected = "true" if idx == 0 else "false"
        tabindex = "0" if idx == 0 else "-1"
        hidden = "" if idx == 0 else " hidden"
        tabs_buttons.append(
            f'      <button class="tab-btn" role="tab" id="btn-{tab_id}" '
            f'aria-selected="{selected}" aria-controls="panel-{tab_id}" '
            f'tabindex="{tabindex}" data-tab="{tab_id}">{_esc(title)}</button>'
        )
        body_html = markdown_to_html(path.read_text(encoding="utf-8"), svgs)
        tab_panels.append(
            f'    <section class="tab-panel" role="tabpanel" id="panel-{tab_id}" '
            f'aria-labelledby="btn-{tab_id}"{hidden}>\n{body_html}\n    </section>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>VEA — Verify. Evolve. Adapt. (Standalone Offline Guide)</title>
  <style>
    :root {{
      --bg: #ffffff;
      --surface: #f8fafc;
      --card: #ffffff;
      --ink: #0f172a;
      --muted: #475569;
      --border: #cbd5e1;
      --accent: #2563eb;
      --accent-soft: #eff6ff;
      --code-bg: #f1f5f9;
      --radius: 10px;
    }}
    @media (prefers-color-scheme: dark) {{
      :root:not([data-theme="light"]) {{
        --bg: #0b1120;
        --surface: #111827;
        --card: #1e293b;
        --ink: #f1f5f9;
        --muted: #cbd5e1;
        --border: #334155;
        --accent: #60a5fa;
        --accent-soft: #172554;
        --code-bg: #0f172a;
      }}
    }}
    :root[data-theme="dark"] {{
      --bg: #0b1120;
      --surface: #111827;
      --card: #1e293b;
      --ink: #f1f5f9;
      --muted: #cbd5e1;
      --border: #334155;
      --accent: #60a5fa;
      --accent-soft: #172554;
      --code-bg: #0f172a;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: {FONT_STACK};
      background: var(--bg);
      color: var(--ink);
      line-height: 1.6;
      overflow-x: hidden;
    }}
    .shell {{
      max-width: 1120px;
      margin: 0 auto;
      padding: 16px;
    }}
    header.topbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 18px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      margin-bottom: 14px;
    }}
    .brand {{ font-size: 1.05rem; font-weight: 700; }}
    .brand span {{ color: var(--muted); font-weight: 500; font-size: 0.9rem; margin-left: 8px; }}
    .theme-btn {{
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--ink);
      padding: 6px 12px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 0.85rem;
      font-weight: 600;
    }}
    .theme-btn:focus-visible, .tab-btn:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }}
    nav.tabs {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      padding: 8px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      margin-bottom: 18px;
    }}
    .tab-btn {{
      border: 1px solid transparent;
      background: transparent;
      color: var(--muted);
      padding: 7px 12px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 0.88rem;
      font-weight: 600;
      white-space: nowrap;
    }}
    .tab-btn[aria-selected="true"] {{
      background: var(--accent-soft);
      border-color: var(--accent);
      color: var(--accent);
    }}
    .tab-panel {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px 24px;
    }}
    h1, h2, h3 {{ line-height: 1.25; margin-top: 1.4em; }}
    h1 {{ margin-top: 0; font-size: 1.75rem; }}
    h2 {{ border-bottom: 1px solid var(--border); padding-bottom: 6px; font-size: 1.3rem; }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    pre {{
      background: var(--code-bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
      overflow-x: auto;
      font-family: {MONO_STACK};
      font-size: 0.84rem;
      line-height: 1.5;
    }}
    code {{
      font-family: {MONO_STACK};
      font-size: 0.86em;
      background: var(--code-bg);
      padding: 2px 5px;
      border-radius: 4px;
    }}
    pre code {{ background: transparent; padding: 0; }}
    blockquote {{
      margin: 14px 0;
      padding: 10px 14px;
      border-left: 4px solid var(--accent);
      background: var(--surface);
      border-radius: 0 8px 8px 0;
    }}
    .table-wrap {{ overflow-x: auto; margin: 14px 0; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 0.9rem; }}
    th, td {{
      border: 1px solid var(--border);
      padding: 8px 10px;
      text-align: left;
      vertical-align: top;
    }}
    th {{ background: var(--surface); font-weight: 700; }}
    details {{
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 14px;
      margin: 12px 0;
      background: var(--surface);
    }}
    summary {{ cursor: pointer; font-weight: 600; }}
    .diagram-frame {{
      margin: 16px 0;
      overflow-x: auto;
    }}
    .diagram-frame svg {{
      display: block;
      max-width: 100%;
      height: auto;
    }}
    .svg-dark {{ display: none; }}
    @media (prefers-color-scheme: dark) {{
      :root:not([data-theme="light"]) .svg-light {{ display: none; }}
      :root:not([data-theme="light"]) .svg-dark {{ display: block; }}
    }}
    :root[data-theme="dark"] .svg-light {{ display: none; }}
    :root[data-theme="dark"] .svg-dark {{ display: block; }}
    @media (max-width: 640px) {{
      .shell {{ padding: 10px; }}
      .tab-panel {{ padding: 14px; }}
      nav.tabs {{ flex-wrap: nowrap; overflow-x: auto; }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div class="brand">VEA — Verify. Evolve. Adapt.<span>Offline Standalone Guide (Zero CDN)</span></div>
      <button id="theme-toggle" class="theme-btn" type="button" aria-label="Toggle light or dark theme">Toggle Theme</button>
    </header>
    <nav class="tabs" role="tablist" aria-label="VEA documentation sections">
{chr(10).join(tabs_buttons)}
    </nav>
    <main>
{chr(10).join(tab_panels)}
    </main>
  </div>
  <script>
    (function() {{
      const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
      const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

      function activate(tabId, focusTab) {{
        let matched = false;
        tabs.forEach((btn) => {{
          const active = btn.dataset.tab === tabId;
          btn.setAttribute('aria-selected', active ? 'true' : 'false');
          btn.tabIndex = active ? 0 : -1;
          if (active) {{
            matched = true;
            if (focusTab) btn.focus();
          }}
        }});
        panels.forEach((p) => {{
          p.hidden = p.id !== 'panel-' + tabId;
        }});
        if (matched && location.hash !== '#tab-' + tabId) {{
          history.replaceState(null, '', '#tab-' + tabId);
        }}
      }}

      tabs.forEach((btn, idx) => {{
        btn.addEventListener('click', () => activate(btn.dataset.tab, false));
        btn.addEventListener('keydown', (e) => {{
          let next = null;
          if (e.key === 'ArrowRight') next = (idx + 1) % tabs.length;
          else if (e.key === 'ArrowLeft') next = (idx - 1 + tabs.length) % tabs.length;
          else if (e.key === 'Home') next = 0;
          else if (e.key === 'End') next = tabs.length - 1;
          if (next !== null) {{
            e.preventDefault();
            activate(tabs[next].dataset.tab, true);
          }}
        }});
      }});

      document.addEventListener('click', (e) => {{
        const a = e.target.closest('a[data-tab-link]');
        if (a) {{
          e.preventDefault();
          activate(a.dataset.tabLink, false);
          window.scrollTo({{ top: 0, behavior: 'smooth' }});
        }}
      }});

      const toggle = document.getElementById('theme-toggle');
      toggle.addEventListener('click', () => {{
        const root = document.documentElement;
        const cur = root.getAttribute('data-theme');
        const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
        const next = cur ? (cur === 'dark' ? 'light' : 'dark') : (prefersDark ? 'light' : 'dark');
        root.setAttribute('data-theme', next);
      }});

      if (location.hash.startsWith('#tab-')) {{
        const initial = location.hash.slice(5);
        if (tabs.some((b) => b.dataset.tab === initial)) activate(initial, false);
      }}
    }})();
  </script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify VEA SVG diagrams and standalone offline HTML guide")
    parser.add_argument("--check", action="store_true", help="Fail if generated artifacts drift from committed files")
    args = parser.parse_args(argv)

    svgs = generate_all_svgs()
    standalone_html = render_standalone_html(svgs)

    if args.check:
        drifts: list[str] = []
        for name, expected in sorted(svgs.items()):
            p = DIAGRAMS_DIR / name
            if not p.is_file() or p.read_text(encoding="utf-8") != expected:
                drifts.append(str(p.relative_to(REPO_ROOT)))
        if not HTML_OUT.is_file() or HTML_OUT.read_text(encoding="utf-8") != standalone_html:
            drifts.append(str(HTML_OUT.relative_to(REPO_ROOT)))
        if drifts:
            print("DOCS_DRIFT:", ", ".join(drifts), file=sys.stderr)
            return 1
        print(f"DOCS_CHECK=OK ({len(svgs)} SVGs + {HTML_OUT.relative_to(REPO_ROOT)})")
        return 0

    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
    for name, content in sorted(svgs.items()):
        (DIAGRAMS_DIR / name).write_text(content, encoding="utf-8")
    HTML_OUT.write_text(standalone_html, encoding="utf-8")
    print(f"RENDERED {len(svgs)} SVGs + {HTML_OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
