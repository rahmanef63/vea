# VEA Skill Catalog & Governance Separation

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Feedback & Calibration](feedback-and-calibration.md) · [Caching & Loading](caching-and-loading.md) · [Extending VEA](extending-vea.md)

VEA currently registers **3 real portable local skills** in [`registry/router.json`](../registry/router.json), with strict separation between **governed** skills (full source/rights audit + frozen eval suite) and **experimental routing previews** (portable general-practice skills with verified SHA-256 hashes but zero behavioral eval claims).

---

## 1. Registered Local Skills (`registry/router.json`)

| Skill ID | Version | Governance Status | Behavioral Eval | Private Memory | Verified `SKILL.md` SHA-256 | Purpose |
|---|---|---|---|---:|---|---|
| `memory` | `0.1.0-experimental.3` | **`governed_experimental`** | Yes (12 frozen cases, Cycles 1–3) | **Yes** (hard veto + human clearance) | `6064bf258f57a791...` | Persistent-memory rules: selective recall, capability/no-save gates, project isolation, untrusted-data defense, bi-temporal conflicts, deduplication, scoped forgetting |
| `clear-writing` | `0.1.0-preview.1` | **`experimental_routing_preview`** | **None yet** (no fake evals) | No | `d79813c477c1d95a...` | Original general-practice English writing guide: audience, one defensible core promise, concrete evidence, no fabricated metrics/testimonials, concise human voice, one clear next action |
| `code-review` | `0.1.0-preview.1` | **`experimental_routing_preview`** | **None yet** (no fake evals) | No | `2f95ebb5f68c81d1...` | Original general-practice read-only defect-first code review: changed location, concrete trigger, impact, minimum fix, and required regression test |

- **Strict separation from governed Memory registry:** `skills/memory/` (`0.1.0-experimental.3`), `registry/sources.json`, `registry/locks/memory.lock.json`, `registry/decisions/memory.json`, and `evals/memory/cases/` remain completely separate and unchanged.
- **Zero-hint discovery in `simple` mode:** Starting from `./bin/vea route --json` with zero flags, simple-tier questions (`needs_code_review`, `needs_writing_polish`, `needs_prior_context`) discover **all three skills** independently — selecting zero, one, two, or all three without degrading pure general-knowledge no-memory flows.

---

## 2. Read-Only Local Skill Inventory Summary (Non-Sensitive Categories Only)

A read-only inventory of standard local skill directories on the development workstation (names counted and grouped strictly into non-sensitive public categories; zero personal data, private paths, or third-party text copied into VEA):

| Source Scope | Count | Non-Sensitive Public Categories |
|---|---:|---|
| VEA repository (`skills/`) before preview adaptation | `1` | `memory` (governed experimental) |
| VEA repository (`skills/`) after preview adaptation | `3` | `memory` (governed), `clear-writing` (preview), `code-review` (preview) |
| External local skill directories scanned read-only (5 dirs) | `111` unique skills | `devops-git-workflow` (12), `testing-qa-review` (10), `frontend-ui-design` (7), `docs-writing-comms` (6), `memory-knowledge` (6), `other-general` (70) |

This inventory motivated starting with two broadly useful, non-private, general-practice original skills (`code-review` and `clear-writing`) that pair cleanly with `memory` during real software engineering tasks.

---

## 3. Multi-Skill Routing Examples (Real Registered Skills)

```bash
# Select BOTH new preview skills (no private memory needed -> privacy_veto not asked)
./bin/vea route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=yes
# -> status: "ready", selected_ids: ["clear-writing", "code-review"]

# Select ONLY code-review
./bin/vea route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no
# -> status: "ready", selected_ids: ["code-review"]

# Select memory + code-review together (with explicit human privacy clearance)
./bin/vea route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer privacy_veto=no
# -> status: "ready", selected_ids: ["code-review", "memory"]

# Load selected skills on demand (SHA-256 verified + bounded local cache)
./bin/vea load --skill code-review --skill memory
```
