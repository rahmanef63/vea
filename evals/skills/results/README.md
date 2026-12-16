# Adapted Skills Benchmark Results (2026-12-16)

Sanitized results for the five adapted experimental skills. No secrets, private paths, or real user data are stored here; all prompts/tasks are synthetic.

- `derivation-2026-12-16.json` — bounded live discovery pass (`core_skill` arm, 2 repetitions, derivation split) used only to count repeated failures by exact model + case before writing optional guidance profiles.
- `derivation-requirements-2026-12-16.json` — targeted confirmation rerun (4 repetitions each model) for `REQ-01` after single occurrences in the first pass; no failure repeated to threshold, so production model-specific profiles remain empty.
- `heldout-2026-12-16.json` — bounded live three-arm validation (`no_skill`, `core_skill`, `adapted_guidance`) on held-out frozen tasks, with task-specific checks on actual model output.
- `live-watch-2026-12-16.json` — safe live read-only watcher check of the five adapted upstream sources and default `weekly --field memory --dry-run` check.

Reproduce deterministic offline checks with `python3 -m tools.eval.skill_benchmark --mode deterministic`. Live runs require the previously approved existing CLI runtimes (`ollama-cloud/deepseek-v4.1-flash:1214` via `opencode` and exact `gemini-4-neon` via `agy` print mode), no delegation, no new providers, and are bounded by `--max-calls`.
