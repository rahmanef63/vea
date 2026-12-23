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

For standalone HTML, return the raw document with tests kept separate. If available, run `vea validate FILE --format html` for structure only. For forms, intercept a synthetic submission locally and compare its method, destination and field names with the brief.

**Deliver** the implemented page. Keep originals. List checks run and gaps.

## Regression example

Test an offline reload, an invalid deep link and a failed clipboard write. Keep a selectable command when copying is unavailable.

## Exercise a stale response

List the component state, event, permitted transition and user-visible result. Number requests per control. Only the latest may update data, errors or loading state, even if the user selects A, then B, then A again.

**Check the result.** Delay a first response until a second one is visible. Confirm the second selection remains, focus stays meaningful and a failed retry preserves entered data. Test the same action without a mouse.
