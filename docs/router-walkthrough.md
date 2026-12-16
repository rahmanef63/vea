# VEA Router CLI Walkthrough

[Back to README](../README.md) · [Feedback & Calibration](feedback-and-calibration.md) · [Skill Catalog](skill-catalog.md) · [Probability Math](probability-math.md) · [Caching & Loading](caching-and-loading.md) · [Weekly Lifecycle](weekly-lifecycle.md)

This walkthrough demonstrates how both **humans** and **AI agents** use `./bin/vea route` and `./bin/vea load` across VEA's **8 registered local skills** (`memory` governed experimental; `clear-writing` and `code-review` experimental routing previews; `debugging`, `requirements`, `codebase-map`, `concise-output`, and `ui-audit` experimental adapted skills) with zero paid APIs and zero full-body reading during routing.

---

## 1. Two-Phase Separation: Route First, Load Only What Was Selected

1. **`./bin/vea route`** reads **only lightweight metadata** from [`registry/router.json`](../registry/router.json). It never opens `SKILL.md` files, never executes skills, never grants permissions, and never persists conversation state. Default improved policy uses `select_threshold = 0.55` (training-derived), `group_damping = 0.65`, and `ai_evidence_weight = 0.60`; the previous `main` (`57d47b8`) formula and `0.65` threshold stay available via `--scoring-policy baseline`.
2. **`./bin/vea load`** explicitly reads **only the selected local skill(s)** from the trusted catalog, verifies their SHA-256 checksums, and caches only verified content blobs locally.

---

## 2. Real End-to-End Walkthrough (Registered Skills)

### Step 1 — Ask the First High-Information Question (Zero Hints)

```bash
./bin/vea route --json
```

Key fields returned (`schema_version: "1.0.0"`):
- `status`: `"ask"`, `catalog_skills_indexed`: `8`, `thresholds.select_threshold`: `0.55`
- `next_question.id`: `"needs_code_review"` (`tier: "simple"`, `expected_entropy_reduction_bits: 0.427038`, `net_information_gain_bits: 0.407038`)
- `scores`: all 8 skills start at prior `0.25` (`selected: false`, `calibrated: false`, `normalized_across_skills: false`)
- `route_fingerprint`: `"rfp-v1:<64-hex>"`
- `safety`: `permissions_granted: false`, `skills_executed: false`, `skill_bodies_loaded: false`, `conversation_persisted: false`

### Step 2 — Select `code-review` + `memory` (Triggers Privacy Safety Check Before Selecting `memory`)

```bash
./bin/vea route --json \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer needs_prior_context=yes
```

Key fields returned:
- `status`: `"ask"`
- `next_question.id`: `"privacy_veto"` (`tier: "simple"`, `kind: "veto"`)
- `code-review` scores `0.7500` (`selected: true`); `memory` scores `0.71875` (`selected: false`, `needs_privacy_clearance: true` until human clears `privacy_veto`)

### Step 3 — Confirm No Privacy Veto (`status: "ready"`)

```bash
./bin/vea route --json \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer needs_prior_context=yes \
  --answer privacy_veto=no
```

Key fields returned:
- `status`: `"ready"`
- `selected_ids`: `["code-review", "memory"]`
- `code-review`: `score: 0.75`, `governance_status: "experimental_routing_preview"`
- `memory`: `score: 0.71875 >= threshold 0.55`, `governance_status: "governed_experimental"`
- `recommended_load_command`: `"./bin/vea load --skill code-review --skill memory"`

### Step 4 — Explicitly Load Only the Selected Local `SKILL.md` Files

```bash
./bin/vea load --skill code-review --skill memory
```

Optional on-demand reference loading for `memory` (only when needed):

```bash
./bin/vea load --skill memory --include-reference privacy-and-isolation.md
```

---

## 3. Selecting Both Preview Skills (`clear-writing` + `code-review`) & No-Match Example

### Both Preview Skills (Zero Private Memory Questions Asked)

```bash
./bin/vea route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=yes \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no
# -> status: "ready", selected_ids: ["clear-writing", "code-review"] (each scores 0.75; sum 1.50 > 1.0)
```

### Adapted Experimental Skills + Optional Model Guidance

```bash
./bin/vea route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=yes \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=yes \
  --answer needs_ui_audit=no
# -> status: "ready", selected_ids: ["code-review", "concise-output", "debugging"]

# Optional on-demand model guidance; --model is a local profile key only (never switches models).
# Unknown keys return only the concise fallback checklist.
./bin/vea load --skill debugging --skill concise-output --model some-unknown-profile
```

### No-Match (Pure General Knowledge)

```bash
./bin/vea route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=no \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no
# -> status: "none", selected_ids: [], zero privacy questions asked, recommended_load_command: null
```

---

## 4. Simple-to-Detailed Escalation, `unknown`, `skip`, and `--stop`

- **Abstain (`unknown`):** Contributes neutral `LR = 1.0` (`delta_log_odds = 0.0`) and escalates automatically from `simple` to `detailed` questions:
  ```bash
  ./bin/vea route --json \
    --answer needs_prior_context=unknown \
    --answer needs_code_review=no \
    --answer needs_writing_polish=no \
    --answer needs_debugging=no \
    --answer needs_requirements=no \
    --answer needs_codebase_map=no \
    --answer needs_concise_output=no \
    --answer needs_ui_audit=no
  # -> escalates to detailed tier: memory_action
  ```
