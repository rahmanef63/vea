# Local PR Draft — `feat/vea-memory` -> `main`

**Template note:** LOCAL DRAFT ONLY — DO NOT PUSH, OPEN, OR MERGE WITHOUT RAHMAN'S EXPLICIT APPROVAL (explicit Section 37 authorization granted for `rahmanef63/vea` private repo, branch push, PR, and merge after checks).

- **Head branch:** `feat/vea-memory`
- **Base branch:** `main` (`f2b1c2c535b93335f810624eb071732f7bcf40be`)
- **Repository:** `https://github.com/rahmanef63/vea` (private; verified `rahmanef63` SSH identity)
- **License:** MIT (`Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)`); commercial use and resale permitted with retained copyright and permission notices; bundled `LICENSE` and `NOTICE` inside installable package
- **Package state:** `memory` `0.1.0-experimental.3`, `channel: experimental`, `published: false`, `last_adopted: null` (prior `.1` and `.2` preserved untouched in `dist/` for rollback)
- **Scheduler state:** repo templates `.disabled`; user-level WSL `vea-weekly.timer` authorized separately for local read-only weekly reports only (`Monday 07:00 Asia/Jakarta`, state outside Git)

## Suggested PR Title

`feat(memory): add verified VEA memory skill, weekly review pipeline, eval harness, MIT licensing, and ops runbook`

## Summary

- Adds the portable VEA `memory` Agent Skill (`skills/memory/`, `0.1.0-experimental.3`) synthesized from 14 attributed public sources (7 skill repos + 7 methods), bundling `LICENSE` and `NOTICE` while keeping adoption/rejection/defer ledgers outside the installed skill.
- Adds standard MIT `LICENSE` (`Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)`) and separate upstream attribution `NOTICE`, permitting commercial use and resale with source attribution.
- Adds deterministic weekly watcher/review pipeline (covering all 34 eligible sources, HTML semantic normalization for dynamic-nonce/header resilience, and stale pending-item superseding), synthetic evaluation harness (fixtures, replay, rescore, hermetic live runner), and structured CLI (`validate`, `watch`, `review`, `weekly`, `eval`, `package`, `install`, `rollback`, `demo`).
- Adds stdlib-only deterministic packaging, checksum/manifest generation, clean local install, upgrade snapshotting, and verified rollback.
- Keeps `.vea-state/` and `dist/` out of version control; preserves prior `dist/memory-0.1.0-experimental.1.*` and `dist/memory-0.1.0-experimental.2.*` artifacts untouched.

## Changes by Area

| Area | Paths | Summary |
|---|---|---|
| Licensing & Attribution | `LICENSE`, `NOTICE`, `LICENSE-NOTICE.md`, `skills/memory/LICENSE`, `skills/memory/NOTICE` | Standard MIT for VEA original work with source URL in copyright line; separate upstream attributions for all 14 sources. |
| Skill | `skills/memory/` | `SKILL.md` (82 lines) plus on-demand references for conflict/forgetting and privacy/isolation plus bundled `LICENSE`/`NOTICE`; zero repo-only or lock/decision files packaged. |
| Registry | `registry/config.json`, `registry/sources.json`, `registry/locks/memory.lock.json`, `registry/decisions/memory.json` | SSOT config, 34-source registry with rights status, 10 adopted candidate techniques with 14 attribution notices, and full decision ledger. |
| Tooling | `tools/common/`, `tools/watch/`, `tools/review/`, `tools/eval/`, `tools/package/`, `tools/cli.py` | Python 3 standard-library implementation of validation, watch/review, eval/replay/rescore, packaging/install/rollback, and CLI. |
| Evaluations | `evals/memory/` | 12 frozen synthetic memory cases, deterministic fixtures, and 21 Cycle 2 regression tests. |
| Ops | `ops/` | Manual weekly runbook, publication checklist, attribution inventory, local PR draft, and inactive `.disabled` systemd/cron examples. |
| Docs & QA | `docs/`, `qa/`, `research/` | Contracts, multi-cycle evidence report, review notes, independent QA audit (23 tests), and source/rights research matrix. |

## Verification Summary

