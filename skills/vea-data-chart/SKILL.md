---
name: vea-data-chart
description: Choose a chart that explains one decision and provide an accessible data table.
license: MIT
---

# Data Chart

**Inputs.** Checked table, decision, comparison, units, coverage and audience.

Use a de-identified copy. Mark unsupported claims.

1. Use aligned bars for magnitudes, lines for ordered time and a dot plot for differences. Keep units comparable. Avoid mixing totals and rates on one scale.

2. Label units and denominators. Anchor bars at zero and preserve missing intervals. Use a second cue besides color for each distinction.

3. Write an observation in the title and a caveat below it. Include the plotted table and a one-sentence text equivalent.

## Worked example

Plot 120 entries, 72 checkouts and 36 orders on one zero-based axis. Annotate 30% overall conversion separately so the annotation cannot be mistaken for a fourth count.

For two rates with unequal bases, show each base beside its value. Recompute the combined rate from counts before labeling a total.

## Acceptance check

Compare each rendered mark with the source. Check the longest label and monochrome rendering. Return the annotated chart with evidence.

## Check the encoding

Name the comparison. Map channels to fields, scales, units and missing-value rules. Keep raw values in an accessible table. Check both extremes and one missing value against the chart.

For horizontal bars in equal-width panels, use one scale spanning both datasets. If the maxima are 10 and 100, bars for 10 must match in length.

**Check the result.** For a monthly series that skips April, draw a gap and mark coverage. A zero-height mark would assert a measurement. For side-by-side bars, check that both use the same baseline.
