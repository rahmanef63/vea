---
name: vea-data-quality
description: Check a dataset for missing rows, duplicate events and inconsistent units before analysis.
license: MIT
---

# Data Quality

**Inputs.** Snapshot, schema, key, row grain, source coverage and allowed missing values.

Use a de-identified copy. Mark unsupported claims.

1. Record row count, source period, time zone and units. Profile missingness separately from zeros and blanks.

2. Group by the intended key. Distinguish duplicate exports from legitimate repeats. Isolate suspect records and keep the original indices.

3. Report before and after totals for each proposed exclusion. If disputed rows change the decision, compute both bounds.

## Worked example

A file has 101 payments but only 100 transaction IDs. Two rows share an ID and differ in status. They may be successive states. Compare timestamps and the status contract before counting revenue.

Distinguish an absent field, an explicit null and a measured zero. Count each before coercion so a valid parse cannot hide data loss.

## Acceptance check

Account for every original row once. Never merge on a display name alone. Return the quality report with evidence.

## Make a validation contract

Record grain, allowed values, unit, null policy and action for each critical column. Report violation counts with denominators. Separate blockers from review flags and link redacted examples to original rows.

For a many-to-one join, require unique, non-null lookup keys. Two payments and two lookup rows for the same key would produce four matches. Block the join and flag both lookup rows.

**Check the result.** Before joining, count unique keys on each side. A many-to-many join can multiply a valid total. Reconcile pre-join and post-join counts and amounts, including unmatched records.
