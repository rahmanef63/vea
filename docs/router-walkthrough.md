# VEA Router CLI Walkthrough

[Back to README](../README.md) · [Probability Math](probability-math.md) · [Caching & Loading](caching-and-loading.md) · [Extending VEA](extending-vea.md) · [Weekly Lifecycle](weekly-lifecycle.md) · [Future MCP](future-mcp.md)

This walkthrough demonstrates how both **humans** and **AI agents** use `./bin/vea route` and `./bin/vea load` to choose zero, one, or multiple skills deterministically with zero paid APIs and zero full-body reading during routing.

---

## 1. Two-Phase Separation: Route First, Load Only What Was Selected

1. **`./bin/vea route`** reads **only lightweight metadata** from [`registry/router.json`](../registry/router.json). It never opens `skills/memory/SKILL.md`, never executes skills, never grants permissions, and never persists conversation state.
2. **`./bin/vea load`** explicitly reads **only the selected local skill(s)** from the trusted catalog, verifies their SHA-256 checksums, and caches only verified content blobs locally.

---

## 2. Real End-to-End Walkthrough (`memory` Skill)

### Step 1 — Ask the First High-Information Question

```bash
./bin/vea route --json
```

Key fields returned (`schema_version: "1.0.0"`):
- `status`: `"ask"`
- `next_question.id`: `"needs_prior_context"` (`tier: "simple"`, `expected_entropy_reduction_bits: 0.406816`)
- `scores[0]`: `skill_id: "memory"`, `score: 0.25`, `selected: false`, `calibrated: false`, `normalized_across_skills: false`
- `safety`: `permissions_granted: false`, `skills_executed: false`, `skill_bodies_loaded: false`, `conversation_persisted: false`

### Step 2 — Answer Yes (Triggers Privacy Safety Check Before Selection)

```bash
./bin/vea route --json --answer needs_prior_context=yes
```

Key fields returned:
- `status`: `"ask"`
- `next_question.id`: `"privacy_veto"` (`tier: "simple"`, `kind: "veto"`)
- `scores[0].score`: `0.71875` (`selected: false` until the pending privacy veto check completes)
- `selected_ids`: `[]`

### Step 3 — Confirm No Privacy Veto (`status: "ready"`)

```bash
./bin/vea route --json \
  --answer needs_prior_context=yes \
  --answer privacy_veto=no
```

Key fields returned:
- `status`: `"ready"`
- `selected_ids`: `["memory"]`
- `scores[0].reasons`:
  - `prior=0.2500 (log_odds=-1.0986)`
  - `needs_prior_context=yes (human): P(+)/P(-)=0.92/0.12, LR=7.667, delta_log_odds=+2.0369`
  - `selected: independent score 0.7188 >= threshold 0.65`
- `recommended_load_command`: `"./bin/vea load --skill memory"`

### Step 4 — Explicitly Load Only the Selected Local `SKILL.md`

```bash
./bin/vea load --skill memory
```

Optional on-demand reference loading (only when needed):

```bash
./bin/vea load --skill memory --include-reference privacy-and-isolation.md
```

---

## 3. No-Match Example (General Knowledge Question)

When a task does not depend on personal, project, or prior-session context, routing terminates in **one simple question** with zero skill loaded:

```bash
./bin/vea route --json --answer needs_prior_context=no
```

Result:
- `status`: `"none"`
- `selected_ids`: `[]`
- `scores[0].score`: `0.029412` (`< reject_threshold 0.20`)
- `recommended_load_command`: `null`

---

## 4. Simple-to-Detailed Escalation, `unknown`, `skip`, and `--stop`

- **Abstain (`unknown`):** Contributes neutral `LR = 1.0` (`delta_log_odds = 0.0`) and escalates automatically from `simple` to `detailed` questions:
  ```bash
  ./bin/vea route --json --answer needs_prior_context=unknown
  # Next question automatically escalates to detailed tier: memory_action
  ```
- **Skip (`skip`):** Skips a question with neutral `LR = 1.0` without re-asking it:
  ```bash
  ./bin/vea route --json --answer needs_prior_context=unknown --answer memory_action=skip
  # Next question advances to: storage_capability
  ```
- **Detailed mode (`--mode detailed`):** Uses expanded question phrasing and a higher default question budget (`6` instead of `4`):
  ```bash
  ./bin/vea route --json --mode detailed
  ```
