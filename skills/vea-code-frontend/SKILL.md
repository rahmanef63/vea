---
name: vea-code-frontend
description: Implement a responsive website from approved content and component states.
license: MIT
---

# Code Frontend

**Inputs.** Route, approved content, form contract and required states.

1. Inspect the host routing, components and tokens. Reuse existing primitives and bind copy and metadata to one source.

2. Build the semantic reading order first. Add layout constraints, preserve image dimensions and progressively enhance interactive controls.

3. Handle slow, empty and failed requests. Give each form a label, keyboard path and announced outcome. Keep focus stable across updates.

4. Run the project checks. Exercise narrow and wide screens and a failed submission. Report the changed paths and actual verification evidence.

For a raw HTML file start with the document itself. Keep tests outside it. Compare the submitted field names and action with the brief, even if the page looks correct.

**Deliver** the implemented page. Keep originals. List checks run and gaps.

## Regression example

Change the selected example twice while the first response is delayed. The older response must never replace the newer selection. Abort stale requests or compare a monotonically increasing request ID. Test an offline reload, an invalid deep link and a failed clipboard write. Keep a selectable command when copying is unavailable.

## Exercise a stale response

List the component state, event, permitted transition and user-visible result. For overlapping requests associate each result with its initiating selection. Abort obsolete work or ignore it when the selection changes.

**Check the result.** Delay a first response until a second one is visible. Confirm the second selection remains, focus stays meaningful and a failed retry preserves entered data. Test the same action without a mouse.
