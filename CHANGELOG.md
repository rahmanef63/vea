# Changelog

All notable changes to VEA (Verify. Evolve. Adapt.) are documented in this file.

## [0.1.0-experimental] — 2026-12-16

### v2 Concise-Output Safe-Removal Model Guidance (DeepSeek 1214)
- Added frozen fresh synthetic advisory-only safe data removal tasks ([`evals/skills/concise-v2-tasks.json`](evals/skills/concise-v2-tasks.json)) and runnable DeepSeek-only derivation/validation script ([`tools/eval/concise_guidance_v2.py`](tools/eval/concise_guidance_v2.py)) with robust JSON stage-order scoring (restorative backup -> restore verification -> explicit consent -> removal, synonym-tolerant, rejects unsafe order; v1 `CON-02` kept historical and not reused).
- Derivation: 1 case × 3 core calls showed repeated `order_backup_verify_consent_removal` misses (2/3; rescored offline after consent-field synonym false-negative review, zero extra calls). Validation: 2 different fresh cases × 2 reps × 3 arms (12 calls, total cap 15, concurrency 3, DeepSeek 1214 only, no Neon) — core 0/4, core+fallback 0/4, core+fallback+candidate **4/4**.
- Added validated exact-model profile `skills/concise-output/references/model-guidance-ollama-cloud-deepseek-v4.1-flash-1214.md` and wired it in `registry/router.json` for `load --skill concise-output --model ollama-cloud/deepseek-v4.1-flash:1214`; unknown profiles still return fallback only. Added empirical observations for DeepSeek/Neon in [`docs/model-guidance.md`](docs/model-guidance.md).
- Bumped bundle schema to `1.1.1` and `vea` meta-skill version to `0.1.0-experimental.3`; rebuilt deterministic `vea.skill`, regenerated docs/HTML, and added v2 tests.
- Review correction (no new model calls): revised the shipped DeepSeek profile wording to state 2/3 benchmark stage-order failures (not necessarily unsafe, removing the false 3/3/consent-failure claim); added prerequisite authority/retention/scope/privacy/backup-permission checks before access/copy with abstention when missing or policy forbids backups; distinguished FINAL deletion confirmation after permitted restore verification while never forbidding earlier consent; and preserved user format unless JSON is requested. The historical 4/4 candidate validation used the earlier wording and does not establish the revised wording.

### Five Adapted Experimental Skills, Model Guidance & Expanded Weekly Watch
- Added five original experimental skills (`debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`, `0.1.0-experimental.1`) with thin `SKILL.md` files, consistent goal/inputs/procedure/verification/stop-abstain/failure checks, concise `fallback-guidance.md` references, bundled `LICENSE`/`NOTICE`, and upstream provenance documented in [`docs/upstream-five-audit.md`](docs/upstream-five-audit.md). Existing `skills/memory/` bytes remain unchanged.
- Registered all **8 skills** in [`registry/router.json`](registry/router.json) (`vea-default-catalog-v3`) with simple-tier questions for every skill, budgets `10` (simple) / `14` (detailed) that avoid budget-truncated missed skills, preserved skip/unknown/privacy-veto semantics, and unchanged historical 3-skill benchmark numbers.
- Added optional on-demand model guidance (`load --model <profile-key>` in repo and standalone bundle): exact keys resolve evidenced profiles only; unknown keys return the fallback checklist; `--model` is a lookup key only and never selects/switches/invokes a model. Every guidance reference is SHA-256 verified and cached.
- Added [`tools/eval/skill_benchmark.py`](tools/eval/skill_benchmark.py), frozen synthetic tasks/checks ([`evals/skills/frozen-tasks.json`](evals/skills/frozen-tasks.json)), deterministic fixtures (positive/negative/counterexample/multi/invariants), and sanitized bounded live results under `evals/skills/results/`; see [`docs/model-guidance.md`](docs/model-guidance.md).
- Added five pinned upstream repositories to [`registry/sources.json`](registry/sources.json) (39 monitored total: 34 Memory refs kept distinct + 5 adapted skill sources), wired source-to-skill routing in `tools/review/state.py`, kept the single existing weekly timer, and added changed/unchanged/failure fixture coverage.
- Bumped `vea.skill` bundle schema to `1.1.0`, added bundled `LICENSE-APACHE-2.0`, updated short README, `docs/guide.md`, `docs/skill-catalog.md`, `docs/router-walkthrough.md`, `docs/resources.md`, regenerated offline HTML/SVGs, and added regression tests.

### Portable Install, `vea.skill` Bundle & Resource Catalog
- Added cross-platform stdlib launcher [`vea.py`](vea.py) (Linux, macOS, WSL, Windows; Python 3.10+) with Windows `msvcrt` advisory lock and `ZoneInfo` UTC+7 fallback in `tools/common/io_utils.py` and `tools/review/state.py`.
- Added canonical router meta-skill [`agents/vea/SKILL.md`](agents/vea/SKILL.md), on-demand workflow & no-shell fallback reference [`agents/vea/references/workflow-and-fallback.md`](agents/vea/references/workflow-and-fallback.md), and deterministic ZIP builder [`tools/package/vea_skill.py`](tools/package/vea_skill.py) producing standalone [`vea.skill`](vea.skill) with nested hash-verified skill blobs (keeping `vea/SKILL.md` as the sole auto-discoverable skill).
- Split concise root [`README.md`](README.md) from the full guide [`docs/guide.md`](docs/guide.md), updated [`tools/docs/render_docs.py`](tools/docs/render_docs.py), and regenerated standalone offline [`docs/vea-guide.html`](docs/vea-guide.html).
- Added [`docs/resources.md`](docs/resources.md) with first-party VEA skills, a distinct link to the 34-source governed Memory upstream registry, and a 33-entry dated (`2026-12-16`) reference-only external catalog.

### Post-Task Feedback, Scoring Audit & Preview Skills (PR #3)
- Added local-only post-task feedback (`feedback record`, `feedback summary`) linked via versioned `route_fingerprint` (`rfp-v1:...`) and opaque task IDs, plus opt-in deterministic human-only calibration (`calibrate fit`, `calibrate rollback`).
- Fixed floating-point order sensitivity (`math.fsum`), correlated evidence overconfidence (`group_damping = 0.65`), AI evidence discounting (`ai_evidence_weight = 0.60`), non-positive net information gain skipping, and applied training-derived `select_threshold = 0.55` (preserving `--scoring-policy baseline` at `0.65`).
- Registered two original experimental routing preview skills (`skills/clear-writing/SKILL.md` and `skills/code-review/SKILL.md`, `0.1.0-preview.1`) separated from governed `memory`.
- Added reproducible stdlib light/dark SVG generator and offline standalone HTML guide (`docs/vea-guide.html`).

### Adaptive Skill Router & Selective Verified Loader (PR #2)
- Added metadata-only adaptive Bayesian router (`route --json`, `--interactive`, `simple`/`detailed`, `unknown`/`skip`/`--stop`), explicit human privacy clearance, and hard privacy veto.
- Added explicit SHA-256-verified on-demand skill loader (`load`) with bounded LRU atomic cache and corrupt-cache recovery.

### Governed `memory` Skill, Upstream Watcher, Review Engine & Eval Harness (PR #1)
- Created governed `skills/memory/` (`0.1.0-experimental.3`, MIT + bundled `NOTICE`), 34-source audited registry (`registry/sources.json`), 12 frozen synthetic evaluation cases (`evals/memory/cases/`), deterministic packager/installer/rollback, upstream watcher (`tools/watch/`), and atomic review engine (`tools/review/`).
