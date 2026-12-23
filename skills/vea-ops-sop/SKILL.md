---
name: vea-ops-sop
description: Convert a repeatable process into an operator guide with decision and stop conditions.
license: MIT
---

# Ops SOP

**Inputs.** Trigger, operator, preconditions, approved tools, recovery point and completion test.

Use a de-identified copy. Mark unsupported claims.

1. List preconditions and the observable start signal. Assign each step to one role and specify the evidence that allows the next step.

2. Write exception branches for missing data, duplicate work and unavailable dependencies. Put irreversible actions behind explicit approval.

3. Dry-run one normal and one failure scenario. Include a safe stop, escalation owner and restart point for every failure.

## Worked example

A duplicate request arrives. Match its case ID, link it to the existing case and check its state before creating any new work. If the ID is ambiguous, stop and request clarification.

Give one normal and one stop example. When the last receipt is missing, check the current state before repeating a side effect.

## Acceptance check

Someone unfamiliar with the task must be able to identify the next owner without asking the author. Return the operating procedure with evidence.

## Design for interrupted work

Bind the work key to the approved input and destination revision. Resume by inspecting the destination using the work key. Reuse an exact receipt. Stop on partial or uncertain results. If nothing landed, recheck the revision and approval before retrying.

**Check the result.** Simulate a retry with the same key and a changed amount. Reject the mismatch even when a receipt exists. A stale preview requires a fresh comparison before approval.
