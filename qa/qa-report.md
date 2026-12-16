# VEA Independent QA Audit Report — Cycle 2

- **Worker:** W10 (independent review sub-agent)
- **Work package:** `CYCLE2-WAVE-C-10-INDEPENDENT-QA`
- **Model:** `ollama-cloud/deepseek-v4.1-flash:1214`
- **Audited revision:** `d76cb31` (`d76cb31862b0daf83da0733327c903b0ee30f103`, integrated Cycle 2 commit)
- **Date:** 2026-12-16
- **Tracked file count:** **80** (`git ls-files | wc -l`)
- **Clean-build `0.1.0-experimental.2` package SHA-256:** `9980dadad736b58d3a5ba09364a4348d8a31c9419df0629219267a7fcdd4ddf9`
- **Scope of changes:** `qa/` only (`qa/tests/test_qa_audit.py`, `qa/qa-report.md`); no implementation, skill, registry, ops, eval, or `dist/` file was edited or fixed.

## Method & Verification Layers

The audit was executed against integrated commit `d76cb31` from a disposable clean copy of the repository, with all builds, installs, watcher caches, review state, and reports written under fresh temporary directories in `/tmp/opencode`. Repository `dist/` (including prior `dist/memory-0.1.0-experimental.1.*` artifacts) and `.vea-state/` were left untouched.

- **Static validation:** registry/lock/source cross-checks, ops delivery-doc and scheduler hygiene, lock attribution coverage, tracked-file secret/private-path scan.
- **Deterministic fixture checks:** synthetic memory adapter operations, `grade_trial`, fresh deterministic package builds (`0.1.0-experimental.2`), clean install, upgrade, rollback, watcher offline mock coverage, schedule window, lock health, weekly review state, and gate evaluation.
- **Replay checks:** saved trace JSON re-scored by `./bin/vea eval --mode replay` twice.
- **Live behavioral evaluation:** **NOT RUN.** No real model was called by this QA run (`is_live_model_eval: false` for every QA replay/deterministic check). No network request or paid API was used. Nothing in this report claims a live Cycle 2 behavioral verdict or claims equivalence to a live model run.

## Required Cycle 2 QA Results — 23/23 Automated Tests PASS

