---
name: vea-design-tokens
description: Consolidate visual roles, type scales and component states into reusable design tokens.
license: MIT
---

# Design Tokens

**Inputs.** Source styles, example screens, themes, semantic roles and state pairs.

Use a de-identified copy. Mark unsupported claims.

1. Inventory repeated values. Group by purpose before merging numbers. Map semantic roles such as surface, ink, action and focus to base values.

2. Choose one type hierarchy and spacing progression from actual content. Document exceptions such as hairlines and minimum tap targets.

3. Test a button, dense list and form in every theme. Check computed colors for ordinary text, secondary labels, error and focus. Keep controls distinct without relying on hue.

## Worked example

Two links and a submit button share a blue today. Keep link ink and action fill separate so a dark theme can lighten the link without erasing the button label.

For a theme override provide a before-and-after mapping with one component per role. Reject circular aliases even when the export parses.

## Acceptance check

Trace each component to a role. Remove duplicated raw values only after verifying both themes. Return the token map with evidence.

## Test role changes

Trace a real component from raw value through semantic role to state. Use a small matrix covering default, hover, keyboard focus, selected and disabled in each theme. Record exceptions with the affected component and reason.

**Check the result.** Swap one semantic role in a local preview. If a focus change also changes unrelated dividers, split the aliases. Verify computed foreground and background pairs in context.
