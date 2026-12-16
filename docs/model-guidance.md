# Model Guidance & Measurable Model-Agnostic Goal

[Back to README](../README.md) · [Skill Catalog](skill-catalog.md) · [Upstream Audit](upstream-five-audit.md) · [Guide](guide.md)

## Design: One Core Skill + Optional On-Demand Guidance

Each adapted experimental skill (`debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`) has one thin, model-agnostic core `SKILL.md`. Optional guidance lives only in `references/` and is loaded **on demand** so routine loads stay small:

- `references/fallback-guidance.md` — a concise checklist that works for any model, including unknown or new profiles. It is always available when guidance is requested and contains no brand stereotypes.
- Optional `references/model-guidance-*.md` — targeted checklists added **only** for mistakes repeatedly observed for an exact model identifier in the frozen benchmark (failure counts by exact model + case are recorded in [docs/model-guidance.md](model-guidance.md) results and `evals/skills/results/`). If a model has no repeated observed mistake, only the fallback checklist applies.

## Using `--model` Safely

```bash
# Core only (default; zero guidance overhead)
python3 vea.py load --skill debugging --skill concise-output

# Optional on-demand guidance for an explicit profile key
python3 vea.py load --skill debugging --model ollama-cloud/deepseek-v4.1-flash:1214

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

Repeated-failure profile rule: add a model-specific profile file only when the same failure check repeats at least twice for that exact model + case. **No failure met that threshold**, so production catalog `model_guidance.profiles` remains empty (no brand-stereotype profiles fabricated). Requesting `--model` for either exact id currently returns only the concise `fallback-guidance.md` checklist; the loader's exact-profile resolution is covered by an offline synthetic test.

### 2. Held-Out Validation Split (3 arms × 5 skills × 2 models = 30 calls, concurrency 3)

Three arms on the same frozen held-out task prompt per skill, with the identical direct-inference directive and scoring checks on actual output: `no_skill`, `core_skill` (core `SKILL.md`), and `adapted_guidance` (core + `fallback-guidance.md`, because no production model-specific profile met the repeated-failure threshold). Every call was a fresh isolated synthetic scratch context; no retries for valid failures; 30/30 calls completed (`truncated_by_max_calls: false`).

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

Limitations and honesty boundary: this is a small bounded synthetic suite (one held-out task per skill, single held-out repetition, two approved runtimes on 2026-12-16). It is directional evidence for this suite, not a guarantee across models/tasks. No production model-specific profile was added because no repeated derivation failure reached the declared threshold; `adapted_guidance` therefore equals core + fallback checklist and shows equal outcomes to core here. The remaining DeepSeek `CON-02` `ordered_steps` failure is reported as an open gap; adding a profile from it would require a fresh derivation set held out from validation before claiming improvement.
