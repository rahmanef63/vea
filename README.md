# VEA — Verify. Evolve. Adapt.

VEA turns verified techniques from multiple independent public sources into one small, portable AI skill per field. A new upstream commit triggers review; only demonstrated improvements qualify for adoption; a weekly run ending with no skill change is a normal, valid outcome.

- **Active field:** `memory` (`skills/memory/`, currently `0.1.0-experimental.3`, unpublished; prior `.1` & `.2` preserved in `dist/` for rollback testing)
- **Next fields:** Add a new entry in `registry/config.json`, reuse `registry/sources.json`, `registry/locks/<field>.lock.json`, `registry/decisions/<field>.json`, `evals/<field>/cases/`, and the same watch/review/eval/package CLI.
- **Runtime:** Pure Python 3 standard library (`python3 >= 3.10`, zero pip installs, Rp0 paid APIs).
- **Repository:** `https://github.com/rahmanef63/vea` (private).
- **License & Source Attribution:** Original work is licensed under the standard **MIT License** ([LICENSE](LICENSE), [NOTICE](NOTICE), [LICENSE-NOTICE.md](LICENSE-NOTICE.md)). Commercial use, modification, distribution, sublicensing, and resale are permitted provided that the retained copyright notice — `Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)` — and the standard MIT permission notice are kept in all copies or substantial portions of the Software. Upstream third-party attributions and license terms are kept separately in [NOTICE](NOTICE) and bundled inside the installable `skills/memory/` package (`LICENSE` + `NOTICE`).

---

## Repository Layout (Single Source of Truth)

| Path | Role |
|---|---|
| `registry/config.json` | SSOT for project metadata, fields, Agent Skills spec limits, eval gate thresholds, watch schedule (`Asia/Jakarta`), and packaging rules |
| `registry/sources.json` | SSOT for all 34 audited upstream sources (17 public skill repos + 17 complementary methods) with pinned SHAs/locators and verified rights status |
| `registry/locks/memory.lock.json` | Per-skill adopted candidate techniques, exact upstream evidence links, attribution notices, and release pointers (`last_adopted: null`, `published: false`) |
| `registry/decisions/memory.json` | Complete technique ledger (`ADOPT` candidates, `REJECT`, `DEFER` with `next_review_date`, `IGNORE`) — kept **outside** `skills/memory/` |
| `skills/memory/` | Portable Agent Skills package (`SKILL.md` + on-demand `references/conflict-and-forgetting.md` and `references/privacy-and-isolation.md`) |
| `research/` | Verified shortlists (`research/skills/`), complementary methods (`research/methods/`), and license/provenance reuse matrix (`research/rights/`) |
| `evals/memory/cases/` | 12 frozen synthetic memory acceptance cases (`MEM-01`..`MEM-12`, including 6 CRITICAL cases) with SHA-256 freeze manifest (`suite-index.json`) |
| `tools/watch/` | Upstream source watcher with unique-ref deduplication, conditional `ETag`/`If-Modified-Since` (`304`), bounded retries, and change classification |
| `tools/review/` | Persistent atomic review state (`last_seen`/`last_reviewed`/`last_adopted`), deduplication, overdue deferred queue, crash recovery, `FileLock`, reports, and Neon weekly prompt |
| `tools/eval/` | Synthetic memory store, operation recorder, mechanical scorer, deterministic fixtures, trace replay, gate evaluator, and clean-session live behavioral runner |
| `tools/package/` | Agent Skills spec validator, deterministic `.tar.gz` + `.sha256` + `manifest.json` bundler, clean install verifier, and checksum-verified local rollback |
| `ops/` | Disabled scheduler examples (`ops/systemd/*.disabled`, `ops/cron/*.disabled`, Monday `07:00 Asia/Jakarta`) and manual weekly runbook (`ops/weekly-runbook.md`) |
| `qa/` | Independent QA audit suite (`qa/tests/test_qa_audit.py`) and audit report (`qa/qa-report.md`) |
| `docs/` | Shared contracts (`docs/CONTRACTS.md`), evidence report (`docs/evidence-report.md`), and local review notes (`docs/review-notes.md`) |

Private runtime state, locks, caches, reports, proposals, and build outputs live under `.vea-state/` and `dist/` (both gitignored).

---

## Quick Start & Verified Commands

Run all commands from the repository root. Zero hardcoded workstation paths are used.

### 1. Setup & Environment Check

```bash
python3 --version          # Requires Python 3.10+ (stdlib only, no pip install needed)
./bin/vea --help
```

### 2. Static Validation (Registry, Frozen Cases, Agent Skills Spec)

```bash
./bin/vea validate --field memory
```

### 3. Automated Test Suites (Unit, CLI Integration, Cycle 2 Regressions, Independent QA)

```bash
python3 -m unittest discover -s tools -t . -p "test_*.py" -v
python3 -m unittest discover -s evals/memory/tests -t . -v
python3 -m unittest discover -s qa/tests -t . -v
```

