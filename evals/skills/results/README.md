# Adapted Skills Benchmark Results (2026-12-16)

Sanitized results for the five adapted experimental skills. No secrets, private paths, or real user data are stored here; all prompts/tasks are synthetic.

- `derivation-2026-12-16.json` — bounded live discovery pass (`core_skill` arm, 2 repetitions, derivation split) used only to count repeated failures by exact model + case before writing optional guidance profiles.
- `derivation-requirements-2026-12-16.json` — targeted confirmation rerun (4 repetitions each model) for `REQ-01` after single occurrences in the first pass; no failure repeated to threshold, so production model-specific profiles remain empty.
- `heldout-2026-12-16.json` — bounded live three-arm validation (`no_skill`, `core_skill`, `adapted_guidance`) on held-out frozen tasks, with task-specific checks on actual model output.
- `live-watch-2026-12-16.json` — safe live read-only watcher check of the five adapted upstream sources and default `weekly --field memory --dry-run` check (5/5 unchanged; Graphify monitored on `v8` matching audited pinned revision).
- `concise-v2-derivation-2026-12-16.json` — DeepSeek 1214 only, frozen v2 safe-removal derivation: 1 fresh case × 3 core calls; rescored offline after a consent-field synonym false-negative review (zero extra model calls).
- `concise-v2-validation-2026-12-16.json` — DeepSeek 1214 only, frozen v2 validation: 2 different fresh cases × 2 reps × 3 arms = 12 calls (core 0/4, core+fallback 0/4, core+fallback+candidate 4/4 after offline rescore; total v2 calls 15, no Neon). Candidate guidance was passed directly for the candidate arm before catalog wiring; the exact-model profile was wired into `registry/router.json` only after validation passed. The historical 4/4 candidate result used the pre-revision profile wording (SHA-256 `40cf80ac...`) and does **not** establish the later revised shipped profile wording; no additional model calls or new model benchmark were run after the review revision.

Reproduce deterministic offline checks with `python3 -m tools.eval.skill_benchmark --mode deterministic`. Live runs require the previously approved existing CLI runtimes (`ollama-cloud/deepseek-v4.1-flash:1214` via `opencode` and exact `gemini-4-neon` via `agy` print mode), no delegation, no new providers, and are bounded by `--max-calls`.
