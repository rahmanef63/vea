# VEA Publication Checklist (Historical Pre-Publication Snapshot)

> **Historical note (superseded):** This checklist is preserved verbatim as the Cycle 2 local pre-publication audit draft. Subsequent authorized milestones superseded the "pending" items below: MIT licensing is active in [`LICENSE`](../LICENSE) and [`NOTICE`](../NOTICE), the verified repository is `https://github.com/rahmanef63/vea` (`registry/config.json:project.identity_status = "verified_github_rahmanef63"`), PRs #1–#3 are merged on `main`, and the repository owner authorized making the repository public (with no automated package publishing or separate public release tags).

**Status (historical Cycle 2 snapshot):** Local-only prototype. Nothing is pushed, merged, published, or scheduled.
**Authorization rule:** Every gate below requires **separate explicit approval from Rahman** before the corresponding action. Completing one gate does not authorize the next. Do not publish, attach a remote, push, open a PR, or activate a scheduler without that approval.

This checklist complements `LICENSE-NOTICE.md`, `registry/config.json`, `docs/review-notes.md`, `docs/evidence-report.md`, `ops/attribution-inventory.md`, and `ops/pr-draft-local.md`.

## Gate 1 — Project License Choice (Requires Rahman's Approval)

- [ ] Rahman has explicitly chosen the repository's public license and recorded the decision.
- [ ] `LICENSE-NOTICE.md` has been updated from **pending** to the approved license status.
- [ ] No license identifier has been guessed, implied, or attached before that approval.
- [ ] Third-party notice obligations are compatible with the chosen license (see `ops/attribution-inventory.md`).

**Current state:** `registry/config.json:project.license_status` is `pending_rahman_approval`. This gate is **NOT PASSED**. Do not distribute or publish the skill package or repository until Rahman approves the project license.

## Gate 2 — Repository Remote and Git Author/Email Verification (Requires Rahman's Approval)

Planned repository name: `rahmanef/vea` (from `registry/config.json:project.planned_repository`).
Current repo-local commit identity: `Rahman (local) <rahman@local.invalid>`.
Current remotes: none attached.

- [ ] Rahman has explicitly approved the target repository remote (owner/name and URL).
- [ ] Rahman has explicitly approved the repository-local Git author name and email to use before any push.
- [ ] Set the approved identity locally only after approval, for example:

```bash
git config --local user.name "{{APPROVED_GIT_NAME}}"
git config --local user.email "{{APPROVED_GIT_EMAIL}}"
git config --local --list | grep -E '^user\.'
git remote -v
```

- [ ] Verify the remote and branch before any push:

```bash
git status --short
git branch --show-current
git remote -v
git config --local user.name
git config --local user.email
```

**Never substitute** unrelated accounts or repositories (`rahmanef63`, `official-manef`, `hr-careers`) as a remote, owner, or author identity. Do not create or attach a guessed remote. If no approved remote exists, stop at this gate.

## Gate 3 — Strip Internal `refs/t3/*` Refs Before Pushing (Requires Rahman's Approval)

Local orchestration checkpoints live under internal `refs/t3/*` refs. They must never be published.

- [ ] Inspect internal refs:

```bash
git for-each-ref --format='%(refname)' refs/t3/
```

- [ ] Never push with `--mirror` or `--all`; push only explicit branch refspecs that Rahman approved (for example, the approved feature branch and/or `main`).
- [ ] Confirm the push is a dry run first, after remote approval:

```bash
git push --dry-run "{{APPROVED_REMOTE}}" feat/vea-memory:feat/vea-memory
```

- [ ] After Rahman confirms the remote contains no `refs/t3/*` refs, optionally remove the local internal refs (destructive; **do not run without separate authorization**):

```bash
git for-each-ref --format='delete %(refname)' refs/t3/ | git update-ref --stdin
```

- [ ] Verify the remote refs do not include `refs/t3/*`.

