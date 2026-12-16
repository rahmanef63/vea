# VEA — Full Guide (Verify. Evolve. Adapt.)

**VEA** helps you and your AI assistant pick **only the skills a task actually needs** — zero, one, or several — before loading any skill file into context. It asks short, high-value questions, shows transparent Bayesian odds and reasons, enforces a hard privacy veto for private-memory skills, loads only the selected local `SKILL.md` with SHA-256 verification, and records optional local-only post-task feedback without storing prompts or raw answers.

**Example task:** *"Review this pull request diff and remember our release checklist preference for this project."*

```bash
# 1) Route using lightweight metadata only into an ephemeral temp file (never reads SKILL.md)
ROUTE_TMP=$(mktemp)
trap 'rm -f "$ROUTE_TMP"' EXIT
python3 vea.py route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer privacy_veto=no > "$ROUTE_TMP"
# -> status: "ready", selected_ids: ["code-review", "memory"], select_threshold: 0.55

# 2) Explicitly load ONLY the selected local SKILL.md files (SHA-256 verified + bounded cache)
python3 vea.py load --skill code-review --skill memory

# 3) Record local-only feedback via opaque task ID, then remove the ephemeral answer-bearing route JSON
#    (.vea-state/feedback/records.json stores ONLY route_fingerprint, predicted scores, and outcome labels)
python3 vea.py feedback record \
  --task-id task-2026-12-16-001 \
  --completed yes --label-origin human \
  --route-json "$ROUTE_TMP" \
  --helpful code-review --helpful memory --irrelevant clear-writing
rm -f "$ROUTE_TMP"
python3 vea.py feedback summary
```

- **Available experimental skills:** `memory` (`0.1.0-experimental.3`, governed with 12 frozen eval cases, unpublished); two experimental routing previews: `clear-writing` & `code-review` (`0.1.0-preview.1`, zero fake evals); five adapted experimental skills (`debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`, `0.1.0-experimental.1`, original prose with upstream audit, deterministic fixtures, bounded live benchmark, and optional on-demand model guidance via `load --model <profile-key>`); and the standalone router skill bundle [`vea.skill`](../vea.skill) (plain source: [`agents/vea/SKILL.md`](../agents/vea/SKILL.md)).
- **Runtime:** Pure Python 3 standard library (`python3 >= 3.10`, zero `pip install`, zero paid APIs, no PyPI/Bun package yet). Cross-platform launcher [`vea.py`](../vea.py) works on Linux, macOS, WSL, and Windows (`python vea.py ...`); `./bin/vea` remains available on POSIX shells.
- **Standalone offline HTML guide:** Open [`docs/vea-guide.html`](vea-guide.html) locally in any browser (interactive keyboard-accessible tabs, inline light/dark SVGs, zero CDN, zero repo files required once downloaded).
- **Repository:** `https://github.com/rahmanef63/vea`.
- **License & Source Attribution:** Original work is licensed under the standard **MIT License** ([LICENSE](../LICENSE), [NOTICE](../NOTICE), [LICENSE-NOTICE.md](../LICENSE-NOTICE.md)). Commercial use, modification, distribution, sublicensing, and resale are permitted provided that the retained copyright notice — `Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)` — and the standard MIT permission notice are kept in all copies or substantial portions of the Software. Upstream attributions and license terms are kept separately in [NOTICE](../NOTICE) and bundled inside `skills/memory/` and `vea.skill`.

---

## Navigation Tabs

