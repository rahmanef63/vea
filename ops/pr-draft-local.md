# Local PR Draft — `feat/vea-memory` -> `main`

**Status:** LOCAL DRAFT ONLY — DO NOT PUSH, OPEN, OR MERGE WITHOUT RAHMAN'S EXPLICIT APPROVAL.

- **Head branch:** `feat/vea-memory`
- **Base branch:** `main`
- **Planned repository:** `rahmanef/vea` (no remote currently attached)
- **Package state:** `memory` `0.1.0-experimental.2`, `channel: experimental`, `published: false`, `last_adopted: null` (prior `0.1.0-experimental.1` preserved in `dist/` for rollback)
- **Scheduler state:** inactive (`watch.schedule_active: false`; all `ops/` examples remain `.disabled`)

## Suggested PR Title

`feat(memory): add verified VEA memory skill, weekly review pipeline, eval harness, packaging, and ops runbook`

## Summary

- Adds the VEA `memory` Agent Skill synthesized from 14 attributed public sources (7 skill repos + 7 methods), with adoption/rejection/defer ledger kept outside the installed skill.
- Adds deterministic weekly watcher/review pipeline, synthetic evaluation harness (fixtures, replay, live behavioral runner), and structured CLI (`validate`, `watch`, `review`, `weekly`, `eval`, `package`, `install`, `rollback`, `demo`).
- Adds stdlib-only deterministic packaging, checksum/manifest generation, clean local install, upgrade snapshotting, and verified rollback.
- Adds disabled-by-default scheduler examples and manual weekly runbook, plus Cycle 2 delivery-readiness artifacts: publication checklist, attribution inventory, and local PR draft.
- Keeps `.vea-state/` and `dist/` out of version control; existing `dist/memory-0.1.0-experimental.1.*` artifacts are preserved untouched.

## Changes by Area

| Area | Paths | Summary |
|---|---|---|
| Skill | `skills/memory/` | `SKILL.md` plus on-demand references for conflict/forgetting and privacy/isolation; no repo-only or lock/decision files packaged. |
| Registry | `registry/config.json`, `registry/sources.json`, `registry/locks/memory.lock.json`, `registry/decisions/memory.json` | SSOT config, 34-source registry with rights status, 10 adopted candidate techniques with attribution notices, and full decision ledger. |
| Tooling | `tools/common/`, `tools/watch/`, `tools/review/`, `tools/eval/`, `tools/package/`, `tools/cli.py` | Python 3 standard-library implementation of validation, watch/review, eval/replay, packaging/install/rollback, and CLI. |
| Evaluations | `evals/memory/` | 12 frozen synthetic memory cases and deterministic fixtures; live runner separated from deterministic/replay layers. |
| Ops | `ops/` | Manual weekly runbook, publication checklist, attribution inventory, local PR draft, and inactive `.disabled` systemd/cron examples. |
| Docs & QA | `docs/`, `qa/`, `research/` | Contracts, evidence report, review notes, independent QA audit, source/rights research and provenance matrix. |
| Packaging prep | `ops/publication-checklist.md`, `ops/attribution-inventory.md`, `ops/pr-draft-local.md` | Cycle 2 delivery-readiness checklists, attribution table, and sanitized local PR draft. |

## Verification Summary

Detailed evidence lives in [docs/evidence-report.md](../docs/evidence-report.md), with review context in [docs/review-notes.md](../docs/review-notes.md) and the independent audit in [qa/qa-report.md](../qa/qa-report.md).

| Verification Layer | Command / Evidence | Current Result |
|---|---|---|
| Static validation | `./bin/vea validate --field memory` | `{{STATIC_VALIDATION_RESULT}}` (see `docs/evidence-report.md`) |
| Package/installer/ops tests | `python3 -m unittest discover -s tools/package/tests -t . -v` | `{{PACKAGE_TEST_RESULT}}` |
| Full tool test suite | `python3 -m unittest discover -s tools -t . -p "test_*.py" -v` | `{{TOOL_SUITE_RESULT}}` |
| Independent QA suite | `python3 -m unittest discover -s qa/tests -t . -v` | `{{QA_SUITE_RESULT}}` |
| Offline demo | `./bin/vea demo` | `{{DEMO_RESULT}}` |
| Live behavioral calibration | Cycle 1 measured + Cycle 2 required (`eval_gate.calibration_cycles_required = 2`) | **Cycle 2 PENDING**; gate currently `INCOMPLETE_EXPERIMENTAL` per `docs/evidence-report.md` |
| Attribution & ops hygiene | `ops/attribution-inventory.md`, `ops/publication-checklist.md` | Attribution inventory prepared; publication gates **not yet approved** |

### Verification Notes / Honesty Boundaries

- Deterministic fixtures, replay, and live behavioral evaluations are kept strictly separate; test doubles are never reported as real model runs.
- Raw evaluation traces and trial logs stay local under `.vea-state/` and are **not** committed or attached to this PR.
- Live behavioral results and limitations are summarized only in [docs/evidence-report.md](../docs/evidence-report.md); do not claim Gate `PASS` until Cycle 2 completes with zero critical failures and zero regressions.
- Scheduler activation was not performed; `ops/systemd/*.disabled` and `ops/cron/*.disabled` remain inactive until separate authorization.

## Pre-Publication Gates Still Required

See `ops/publication-checklist.md` for full details. Before any push, PR, or publication:

- [ ] Rahman approves the project license (`LICENSE-NOTICE.md`; currently pending).
- [ ] Rahman approves the repository remote (`rahmanef/vea`) and Git author/email; never substitute unrelated accounts (`rahmanef63`, `official-manef`, `hr-careers`).
- [ ] Internal `refs/t3/*` refs are excluded from any push (push explicit refspecs only, never `--mirror`/`--all`).
- [ ] Attribution bundle is verified against the 14 sources and excluded/blocked sources are confirmed absent.
- [ ] Two completed calibration cycles with zero critical failures (Cycle 2 pending).
- [ ] `.vea-state/` and `dist/` remain unstaged/uncommitted; prior `dist/memory-0.1.0-experimental.1.*` artifacts remain untouched.

## Rollback Instructions

### Package / Install Rollback (Local)

If a local `0.1.0-experimental.2` candidate install regresses behavior, restore the previous verified install backup:

```bash
./bin/vea rollback --target "{{INSTALL_TARGET_DIR}}" --field memory
```

Rollback verifies every restored file against the recorded manifest SHA-256, re-validates the skill, swaps it atomically, and updates `.vea-install-state.json`. Confirm `restored_version == "0.1.0-experimental.1"` and `files_verified` in the JSON output.

### Scheduler Rollback

If a scheduler was explicitly authorized and activated on one host, disable and remove only that host's mechanism as documented in `ops/publication-checklist.md` (`systemctl --user disable --now vea-weekly.timer` or restore the pre-activation crontab backup), then set `registry/config.json:watch.schedule_active` back to `false` in a reviewed follow-up change.

### Repository / Release Rollback (After Authorization Only)

- Before merge, discard the draft by not opening/merging the PR; no remote action is performed by this local draft.
- After any authorized merge, roll back via a reviewed `git revert` of the merge/squash commit on `main`; never rewrite shared history or force-push.
- Keep existing `dist/memory-0.1.0-experimental.1.*` artifacts intact; do not delete or overwrite prior release artifacts during rollback.

## Sanitization Check

- [ ] No workstation-specific home paths.
- [ ] No credentials, tokens, keys, or `.env` content.
- [ ] No raw trial logs or private runtime state.
- [ ] All file links point to tracked repository paths.