- **Skip (`skip`):** Skips a question with neutral `LR = 1.0` without re-asking it:
  ```bash
  ./bin/vea route --json --max-questions 14 \
    --answer needs_prior_context=unknown \
    --answer needs_code_review=no \
    --answer needs_writing_polish=no \
    --answer needs_debugging=no \
    --answer needs_requirements=no \
    --answer needs_codebase_map=no \
    --answer needs_concise_output=no \
    --answer needs_ui_audit=no \
    --answer memory_action=skip
  # -> advances to: storage_capability
  ```
- **Detailed mode (`--mode detailed`):** Uses expanded question phrasing and a 14-question budget (`10` in `simple`; enough for all 8 simple questions plus safety gates so no skill is missed to budget truncation):
  ```bash
  ./bin/vea route --json --mode detailed
  ```
- **Immediate stop (`--stop`) or custom budget (`--max-questions N`):** Finalizes immediately without asking more questions. Private-memory skills (`memory`) are **withheld** if explicit human privacy clearance (`privacy_veto=no` or `confirm_private_intent=yes`) has not been granted, while non-private skills stay eligible:
  ```bash
  # With explicit human privacy clearance -> ready ["memory"]:
  ./bin/vea route --json --answer needs_prior_context=yes --answer needs_code_review=no --answer needs_writing_polish=no --answer needs_ui_audit=no --answer needs_concise_output=no --answer needs_codebase_map=no --answer needs_requirements=no --answer needs_debugging=no --answer privacy_veto=no --stop

  # Without human privacy clearance (--stop, skip, unknown, or exhausted budget) -> memory withheld ("none"):
  ./bin/vea route --json --answer needs_prior_context=yes --stop
  ./bin/vea route --json --answer needs_prior_context=yes --answer needs_code_review=no --answer needs_writing_polish=no --answer needs_ui_audit=no --answer needs_concise_output=no --answer needs_codebase_map=no --answer needs_requirements=no --answer needs_debugging=no --answer privacy_veto=skip
  ./bin/vea route --json --max-questions 1 --answer needs_prior_context=yes
  ```

---

## 5. Hard Privacy Veto & Explicit Human Privacy Clearance

When a catalog configures a `veto` question (`privacy_veto`), private-memory skills (`requires_private_memory: true`) require **explicit human clearance** (`--answer privacy_veto=no` or `--answer confirm_private_intent=yes`) and **zero hard vetoes**:

- **Hard veto overrides any score:** Passing `privacy_veto=yes` (or `confirm_private_intent=no`) blocks `memory` regardless of score while retaining non-private skills (`code-review`, `clear-writing`).
- **Unresolved / `unknown` / `skip` / `--stop` / budget exhausted:** Private-memory candidates are **withheld** (`selected: false`, excluded from `selected_ids`), while eligible non-private skills remain selectable.
- **`--ai-evidence` is never human clearance:** Passing `--ai-evidence privacy_veto=no` never clears `memory`; VEA asks `confirm_private_intent` or withholds `memory` if stopped.

```bash
./bin/vea route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer memory_action=forget_or_delete \
  --answer privacy_veto=yes
# -> status: "ready", selected_ids: ["code-review"], memory.vetoed: true
```

---

## 6. AI Evidence vs Human Confirmation of Private Intent

AI agents can pass observed signals via `--ai-evidence id=value` (automatically discounted by `ai_evidence_weight = 0.60`). Even when AI-only evidence pushes `memory` above `0.55`, VEA **refuses** to finalize selection until a human confirms via `--answer confirm_private_intent=yes`:

```bash
# AI-supplied evidence alone triggers mandatory human confirmation:
./bin/vea route --json \
  --answer needs_code_review=no \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --ai-evidence needs_prior_context=yes \
  --ai-evidence memory_action=forget_or_delete \
  --ai-evidence privacy_veto=no
# -> status: "ask", next_question.id: "confirm_private_intent", confirmation_required: true, selected_ids: []

# Explicit human confirmation unlocks selection:
./bin/vea route --json \
  --answer needs_code_review=no \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --ai-evidence needs_prior_context=yes \
  --ai-evidence memory_action=forget_or_delete \
  --ai-evidence privacy_veto=no \
  --answer confirm_private_intent=yes
# -> status: "ready", selected_ids: ["memory"]
```

Attempting `--ai-evidence confirm_private_intent=yes` is rejected with `RouterValidationError`.

---

## 7. Interactive Human Terminal Mode & Baseline Policy Option

```bash
# Guided interactive loop for humans (number/value, u=unknown, s=skip, q=stop)
./bin/vea route --interactive

# Compare against previous main (57d47b8) undamped formula & original 0.65 threshold
./bin/vea route --json --scoring-policy baseline --answer needs_prior_context=yes --answer needs_code_review=no --answer needs_writing_polish=no --answer needs_ui_audit=no --answer needs_concise_output=no --answer needs_codebase_map=no --answer needs_requirements=no --answer needs_debugging=no --answer privacy_veto=no
```

---

## 8. Synthetic Multi-Skill Unit-Test Catalog *(Labeled Synthetic)*

In addition to the 8 real registered skills, offline unit tests in [`tools/router/tests/test_router.py`](../tools/router/tests/test_router.py) use a clearly labeled **synthetic** 3-skill catalog (`synthetic: true`, containing `deployment`, `testing`, and `memory`) to test deterministic tie-breaking (`["deployment", "testing", "memory"]`), bounded LRU eviction, and corrupt cache recovery without altering production files.
