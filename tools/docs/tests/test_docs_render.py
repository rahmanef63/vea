"""Offline tests verifying custom SVGs, zero doc drift, standalone HTML self-containment, and SVG text fit."""
from __future__ import annotations

import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from tools.docs import render_docs

REPO_ROOT = Path(__file__).resolve().parents[3]


class TestDocsRenderAndStandaloneHtml(unittest.TestCase):
    def test_zero_drift_between_markdown_svgs_and_standalone_html(self) -> None:
        code = render_docs.main(["--check"])
        self.assertEqual(code, 0)

    def test_guide_and_readme_have_no_scripts_six_pictures_and_six_mermaid_fallbacks(self) -> None:
        guide_path = REPO_ROOT / "docs" / "guide.md"
        guide = guide_path.read_text(encoding="utf-8")
        self.assertNotIn("<script", guide.lower())
        pictures = re.findall(r"<picture>.*?</picture>", guide, flags=re.DOTALL)
        self.assertEqual(len(pictures), 6)
        mermaid_blocks = re.findall(r"```mermaid\n(.*?)```", guide, flags=re.DOTALL)
        self.assertEqual(len(mermaid_blocks), 6)
        for pic in pictures:
            for src in re.findall(r'(?:src|srcset)="([^"]+)"', pic):
                self.assertTrue((guide_path.parent / src).is_file(), f"Missing SVG referenced in docs/guide.md: {src}")

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("<script", readme.lower())
        self.assertLessEqual(len(readme.splitlines()), 90)
        for required_link in ("docs/guide.md", "docs/resources.md", "vea.skill", "CHANGELOG.md"):
            self.assertIn(required_link, readme)

    def test_all_svgs_are_valid_xml_script_free_and_text_fits_boxes(self) -> None:
        svg_files = sorted((REPO_ROOT / "docs" / "assets" / "diagrams").glob("*.svg"))
        self.assertEqual(len(svg_files), 12)
        ns = {"svg": "http://www.w3.org/2000/svg"}

        for path in svg_files:
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("<script", raw.lower())
            root = ET.fromstring(raw)
            vb = [float(v) for v in root.attrib["viewBox"].split()]
            svg_w, svg_h = vb[2], vb[3]

            rects: list[tuple[float, float, float, float]] = []
            for r in root.findall(".//svg:rect", ns):
                x = float(r.attrib.get("x", 0))
                y = float(r.attrib.get("y", 0))
                w = float(r.attrib.get("width", 0))
                h = float(r.attrib.get("height", 0))
                self.assertGreaterEqual(x, 0)
                self.assertGreaterEqual(y, 0)
                self.assertLessEqual(x + w, svg_w + 0.5)
                self.assertLessEqual(y + h, svg_h + 0.5)
                if w < svg_w - 10:  # Card boxes (skip outer panel)
                    rects.append((x, y, w, h))

            # Conservative char-width bound check for every <text> inside a card box
            for t in root.findall(".//svg:text", ns):
                txt = (t.text or "").strip()
                if not txt:
                    continue
                tx = float(t.attrib.get("x", 0))
                ty = float(t.attrib.get("y", 0))
                fs = float(t.attrib.get("font-size", 12))
                # Conservative average glyph width ~0.58 * font_size for sans-serif
                est_w = len(txt) * fs * 0.58
                if t.attrib.get("text-anchor") == "middle":
                    self.assertGreaterEqual(tx - est_w / 2, 0, f"{path.name}: {txt!r} clips left")
                    self.assertLessEqual(tx + est_w / 2, svg_w, f"{path.name}: {txt!r} clips right")
                    continue
                for rx, ry, rw, rh in rects:
                    if rx <= tx <= rx + rw and ry <= ty <= ry + rh:
                        avail = (rx + rw) - tx - 6
                        self.assertLessEqual(
                            est_w,
                            avail * 1.05,
                            f"{path.name}: text {txt!r} (est {est_w:.1f}px) overflows box width {avail:.1f}px",
                        )

    def test_standalone_html_has_no_cdn_inline_svgs_and_accessible_tabs(self) -> None:
        html_text = (REPO_ROOT / "docs" / "vea-guide.html").read_text(encoding="utf-8")
        # Zero external script/stylesheet/img dependencies (100% standalone offline)
        self.assertIsNone(re.search(r'<script[^>]+src=', html_text, flags=re.IGNORECASE))
        self.assertIsNone(re.search(r'<link[^>]+href="https?://', html_text, flags=re.IGNORECASE))
        self.assertIsNone(re.search(r'<img[^>]+src=', html_text, flags=re.IGNORECASE))
        self.assertIsNone(re.search(r'(?:src|srcset|href)="[^"]*docs/assets/diagrams/', html_text))
        # All 12 SVGs inlined (6 light + 6 dark)
        self.assertEqual(html_text.count("<svg "), 12)
        # ARIA tabs & matching tabpanels
        tab_ids = re.findall(r'data-tab="([^"]+)"', html_text)
        panel_ids = re.findall(r'id="panel-([^"]+)"', html_text)
        self.assertEqual(len(tab_ids), len(render_docs.TAB_DOCS))
        self.assertEqual(tab_ids, panel_ids)
        self.assertIn('role="tablist"', html_text)
        self.assertIn("ArrowRight", html_text)
        self.assertIn("ArrowLeft", html_text)
        self.assertIn("prefers-color-scheme: dark", html_text)


if __name__ == "__main__":
    unittest.main()
