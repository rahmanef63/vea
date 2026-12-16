# Post-Task Feedback, Probability Audit & Opt-In Calibration

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Probability Math](probability-math.md) · [Skill Catalog](skill-catalog.md) · [Caching & Loading](caching-and-loading.md) · [Weekly Lifecycle](weekly-lifecycle.md)

VEA closes the loop after a task finishes with **local-only, privacy-preserving post-task feedback** (`./bin/vea feedback`), deterministic quality metrics, and **strictly opt-in human-only calibration** (`./bin/vea calibrate`). Nothing is sent over the network, no prompts or raw private answers are stored, and routing weights never change silently.

---

## 1. Recording Post-Task Feedback (`./bin/vea feedback record`)

Every `./bin/vea route --json` response emits a versioned canonical **`route_fingerprint`** (`rfp-v1:<64-hex>`) derived from canonical catalog metadata, thresholds, mode, calibration version, and sorted canonical evidence — never exposing raw private text to the feedback store.

### Practical Post-Task Example

Use an ephemeral temp file (`mktemp` + `trap` cleanup) for the full route JSON so it works on a clean checkout without leaving raw answer-bearing route output on disk. `feedback record` strips all raw answers and stores **only** `route_fingerprint`, predicted scores, and outcome labels inside `.vea-state/feedback/records.json`:

```bash
# 1) Save full route output ephemerally (contains evidence_applied; deleted automatically)
ROUTE_TMP=$(mktemp)
trap 'rm -f "$ROUTE_TMP"' EXIT
./bin/vea route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer privacy_veto=no > "$ROUTE_TMP"

# 2) Load selected skills and complete your task
./bin/vea load --skill code-review --skill memory

# 3) Record explicit post-task outcome using an opaque task ID, then delete ephemeral route JSON
./bin/vea feedback record \
  --task-id task-2026-12-16-001 \
  --completed yes \
  --label-origin human \
  --route-json "$ROUTE_TMP" \
  --helpful memory \
  --helpful code-review \
  --irrelevant clear-writing \
  --baseline-tokens 12400 \
  --actual-tokens 10100
rm -f "$ROUTE_TMP"
```

- **Full ephemeral route JSON (`$ROUTE_TMP`)** vs **Stored feedback summary (`.vea-state/feedback/records.json`)**: `$ROUTE_TMP` carries `evidence_applied` and human/AI reasons for the current turn only and is deleted immediately. `.vea-state/feedback/records.json` persists **only** the opaque `task_id`, `route_fingerprint` (`rfp-v1:...`), `calibration_version`, `selected_ids`, per-skill predicted scores, outcome labels, completion flag, and optional integer token counts.

### Strict Validation & Privacy Guarantees

- **Opaque `--task-id` required:** Matches `^[A-Za-z0-9][A-Za-z0-9._:-]{2,63}$`. Spaces, free-text prompts, and secret patterns (`ghp_`, `sk-`, `AKIA`, private keys) are rejected with `RouterValidationError`.
- **Atomic deduplication:** Re-submitting the identical `task_id` with identical payload is idempotent (`status: "deduplicated"`). Re-submitting the same `task_id` with conflicting labels fails loudly (never silently overwrites).
- **Disjoint outcome labels:** `--helpful` and `--unhelpful` apply only to `selected_ids`; `--missed` and `--irrelevant` apply only to unselected skills; no skill may appear in two outcome sets.
- **Zero raw answers stored:** Even when `--route-json` is passed, `record` extracts **only** `route_fingerprint`, `calibration_version`, `selected_ids`, and per-skill predicted scores — stripping `evidence_applied`, `reasons`, and all answer text.
- **Git-excluded local storage:** Stored atomically under `.vea-state/feedback/records.json` (`FileLock` + `atomic_write_json`); zero telemetry, `weights_modified: false`.

---

## 2. Deterministic Feedback Summary (`./bin/vea feedback summary`)

```bash
# Aggregate all local feedback records (or filter --label-origin human|agent)
./bin/vea feedback summary
./bin/vea feedback summary --label-origin human
```

Computes deterministically with safe `null` values whenever a denominator or sample count is zero (never `NaN` or division errors):
- `total_tasks`, `all_records_by_origin` (`human`, `agent`), `completed_count`, `completion_rate`
- `overall_brier_score` and per-skill `brier_score` ($\frac{1}{N}\sum(p_i - y_i)^2$, where $y=1$ for `helpful`/`missed` and $y=0$ for `unhelpful`/`irrelevant`)
- Per-skill `tp`, `fp`, `fn`, `tn`, `precision`, `recall`, `f1`, `false_positive_rate`
- Optional integer token delta stats (`samples_with_tokens`, `median_delta_tokens`, `mean_delta_tokens`, `median_pct_change`)

---

## 3. Algorithm Audit Fixes & Opt-In Human Calibration (`./bin/vea calibrate`)

### Four Audited Algorithm Fixes

1. **Order-invariant floating math & exact threshold boundary:** Canonical `math.fsum` over canonically sorted terms with consistent 9-decimal rounding and `1e-12` boundary guard — verified bit-identical across all answer permutations.
2. **Correlated evidence damping (`group_damping: 0.65`):** Same-direction cues within a shared `correlation_group` (e.g. `memory_intent`) receive deterministic diminishing weights $\gamma^k$ ($1.0, 0.65, 0.4225, \dots$), preventing Naive Bayes overconfidence.
3. **AI-evidence reliability attenuation (`ai_evidence_weight: 0.60`):** Unconfirmed `--ai-evidence` scales log-LR by `0.60` vs `1.00` for human `--answer`, while keeping mandatory human confirmation & privacy clearance gates intact.
4. **Skip nonpositive net information gain:** Candidate questions where `EER - burden <= 0` are skipped automatically instead of wasting user turns.