**Current state:** internal `refs/t3/*` refs exist locally. This gate is **NOT PASSED**.

## Gate 4 — Attribution Bundle Verification (Requires Rahman's Approval)

- [ ] `ops/attribution-inventory.md` matches all 14 sources in `registry/locks/memory.lock.json` (`attribution_notices` and adopted techniques).
- [ ] Recall Loom Apache-2.0 NOTICE text is reproduced in the attribution bundle, with the Apache-2.0 license copy and a change statement.
- [ ] `operator-memory-aerovato` BSD-3-Clause copyright notice, conditions, and disclaimer are preserved without implying endorsement.
- [ ] MIT sources retain their copyright and permission notices; CC BY 4.0 papers retain author/title/version/URL credit, license link, and change indication.
- [ ] Reference-only citations (including all-rights-reserved Anthropic documentation) contain no copied or adapted upstream text.
- [ ] All excluded/blocked sources (`blocked_unclear_rights` and `blocked_restrictive`) are absent from `skills/memory/`, the built archive, and the proposed publication bundle.
- [ ] Verification commands pass:

```bash
./bin/vea validate --field memory
python3 -m unittest discover -s tools/package/tests -t . -v
```

**Current state:** Inventory prepared in `ops/attribution-inventory.md`; publication remains **NOT APPROVED**.

## Gate 5 — Evaluation Calibration and Critical-Failure Gate (Requires Rahman's Approval)

Per `registry/config.json:eval_gate`:

- [ ] **2 completed calibration cycles** (`calibration_cycles_required = 2`) with live behavioral model runs, clearly distinguished from deterministic/replay tests.
- [ ] **Zero critical failures** in the candidate arm (`critical_failures_max = 0`).
- [ ] **Zero regressions** (`regressions_max = 0`).
- [ ] Median token reduction of at least **15.0%** (`min_median_token_reduction_pct = 15.0`).
- [ ] Unexplained cost or latency increase no greater than **10.0%** (`max_unexplained_cost_or_latency_increase_pct = 10.0`).
- [ ] Evaluation gate returns `PASS` with explicit live behavioral metadata; never treat a test double or omitted metadata as a live run.

**Current state:** Only Cycle 1 has been measured and the gate result is `INCOMPLETE_EXPERIMENTAL` (see `docs/evidence-report.md`). Cycle 2 is **NOT COMPLETED**. Package must remain `channel: experimental`, `published: false`, `last_adopted: null`.

## Gate 6 — Separate Committable Files from Local State and Build Artifacts

- [ ] Committable files are tracked source, docs, tests, registry, research, QA, and ops files approved by Rahman.
- [ ] `.vea-state/` is **not** staged or committed (private runtime state, reports, eval traces, and checkpoints).
- [ ] `dist/` is **not** staged or committed (local build outputs). Existing `dist/memory-0.1.0-experimental.1.*` artifacts must remain untouched.
- [ ] Stage files explicitly and review the staged set before any commit:

```bash
git status --short
git diff --stat
git ls-files --others --exclude-standard
```

- [ ] Confirm `git diff --cached --name-only` contains no `.vea-state/`, no `dist/`, no `.env*`, no credentials, and no raw trial logs.

## Gate 7 — Pre-Publication Verification Summary

- [ ] Static validation passes: `./bin/vea validate --field memory`.
- [ ] Package, installer, and ops tests pass: `python3 -m unittest discover -s tools/package/tests -t . -v`.
- [ ] Full tool and QA suites pass as applicable, with results linked in `docs/evidence-report.md` and the local PR draft `ops/pr-draft-local.md`.
- [ ] Secret/path hygiene scan confirms zero credentials and zero workstation-specific home paths in committable files.
- [ ] Rahman has reviewed the sanitized local PR draft and given explicit approval for any push or PR creation.

---

## Scheduler Activation and Disable/Rollback Commands

**INACTIVE / DO NOT RUN WITHOUT AUTHORIZATION**

