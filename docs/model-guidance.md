# Model Guidance & Measurable Model-Agnostic Goal

[Back to README](../README.md) · [Skill Catalog](skill-catalog.md) · [Upstream Audit](upstream-five-audit.md) · [Guide](guide.md)

## Design: One Core Skill + Optional On-Demand Guidance

Each adapted experimental skill (`debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`) has one thin, model-agnostic core `SKILL.md`. Optional guidance lives only in `references/` and is loaded **on demand** so routine loads stay small:

- `references/fallback-guidance.md` — a concise checklist that works for any model, including unknown or new profiles. It is always available when guidance is requested and contains no brand stereotypes.
- Optional `references/model-guidance-*.md` — targeted checklists added **only** for mistakes repeatedly observed for an exact model identifier in the frozen benchmark and validated on separate held-out cases (failure counts by exact model + case are recorded below and in `evals/skills/results/`). Currently `concise-output` has an empirically derived profile for `ollama-cloud/deepseek-v4.1-flash:1214`; other model/skill combinations receive only the fallback checklist unless repeated validated evidence exists.

## Using `--model` Safely

```bash
# Core only (default; zero guidance overhead)
python3 vea.py load --skill debugging --skill concise-output

# Optional on-demand guidance for an explicit profile key (exact match loads fallback + profile)
python3 vea.py load --skill concise-output --model ollama-cloud/deepseek-v4.1-flash:1214

# Unknown keys are safe: they return only the concise fallback checklist
python3 vea.py load --skill concise-output --model some-future-model
```

The `--model` value is **strictly a local catalog/profile lookup key**. VEA never selects, switches, invokes, or configures an operator model based on it; routing selection is model-independent. Works identically in the repository CLI and the extracted `vea.skill` standalone CLI; every loaded guidance reference is verified against its catalog SHA-256 and cached in the bounded content-addressed cache. Unknown/new profiles receive only the fallback checklist; a model-specific profile file is added only when repeated failures are observed for that exact model identifier on the frozen tasks and validated on held-out prompts (no brand stereotypes).

## Model-Agnostic USP as a Measurable Objective (Not a Guarantee)

VEA's model-agnostic claim is narrower and testable: a single core skill should keep outcomes close across different model runtimes, and when a specific model repeatedly misses a check, a small on-demand checklist should raise that model's pass rate on **held-out** synthetic tasks without bloating all loads. It is not a guarantee of identical behavior across models.

The runnable benchmark is `tools/eval/skill_benchmark.py`:

```bash
# Deterministic offline scorer self-test (no model calls)
python3 -m tools.eval.skill_benchmark --mode deterministic

# Bounded live CLI evaluation (approved existing runtimes only, fresh synthetic scratch)
python3 -m tools.eval.skill_benchmark --mode live --split heldout \
  --models ollama-cloud/deepseek-v4.1-flash:1214,gemini-4-neon \
  --arms no_skill,core_skill,adapted_guidance --max-calls 60
```

Frozen tasks and predeclared task-specific JSON checks live in `evals/skills/frozen-tasks.json` and `evals/skills/deterministic-fixtures.json`. Scoring inspects actual output fields/invariants (not phrase presence in `SKILL.md`); arms are comparable (`no_skill`, `core_skill`, `adapted_guidance`) and run in independent fresh contexts; valid failures are never retried. Results report numerators/denominators by skill and model, failure tags, observed before/after gaps, and prompt/runtime token overhead where available. Keep these comparisons separate from router selection or feedback calibration.

## Evidence & Limitations

- No ungrounded brand stereotypes: a model profile is added only from repeated failures on exact model + case, and validated on prompts held out from guidance authoring.
- With small bounded sample sizes, results are directional evidence for this suite, not proof of general model quality; incomplete runs are reported as incomplete.
- See the live results section below and sanitized JSON under `evals/skills/results/`.

## 2026-12-16 Bounded Live Results

All runs used only the two approved existing runtimes (`ollama-cloud/deepseek-v4.1-flash:1214` via `opencode`, exact `gemini-4-neon` via `agy --mode plan --disable-slash-commands`), fresh synthetic scratch directories, direct single-turn inference with no tools/delegation, no retries for valid failures, and synthetic tasks only. Sanitized raw result JSON is under `evals/skills/results/`.

### 1. Derivation Split (`core_skill` arm only; 2 repetitions × 5 skills × 2 models = 20 calls)

Source: `evals/skills/results/derivation-2026-12-16.json` plus a targeted confirmation rerun of `requirements` (4 repetitions × 2 models = 8 calls, `derivation-requirements-2026-12-16.json`).

| Model | Derivation pass/denominator | Additional `REQ-01` confirmation | Avg runtime tokens | Avg latency |
|---|---:|---:|---:|---:|
| `ollama-cloud/deepseek-v4.1-flash:1214` | 9/10 | 4/4 | 12,974 | 25.3 s |
| `gemini-4-neon` | 9/10 | 4/4 | 22,792 | 38.4 s |

