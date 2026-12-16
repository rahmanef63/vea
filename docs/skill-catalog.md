# VEA Skill Catalog & Governance Separation

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Feedback & Calibration](feedback-and-calibration.md) · [Caching & Loading](caching-and-loading.md) · [Model Guidance](model-guidance.md) · [Upstream Audit](upstream-five-audit.md)

VEA registers **8 real portable local skills** in [`registry/router.json`](../registry/router.json), with clear separation between **governed** Memory (full source/rights audit + frozen eval suite + two live calibration cycles), **experimental routing previews** (portable general-practice skills with verified SHA-256 hashes and no behavioral eval claims), and **experimental adapted skills** (original VEA prose synthesized from audited pinned upstream references, with deterministic fixtures, bounded live benchmark evidence, bundled notices, and optional on-demand model guidance).

---

## 1. Registered Local Skills (`registry/router.json`)

| Skill ID | Version | Governance Status | Behavioral Eval | Private Memory | Verified `SKILL.md` SHA-256 | Purpose |
|---|---|---|---|---|---:|---|---|
| `memory` | `0.1.0-experimental.3` | **`governed_experimental`** | Yes (12 frozen cases, Cycles 1–3) | **Yes** (hard veto + human clearance) | `6064bf258f57a791...` | Persistent-memory rules: selective recall, capability/no-save gates, project isolation, untrusted-data defense, bi-temporal conflicts, deduplication, scoped forgetting |
| `clear-writing` | `0.1.0-preview.1` | **`experimental_routing_preview`** | None yet (no fake evals) | No | `d79813c477c1d95a...` | Original general-practice English writing guide: audience, one defensible core promise, concrete evidence, no fabricated metrics/testimonials, concise human voice, one clear next action |
| `code-review` | `0.1.0-preview.1` | **`experimental_routing_preview`** | None yet (no fake evals) | No | `2f95ebb5f68c81d1...` | Original general-practice read-only defect-first code review: changed location, concrete trigger, impact, minimum fix, and required regression test |
| `debugging` | `0.1.0-experimental.1` | **`experimental_adapted`** | Deterministic fixtures + bounded live CLI benchmark | No | `2714160c1c56a4ca...` | Root-cause-first debugging: reproduce/evidence, trace data flow, single hypothesis probe, failing regression test, minimal fix, escalation after three failed fixes |
| `requirements` | `0.1.0-experimental.1` | **`experimental_adapted`** | Deterministic fixtures + bounded live CLI benchmark | No | `177dc06c090dd115...` | Synthesize conversation/context into a structured spec (problem, solution, user stories, implementation/testing decisions, out-of-scope, open questions) without side effects |
| `codebase-map` | `0.1.0-experimental.1` | **`experimental_adapted`** | Deterministic fixtures + bounded live CLI benchmark | No | `3069c2def2beb132...` | Evidence-tagged structural map of codebases with anchors, relationships/hotspots, EXTRACTED/INFERRED/AMBIGUOUS labels, direct-lookup fast path |
| `concise-output` | `0.1.0-experimental.1` | **`experimental_adapted`** | Deterministic fixtures + bounded live CLI benchmark + v2 exact-model profile validation | No | `6b8cb303df1e7938...` | Terse answer-first technical output: cut ceremony, preserve payload/negations verbatim, safety/full-sentence overrides, no persona role-play; validated DeepSeek 1214 safe-removal ordering profile |
| `ui-audit` | `0.1.0-experimental.1` | **`experimental_adapted`** | Deterministic fixtures + bounded live CLI benchmark | No | `035a4689df3cb255...` | Read-only web UI technical audit: five dimensions scored 0-4, total/rating band, P0-P3 verified findings, positive findings, honest gaps, abstain on non-web |

- **Strict separation from governed Memory registry:** `skills/memory/` (`0.1.0-experimental.3`), `registry/sources.json` Memory entries (`34` refs kept distinct), `registry/locks/memory.lock.json`, `registry/decisions/memory.json`, and `evals/memory/cases/` remain separate and Memory bytes are unchanged.
- **Zero-hint discovery in `simple` mode:** Starting from `python3 vea.py route --json` with zero flags, simple-tier evidence questions discover **all 8 skills** independently — selecting zero, one, two, or all eight (with explicit human privacy clearance for `memory`). Simple budget is 10 questions and detailed budget is 14, enough to cover all 8 simple questions plus privacy gates with no skill missed due to budget truncation. `skip`/`unknown` stay neutral and privacy veto still blocks only `memory`.
- **Historical 3-skill benchmark preserved:** The frozen synthetic router benchmark remains at its original 3-skill numbers; new adapted skills start at prior `0.25` and are not selected when unanswered, so historical metrics/feedback are not falsified.
- **Optional on-demand model guidance:** Each adapted skill's core `SKILL.md` is model-agnostic and thin. `load --skill <id> --model <profile-key>` optionally appends the SHA-verified fallback checklist and, only when evidence exists, a model-specific checklist for repeated observed mistakes. `concise-output` includes a validated exact-model profile for `ollama-cloud/deepseek-v4.1-flash:1214` (safe-removal stage ordering; validated 4/4 vs 0/4 core/fallback on fresh v2 validation cases). Unknown keys use the fallback checklist; `--model` never switches/invokes an operator model. It does not affect router selection. See [model-guidance.md](model-guidance.md).

---

## 2. Read-Only Local Skill Inventory Summary (Non-Sensitive Categories Only)

A read-only inventory of standard local skill directories on the development workstation (names counted and grouped strictly into non-sensitive public categories; zero personal data, private paths, or third-party text copied into VEA):

| Source Scope | Count | Non-Sensitive Public Categories |
|---|---:|---|
| VEA repository (`skills/`) before preview adaptation | `1` | `memory` (governed experimental) |
| VEA repository (`skills/`) after this five-skill adaptation | `8` | `memory` (governed), `clear-writing` & `code-review` (preview), `debugging`/`requirements`/`codebase-map`/`concise-output`/`ui-audit` (adapted experimental) |
| External local skill directories scanned read-only (5 dirs) | `111` unique skills | `devops-git-workflow` (12), `testing-qa-review` (10), `frontend-ui-design` (7), `docs-writing-comms` (6), `memory-knowledge` (6), `other-general` (70) |

---

## 3. Multi-Skill Routing Examples (Real Registered Skills)

```bash
# Select BOTH preview skills (no private memory needed -> privacy_veto not asked)
python3 vea.py route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=yes \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no
# -> status: "ready", selected_ids: ["clear-writing", "code-review"]

# Select ONLY code-review
python3 vea.py route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no
# -> status: "ready", selected_ids: ["code-review"]

# Select memory + code-review together (with explicit human privacy clearance)
python3 vea.py route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer privacy_veto=no
# -> status: "ready", selected_ids: ["code-review", "memory"]

# Select multiple adapted skills (debugging + concise-output + ui-audit)
python3 vea.py route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=no \
  --answer needs_writing_polish=no \
  --answer needs_debugging=yes \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=yes \
  --answer needs_ui_audit=yes
# -> status: "ready", selected_ids: ["concise-output", "debugging", "ui-audit"]

# Load selected skills on demand (SHA-256 verified + bounded local cache)
python3 vea.py load --skill code-review --skill memory

# Optional model guidance for an adapted skill (profile key only; unknown -> fallback checklist)
python3 vea.py load --skill debugging --model unknown-future-model
```