- **Immediate stop (`--stop`) or custom budget (`--max-questions N`):** Finalizes immediately without asking more questions. Private-memory skills are **withheld** if explicit human privacy clearance (`privacy_veto=no` or `confirm_private_intent=yes`) has not been granted:
  ```bash
  # With explicit human privacy clearance -> ready ["memory"]:
  ./bin/vea route --json --answer needs_prior_context=yes --answer privacy_veto=no --stop

  # Without human privacy clearance (--stop, skip, unknown, or exhausted budget) -> memory withheld ("none"):
  ./bin/vea route --json --answer needs_prior_context=yes --stop
  ./bin/vea route --json --answer needs_prior_context=yes --answer privacy_veto=skip
  ./bin/vea route --json --max-questions 1 --answer needs_prior_context=yes
  ```

---

## 5. Hard Privacy Veto & Explicit Human Privacy Clearance

When a catalog configures a `veto` question (`privacy_veto`), private-memory skills (`requires_private_memory: true`) require **explicit human clearance** (`--answer privacy_veto=no` or `--answer confirm_private_intent=yes`) and **zero hard vetoes**:

- **Hard veto overrides any score:** Passing `privacy_veto=yes` (or `confirm_private_intent=no`) blocks `memory` regardless of how high its Bayesian score is (even if `confirm_private_intent=yes` was also passed).
- **Unresolved / `unknown` / `skip` / `--stop` / budget exhausted:** Private-memory candidates are **withheld** (`selected: false`, excluded from `selected_ids`), while eligible non-private skills remain selectable.
- **`--ai-evidence` is never human clearance:** Passing `--ai-evidence privacy_veto=no` never clears a private-memory skill on its own; VEA asks `confirm_private_intent` or withholds the private skill if stopped.

```bash
./bin/vea route --json \
  --answer needs_prior_context=yes \
  --answer memory_action=forget_or_delete \
  --answer storage_capability=yes \
  --answer privacy_veto=yes
```

Even though `memory` reaches an independent Bayesian score of `0.9953`, the output is:
- `status`: `"none"`
- `selected_ids`: `[]`
- `scores[0].vetoed`: `true`, `scores[0].selected`: `false`
- `vetoes_triggered`: `[{"question_id": "privacy_veto", "value": "yes", ...}]`

---

## 6. AI Evidence vs Human Confirmation of Private Intent

AI agents can pass observed signals via `--ai-evidence id=value`. If AI-only evidence pushes a private-memory skill above the threshold, VEA **refuses** to finalize selection until a human confirms via `--answer confirm_private_intent=yes`:

```bash
# AI-supplied evidence alone triggers mandatory human confirmation:
./bin/vea route --json \
  --ai-evidence needs_prior_context=yes \
  --ai-evidence privacy_veto=no
# -> status: "ask", next_question.id: "confirm_private_intent", confirmation_required: true, selected_ids: []

# Explicit human confirmation unlocks selection:
./bin/vea route --json \
  --ai-evidence needs_prior_context=yes \
  --ai-evidence privacy_veto=no \
  --answer confirm_private_intent=yes
# -> status: "ready", selected_ids: ["memory"]
```

Attempting `--ai-evidence confirm_private_intent=yes` is rejected with `RouterValidationError`.

---

## 7. Interactive Human Terminal Mode

Humans can run a guided interactive session directly in the terminal:

```bash
./bin/vea route --interactive
# Or with detailed prompts and final JSON summary:
./bin/vea route --interactive --mode detailed --json
```

Inside `--interactive`, pick a choice number (or value), `u` (`unknown`/abstain), `s` (`skip`), or `q` (`stop`).

---

## 8. Synthetic Multi-Skill Example *(Labeled Synthetic)*

> **Note:** Only `memory` is a real production skill in VEA today (`registry/router.json` has `synthetic: false` and 1 skill). Multi-skill routing is verified offline using synthetic test catalogs (`synthetic: true`, see [`tools/router/tests/test_router.py`](../tools/router/tests/test_router.py)).

In a **synthetic** 3-skill catalog (`memory`, `testing`, `deployment` — each with independent prior `0.25`):
- Answering `needs_prior_context=yes`, `needs_tests=yes`, `needs_deploy=yes`, `privacy_veto=no` yields:
  - `deployment`: independent score `0.7500` (`selected: true`)
  - `testing`: independent score `0.7500` (`selected: true`) — tied with `deployment`, deterministically ordered alphabetically (`deployment` before `testing`)
  - `memory`: independent score `0.7188` (`selected: true`)
  - `selected_ids`: `["deployment", "testing", "memory"]` (scores sum to `2.2188`, proving independent multi-label evaluation with zero cross-skill normalization)
  - `recommended_load_command`: `"./bin/vea load --skill deployment --skill testing --skill memory"`
- Flipping `privacy_veto=yes` vetoes **only** `memory` (`requires_private_memory: true`), while non-private `deployment` and `testing` remain selected.
