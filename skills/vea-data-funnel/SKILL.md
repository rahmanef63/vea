---
name: vea-data-funnel
description: Find where users leave a multi-step journey with consistent cohorts and time windows.
license: MIT
---

# Data Funnel

**Inputs.** Ordered events, identity key, eligibility rule, window and output fields.

Use a de-identified copy. Mark unsupported claims.

1. Define entry once per person. Count later events only if they follow the prior step inside the same window. Exclude immature cohorts explicitly.

2. Show entrant count, eligible denominator, step rate and cumulative rate. Treat a rate with no eligible users as undefined.

3. Compare like-for-like segments. Rank losses by absolute people and rate change. State one plausible instrumentation error to test first.

## Worked example

Of 120 entries, 72 start checkout and 36 finish. Completion is 50% of starters and 30% of entries. The larger absolute loss is the first step, with 48 people.

Exclude a conversion with no prior entry. With zero eligible users, use the agreed missing-value representation, such as JSON null when allowed. Zero percent means a measured rate.

## Acceptance check

Counts in a closed funnel must never increase between steps. Report changed tracking separately from user behavior. Return the funnel comparison with evidence.

## Reconcile cohort loss

Construct one ordered path per eligible identity. Select the earliest valid event for each next step after its predecessor. State how repeated sessions, simultaneous events, late arrivals and incomplete windows are treated.

**Check the result.** For each step show eligible, advanced, exited and pending. Reconcile the four counts before rounding any rate. Split acquisition sources before blaming a page when the traffic mix changed.
