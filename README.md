# VEA — Verify. Evolve. Adapt.

**VEA** helps you and your AI assistant pick **only the skills a task actually needs** — zero, one, or several — before loading any skill file into context. It asks short, high-value questions, shows transparent Bayesian odds and reasons, enforces a hard privacy veto for private-memory skills, and loads only the selected local `SKILL.md` with SHA-256 verification.

**Example task:** *"Update my project deployment schedule and remember it for future sessions."*

```bash
# 1) Ask what question matters most next (reads metadata only — never loads SKILL.md)
./bin/vea route --json

# 2) Answer that the task needs prior/project context and private memory is allowed
./bin/vea route --json --answer needs_prior_context=yes --answer privacy_veto=no
# -> status: "ready", selected_ids: ["memory"], score: 0.71875

# 3) Explicitly load ONLY the selected local SKILL.md (SHA-256 verified + bounded cache)
./bin/vea load --skill memory
```

- **Available experimental skill:** `memory` (`skills/memory/`, `0.1.0-experimental.3`, unpublished; prior `.1` & `.2` preserved in `dist/` for rollback testing).
- **Runtime:** Pure Python 3 standard library (`python3 >= 3.10`, zero `pip install`, Rp0 extra budget, zero paid APIs).
- **Repository:** `https://github.com/rahmanef63/vea` (private).
- **License & Source Attribution:** Original work is licensed under the standard **MIT License** ([LICENSE](LICENSE), [NOTICE](NOTICE), [LICENSE-NOTICE.md](LICENSE-NOTICE.md)). Commercial use, modification, distribution, sublicensing, and resale are permitted provided that the retained copyright notice — `Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)` — and the standard MIT permission notice are kept in all copies or substantial portions of the Software. Upstream attributions and license terms are kept separately in [NOTICE](NOTICE) and bundled inside `skills/memory/` (`LICENSE` + `NOTICE`).

---

## Navigation Tabs