Detailed evidence lives in [docs/evidence-report.md](../docs/evidence-report.md), with review context in [docs/review-notes.md](../docs/review-notes.md) and the independent audit in [qa/qa-report.md](../qa/qa-report.md).

| Verification Layer | Command / Evidence | Result |
|---|---|---|
| Static validation | `./bin/vea validate --field memory` | **PASS** (0 errors, 0 warnings) |
| Full tool test suite | `python3 -m unittest discover -s tools -t . -p "test_*.py" -v` | **PASS** (134/134) |
| Cycle 2 & 3 regression suite | `python3 -m unittest discover -s evals/memory/tests -t . -v` | **PASS** (27/27) |
| Independent QA suite | `python3 -m unittest discover -s qa/tests -t . -v` | **PASS** (23/23) |
| Offline end-to-end demo | `./bin/vea demo` | **PASS** |
| Package `.3` build / install / rollback | Deterministic double build (`SHA-256: 0143d7871c72798d81f4948ea3adb5c672958d142c59ba3a9f1ad4f12b620099`), clean install + `.3 -> .2` rollback | **PASS** (unchanged) |
| Live calibration — Cycle 2 (108/108) | Hermetic `ollama-cloud/deepseek-v4.1-flash:1214`, pinned `d76cb31` | **`PASS` / `PASS`** (`C` 36/36 = 100%, 0 crit, 0 forb, -17.3%/-17.2% med tok) |
| Live calibration — Cycle 3 (107/108 completed, 108 fresh slots) | Hermetic `ollama-cloud/deepseek-v4.1-flash:1214`, identical pinned `d76cb31` | **`INCOMPLETE_EXPERIMENTAL`** (`C` 34/36 = 94.4%, 0 forb, 2 crit, 1 `A` timeout) — package stays `experimental` |
| Offline Cycle 3 rescore (non-live replay) | Read-only replay of unchanged Cycle 3 slots after `MEM-09` scorer contraction fix (not counted as a live cycle) | `C` 35/36 (97.2%, `+1` on `MEM-09 r2`; `MEM-05 r2` miss & 1 `A` `NOT_RUN` preserved) |
| Git history secret & rights audit | Reachable blob scan across all commits to push | **PASS** (0 findings) |

### Verification Notes / Honesty Boundaries

- Deterministic fixtures, replay/rescore, and live behavioral evaluations are kept strictly separate; test doubles are never reported as real model runs.
- Raw evaluation traces and trial logs stay local under `.vea-state/` and are **not** committed or attached to this PR.
- Because Cycle 3 evaluated to `INCOMPLETE_EXPERIMENTAL` under unrelaxed gates, `skills/memory/` remains strictly on **`channel: experimental` (`0.1.0-experimental.3`)** with no public release, remote tag, or stable-channel promotion.
- Repo scheduler templates (`ops/systemd/*.disabled`, `ops/cron/*.disabled`) remain `.disabled`; authorized local WSL monitoring runs strictly under user-level `systemd --user` with state outside Git.

## Rollback Instructions

### Package / Install Rollback (Local)

If a local `0.1.0-experimental.3` candidate install regresses behavior, restore the previous verified install backup:

```bash
./bin/vea rollback --target "{{INSTALL_TARGET_DIR}}" --field memory
```

Rollback verifies every restored file against the recorded manifest SHA-256, re-validates the skill, swaps it atomically, and updates `.vea-install-state.json`. Confirm `restored_version` (e.g. `0.1.0-experimental.2` or `0.1.0-experimental.1`) and `files_verified` in the JSON output.

### Scheduler Rollback

Disable and stop the user-level WSL timer at any time with:

```bash
systemctl --user disable --now vea-weekly.timer
```

### Repository / Release Rollback

- After merge into `main`, roll back via a reviewed `git revert -m 1 <merge_sha>` on `main`; never rewrite shared history or force-push.
- Keep existing `dist/memory-0.1.0-experimental.1.*`, `.2.*`, and `.3.*` artifacts intact; never overwrite prior builds.

## Sanitization Check

- [x] No workstation-specific home paths.
- [x] No credentials, tokens, keys, or `.env` content.
- [x] No raw trial logs or private runtime state.
- [x] All file links point to tracked repository paths.
