---
name: vea-support-triage
description: Classify a support ticket by user impact and route it to the right owner.
license: MIT
---

# Support Triage

Start with the redacted report, observed symptoms and available support policy. If the source is incomplete, state which result remains uncertain. Work on a copy and omit personal identifiers.

1. Separate the customer goal, expected result and actual result. Mark unknown scope and distinguish a single report from a confirmed outage.

2. Check duplicates and available workarounds. Use the supplied severity policy. Otherwise report scope, urgency and reversibility without inventing a service level.

3. Ask only for the smallest non-sensitive observation that would change the next step. Name a proposed owner and why.

## Worked example

A user sees “Preparing export” after ten minutes. Ask for the job reference and approximate start time. Avoid asking for their entire spreadsheet or a password.

## Acceptance check

Escalate suspected broad impact for verification. Keep internal hypotheses out of the customer reply. Return the ticket brief with the evidence behind each decision.

## Distinguish tickets from incidents

Group reports by incident key, affected operation and time window. Count distinct users, jobs and reports separately. Attach reproduction steps, first occurrence, workaround and business impact to the escalation. Use only approved severity criteria.

**Check the result.** If two reports share one job ID, link the cases and keep the unique affected-job count at one. Do not merge separate customer histories. Ask for a redacted reference if matching is uncertain.
