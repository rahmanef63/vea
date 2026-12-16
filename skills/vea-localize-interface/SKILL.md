---
name: vea-localize-interface
description: Localize interface copy while preserving placeholders, quantities and interaction meaning.
license: MIT
---

# Localize Interface

Start with a keyed source string table, target locale, terminology and screenshots if available. If the source is incomplete, state which result remains uncertain. Work on a copy and omit personal identifiers.

1. Identify the action behind each key. Lock variables, markup, names, units and plural branches. Request context for ambiguous verbs.

2. Translate by intent and register. Use locale-aware numbers and dates only when the underlying value is clear. Keep action labels short and unambiguous.

3. Compare the placeholder multiset per key. Check empty, one and many states. Render the longest translation before shortening it.

## Worked example

For Indonesian, “Save {count} items” can become “Simpan {count} item”. Preserve the count variable exactly. An action that publishes immediately needs a different verb from saving a draft.

## Acceptance check

List missing keys and unresolved context. Reject a translation that changes who can see the result. Return the localized string table with the evidence behind each decision.

## Protect the string contract

Compare keys and placeholder counts by branch, including format specifiers. Keep variable escaping consistent with the host. Test plural and fallback behavior with representative locale values. Report unresolved keys separately from intentionally shared brand terms.

**Check the result.** Pseudo-expand the longest button label and test wrapping and focus. Substitute sample values containing punctuation. A translated label that silently truncates the amount or changes publication scope must block handoff.