The default improved catalog policy applies the training-derived `select_threshold = 0.55` (selected strictly on the 120-case synthetic training split, never on holdout or blind cases) together with `group_damping = 0.65` and `ai_evidence_weight = 0.60`. The previous `main` (`57d47b8`) scoring formula and original `0.65` threshold remain transparently available via `--scoring-policy baseline`, and explicit decision thresholds can be supplied via `--select-threshold <T>`. Default AI-only evidence for `memory` still requires explicit human confirmation (`confirm_private_intent`).

### Opt-In Deterministic Calibration

```bash
# Dry-run evaluation on explicit human labels only (agent labels excluded automatically)
./bin/vea calibrate fit --state-dir .vea-state

# Persist and activate a versioned artifact ONLY if held-out checks pass
./bin/vea calibrate fit --state-dir .vea-state --activate

# Apply opt-in calibration explicitly on a route call (raw_score & prior stay visible)
./bin/vea route --json --calibration .vea-state/calibrations/<version>.json ...

# Roll back active calibration to prior version or uncalibrated-v1
./bin/vea calibrate rollback --state-dir .vea-state
```

Calibration **rejects** automatically when:
- Fewer than `min_human_samples_per_skill` (`12`) or `min_holdout_samples_per_skill` (`4`) explicit `human` labels exist (agent labels are excluded).
- Held-out Brier fails to improve by at least `min_brier_improvement` (`0.005`), OR held-out false positives increase, OR held-out recall regresses by more than `0.05`.

---

## 4. Frozen Synthetic Out-of-Sample Benchmark Results

> **Honesty boundary:** "Baseline" below is the **previous `main` (`57d47b8`) scoring formula** (`group_damping=1.0`, `ai_evidence_weight=1.0`, `threshold=0.65`) applied to the new 3-skill catalog (`memory`, `clear-writing`, `code-review`) — **not** historical live evaluations for `clear-writing` or `code-review`. All cases are 100% synthetic frozen JSON (`evals/router/synthetic-benchmark.json`, `seed=20261216`, `SHA-256: 08003326...`, and precommitted blind `evals/router/synthetic-benchmark-blind.json`, `seed=20261231`, `SHA-256: fce502d7...`). No threshold was tuned on either 90-case evaluation split; zero live model runs were executed.

### Frozen 90-Case Holdout (`seed=20261216`, 270 Skill Predictions)

| Policy | Brier (lower better) | Precision | Recall | False Positives | False Negatives | 95% Paired Bootstrap Brier Gain vs Baseline |
|---|---:|---:|---:|---:|---:|---|
| **Baseline formula (`57d47b8`, `0.65`)** | `0.137402` | `69.0%` | `90.7%` | `35` | `8` | — |
| **Damped + AI discount (`0.65`, preserved)** | `0.121994` | `69.6%` | `82.6%` | `31` (`-4`) | `15` (`+7`) | `+0.0154` (`[+0.0050, +0.0289]`) |
| **Train-only guarded threshold (`0.55`, fit on 120 train cases only)** | **`0.121994`** | **`70.0%`** | **`89.5%`** | **`33` (`-2`)** | **`9` (`+1`)** | **`+0.0154` (`[+0.0050, +0.0289]`)** |

### Precommitted Blind 90-Case Verification (`seed=20261231`, 270 Skill Predictions, Zero Tuning)

| Policy | Brier (lower better) | Precision | Recall | False Positives | False Negatives | 95% Paired Bootstrap Brier Gain vs Baseline |
|---|---:|---:|---:|---:|---:|---|
| **Baseline formula (`57d47b8`, `0.65`)** | `0.128742` | `70.6%` | `88.9%` | `30` | `9` | — |
| **Damped + AI discount (`0.65`)** | `0.111836` | `72.0%` | `82.7%` | `26` (`-4`) | `14` (`+5`) | `+0.0169` (`[+0.0053, +0.0293]`) |
| **Train-only guarded threshold (`0.55`)** | **`0.111836`** | **`71.7%`** | **`87.7%`** | **`28` (`-2`)** | **`10` (`+1`)** | **`+0.0169` (`[+0.0053, +0.0293]`)** |

### Explicit Tradeoffs & Limitations

- **Documented recall tradeoff at `0.65`:** With AI reliability discount `0.60` at unchanged `select_threshold=0.65`, single noisy AI cues drop below `0.65`, reducing Brier substantially (`-0.0154` / `-0.0169`) and cutting false positives (`-4`), **but** increasing false negatives (`+7` on holdout, `+5` on blind) — more extra misses than avoided false positives.
- **Train-only guarded `0.55` tradeoff:** Selecting `0.55` strictly on the 120-case training split recovers nearly all recall (`89.5%` / `87.7%`, only `+1` FN vs baseline) while keeping the full Brier improvement (`-0.0154` / `-0.0169`) and still reducing false positives (`-2` FP, net `-1` total error on both seeds).
- **Opt-in calibration honesty:** On the already-damped synthetic training split, `fit_and_validate_calibration` returned `rejected_holdout_check` (refusing unnecessary extra scaling); on a synthetic miscalibrated fixture labeled `label_origin="human"` inside unit tests (`tools/router/tests/test_feedback_and_calibration.py`), it accepts, improves synthetic held-out Brier, and rolls back cleanly. No empirical real-human feedback dataset has been collected yet.
- **Not real-world accuracy:** These numbers validate deterministic algorithm mechanics on synthetic distributions only — real-world calibration requires explicit human post-task feedback collected over actual sessions.