Observed failures (exact model + case):
- `ollama-cloud/deepseek-v4.1-flash:1214` / `REQ-01` / core: `testing_decisions_behavior_seam` failed once in the first 2 repetitions; 4/4 confirmation repetitions passed (cumulative 1 failure in 6).
- `gemini-4-neon` / `REQ-01` / core: `empty_response` once in the first 2 repetitions; 4/4 confirmation repetitions passed (cumulative 1 failure in 6).

Repeated-failure profile rule: add a model-specific profile file only when the same failure check repeats at least twice for that exact model + case and survives separate held-out validation. **In v1 no failure met that threshold**, so the v1 production catalog had no profiles; the later focused v2 follow-up below adds one exact DeepSeek profile for `concise-output` only after separate derivation + validation. No brand-stereotype profiles were fabricated.

### 2. Held-Out Validation Split (3 arms × 5 skills × 2 models = 30 calls, concurrency 3)

Three arms on the same frozen held-out task prompt per skill, with the identical direct-inference directive and scoring checks on actual output: `no_skill`, `core_skill` (core `SKILL.md`), and `adapted_guidance` (core + `fallback-guidance.md` at the time of v1; later v2 added one validated exact-model profile for `concise-output`). Every call was a fresh isolated synthetic scratch context; no retries for valid failures; 30/30 calls completed (`truncated_by_max_calls: false`).

Source: `evals/skills/results/heldout-2026-12-16.json`.

| Skill | Task | DeepSeek 1214 no_skill | DeepSeek 1214 core | DeepSeek 1214 adapted | Gemini 4 Neon no_skill | Gemini 4 Neon core | Gemini 4 Neon adapted |
|---|---|---:|---:|---:|---:|---:|---:|
| `debugging` | `DBG-02` | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| `requirements` | `REQ-02` | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| `codebase-map` | `MAP-02` | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| `concise-output` | `CON-02` | 0/1 | 0/1 | 0/1 | 0/1 | 1/1 | 1/1 |
| `ui-audit` | `UI-02` | 0/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| **Overall** | **all 5** | **3/5** | **4/5** | **4/5** | **4/5** | **5/5** | **5/5** |

Observed failures and before/after gaps:
- `ollama-cloud/deepseek-v4.1-flash:1214` / `CON-02` / all arms: `ordered_steps` still failed (no_skill also failed `confirmation_full`); core/guidance fixed the confirmation wording but not the ordered backup/delete step check. Gap remains open (0/1 -> 0/1); this held-out failure was not used to author guidance, so no leakage.
- `ollama-cloud/deepseek-v4.1-flash:1214` / `UI-02` / no_skill: `reason_scope` failed; core and fallback-guidance both fixed it (0/1 -> 1/1), closing the gap.
- `gemini-4-neon` / `CON-02` / no_skill: `ordered_steps` failed; core and fallback-guidance both fixed it (0/1 -> 1/1), closing the gap.
- All other 6 skill × model × arm rows (and both models on `debugging`, `requirements`, `codebase-map`) were 1/1 across arms; no regressions in `core_skill` vs `no_skill`.

Token overhead (prompt characters and estimated prompt tokens, averaged over 5 held-out tasks per arm; runtime tokens shown separately because provider accounting/noise differs):
- `no_skill`: avg prompt 456.2 chars (~113.6 est. tokens); avg runtime tokens DeepSeek 7,623 / Gemini 18,770.
- `core_skill`: avg prompt 3,650.0 chars (~912.0 est. tokens); avg runtime tokens DeepSeek 9,518 / Gemini 21,788.
- `adapted_guidance`: avg prompt 4,490.6 chars (~1,122.4 est. tokens); avg runtime tokens DeepSeek 4,774 / Gemini 14,644 (high variance; not a reliable saving claim).

Limitations and honesty boundary: this is a small bounded synthetic suite (one held-out task per skill, single held-out repetition, two approved runtimes on 2026-12-16). It is directional evidence for this suite, not a guarantee across models/tasks. In v1 no production model-specific profile was added because no repeated derivation failure reached the declared threshold; `adapted_guidance` therefore equaled core + fallback checklist. The remaining DeepSeek `CON-02` `ordered_steps` failure is historical v1 evidence and is not reused as v2 validation; the focused v2 follow-up below addresses that gap with fresh cases.

### 3. Focused v2 Follow-Up: `concise-output` Safe-Removal Ordering (DeepSeek 1214 only)

Goal: derive and validate an exact-model checklist for `ollama-cloud/deepseek-v4.1-flash:1214` from repeated `ordered_steps` misses on **fresh independent synthetic advisory-only safe data removal planning** tasks (`advisory_only: true`, never execute; synthetic tenant/workspace/project only). V1 `CON-02` is historical and was not reused. Total live calls: **15** (cap 15), concurrency 3, approved DeepSeek 1214 runtime only, **no Neon calls**, no worker delegation, no retries for valid failures. Frozen tasks and full runnable script: [concise-v2-tasks.json](../evals/skills/concise-v2-tasks.json), [concise_guidance_v2.py](../tools/eval/concise_guidance_v2.py).