All scheduler examples under `ops/systemd/` and `ops/cron/` remain `.disabled`, and `registry/config.json:watch.schedule_active` is `false`. The commands below are documented only for a future **explicitly authorized, single-host** activation. Choose **one host** and **one mechanism** (systemd user timer **or** cron), never both and never multiple hosts. Do not run any command in this section without Rahman's explicit authorization.

### Option A — systemd User Timer (Monday `07:00 Asia/Jakarta`, `Persistent=true`)

**INACTIVE / DO NOT RUN WITHOUT AUTHORIZATION**

Replace `{{VEA_REPO_ROOT}}` and `{{VEA_STATE_DIR}}` with approved concrete values for the chosen host before running. The timer uses `OnCalendar=Mon *-*-* 07:00:00 Asia/Jakarta` and `Persistent=true` (at most one catch-up run).

Activation (authorized single host only):

```bash
mkdir -p "{{VEA_STATE_DIR}}/logs" ~/.config/systemd/user
sed -e "s|{{VEA_REPO_ROOT}}|$VEA_REPO_ROOT|g" -e "s|{{VEA_STATE_DIR}}|$VEA_STATE_DIR|g" ops/systemd/vea-weekly.service.disabled > ~/.config/systemd/user/vea-weekly.service
sed -e "s|{{VEA_REPO_ROOT}}|$VEA_REPO_ROOT|g" -e "s|{{VEA_STATE_DIR}}|$VEA_STATE_DIR|g" ops/systemd/vea-weekly.timer.disabled > ~/.config/systemd/user/vea-weekly.timer
systemctl --user daemon-reload
systemctl --user enable --now vea-weekly.timer
systemctl --user list-timers --all vea-weekly.timer
systemctl --user show vea-weekly.timer --property=NextElapseUSecRealtime,TimersCalendar
```

Disable and rollback:

```bash
systemctl --user disable --now vea-weekly.timer
systemctl --user daemon-reload
rm -f ~/.config/systemd/user/vea-weekly.timer ~/.config/systemd/user/vea-weekly.service
systemctl --user reset-failed vea-weekly.service 2>/dev/null || true
systemctl --user list-timers --all vea-weekly.timer
```

### Option B — User Crontab (Monday `07:00 Asia/Jakarta`, `0 7 * * 1`)

**INACTIVE / DO NOT RUN WITHOUT AUTHORIZATION**

Cron does not replay missed runs while a host is offline. If a Monday run was missed, perform at most one manual catch-up run using `ops/weekly-runbook.md`.

Activation (authorized single host only; back up the existing user crontab first):

```bash
mkdir -p "{{VEA_STATE_DIR}}/logs"
crontab -l > ~/vea-crontab.backup 2>/dev/null || true
sed -e "s|{{VEA_REPO_ROOT}}|$VEA_REPO_ROOT|g" -e "s|{{VEA_STATE_DIR}}|$VEA_STATE_DIR|g" -e 's/^# CRON_TZ=/CRON_TZ=/' -e 's/^# \(0 7 \* \* 1 \)/\1/' ops/cron/vea-weekly.cron.disabled | grep -E '^(CRON_TZ=|0 7 \* \* 1 )' > "{{VEA_STATE_DIR}}/vea-weekly.cron"
(cat ~/vea-crontab.backup "$VEA_STATE_DIR/vea-weekly.cron") | crontab -
crontab -l
```

Disable and rollback (restore the pre-activation crontab backup):

```bash
crontab ~/vea-crontab.backup
crontab -l
```

### Post-Activation Bookkeeping (Only After Authorized Enable or Disable)

- [ ] After an authorized activation, update `registry/config.json:watch.schedule_active` to `true` only as part of that approved change and record the authorization and chosen host.
- [ ] After an authorized disable/rollback, set `registry/config.json:watch.schedule_active` back to `false` and record the rollback.
- [ ] Confirm only one host and one scheduler mechanism are active.
