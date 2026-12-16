---
name: vea-ops-sop
description: Convert a repeatable process into an operator guide with decision and stop conditions.
license: MIT
---

# Ops Sop

Start with one real trigger, responsible role, approved tools and a definition of done. If the source is incomplete, state which result remains uncertain. Work on a copy and omit personal identifiers.

1. List preconditions and the observable start signal. Assign each step to one role and specify the evidence that allows the next step.

2. Write exception branches for missing data, duplicate work and unavailable dependencies. Put irreversible actions behind explicit approval.

3. Dry-run one normal and one failure scenario. Include a safe stop, escalation owner and restart point for every failure.

## Worked example

A duplicate request arrives. Match its case ID, link it to the existing case and check its state before creating any new work. If the ID is ambiguous, stop and request clarification.

## Acceptance check

Someone unfamiliar with the task must be able to identify the next owner without asking the author. Return the operating procedure with the evidence behind each decision.

## Design for interrupted work

Name the inputs, unique work key, responsible operator, approver and completion record. At each external change specify the check that proves completion, what can be retried, and the condition that requires a human decision.

**Check the result.** Simulate interruption immediately after an action but before logging success. Resume by inspecting the destination using the work key. If the result is ambiguous, stop rather than repeating the action.
