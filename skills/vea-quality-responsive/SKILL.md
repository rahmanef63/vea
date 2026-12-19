---
name: vea-quality-responsive
description: Test a real interface across viewport, zoom, keyboard, touch and long-content states.
license: MIT
---

# Quality Responsive

**Inputs.** Runnable page, key journey and states, widths, zoom, long content and input devices.

Use a de-identified copy. Mark unsupported claims.

1. Run the same task at narrow phone, tablet and desktop widths. Inspect actual document width, clipped labels, focus rings and sticky regions. Include a 320 CSS pixel view.

2. Use only keyboard to enter, operate and leave each control. Test pointer targets, reduced motion and text enlargement. Capture both the failing width and a nearby passing width.

3. Force empty, failed and retry states. Log the action, observed behavior, expected behavior and reproduction steps. Distinguish emulation from real-device tests.

## Worked example

An inspector below a long list updates offscreen on tap. Reproduce at 375 pixels, move its detail beside the selected row and verify that dismissing it returns focus to the row.

Record viewport, action, visible result and evidence together. At high zoom verify a long label still leaves its submit action reachable without a pointer.

## Acceptance check

Report untested states explicitly. A screenshot alone cannot prove keyboard support. Return the viewport test log with evidence.

## Reproduce the exact breakpoint

Record the first broken width, closest working width, font scale, theme and focused control. Test long strings and error messages. Compare the bounding box and visible intersection of the last interactive item with the usable viewport.

**Check the result.** A fixed footer can hide the primary action without triggering overflow. Scroll by keyboard, open the software keyboard when available and confirm the focused control and recovery action remain reachable.