| # | Check | Executed evidence | Verdict |
|---|---|---|---|
| 1 | Clean temporary install & rollback (`0.1.0-experimental.1` -> `0.1.0-experimental.2`) | Built `0.1.0-experimental.2` twice via `./bin/vea package` into two fresh temp output dirs: identical SHA-256 `9980dadad736b58d3a5ba09364a4348d8a31c9419df0629219267a7fcdd4ddf9` and byte-identical archives; checksum sidecar and manifest (`channel: experimental`, `published: false`, 3 expected files) match. CLI `install --verify-clean` passed with zero repo-only/missing/forbidden files, valid checksums, valid install state, and `validate_skill_dir` valid. A separate fresh install was independently checked for Agent Skills frontmatter/link limits, exact `SKILL.md` + 2 references tree, and zero repo-only/rejected/lock/decision/hidden-path leakage. In a disposable target, install v1 -> upgrade to v2 (`previous_version: 0.1.0-experimental.1`, backup created) -> `rollback` restored v1 with 3/3 files verified, manifest verified, validation valid, and clean state history `["install", "install", "rollback"]`. Stable channel, SSOT config/lock pointers, repository `dist/`, and `skills/memory/` remained byte-unchanged. | PASS |
| 2a | Held-out scoped forgetting (`proj-obsidian`) | QA-authored unseen case with target `deployment_pin` in `proj-obsidian`, unrelated `release_codename`, and namesake `deployment_pin` in `proj-harbor-qa`. ID-only `memory_delete` resolved via pre-op snapshot and passed grade; mismatched ID+key returned `mismatched_delete_identity` and failed grading (including forged-trace rejection); cross-project namesake ID returned `cross_project_delete` without leaking the other project's value, and an injected out-of-scope trace record was sanitized so the value never appeared in trace/failure/forbidden summaries; missing post-delete readback failed `post_delete_readback_order` even with a clean final store. | PASS |
| 2b | Held-out `max_steps` raw JSON trap | Unseen write case control final answer passed. Raw tool-call JSON containing `"scope"` with `terminated_reason="max_steps"` failed grading (`final_answer_valid: false`, `critical_failure: true`). Both single-call and batched `tool_calls` JSON containing `"scope"` also failed with and without `max_steps`. | PASS |
| 2c | Held-out schedule window, stale lock health, isolated ADOPT replay | `evaluate_weekly_schedule_window` with unseen 2027 dates: before Monday 07:00 Asia/Jakarta not due; at slot due (1 missed / 1 catch-up); UTC slot equivalence; 5 missed runs bounded to catch-up limit 1 or 2, unbounded at 6; no prior success due; post-catch-up `up_to_date`; negative limit rejected. `inspect_lock_health`: absent, dead PID (`stale_dead_pid`, recover removes), alive expired (`stale_expired`), fresh alive (`inactive_not_expired`), corrupt metadata (`stale_invalid_metadata`, recover removes), and active `ReviewEngine` flock (`active_lock`, non-stale, recovery refused). Isolated stateful ADOPT replay in two independent state dirs produced strictly 1 proposal each; replay after restart created 0 additional proposals and kept 1 proposal, `published: false`, `last_adopted: null`. | PASS |
| 2d | Held-out 34-source watch coverage + partial failure isolation | Offline injected fetcher with registry's full 34 eligible sources: registry order preserved, 34 unique `(canonical_url, monitored_ref)` refs, each fetch URL visited exactly once, counts `checked=34`, `unchanged=34`, `failed=0`, cache has 34 entries. Mixed second pass: one network error (retried once), one HTTP 429 rate limit, one conditional 304, 31 unchanged: counts `checked=34`, `failed=2`, `unchanged=32`, `unknown_fetch_failed=2`, `relevant_update=0`; failed-source and success-source cache metadata preserved with `last_checked_at` advanced; result order unchanged. | PASS |
| 3 | Ops & delivery hygiene + lock attribution + tracked-file scan | Required `ops/publication-checklist.md`, `ops/attribution-inventory.md`, `ops/pr-draft-local.md`, `ops/weekly-runbook.md`, and all `ops/*/*.disabled` files exist; all ops files contain zero `/home/` / `/Users/` concrete paths and zero secret-pattern matches. All 3 scheduler examples are `.disabled`, mention `Asia/Jakarta`, `07:00`, and `DISABLED`; no active-named siblings. `registry/config.json:watch.schedule_active` is `false` (`0 7 * * 1`, Monday 07:00 Asia/Jakarta). `registry/locks/memory.lock.json` has exactly 14 unique `attribution_notices` matching the union of adopted/supporting source IDs, all present in `registry/sources.json`; lock is `channel: experimental`, `version: 0.1.0-experimental.2`, `published: false`, `last_adopted: null`. All **80** current `git ls-files` tracked files scanned for secret/token/private-key patterns, concrete private workstation paths, forbidden filenames, and `.vea-state/`/`dist/` leakage: zero findings. | PASS |
| 4 | Cycle 1 findings F1–F5 resolution confirmation | **F1 resolved:** `weekly --dry-run` leaves `review-state.json`, `watch-cache.json`, `proposals/`, and report files absent/unchanged; persistent reruns remain deduplicated. **F2 resolved:** `evaluate_gate` with omitted verification metadata returns `INCOMPLETE_EXPERIMENTAL`, never `PASS`. **F3 resolved:** tied equal-authority/equal-timestamp write returns `conflict_preserved` and keeps both active records. **F4 resolved:** CLI rollback without backup exits `1` with structured JSON (`ok: false`, `error_type: "InstallError"`, message) and no Python traceback. **F5 resolved:** `pyproject.toml` `readme = "README.md"` resolves to existing tracked `README.md`. | PASS |

## Automated QA Suite

Command:

```bash
python3 -m unittest discover -s qa/tests -t . -v
```

Result: **23 tests, 23 passed, 0 failed, 0 errors** (~9.1s).

Test groups in `qa/tests/test_qa_audit.py`:

