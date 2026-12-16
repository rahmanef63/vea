---
name: vea-data-funnel
description: Find where users leave a multi-step journey with consistent cohorts and time windows.
license: MIT
---

# Data Funnel

Start with ordered event definitions, one identity key and an observation window. If the source is incomplete, state which result remains uncertain. Work on a copy and omit personal identifiers.

1. Define entry once per person. Count later events only if they follow the prior step inside the same window. Exclude immature cohorts explicitly.

2. Show entrant count, eligible denominator, step rate and cumulative rate. Use undefined for a zero denominator.

3. Compare like-for-like segments. Rank losses by absolute people and rate change. State one plausible instrumentation error to test first.

## Worked example

Of 120 entries, 72 start checkout and 36 finish. Completion is 50% of starters and 30% of entries. The larger absolute loss is the first step, with 48 people.

## Acceptance check

Counts in a closed funnel must never increase between steps. Report changed tracking separately from user behavior. Return the funnel comparison with the evidence behind each decision.

## Reconcile cohort loss

Construct one ordered path per eligible identity. Select the earliest valid event for each next step after its predecessor. State how repeated sessions, simultaneous events, late arrivals and incomplete windows are treated.

**Check the result.** For each step show eligible, advanced, exited and pending. Reconcile the four counts before rounding any rate. Split acquisition sources before blaming a page when the traffic mix changed.