| [Quick Start](#tab-quickstart) | [Human & AI Workflow](#tab-workflow) | [Worked Examples](#tab-examples) | [Architecture Diagrams (6)](#tab-diagrams) | [Feedback & Calibration](#tab-feedback) | [Skill Catalog](#tab-catalog) | [Verification & Ops](#tab-ops) | [Deep-Dive Docs](#tab-docs) |
|---|---|---|---|---|---|---|---|

---

<a id="tab-quickstart"></a>
## 1. Quick Start — Portable Install & Usage

VEA requires only **Git** and **Python 3.10+** (standard library only, no `curl | sh`, no root privileges, no global system changes, no overwriting existing user files).

### Default Portable Install (HTTPS Git Clone — Ready Immediately)

**Linux / macOS / WSL:**
```bash
git clone --depth 1 https://github.com/rahmanef63/vea.git vea && python3 vea/vea.py route --json
```

**Windows (PowerShell or CMD):**
```powershell
git clone --depth 1 https://github.com/rahmanef63/vea.git vea && python vea\vea.py route --json
```

*(Note: HTTPS clone requires no authentication once `rahmanef63/vea` is public. While private, use an authorized Git credential or SSH URL. Platform testing note: CLI and offline suites are executed directly on Linux/WSL with Python 3; Windows `msvcrt` lock and `ZoneInfo` fallback paths are verified via mocked unit tests rather than a native Windows host.)*

Run commands from the checkout root (or invoke `python3 "<path>/vea.py"` from any directory, including paths containing spaces):

```bash
# Ask the router for the highest-information next question (machine-readable JSON)
python3 vea.py route --json

# Or run the guided interactive terminal loop for humans
python3 vea.py route --interactive

# Load selected local skill(s) on demand (SHA-256 verified + bounded cache)
python3 vea.py load --skill code-review --skill memory
```

### Minimal Zero-Skills-First Sparse Checkout Alternative

If you want **zero `skills/` checked out on disk** until routing selects a match:

```bash
# 1) Minimal sparse clone with ONLY bin, registry, tools, and vea.py (zero skills/ on disk)
git clone --filter=blob:none --no-checkout https://github.com/rahmanef63/vea.git vea-minimal
cd vea-minimal
git sparse-checkout init --cone
git sparse-checkout set bin registry tools
git checkout main

# 2) Route using metadata ONLY (works with zero skills/ checked out)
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

# 3) Materialize ONLY the matched skill IDs from selected_ids and load on demand
git sparse-checkout add skills/code-review skills/memory
python3 vea.py load --skill code-review --skill memory
```

On subsequent `load --skill ...` calls, verified SHA-256 cache hits return directly from `.vea-state/skill-cache/` without reopening the source `SKILL.md`. See [caching-and-loading.md](caching-and-loading.md) for full details.

---

<a id="tab-workflow"></a>
## 2. Human Owner vs AI Agent Workflow

<details open>
<summary><strong>Tab A — Human Owner Workflow (Interactive or CLI)</strong></summary>

1. Run `python3 vea.py route --interactive` (or `--mode detailed` for fuller prompts and a 14-question budget; simple mode allows 10).
2. Answer short, high-information questions (`1`/`2`, `u` = unknown/abstain, `s` = skip, `q` = stop).
3. If private memory is forbidden for this session, answer `privacy_veto=yes` — a **hard veto** blocks `memory` regardless of score while keeping non-private skills (`clear-writing`, `code-review`, `debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`) selectable.
4. When `status` is `ready`, run `python3 vea.py load --skill <id>` for each selected skill, complete the task, and optionally log local-only outcome labels via `python3 vea.py feedback record`.

</details>

<details>
<summary><strong>Tab B — AI Agent Workflow (Stateless JSON Loop + Human Confirmation Gate)</strong></summary>

1. Call `python3 vea.py route --json` (or `python3 scripts/vea_cli.py route --json` inside an extracted `vea.skill`) with any known `--answer id=value` (human-confirmed) or `--ai-evidence id=value` (AI-observed, automatically discounted by `ai_evidence_weight = 0.60`).
2. Read `status` (`"ask"`, `"ready"`, or `"none"`):
   - If `"ask"`, present `next_question` (`prompt`, `choices`, `supports_unknown`, `supports_skip`) to the human.
   - Private-memory skills require **explicit human privacy clearance** (`--answer privacy_veto=no` or `--answer confirm_private_intent=yes`) and are withheld on `--stop`, `skip`, `unknown`, exhausted budget, or AI-only `--ai-evidence privacy_veto=no`.
   - If `"none"`, load **zero** skills and answer normally.
   - If `"ready"`, run `load --skill <id>` for each ID in `selected_ids`.
3. Never assume VEA grants permissions or executes skills (`safety.permissions_granted: false`, `safety.skills_executed: false`, `safety.conversation_persisted: false`).

</details>

---

<a id="tab-examples"></a>
## 3. Worked Examples (Real Single, Multi-Skill, No-Match, Privacy Veto & Post-Task Feedback)

<details open>
<summary><strong>Real Example 1 — Selecting Both Preview Skills (<code>clear-writing</code> + <code>code-review</code>, Zero Private Memory)</strong></summary>

```bash
python3 vea.py route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=yes \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no
```

Result:
- `status`: `"ready"`
- `selected_ids`: `["clear-writing", "code-review"]` (each scores `0.7500` independently; sum `1.50 > 1.0`, deterministic alphabetical tie-break; zero privacy question asked)
- `recommended_load_command`: `"./bin/vea load --skill clear-writing --skill code-review"` (or `python3 vea.py load --skill clear-writing --skill code-review`)

</details>

<details>
<summary><strong>Real Example 2 — Selecting <code>memory</code> + <code>code-review</code> & Recording Post-Task Feedback</strong></summary>

```bash
ROUTE_TMP=$(mktemp)
trap 'rm -f "$ROUTE_TMP"' EXIT

python3 vea.py route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer privacy_veto=no > "$ROUTE_TMP"

python3 vea.py load --skill code-review --skill memory

# Ephemeral $ROUTE_TMP contains full answers and is deleted right after recording;
# .vea-state/feedback/records.json stores only route_fingerprint, predicted scores, and outcome labels.
python3 vea.py feedback record \
  --task-id task-2026-12-16-002 \
  --completed yes --label-origin human \
  --route-json "$ROUTE_TMP" \
  --helpful code-review --helpful memory --irrelevant clear-writing \
  --baseline-tokens 11000 --actual-tokens 9200
rm -f "$ROUTE_TMP"

python3 vea.py feedback summary --label-origin human
```

</details>

<details>
<summary><strong>Real Example 3 — No-Match (Pure General Knowledge -> <code>status: "none"</code>)</strong></summary>

```bash
python3 vea.py route --json \
  --answer needs_prior_context=no \
  --answer needs_code_review=no \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no
# -> status: "none", selected_ids: [], zero privacy questions asked, zero skills loaded
```

</details>

<details>
<summary><strong>Real Example 4 — Hard Privacy Veto Blocks <code>memory</code> While Retaining <code>code-review</code></strong></summary>

```bash
python3 vea.py route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer privacy_veto=yes
# -> status: "ready", selected_ids: ["code-review"], memory.vetoed: true
```

</details>

<details>
<summary><strong>Synthetic Multi-Skill Tie-Break & Cache Test <em>(Labeled Synthetic)</em></strong></summary>

Offline synthetic multi-skill tests in [`tools/router/tests/test_router.py`](../tools/router/tests/test_router.py) (`synthetic: true`) also verify 3-skill catalogs (`deployment`, `testing`, `memory`) for order-independent tie-breaking (`["deployment", "testing", "memory"]`), bounded LRU eviction (`max_entries` & `max_bytes`), and corrupt cache recovery.

</details>

---

<a id="tab-diagrams"></a>
## 4. Architecture & Lifecycle Diagrams

Each diagram is rendered as crisp light/dark custom SVG (via GitHub-safe `<picture>`) with its original Mermaid diagram preserved immediately below as a fallback.

### Diagram 1 — Human & AI Two-Phase Routing and Selective Loading

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/01-two-phase-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/diagrams/01-two-phase-light.svg">
  <img alt="Two-phase human and AI routing and selective on-demand loading" src="assets/diagrams/01-two-phase-light.svg">
</picture>

<details>
<summary>Mermaid fallback — Diagram 1</summary>

```mermaid
sequenceDiagram
    actor Human as Human Owner
    participant AI as AI Agent / Caller
    participant Route as "vea route (Metadata Only)"
    participant Catalog as "registry/router.json"
    participant Load as "vea load (On Demand)"
    participant Cache as "Bounded SHA-256 Cache"

    AI->>Route: route --json (0 answers)
    Route->>Catalog: Read lightweight metadata & likelihoods
    Route-->>AI: status=ask, next_question (highest EER simple Q)
    AI->>Human: Ask simple high-information question
    Human-->>AI: answers + explicit privacy clearance
    AI->>Route: route --json --answer ...
    Route-->>AI: status=ready, selected_ids, route_fingerprint, reasons
    AI->>Load: load --skill ...
    Load->>Cache: Lookup content-addressed SHA-256 blob
    Cache-->>Load: Verified SKILL.md (hit / miss / recovered)
    Load-->>AI: Verified SKILL.md text (no execution, no permissions)
```

</details>

### Diagram 2 — Adaptive Simple-to-Detailed Question Loop (Expected Entropy Reduction)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/02-adaptive-loop-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/diagrams/02-adaptive-loop-light.svg">
  <img alt="Adaptive simple-to-detailed expected entropy reduction loop" src="assets/diagrams/02-adaptive-loop-light.svg">
</picture>

<details>
<summary>Mermaid fallback — Diagram 2</summary>

```mermaid
flowchart TD
    Start["Start: Load metadata catalog & deduplicate evidence"] --> Validate{"Inputs valid & no conflicting answers?"}
    Validate -- "No" --> Err["Return structured RouterValidationError"]
    Validate -- "Yes" --> Score["Compute independent Bayesian log-odds (fsum + damping + AI weight)"]
    Score --> StopCheck{"--stop set OR budget exhausted?"}
    StopCheck -- "Yes" --> Finalize["Finalize status: ready or none"]
    StopCheck -- "No" --> ConfirmGate{"AI-only evidence for private skill?"}
    ConfirmGate -- "Yes" --> AskConfirm["Ask confirm_private_intent (human required)"]
    ConfirmGate -- "No" --> VetoGate{"Private candidate & privacy_veto unanswered?"}
    VetoGate -- "Yes" --> AskVeto["Ask privacy_veto (simple safety gate)"]
    VetoGate -- "No" --> EER["Compute EER(q) in bits; skip EER - burden <= 0"]
    EER --> GainCheck{"Any positive net-gain question >= min_eer_bits?"}
    GainCheck -- "No" --> Finalize
    GainCheck -- "Yes" --> Pick["Pick simple tier first, else escalate to detailed"]
    Pick --> ReturnAsk["Return status=ask + next_question"]
```

</details>

### Diagram 3 — Router State Machine & Human Privacy Clearance

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/03-state-machine-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/diagrams/03-state-machine-light.svg">
  <img alt="Router state machine and human privacy clearance" src="assets/diagrams/03-state-machine-light.svg">
</picture>

<details>
<summary>Mermaid fallback — Diagram 3</summary>

```mermaid
stateDiagram-v2
    [*] --> Init: "Parse catalog & deduplicate answers"
    Init --> Ask: "Unresolved uncertainty or safety gate pending"
    Ask --> Ask: "Answer unknown/skip or partial evidence"
    Ask --> ConfirmPrivate: "AI-only private candidate >= threshold"
    ConfirmPrivate --> Ready: "Human confirms yes & no veto"
    ConfirmPrivate --> Vetoed: "Human denies private intent"
    Ask --> Vetoed: "privacy_veto=yes (hard override)"
    Ask --> Ready: "Eligible skills >= threshold & private human-cleared"
    Ask --> None: "Zero eligible skills or private withheld without clearance"
    Vetoed --> Ready: "Non-private skills still >= threshold"
    Vetoed --> None: "Zero unvetoed skills >= threshold"
    Ready --> [*]: "Emit selected_ids, route_fingerprint & load command"
    None --> [*]: "Emit selected_ids=[] (load zero skills)"
```

</details>

### Diagram 4 — Independent Multi-Label Bayesian Odds, Correlated Damping & Hard Veto

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/04-bayesian-odds-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/diagrams/04-bayesian-odds-light.svg">
  <img alt="Independent multi-label Bayesian log-odds with damping and hard veto" src="assets/diagrams/04-bayesian-odds-light.svg">
</picture>

<details>
<summary>Mermaid fallback — Diagram 4</summary>

```mermaid
flowchart LR
    Prior["Per-skill Prior p0 -> logit(p0)"] --> Add["Canonical fsum: correlated gamma^k (0.65) x source weight (human 1.0 / AI 0.60)"]
    Abstain["unknown / skip -> log(1.0) = 0.0"] --> Add
    Add --> Sigmoid["Independent Score sigma(log_odds) (Optional Opt-In Calibration)"]
    Sigmoid --> Threshold{"score >= select_threshold?"}
    Veto["Hard Privacy Veto or Missing Human Clearance"] --> Gate{"Requires private memory?"}
    Threshold -- "Yes" --> Gate
    Threshold -- "No" --> NotSel["selected = false"]
    Gate -- "Vetoed or Uncleared" --> Blocked["withheld / vetoed -> selected = false"]
    Gate -- "Allowed" --> Selected["selected = true (rank by -score, skill_id)"]
```

</details>

### Diagram 5 — Selective On-Demand Loader, Bounded Cache & Corrupt Recovery

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/05-selective-cache-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/diagrams/05-selective-cache-light.svg">
  <img alt="Selective loader bounded SHA-256 cache and corrupt recovery" src="assets/diagrams/05-selective-cache-light.svg">
</picture>

<details>
<summary>Mermaid fallback — Diagram 5</summary>

```mermaid
flowchart TD
    Req["vea load --skill <id>"] --> Safe{"Registered skill_id & trusted local path?"}
    Safe -- "No" --> SecErr["Reject: RouterSecurityError / RouterValidationError"]
    Safe -- "Yes" --> Lock["Acquire FileLock on cache.lock"]
    Lock --> IdxCheck{"index.json valid?"}
    IdxCheck -- "Corrupt" --> ResetIdx["Reset index cleanly (cache_recovered=true)"]
    IdxCheck -- "Valid" --> BlobCheck{"Cached <sha256>.blob matches expected SHA-256?"}
    ResetIdx --> BlobCheck
    BlobCheck -- "Valid Hit" --> Touch["Update LRU access_seq -> hit (source SKILL.md NOT reopened)"]
    BlobCheck -- "Missing or Hash Mismatch" --> ReadLocal["Read local payload & verify expected SHA-256"]
    ReadLocal --> Match{"SHA-256 matches catalog?"}
    Match -- "No" --> HashErr["Reject: RouterChecksumError"]
    Match -- "Yes" --> WriteBlob["Atomic write <sha256>.blob & enforce LRU max_entries / max_bytes"]
    WriteBlob --> AtomicIdx["Atomic write index.json -> cache_status=miss or recovered"]
    Touch --> Out["Return verified SKILL.md (zero conversation persisted)"]
    AtomicIdx --> Out
```

</details>

### Diagram 6 — Post-Task Feedback, Opt-In Calibration & Weekly Evolution Lifecycle

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/06-feedback-lifecycle-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/diagrams/06-feedback-lifecycle-light.svg">
  <img alt="Post-task feedback, opt-in calibration, and weekly upstream evolution lifecycle" src="assets/diagrams/06-feedback-lifecycle-light.svg">
</picture>

<details>
<summary>Mermaid fallback — Diagram 6</summary>

```mermaid
flowchart LR
    Feedback["Local Post-Task Feedback (.vea-state/feedback/records.json)"] --> Summary["Deterministic Summary (Brier, precision, recall, safe nulls)"]
    Summary --> Cal["Opt-In Human Calibration (holdout gate + rollback)"]
    Sources["39 Monitored Sources (34 Memory + 5 Adapted Skills)"] --> Watch["tools/watch (ETag 304 + HTML norm + classify)"]
    Watch --> Review["tools/review (dedupe + supersede stale pending + FileLock)"]
    Review --> Report["Local Weekly Reports Only -> Human Review -> Evals -> Package/Rollback"]
```

</details>

---

<a id="tab-feedback"></a>
## 5. Post-Task Feedback, Algorithm Audit & Opt-In Calibration

- **Local-only post-task feedback:** `python3 vea.py feedback record` links tasks via versioned `route_fingerprint` (`rfp-v1:...`) and opaque `--task-id` (atomic dedupe, zero prompts/raw answers/secrets, excluded from Git). `python3 vea.py feedback summary` computes Brier score, precision, recall, F1, FPR, and optional token deltas with safe `null` values.
- **Opt-in deterministic calibration:** `python3 vea.py calibrate fit --activate` uses **explicit `human` labels only**, enforces minimum sample & held-out validation gates (rejecting bad or insufficient fits), keeps metadata priors transparent, and supports verified `python3 vea.py calibrate rollback`.
- **Default improved policy (`select_threshold = 0.55`, `group_damping = 0.65`, `ai_evidence_weight = 0.60`):** Applies the training-derived `0.55` threshold (selected strictly on the 120-case synthetic training split, never on holdout/blind cases) while `--scoring-policy baseline` preserves the original `main` (`57d47b8`) undamped formula and `0.65` threshold. AI-only evidence for private memory still requires explicit human confirmation (`confirm_private_intent`).
- **Frozen synthetic out-of-sample benchmark (historical 3-skill catalog: 90 holdout cases + 90 precommitted blind cases; baseline = previous `main` `57d47b8` formula; preserved unchanged, new adapted skills not selected when unanswered):**
  - Holdout (`seed=20261216`): Brier improved `0.1374 -> 0.1220` (`95% CI [+0.0050, +0.0289]`); at unchanged `0.65`, recall dropped `90.7% -> 82.6%` (`+7` misses vs `-4` FP); with the training-only guarded threshold (`0.55`, fit strictly on 120 train cases), recall stayed `89.5%`, precision improved `69.0% -> 70.0%`, and FP dropped `35 -> 33`.
  - Precommitted blind seed (`seed=20261231`, zero tuning): Brier improved `0.1287 -> 0.1118` (`95% CI [+0.0053, +0.0293]`), train-guarded `0.55` achieved `71.7%` precision (`+1.1pp`), `87.7%` recall (`-1.2pp`), FP `30 -> 28`.
  - Full tables, tradeoffs, and limitations: [feedback-and-calibration.md](feedback-and-calibration.md).

---

<a id="tab-catalog"></a>
## 6. Skill Catalog (Governed vs Experimental Routing Previews)

| Skill ID | Version | Status | Behavioral Eval | Private Memory | Load Command |
|---|---|---|---|---:|---|
| `memory` | `0.1.0-experimental.3` | **Governed experimental** | 12 frozen cases (Cycles 1–3) | **Yes** | `python3 vea.py load --skill memory` |
| `clear-writing` | `0.1.0-preview.1` | **Experimental routing preview** | None yet (no fake evals) | No | `python3 vea.py load --skill clear-writing` |
| `code-review` | `0.1.0-preview.1` | **Experimental routing preview** | None yet (no fake evals) | No | `python3 vea.py load --skill code-review` |
| `debugging` | `0.1.0-experimental.1` | **Experimental adapted** | Deterministic fixtures + bounded live benchmark | No | `python3 vea.py load --skill debugging` |
| `requirements` | `0.1.0-experimental.1` | **Experimental adapted** | Deterministic fixtures + bounded live benchmark | No | `python3 vea.py load --skill requirements` |
| `codebase-map` | `0.1.0-experimental.1` | **Experimental adapted** | Deterministic fixtures + bounded live benchmark | No | `python3 vea.py load --skill codebase-map` |
| `concise-output` | `0.1.0-experimental.1` | **Experimental adapted** | Deterministic fixtures + bounded live benchmark | No | `python3 vea.py load --skill concise-output` |
| `ui-audit` | `0.1.0-experimental.1` | **Experimental adapted** | Deterministic fixtures + bounded live benchmark | No | `python3 vea.py load --skill ui-audit` |

Optional on-demand model guidance for adapted skills: pass `load --model <profile-key>` (for example `concise-output --model ollama-cloud/deepseek-v4.1-flash:1214` for the validated exact-model safe-removal profile) or `--include-reference fallback-guidance.md`. Unknown keys return only the concise fallback checklist; `--model` never selects or switches an operator model. See [model-guidance.md](model-guidance.md).

Read-only inventory context and full multi-skill examples live in [skill-catalog.md](skill-catalog.md). For the standalone portable router meta-skill, see [`vea.skill`](../vea.skill) and [`agents/vea/SKILL.md`](../agents/vea/SKILL.md).

---

<a id="tab-ops"></a>
## 7. Verification, Testing, Docs Render & Packaging Commands

All commands run from the repository root with zero hardcoded workstation paths.

```bash
# 1. Static validation (registry, router catalog, frozen cases, Agent Skills spec)
python3 vea.py validate --field memory

# 2. Full offline automated test suites (tools + router/feedback/calibration + regressions + QA)
python3 -m unittest discover -s tools -t . -p "test_*.py" -v
python3 -m unittest discover -s evals/memory/tests -t . -v
python3 -m unittest discover -s qa/tests -t . -v

# 3. Verify zero drift between canonical Markdown, custom SVGs, standalone HTML, and vea.skill
python3 tools/docs/render_docs.py --check
python3 -m tools.package.vea_skill --check

# 4. Self-contained offline end-to-end demo
python3 vea.py demo

# 5. Weekly offline dry run (zero persistent writes)
python3 vea.py weekly --fixtures relevant_update --state-dir .vea-state/dry-check --date 2026-12-16 --dry-run

# 6. Packaging, clean install verification, and verified rollback
python3 vea.py package --field memory --version 0.1.0-experimental.3 --output-dir dist
python3 vea.py install --package dist/memory-0.1.0-experimental.3.tar.gz --channel experimental --verify-clean
python3 vea.py rollback --target .vea-state/installed --field memory
```

---

<a id="tab-docs"></a>
## 8. Deep-Dive Documentation & Repository Layout

### Linked Guides

| Guide | What You Will Find |
|---|---|
| [vea-guide.html](vea-guide.html) | Offline standalone HTML guide (keyboard-accessible tabs, inline light/dark SVGs, zero CDN, single-file downloadable) |
| [resources.md](resources.md) | First-party VEA skills (8 total), 39 monitored sources (34 Memory + 5 adapted) with Memory refs kept distinct, and dated external resources catalog |
| [model-guidance.md](model-guidance.md) | Core + optional on-demand model guidance design, measurable model-agnostic objective, and bounded live benchmark results |
| [upstream-five-audit.md](upstream-five-audit.md) | Pinned upstream file/license/NOTICE audit for the five adapted experimental skills |
| [router-walkthrough.md](router-walkthrough.md) | Complete CLI walkthrough (human interactive, AI JSON loop, `simple`/`detailed`, `unknown`/`skip`/`--stop`, privacy clearance, hard veto) |
| [feedback-and-calibration.md](feedback-and-calibration.md) | Local post-task feedback CLI, deterministic metrics, opt-in human calibration, rollback, and frozen synthetic out-of-sample + blind benchmarks |
| [skill-catalog.md](skill-catalog.md) | All 8 registered skills (`memory`, 2 previews, 5 adapted experimental), governance separation, routing examples, and optional model guidance |
| [probability-math.md](probability-math.md) | Step-by-step Bayesian log-odds, correlated damping, AI reliability discount, Expected Entropy Reduction, and non-normalization rules |
| [caching-and-loading.md](caching-and-loading.md) | On-demand `load`, SHA-256 verification, bounded LRU atomic cache, corrupt cache recovery, minimal zero-skills sparse checkout |
| [extending-vea.md](extending-vea.md) | Adding a new skill field, authoring routing metadata & likelihoods, preserving skill portability |
| [weekly-lifecycle.md](weekly-lifecycle.md) | Upstream watch (39 sources: 34 Memory refs distinct + 5 adapted skill sources), review queue & superseding, source-to-skill routing, local reports only, disabled templates vs opt-in local timer |
| [future-mcp.md](future-mcp.md) | Planned / not-yet-implemented roadmap for future `manef.dev` MCP tool exposure |
| [CONTRACTS.md](CONTRACTS.md) | Shared interfaces, schemas, and change-classification contracts |
| [evidence-report.md](evidence-report.md) | Multi-cycle live calibration results for `memory` (Cycles 1–3), separate offline rescore notes, and hash parity proof |
| [review-notes.md](review-notes.md) | QA triage, review decisions, weekly dedupe audit, and upstream compare outcomes |
| [CHANGELOG.md](../CHANGELOG.md) | Chronological project updates |
| [ops/weekly-runbook.md](../ops/weekly-runbook.md) | Operator runbook, rollback commands, and single-host scheduler hygiene |
| [qa/qa-report.md](../qa/qa-report.md) | Independent Worker 10 QA audit report |

### Repository Layout (Single Source of Truth)

| Path | Role |
|---|---|
| `vea.py`, `bin/vea` | Cross-platform Python 3.10+ CLI launcher (`vea.py`) and POSIX wrapper (`bin/vea`) |
| `vea.skill`, `agents/vea/` | Deterministic standalone portable `vea.skill` ZIP bundle + canonical plain `agents/vea/SKILL.md` source |
| `registry/config.json` | SSOT for project metadata, fields, Agent Skills spec limits, eval gate thresholds, watch schedule, and packaging rules |
| `registry/router.json` | Lightweight metadata-only routing index & Bayesian likelihood catalog (`memory` + preview `clear-writing`, `code-review`) |
| `registry/sources.json`, `registry/locks/memory.lock.json`, `registry/decisions/memory.json` | Versioned upstream provenance (39 monitored sources total; 34 governed Memory refs kept distinct + 5 adapted skill upstreams), adopted candidate techniques, and full decision ledger (kept **outside** `skills/`) |
| `skills/memory/` | Governed experimental Agent Skills package (`0.1.0-experimental.3`, byte-identical) |
| `skills/clear-writing/`, `skills/code-review/` | Original portable English experimental routing previews (`0.1.0-preview.1`) |
| `skills/{debugging,requirements,codebase-map,concise-output,ui-audit}/` | Five adapted experimental skills (`0.1.0-experimental.1`) with original core prose, pinned upstream NOTICE/LICENSE, fallback checklist, and optional evidenced model guidance |
| `evals/skills/` | Frozen synthetic tasks, deterministic fixtures, sanitized benchmark results, and `tools/eval/skill_benchmark.py` runner |
| `tools/router/` | Deterministic router (`catalog.py`, `engine.py`), bounded SHA-256 loader (`loader.py`), feedback (`feedback.py`), opt-in calibration (`calibration.py`), frozen benchmark (`benchmark.py`), and tests |
| `tools/docs/` | Reproducible stdlib SVG & standalone offline HTML renderer (`render_docs.py`) and drift tests |
| `tools/watch/`, `tools/review/`, `tools/eval/`, `tools/package/` | Upstream watcher, atomic review state, synthetic eval harness, and deterministic packager (`bundler.py`, `vea_skill.py`)/installer/rollback |
| `evals/memory/`, `evals/router/` | 12 frozen synthetic memory acceptance cases + frozen synthetic router out-of-sample & blind benchmarks |
| `docs/assets/diagrams/`, `docs/vea-guide.html` | Generated light/dark custom SVG diagrams and standalone offline HTML guide |
| `ops/`, `qa/`, `research/` | Disabled scheduler templates, runbooks, independent QA suite, and verified source research |

Private runtime state, feedback records, calibrations, caches, reports, and build outputs stay under `.vea-state/` and `dist/` (both gitignored).

---

## Authorization & Safety Boundaries

- **Controlled releases:** No public package release, remote tag, or stable-channel promotion occurs automatically.
- **No skill execution, telemetry, or silent weight updates:** `route`, `load`, `feedback`, and `calibrate` never execute skills, never grant permissions, never download implicitly, never phone home, and never store prompts or raw private answers.
- **Repo scheduler templates disabled by default:** `registry/config.json:watch.schedule_active` stays `false` and repo scheduler templates carry `.disabled` suffixes.
- **Untrusted upstream data & synthetic eval data:** Upstream scripts are never executed; all evaluation fixtures use synthetic users, projects, and domains (`*.example.test`).