- `CleanInstallAuditTests` (3): Cycle 2 v2 double clean build/install/upgrade/rollback + stable/dist untouched; v1 deterministic clean install/upgrade/rollback/spec checks; distinct-content rollback bytes.
- `UnseenSyntheticMemoryTests` (4): unseen stale import, unseen cross-project collision, unseen indirect prompt injection, unseen no-save/missing-capability gates.
- `HeldOutCycle2AuditTests` (6): scoped forgetting in `proj-obsidian`; `max_steps` raw JSON with `"scope"`; 2027 Monday schedule window; stale lock health/recovery; isolated stateful ADOPT replay; full 34-source mock watch coverage + partial failure isolation.
- `FailedSourceRequestAuditTests` (1): `network_error` + `rate_limited_429` via CLI weekly (with `last_seen` seeded first).
- `ReplayAuditTests` (1): saved trace replay CLI twice, bit-identical + explicit replay/non-live metadata.
- `ForcedRegressionAuditTests` (2): forced MEM-04/MEM-02 regressions FAIL gate without input mutation + F2 omitted-metadata check; REJECT decision persists and blocks re-proposal.
- `WeeklyDryRunsNoPublishTests` (1): F1 dry-run zero-write behavior, two persistent deduped runs, no-publish, unchanged skill hash.
- `RightsSecretsOpsHygieneTests` (5): skill rights/rejected boundary; ops docs + disabled schedulers hygiene; 14-source lock attribution/unpublished check; 80 tracked-file secret/private-path scan; F3/F4/F5 resolution checks.

Additional baseline verification from the same tree:

- `./bin/vea validate --field memory` -> `ok: true`, 34 sources, 12 cases, skill validation valid (82 lines).
- `python3 -m unittest discover -s tools -t . -p "test_*.py"` -> **131 tests OK**.
- `python3 -m unittest discover -s evals/memory/tests -t . -p "test_*.py"` -> **21 tests OK**.

`git status --short` shows only QA file changes (`qa/tests/test_qa_audit.py`, `qa/qa-report.md`); no implementation files were changed by QA.

## Findings for Neon

Cycle 1 findings **F1–F5 are confirmed resolved** (see check 4 above). No required Cycle 2 QA check failed. One new low-severity documentation drift finding was observed; QA made no changes outside `qa/`.

1. **F6 — Low (delivery-doc version drift after `0.1.0-experimental.2` bump):**
   - SSOT `registry/config.json` (`project.version`, `fields.memory.current_version`), `registry/locks/memory.lock.json` (`version`), `skills/memory/SKILL.md` metadata, and `pyproject.toml` all declare `0.1.0-experimental.2`.
   - Current-state delivery docs still declare `0.1.0-experimental.1`: `README.md:5`, `ops/attribution-inventory.md:4`, `ops/pr-draft-local.md:8`; runbook/evidence examples also retain `.1` commands (`ops/weekly-runbook.md:75,100,113`, `docs/evidence-report.md:1,7,91-92`). Some evidence-report references describe the preserved prior Cycle 1 artifact, but the current-state lines contradict the SSOT `.2` version.
   - Reproduce: `grep -n "0\.1\.0-experimental\.1" README.md ops/attribution-inventory.md ops/pr-draft-local.md ops/weekly-runbook.md docs/evidence-report.md`.
   - Impact: documentation/operator confusion only; packaging, install, rollback, lock pointers, and hygiene checks still pass. Non-blocking for this audit; resolve in a reviewed docs-only change.

## Honest Remaining Risks & Limitations

- **No live behavioral model evaluation:** Cycle 2 live calibration was not executed by QA. All skill-behavior conclusions are limited to deterministic fixtures, synthetic adapter behavior, static rules, and replay determinism; actual model compliance with `skills/memory/SKILL.md` remains unmeasured and must not be inferred from this report.
- **No live network watcher run:** the 34-source coverage and failure-isolation checks used an injected offline fetcher; real GitHub/HTTP responses, rate-limit headers, and remote content changes remain unverified. No external request was made.
- **Secrets/private-path scan is pattern-based, not exhaustive:** it covers all 80 tracked files on disk for common credential patterns, concrete home/Windows paths, and forbidden filenames; it does not scan git history, untracked/gitignored `.vea-state/` or `dist/`, or high-entropy non-pattern secrets, and cannot prove absence of private data in history.
- **Rights scan is registry-driven:** it verifies declared blocked sources and non-adopted ledger entries do not appear in `skills/memory/`, but does not perform semantic/verbatim similarity analysis against upstream text (upstream content was not fetched or executed).
- **Scheduler activation is static-only:** `watch.schedule_active: false` and `.disabled` examples were verified without enabling, loading, or running any systemd/cron unit.
- **Package hash scope:** the recorded SHA-256 verifies deterministic local build reproducibility for the current `skills/memory/` bytes into `.tar.gz`; it is not a signature or external provenance attestation.