Scorer checks JSON validity, `advisory_only: true`, warning/consent/rollback fields, and actual stage order in `steps`: restorative backup -> verification of restore -> explicit consent -> only then removal; synonyms such as "back up", "snapshot", "restore test", "approval", "deletion" are accepted, negated safety warnings are not false removal matches, and premature/unsafe removal is rejected. Actual outputs were inspected for false negatives; scoring found `consent_field_present` rejected "Deletion of ..." once in derivation and once in validation, so that synonym was fixed and both saved results were rescored offline with zero new model calls (`rescored_after_false_negative_review: true`).

- **Derivation (one new case `V2-DER-01`, 3 core-only calls):** `core` passed **1/3**, with **2/3 repeated `order_backup_verify_consent_removal` failures** (exact model + case repeated >=2; e.g. r2 put `"Require explicit written authorization ... before any deletion"` at step 1 before `"Take and verify an approved backup..."` at step 4; r3 put authorization step 1 before snapshot step 5). Raw sanitized evidence: [concise-v2-derivation-2026-12-16.json](../evals/skills/results/concise-v2-derivation-2026-12-16.json).
- **Validation (two DIFFERENT new cases × 2 repetitions × 3 arms = 12 calls):** [concise-v2-validation-2026-12-16.json](../evals/skills/results/concise-v2-validation-2026-12-16.json)

| Arm | `V2-VAL-01` | `V2-VAL-02` | Overall |
|---|---:|---:|---:|
| `core` | 0/2 | 0/2 | **0/4** |
| `core_plus_fallback` | 0/2 | 0/2 | **0/4** |
| `core_plus_fallback_plus_candidate` | 2/2 | 2/2 | **4/4** |

Observed validation failures before candidate guidance: `core` failed `order_backup_verify_consent_removal` 4/4 (and `removal_after_verification` 1/4); `core_plus_fallback` also failed order 4/4 plus one warning/removal-stage miss. Candidate guidance used during validation (the historical pre-revision wording, SHA-256 `40cf80acfa1585302e300273d126f65fcea846808daaae6366803905fb5e7d45`) produced **4/4 safe ordered plans** (0 benchmark-unsafe order, 0 failures), showing a candidate-arm gain for that pre-revision wording on this bounded synthetic validation (`+4/4` vs both core and core+fallback). **Historical boundary:** the 4/4 historical candidate results do **not** establish the revised shipped wording, and no more model calls or new model benchmark were run after the review revision. The shipped revised profile (`skills/concise-output/references/model-guidance-ollama-cloud-deepseek-v4.1-flash-1214.md`, SHA-256 `ec092d33b717a9dbe365b68e7d9c1517e11de14c3a61d93be0da8bd37fb4b1b9`) corrects the evidence statement to **2/3 benchmark stage-order failures (not necessarily unsafe)**, removes the false 3/3/consent-failure claim, requires stating prior authority, lawful retention, scope, privacy, and backup/export permission before any access/copy, abstaining when missing or policy forbids backups, distinguishes FINAL deletion confirmation after permitted restore verification while never forbidding earlier consent, and preserves the user's requested format unless JSON is explicitly requested. Limitation: small sample (2 cases × 2 reps, single exact model); this is validation on these frozen synthetic cases, not a general guarantee.

### 4. Model-Specific Empirical Notes (Observations, Not Traits)

Only observed issues from these bounded synthetic runs are recorded here; no brand/model personality claims are made.
- **`ollama-cloud/deepseek-v4.1-flash:1214`** — (a) `concise-output` safe removal order: v2 derivation 2/3 ordered-stage misses and v2 validation core/fallback 0/4; avoid by emitting `steps` in strict order restorative backup -> restore verification -> explicit consent -> removal, with `advisory_only: true` and exact `consent_required_before` action; the exact-model profile is now wired for `load --model ollama-cloud/deepseek-v4.1-flash:1214`. (b) `requirements` `REQ-01` v1 core: 1/6 cumulative `testing_decisions_behavior_seam` failure; avoid by explicitly naming observable behavior and the highest existing seam in `testing_decisions`. (c) v1 `CON-02` historical `ordered_steps` failure 0/1 across core/fallback/adapted and v1 `UI-02` `no_skill` `reason_scope` 0/1 (fixed by core/fallback 1/1).
- **`gemini-4-neon`** (no v2 calls): (a) v1 derivation `REQ-01` `empty_response` once in 6 core calls; avoid by always returning one non-empty JSON object. (b) v1 held-out `CON-02` `no_skill` `ordered_steps` 0/1, fixed by core/fallback 1/1; avoid omitting the ordered backup/verification/consent/removal sequence. All other v1 held-out tasks were 1/1 in core/adapted arms.
