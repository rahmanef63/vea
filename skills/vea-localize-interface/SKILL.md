---
name: vea-localize-interface
description: Localize interface copy while preserving placeholders, quantities and interaction meaning.
license: MIT
---

# Localize Interface

**Inputs.** Locale, keyed strings, terms, protected placeholders and adjacent UI.

Use a de-identified copy. Mark unsupported claims.

1. Identify the action behind each key. Lock variables, markup, names, units and plural branches. Request context for ambiguous verbs.

2. Translate by intent and register. Use locale-aware numbers and dates only when the underlying value is clear. Keep action labels short and unambiguous.

3. Compare the placeholder multiset per key. Check empty, one and many states. Render the longest translation before shortening it.

## Worked example

For Indonesian, “Save {count} items” can become “Simpan {count} item”. Preserve the count variable exactly. An action that publishes immediately needs a different verb from saving a draft.

Use a translated pair to set tone. Allow variables to move while preserving their names and counts.

## Acceptance check

List missing keys and unresolved context. Reject a translation that changes who can see the result. Return the localized string table with evidence.

## Protect the string contract

Compare placeholders, format specifiers and escaping per branch. Exercise the host’s plural rules. Interpolate `0`, `false` and an empty string separately, then omit the variable. Check that valid values survive and record how missing input is handled. Separate unresolved keys from shared brand terms.

**Check the result.** Pseudo-expand the longest button label and test wrapping and focus. Substitute sample values containing punctuation. A translated label that silently truncates the amount or changes publication scope must block handoff.
