# UI Audit — Fallback Checklist (Any Model)

Use this short checklist when no model-specific profile matches or before a model-specific mistake is observed.

- Audit web UI only; return `cannot_audit` for native-only targets or missing artifacts.
- Score Accessibility, Performance, Theming, Responsive Design, and Implementation Integrity each 0-4; total must equal the sum (0-20) and match its rating band.
- Tag findings P0-P3 with location, category, impact, standard, recommendation, and verified flag.
- Keep deterministic evidence separate from visual judgment; verify findings instead of assuming.
- Include positive findings and explicitly list what could not be verified (browser, touch, device).
- Stay read-only; do not edit code, run fixes, or claim checks that did not run.
