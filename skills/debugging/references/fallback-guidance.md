# Debugging — Fallback Checklist (Any Model)

Use this short checklist when no model-specific profile matches or before a model-specific mistake is observed.

- Quote the decisive error line, exact command/input, and whether it reproduces.
- Trace the bad value to its origin; do not stop at the visible symptom.
- Compare with a nearby working path and list concrete differences.
- State one hypothesis plus the probe that would refute it; change one variable at a time.
- Write the failing regression test before the minimal root-cause fix.
- If reproduction is missing, mark the cause unverified and gather evidence instead of guessing.
- After three failed fixes, stop and question the architecture.
- Verify by running the regression test and nearby tests; report exact commands run.
