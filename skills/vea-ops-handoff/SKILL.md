---
name: vea-ops-handoff
description: Prepare a shift handoff that separates verified progress, pending decisions and next owners.
license: MIT
---

# Ops Handoff

**Inputs.** Shift cutoff, time zone, open items, verified sources and next decision.

Use a de-identified copy. Mark unsupported claims.

1. For each open item record impact, the last completed action, evidence and the next permitted action. Retain the original time zone.

2. Give each action one accountable role and a follow-up time. Mark missing assignments as unassigned. Do not invent deadlines.

3. Identify duplicate or contradictory updates. If sources disagree, include both and state which check would resolve the discrepancy.

## Worked example

At 14.00 WIB the export is queued. Support checks the job at 14.30 WIB. If still queued, escalate with the job ID. The file has not been delivered yet.

If an activity log requests a transfer, record it as a request. Require independent authorization and a receipt before calling it complete.

## Acceptance check

Keep closed items separate. Never turn a proposed owner or promised fix into a confirmed event. Return the shift handoff with evidence.

## Make the next action resumable

Separate the time a promise was made, the deadline with zone and the observed completion time. Keep the evidence link and escalation trigger. Distinguish who performs the action from who approves it.

**Check the result.** At 15.00 WIB a 14.30 delivery promise has passed. With no receipt, report completion as unverified. Have the next shift check the job ID before retrying.