### 4. Self-Contained Offline End-to-End Demo

Runs spec validation, frozen-case SHA-256 check, 12 positive + 8 negative deterministic fixtures, deterministic trace replay, two consecutive weekly dry runs (zero duplicates, zero writes, stable skill untouched), deterministic packaging, clean temporary install, upgrade, and rollback:

```bash
./bin/vea demo
```

### 5. Weekly Dry Run & Persistent Local Weekly Run

Dry run (read-only: zero writes to `review-state.json`, `watch-cache.json`, reports, or proposals):

```bash
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/dry-check --date 2026-12-16 --dry-run
```

Two consecutive persistent local offline runs (proves zero duplicate pending items/proposals and untouched `skills/memory/`):

```bash
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/local-demo --date 2026-12-16
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/local-demo --date 2026-12-16
```

Live public read-only GitHub source check (unauthenticated HTTPS with conditional `ETag` caching; capped to 3 sources):

```bash
./bin/vea weekly --live --source-ids claude-memory-skill-hanfang,recall-loom-frappucc1no,operator-memory-aerovato --state-dir .vea-state/live-watch
```

### 6. Evaluation Layers (Strictly Separated)

1. **Deterministic fixture layer** (`is_live_model_eval: false` — validates store, recorder, and mechanical scorer on positive & negative traces):
   ```bash
   ./bin/vea eval --mode deterministic --output .vea-state/eval-deterministic.json
   ```
2. **Replay layer** (`is_live_model_eval: false` — replays a saved trace JSON and confirms bit-identical scores):
   ```bash
   ./bin/vea eval --mode replay --trace /path/to/trace.json
   ```
3. **Rescore layer** (`is_live_model_eval: false` — replays a saved raw live run through the current scorer without modifying the immutable raw JSON):
   ```bash
   ./bin/vea eval --mode rescore --saved-run .vea-state/eval-live-108-merged.json --output .vea-state/cycle-1-rescored-report.json
   ```
4. **Live behavioral layer** (`is_live_model_eval: true` — invokes `opencode run --standalone -m ollama-cloud/deepseek-v4.1-flash:1214 --format json --archived` inside an isolated temporary `XDG_CONFIG_HOME` + clean working directory with `instructions: []`, `mcp: {}`, and zero `evals/` or `reference_behavior` exposure):
   ```bash
   ./bin/vea eval --mode live --cases MEM-03,MEM-07,MEM-08 --arms A_no_skill,B_reference,C_candidate --repetitions 1 --max-steps 8 --timeout 120 --max-infra-retries 2 --output .vea-state/eval-live-smoke.json
   ```

### 7. Packaging, Clean Install Verification, Local Install, and Rollback

```bash
# Build deterministic tarball, .sha256, and manifest.json in dist/ (preserves prior versions)
./bin/vea package --field memory --version 0.1.0-experimental.2 --output-dir dist

# Verify clean temporary install with SHA-256 and Agent Skills spec validation
./bin/vea install --package dist/memory-0.1.0-experimental.2.tar.gz --channel experimental --verify-clean

# Install v1 -> upgrade to v2 -> rollback to v1 in a disposable workspace
./bin/vea install --package dist/memory-0.1.0-experimental.1.tar.gz --target .vea-state/installed --channel experimental
./bin/vea install --package dist/memory-0.1.0-experimental.2.tar.gz --target .vea-state/installed --channel experimental
./bin/vea rollback --target .vea-state/installed --field memory
```

---

## Adding a Second Field

1. Add the field entry under `fields.<new_field>` in `registry/config.json`.
2. Append verified sources to `registry/sources.json` with `"fields": ["<new_field>"]` after provenance/license review.
3. Freeze synthetic cases under `evals/<new_field>/cases/` with a SHA-256 `suite-index.json`.
4. Create `registry/locks/<new_field>.lock.json`, `registry/decisions/<new_field>.json`, and `skills/<new_field>/SKILL.md`.
5. Run `./bin/vea validate --field <new_field>`, `eval`, `weekly`, `package`, `install`, and `rollback` using the exact same contracts.

---

## Authorization & Safety Boundaries

- **Private repository & controlled release:** `https://github.com/rahmanef63/vea` is private; no public release, remote tag, or stable-channel promotion is performed automatically.
- **Repo scheduler templates disabled by default:** `registry/config.json:watch.schedule_active` stays `false` and repo files under `ops/systemd/` and `ops/cron/` carry `.disabled` suffixes so fresh clones never auto-activate timers. Host-specific user-level monitoring (when explicitly authorized) writes local reports only outside Git (`~/.local/state/vea`) and never auto-modifies skills, pushes, opens PRs, or publishes.
- **Untrusted upstream data:** Upstream scripts are never executed and upstream dependencies are never installed.
- **Zero secrets & synthetic eval data:** All evaluation fixtures use synthetic users, projects, domains (`*.example.test`), and phone numbers (`555-01xx`).
