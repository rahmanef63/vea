# Changelog

All notable changes to VEA (Verify. Evolve. Adapt.) are documented in this file.

## [0.1.0-experimental] — 2026-12-16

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