| [Quick Start](#tab-quickstart) | [Human & AI Workflow](#tab-workflow) | [Worked Examples](#tab-examples) | [Architecture Diagrams (6)](#tab-diagrams) | [Math & Selective Cache](#tab-math-cache) | [Verification & Ops](#tab-ops) | [Deep-Dive Docs](#tab-docs) |
|---|---|---|---|---|---|---|

---

<a id="tab-quickstart"></a>
## 1. Quick Start — How an Owner and an AI Agent Use VEA

Run all commands from the repository root (`python3 >= 3.10`, stdlib only). Routing reads **only lightweight metadata** from [`registry/router.json`](registry/router.json) and never reads `SKILL.md` until you explicitly call `./bin/vea load`.

```bash
# 1) Ask the router for the highest-information next question (machine-readable JSON)
./bin/vea route --json

# 2) Supply human answers step by step (repeatable --answer id=value)
./bin/vea route --json --answer needs_prior_context=yes --answer privacy_veto=no

# 3) Explicitly load ONLY the selected local SKILL.md (SHA-256 verified + bounded cache)
./bin/vea load --skill memory

# Or run the guided interactive terminal loop for humans:
./bin/vea route --interactive
```

### Minimal Zero-Skills-First Sparse Checkout (Private Repo `rahmanef63/vea`)

With authorized SSH access, you can start with **zero `skills/` checked out on disk**, run `./bin/vea route --json` against lightweight metadata only, and materialize `skills/memory` **only if** `selected_ids` contains `"memory"`:

```bash
# 1) Minimal sparse clone with ONLY bin, registry, and tools (zero skills/ on disk)
git clone --filter=blob:none --no-checkout git@github.com:rahmanef63/vea.git vea-minimal
cd vea-minimal
git sparse-checkout init --cone
git sparse-checkout set bin registry tools
git checkout main

# 2) Route using metadata ONLY (works with zero skills/ checked out)
./bin/vea route --json --answer needs_prior_context=yes --answer privacy_veto=no

# 3) ONLY if selected_ids contains "memory", fetch skills/memory and load on demand
git sparse-checkout add skills/memory
./bin/vea load --skill memory
```

On subsequent `./bin/vea load --skill memory` calls, verified SHA-256 cache hits return directly from `.vea-state/skill-cache/` without reopening the source `SKILL.md`. See [docs/caching-and-loading.md](docs/caching-and-loading.md#4-minimal-two-step-sparse-checkout-for-the-private-repository) for full details (full validation and test suites require a full clone).

---

<a id="tab-workflow"></a>
## 2. Human Owner vs AI Agent Workflow

<details open>
<summary><strong>Tab A — Human Owner Workflow (Interactive or CLI)</strong></summary>

1. Run `./bin/vea route --interactive` (or `--mode detailed` for fuller prompts and a 6-question budget).
2. Answer short, high-information questions (`1`/`2`, `u` = unknown/abstain, `s` = skip, `q` = stop).
3. If private memory is forbidden for this session, answer `privacy_veto=yes` — a **hard veto** blocks private skills regardless of their score.
4. When `status` is `ready`, run the printed `./bin/vea load --skill <id>` command to inspect or supply the verified `SKILL.md` content on demand.

</details>

<details>
<summary><strong>Tab B — AI Agent Workflow (Stateless JSON Loop + Human Confirmation Gate)</strong></summary>

1. Call `./bin/vea route --json` with any known `--answer id=value` (human-confirmed) or `--ai-evidence id=value` (AI-observed).
2. Read `status` (`"ask"`, `"ready"`, or `"none"`):
   - If `"ask"`, present `next_question` (`prompt`, `choices`, `supports_unknown`, `supports_skip`) to the human or supply the next answer on the following call.
   - If only `--ai-evidence` pushes a private-memory skill above the threshold, VEA enforces `next_question.id = "confirm_private_intent"` (`confirmation_required: true`) and refuses to select the private skill until the human answers `--answer confirm_private_intent=yes`.
   - If `"none"`, load **zero** skills and answer normally.
   - If `"ready"`, run `./bin/vea load --skill <id>` for each ID in `selected_ids`.
3. Never assume VEA grants permissions or executes skills (`safety.permissions_granted: false`, `safety.skills_executed: false`, `safety.conversation_persisted: false`).

</details>

---

<a id="tab-examples"></a>
## 3. Worked Examples (Real `memory`, No-Match, Privacy Veto, & Synthetic Multi-Skill)

<details open>
<summary><strong>Real Example 1 — Selecting <code>memory</code> (Next Question -> Answer -> Reasons -> Loaded Content)</strong></summary>

**Step 1 (`./bin/vea route --json`):** asks the highest expected-entropy-reduction simple question (`0.406816` bits):

```json
{
  "schema_version": "1.0.0",
  "status": "ask",
  "next_question": {
    "id": "needs_prior_context",
    "tier": "simple",
    "prompt": "Does this task depend on personal, project, or prior-session facts or preferences?",
    "choices": [
      {"value": "yes", "label": "Yes — it needs user, project, or prior-session context"},
      {"value": "no", "label": "No — pure general knowledge or self-contained prompt"}
    ],
    "expected_entropy_reduction_bits": 0.406816
  },
  "selected_ids": []
}
```

**Step 2 (`./bin/vea route --json --answer needs_prior_context=yes --answer privacy_veto=no`):**

```json
{
  "schema_version": "1.0.0",
  "status": "ready",
  "selected_ids": ["memory"],
  "scores": [
    {
      "skill_id": "memory",
      "prior": 0.25,
      "log_odds": 0.93827,
      "score": 0.71875,
      "calibrated": false,
      "normalized_across_skills": false,
      "selected": true,
      "vetoed": false,
      "reasons": [
        "prior=0.2500 (log_odds=-1.0986)",
        "needs_prior_context=yes (human): P(+)/P(-)=0.92/0.12, LR=7.667, delta_log_odds=+2.0369",
        "selected: independent score 0.7188 >= threshold 0.65"
      ]
    }
  ],
  "recommended_load_command": "./bin/vea load --skill memory"
}
```

**Step 3 (`./bin/vea load --skill memory`):** verifies SHA-256 `6064bf258f57a7914af73bc88f08dcc31d2f548bc8b89303e054d93c80d4aafd`, caches atomically (`miss` on first load, `hit` on subsequent loads), and returns the exact `skills/memory/SKILL.md` content plus `available_references: ["conflict-and-forgetting.md", "privacy-and-isolation.md"]`.

</details>

<details>
<summary><strong>Real Example 2 — No-Match (Pure General Knowledge -> <code>status: "none"</code>)</strong></summary>

```bash
./bin/vea route --json --answer needs_prior_context=no
```

```json
{
  "schema_version": "1.0.0",
  "status": "none",
  "selected_ids": [],
  "scores": [
    {
      "skill_id": "memory",
      "score": 0.029412,
      "selected": false,
      "reasons": [
        "prior=0.2500 (log_odds=-1.0986)",
        "needs_prior_context=no (human): P(+)/P(-)=0.08/0.88, LR=0.091, delta_log_odds=-2.3979",
        "not selected: independent score 0.0294 < threshold 0.65"
      ]
    }
  ],
  "recommended_load_command": null
}
```

</details>

<details>
<summary><strong>Real Example 3 — Hard Privacy Veto & AI-Evidence Human Confirmation</strong></summary>

```bash
# Hard privacy veto excludes memory even when Bayesian score is 0.9656:
./bin/vea route --json \
  --answer needs_prior_context=yes \
  --answer memory_action=forget_or_delete \
  --answer privacy_veto=yes
# -> status: "none", selected_ids: [], scores[0].score: 0.965648, vetoed: true

# AI-supplied evidence alone triggers mandatory human confirmation:
./bin/vea route --json \
  --ai-evidence needs_prior_context=yes \
  --ai-evidence privacy_veto=no
# -> status: "ask", next_question.id: "confirm_private_intent", confirmation_required: true, selected_ids: []
```

</details>

<details>
<summary><strong>Synthetic Multi-Skill Example <em>(Labeled Synthetic — Only <code>memory</code> Is Real Today)</em></strong></summary>

Only `memory` is a real production skill in [`registry/router.json`](registry/router.json). Multi-skill selection and tie-breaking are verified offline using a **synthetic** 3-skill catalog (`synthetic: true` in [`tools/router/tests/test_router.py`](tools/router/tests/test_router.py)) containing `memory` (`requires_private_memory: true`), `testing`, and `deployment`:

- Independent posteriors when all three apply (`needs_prior_context=yes`, `needs_tests=yes`, `needs_deploy=yes`, `privacy_veto=no`):
  - `deployment`: `0.7500` (tied with `testing`, ordered first alphabetically)
  - `testing`: `0.7500`
  - `memory`: `0.7188`
  - `selected_ids`: `["deployment", "testing", "memory"]` (sum of independent scores = `2.2188`, proving zero cross-skill normalization)
- When `privacy_veto=yes` is applied, **only** `memory` is vetoed; non-private skills remain selectable independently.

</details>

---

<a id="tab-diagrams"></a>
## 4. Architecture & Lifecycle Diagrams

### Diagram 1 — Human & AI Two-Phase Routing and Selective Loading

```mermaid
sequenceDiagram
    actor Human as Human Owner
    participant AI as AI Agent / Caller
    participant Route as "./bin/vea route (Metadata Only)"
    participant Catalog as "registry/router.json"
    participant Load as "./bin/vea load (On Demand)"
    participant Cache as "Bounded SHA-256 Cache"

    AI->>Route: route --json (0 answers)
    Route->>Catalog: Read lightweight metadata & likelihoods
    Route-->>AI: status=ask, next_question=needs_prior_context (EER=0.407 bits)
    AI->>Human: Ask simple high-information question
    Human-->>AI: needs_prior_context=yes, privacy_veto=no
    AI->>Route: route --json --answer needs_prior_context=yes --answer privacy_veto=no
    Route-->>AI: status=ready, selected_ids=[memory], reasons
    AI->>Load: load --skill memory
    Load->>Cache: Lookup content-addressed SHA-256 blob
    Cache-->>Load: Verified SKILL.md (hit / miss / recovered)
    Load-->>AI: Verified SKILL.md text (no execution, no permissions)
```

### Diagram 2 — Adaptive Simple-to-Detailed Question Loop (Expected Entropy Reduction)

```mermaid
flowchart TD
    Start["Start: Load metadata catalog & deduplicate evidence"] --> Validate{"Inputs valid & no conflicting answers?"}
    Validate -- "No" --> Err["Return structured RouterValidationError"]
    Validate -- "Yes" --> Score["Compute independent Bayesian log-odds per skill"]
    Score --> StopCheck{"--stop set OR budget exhausted?"}
    StopCheck -- "Yes" --> Finalize["Finalize status: ready or none"]
    StopCheck -- "No" --> ConfirmGate{"AI-only evidence for private skill?"}
    ConfirmGate -- "Yes" --> AskConfirm["Ask confirm_private_intent (human required)"]
    ConfirmGate -- "No" --> VetoGate{"Private candidate & privacy_veto unanswered?"}
    VetoGate -- "Yes" --> AskVeto["Ask privacy_veto (simple safety gate)"]
    VetoGate -- "No" --> EER["Compute EER(q) in bits across unresolved skills"]
    EER --> GainCheck{"Best EER >= min_eer_bits?"}
    GainCheck -- "No" --> Finalize
    GainCheck -- "Yes" --> Pick["Pick simple tier first, else escalate to detailed (max EER - burden)"]
    Pick --> ReturnAsk["Return status=ask + next_question"]
```

### Diagram 3 — Router State Machine

```mermaid
stateDiagram-v2
    [*] --> Init: "Parse catalog & answers"
    Init --> Ask: "Unresolved uncertainty or safety gate pending"
    Ask --> Ask: "Answer unknown/skip or partial evidence"
    Ask --> ConfirmPrivate: "AI-only private candidate >= threshold"
    ConfirmPrivate --> Ready: "Human confirms yes & no veto"
    ConfirmPrivate --> Vetoed: "Human denies private intent"
    Ask --> Vetoed: "privacy_veto=yes (hard override)"
    Ask --> Ready: "One or more skills >= 0.65 & not vetoed"
    Ask --> None: "All skills < 0.65 or stopped with 0 selected"
    Vetoed --> Ready: "Non-private skills still >= 0.65"
    Vetoed --> None: "Zero unvetoed skills >= 0.65"
    Ready --> [*]: "Emit selected_ids & load command"
    None --> [*]: "Emit selected_ids=[] (load zero skills)"
```

### Diagram 4 — Independent Multi-Label Bayesian Log-Odds + Hard Privacy Veto

```mermaid
flowchart LR
    Prior["Per-skill Prior p0 -> logit(p0)"] --> Add["Add unique log(P(+)/P(-)) per answered question"]
    Abstain["unknown / skip -> log(1.0) = 0.0"] --> Add
    Add --> Sigmoid["Independent Score sigma(log_odds) (Uncalibrated, Not Normalized)"]
    Sigmoid --> Threshold{"score >= select_threshold?"}
    Veto["Hard Privacy Veto (privacy_veto=yes / deny)"] --> Gate{"Requires private memory?"}
    Threshold -- "Yes" --> Gate
    Threshold -- "No" --> NotSel["selected = false"]
    Gate -- "Vetoed or Unconfirmed AI" --> Blocked["vetoed / awaiting confirmation -> selected = false"]
    Gate -- "Allowed" --> Selected["selected = true (rank by -score, skill_id)"]
```

### Diagram 5 — On-Demand Loader, Content-Addressed Bounded Cache & Corrupt Recovery

```mermaid
flowchart TD
    Req["./bin/vea load --skill <id>"] --> Safe{"Registered skill_id & path inside skills/<id>/?"}
    Safe -- "No" --> SecErr["Reject: RouterSecurityError / RouterValidationError"]
    Safe -- "Yes" --> Lock["Acquire FileLock on cache.lock"]
    Lock --> IdxCheck{"index.json valid?"}
    IdxCheck -- "Corrupt" --> ResetIdx["Reset index cleanly (cache_recovered=true)"]
    IdxCheck -- "Valid" --> BlobCheck{"Cached <sha256>.blob matches expected SHA-256?"}
    ResetIdx --> BlobCheck
    BlobCheck -- "Valid Hit" --> Touch["Update LRU access_seq -> cache_status=hit"]
    BlobCheck -- "Missing or Hash Mismatch" --> ReadLocal["Read local SKILL.md & verify expected SHA-256"]
    ReadLocal --> Match{"SHA-256 matches catalog?"}
    Match -- "No" --> HashErr["Reject: RouterChecksumError"]
    Match -- "Yes" --> WriteBlob["Atomic write <sha256>.blob & enforce LRU max_entries / max_bytes"]
    WriteBlob --> AtomicIdx["Atomic write index.json -> cache_status=miss or recovered"]
    Touch --> Out["Return verified SKILL.md (zero conversation persisted)"]
    AtomicIdx --> Out
```

### Diagram 6 — Weekly Upstream Evolution, Verification & Local Delivery Lifecycle

```mermaid
flowchart LR
    Sources["34 Audited Public Sources (registry/sources.json)"] --> Watch["tools/watch (ETag 304 + HTML norm + classify)"]
    Watch --> Review["tools/review (dedupe + supersede stale pending + FileLock)"]
    Review --> Report["Local Weekly Reports Only (~/.local/state/vea/reports/)"]
    Report --> HumanRev["Explicit Human Review (No Auto-Adopt / No Auto-Publish)"]
    HumanRev --> Evals["Separated Evals (Validate -> Fixtures -> Replay -> Live Calibration)"]
    Evals --> Pkg["Deterministic Package + SHA-256 + Clean Install + Verified Rollback"]
```

---

<a id="tab-math-cache"></a>
## 5. Probability Math & Selective Cache Highlights

- **Transparent Bayesian log-odds (zero black box):** Every answer contributes $\Delta\ell_s = \ln(P(q=v \mid s=1) / P(q=v \mid s=0))$ to each skill independently. Scores are explicitly tagged `"calibrated": false` and `"normalized_across_skills": false`. See the full worked numerical derivation in [docs/probability-math.md](docs/probability-math.md).
- **Evidence hygiene:** Identical repeated `--answer` flags are deduplicated (`identical_duplicates_ignored`); conflicting answers for the same question raise `RouterValidationError`; human `--answer` overrides `--ai-evidence` without double-counting.
- **Selective on-demand cache:** `./bin/vea load` stores only content-addressed verified skill blobs under `.vea-state/skill-cache/` (`index.json` + `objects/<sha256>.blob`), enforces bounded LRU eviction (`max_entries` & `max_bytes`), auto-recovers from corrupt indexes or tampered blobs, and persists **zero** conversation data. See [docs/caching-and-loading.md](docs/caching-and-loading.md).

---

<a id="tab-ops"></a>
## 6. Verification, Testing, Weekly Pipeline & Packaging Commands

All commands run from the repository root with zero hardcoded workstation paths.

### 1. Static Validation (Registry, Router Catalog, Frozen Cases, Agent Skills Spec)

```bash
./bin/vea validate --field memory
```

### 2. Full Offline Automated Test Suites (Tools + Router + Regressions + Independent QA)

```bash
python3 -m unittest discover -s tools -t . -p "test_*.py" -v
python3 -m unittest discover -s evals/memory/tests -t . -v
python3 -m unittest discover -s qa/tests -t . -v
```

### 3. Self-Contained Offline End-to-End Demo

```bash
./bin/vea demo
```

### 4. Weekly Dry Run & Offline Local Persistence Check

```bash
# Dry run (read-only: zero writes to state, cache, or reports)
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/dry-check --date 2026-12-16 --dry-run

# Two consecutive offline runs (proves zero duplicate pending items/proposals and untouched skills/memory/)
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/local-demo --date 2026-12-16
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/local-demo --date 2026-12-16
```

### 5. Evaluation Layers (Strictly Separated)

```bash
# 1. Deterministic fixture layer (is_live_model_eval: false)
./bin/vea eval --mode deterministic --output .vea-state/eval-deterministic.json

# 2. Trace replay layer (is_live_model_eval: false)
./bin/vea eval --mode replay --trace /path/to/trace.json

# 3. Offline rescore layer (read-only replay over immutable raw run)
./bin/vea eval --mode rescore --saved-run .vea-state/cycle-3-108-merged.json --output .vea-state/cycle-3-rescored-report.json
```

### 6. Packaging, Clean Install Verification, Local Install, and Rollback

```bash
# Build deterministic tarball, .sha256, and manifest.json in dist/ (preserves prior versions)
./bin/vea package --field memory --version 0.1.0-experimental.3 --output-dir dist

# Verify clean temporary install with SHA-256 and Agent Skills spec validation
./bin/vea install --package dist/memory-0.1.0-experimental.3.tar.gz --channel experimental --verify-clean

# Install v2 -> upgrade to v3 -> verified rollback to v2 in a disposable directory
./bin/vea install --package dist/memory-0.1.0-experimental.2.tar.gz --target .vea-state/installed --channel experimental
./bin/vea install --package dist/memory-0.1.0-experimental.3.tar.gz --target .vea-state/installed --channel experimental
./bin/vea rollback --target .vea-state/installed --field memory
```

---

<a id="tab-docs"></a>
## 7. Deep-Dive Documentation & Repository Layout

### Linked Guides

| Guide | What You Will Find |
|---|---|
| [docs/router-walkthrough.md](docs/router-walkthrough.md) | Complete CLI walkthrough (human interactive, AI JSON loop, `simple`/`detailed`, `unknown`/`skip`/`--stop`, privacy veto, human confirmation, real & synthetic multi-skill examples) |
| [docs/probability-math.md](docs/probability-math.md) | Step-by-step worked numerical Bayesian log-odds & Expected Entropy Reduction example, deduplication, non-normalization, calibration disclaimer |
| [docs/caching-and-loading.md](docs/caching-and-loading.md) | On-demand `./bin/vea load`, SHA-256 verification, bounded LRU atomic cache, corrupt cache recovery, minimal private-repo sparse checkout |
| [docs/extending-vea.md](docs/extending-vea.md) | Adding a new skill field, authoring routing metadata & likelihoods, preserving skill portability |
| [docs/weekly-lifecycle.md](docs/weekly-lifecycle.md) | Upstream watch (34 sources), review queue & superseding, local reports only, disabled templates vs opt-in local timer |
| [docs/future-mcp.md](docs/future-mcp.md) | Planned / not-yet-implemented roadmap for future `manef.dev` MCP tool exposure |
| [docs/CONTRACTS.md](docs/CONTRACTS.md) | Shared interfaces, schemas, and change-classification contracts |
| [docs/evidence-report.md](docs/evidence-report.md) | Multi-cycle live calibration results (Cycles 1–3), separate offline rescore notes, and hash parity proof |
| [docs/review-notes.md](docs/review-notes.md) | QA triage, review decisions, weekly dedupe audit, and upstream compare outcomes |
| [ops/weekly-runbook.md](ops/weekly-runbook.md) | Operator runbook, rollback commands, and single-host scheduler hygiene |
| [qa/qa-report.md](qa/qa-report.md) | Independent Worker 10 QA audit report |

### Repository Layout (Single Source of Truth)

| Path | Role |
|---|---|
| `registry/config.json` | SSOT for project metadata, fields, Agent Skills spec limits, eval gate thresholds, watch schedule (`Asia/Jakarta`), and packaging rules |
| `registry/router.json` | Lightweight metadata-only routing index & Bayesian likelihood catalog (production contains only real `memory`) |
| `registry/sources.json` | SSOT for all 34 audited upstream sources with pinned SHAs/locators and verified rights status |
| `registry/locks/memory.lock.json` | Adopted candidate techniques, upstream evidence links, attribution notices, and release pointers (`last_adopted: null`, `published: false`) |
| `registry/decisions/memory.json` | Full technique ledger (`ADOPT`, `REJECT`, `DEFER`, `IGNORE`) — kept **outside** `skills/memory/` |
| `skills/memory/` | Portable Agent Skills package (`SKILL.md`, on-demand `references/*.md`, bundled `LICENSE`, and `NOTICE`) |
| `tools/router/` | Deterministic adaptive router (`catalog.py`, `engine.py`), selective on-demand SHA-256 cache loader (`loader.py`), and offline tests |
| `tools/watch/`, `tools/review/`, `tools/eval/`, `tools/package/` | Upstream watcher, atomic review state, synthetic eval harness, and deterministic packager/installer/rollback |
| `evals/memory/` | 12 frozen synthetic acceptance cases (`MEM-01`..`MEM-12`, SHA-256 verified) and 27 regression tests |
| `ops/` | Disabled scheduler examples (`ops/systemd/*.disabled`, `ops/cron/*.disabled`), weekly runbook, attribution inventory, and publication checklist |
| `qa/` | Independent QA audit suite (`qa/tests/test_qa_audit.py`) and report |
| `research/` | Verified skill shortlists, complementary methods, and license/provenance reuse matrix |

Private runtime state, caches, locks, reports, and build outputs stay under `.vea-state/` and `dist/` (both gitignored).

---

## Authorization & Safety Boundaries

- **Private repository & controlled release:** `https://github.com/rahmanef63/vea` is private; no public release, remote tag, or stable-channel promotion occurs automatically.
- **No skill execution or permission escalation:** `./bin/vea route` and `./bin/vea load` never execute skills, never grant host permissions, never perform implicit network downloads, and never persist user conversations.
- **Repo scheduler templates disabled by default:** `registry/config.json:watch.schedule_active` stays `false` and repo scheduler templates carry `.disabled` suffixes so fresh clones never auto-activate timers.
- **Untrusted upstream data & synthetic eval data:** Upstream scripts are never executed; all evaluation fixtures use synthetic users, projects, domains (`*.example.test`), and phone numbers (`555-01xx`).
