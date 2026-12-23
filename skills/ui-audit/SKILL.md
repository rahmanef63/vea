---
name: ui-audit
description: Use when auditing a web interface's implementation quality across accessibility, performance, theming, responsive design, and implementation integrity, producing a scored read-only report with severity-ranked evidence and no code fixes. Skip for native-only apps without web artifacts, pure visual taste critique, or when no implementation or verifiable artifact is available.
license: MIT
metadata:
  author: "rahmanef"
  version: "0.1.0-experimental.1"
  channel: "experimental"
  status: "experimental-adapted"
  field: "ui-audit"
---

# UI Audit

**Inputs.** Page, target action, viewport and input method.

## Goal

Produce a measurable, read-only technical audit of a web interface with comparable 0-4 dimension scores and verified, prioritized findings.

## Inputs & Scope

- Use with source files, rendered UI, or committed visual/regression artifacts of a web interface.
- Scope is web UI only; native-only platforms are out of scope unless web artifacts are supplied.
- Read-only: document issues, do not edit code or run destructive actions.

## Procedure

1. **Establish evidence.** Identify the target, how it runs or which static/screenshot artifacts exist, and what cannot be verified. Separate deterministic findings from visual judgment.
2. **Score five dimensions 0-4.** Cite the worst verified impact in each dimension. Give 0 for a blocked primary task, 1 for a major disruption, 2 for repeated minor failures, 3 for one minor failure and 4 when all scoped checks pass. If evidence cannot support a score, return `cannot_audit` and name the missing check.
   - Accessibility: contrast, keyboard/focus, roles/labels/states, semantics, alt text, forms, motion sensitivity.
   - Performance: layout thrashing, expensive animation/filter/blur, asset loading, bundle/render cost.
   - Theming: token use, hard-coded colors, dark-mode correctness, theme updates.
   - Responsive design: fixed widths/overflow, touch targets, text scaling, breakpoints, touch gestures; check RTL only on pages declaring RTL.
   - Implementation integrity: repeated drift, interchangeable/decorative shortcuts, misleading content, consistency with the product system.
3. **Verify each finding in context.** Cite location, category, impact, applicable standard, concrete recommendation, and whether it was directly verified. Call out false positives you checked.
4. **Compute the report.** Total = sum of five scores (0-20) with the matching rating band: 18-20 excellent, 14-17 good, 10-13 acceptable, 6-9 poor, 0-5 critical. Tag findings P0 blocking, P1 major, P2 minor, P3 polish.
5. **Include positives and gaps.** Lead with any P0 even if the total rates well. State what passed and what remains unverified.

## Verification

- All five integer scores exist, total matches their sum, and rating band matches the total.
- Every finding has severity, location, category, impact, and recommendation, and was checked against evidence.
- Read-only status and unverified aspects are stated; P3 count stays small.

## Stop / Abstain

- Return `cannot_audit` when no web implementation/artifact exists, the target is native-only, or evidence is insufficient to score.
- Do not fabricate scores, screenshots, rendered behavior, or detector results.
- Do not modify files or trigger fixes as part of the audit.

## Failure Checks

- A screenshot can show clipping. It cannot establish keyboard reachability or load time.

## Test beyond the happy path

Record viewport, theme, input method, route and build alongside each finding. Start at the first meaningful action. Follow it through empty, loading, error and recovery states. Compare computed styles and keyboard behavior with the screenshot before assigning severity.

For a modal opened from a table row, record which control receives focus on open and on dismissal. Distinguish keyboard observations from code inspection.

**Check the result.** A clipped drawer can leave document width unchanged. Tab through its last control and inspect the focused element bounds. Report unobserved states separately from failed checks.
