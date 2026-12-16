# VEA Weekly Manual Runbook

This runbook describes the manual weekly operating procedure for VEA (Verify. Evolve. Adapt.) on the `memory` field. It is the authoritative human workflow while scheduling stays disabled.

- **Default schedule intent:** Monday **07:00 Asia/Jakarta** (see `registry/config.json:watch`).
- **Scheduler status:** all scheduler examples under `ops/systemd/` and `ops/cron/` are `.disabled` and inactive. `watch.schedule_active` is `false`.
- **Authorization rule:** never enable a scheduler, publish a package, push a branch, or send external messages without explicit authorization from Rahman.

## 1. Preconditions

1. Work from the repository root: `cd {{VEA_REPO_ROOT}}` (replace the placeholder locally with your checkout path; do not hardcode workstation paths into repo files).
2. Use Python 3 standard library only; no third-party installs or paid APIs.
3. Create or reuse a private runtime state directory outside version control, e.g. `export VEA_STATE_DIR="$PWD/.vea-state"`. `.vea-state/` is gitignored.
4. Confirm the repository is clean except for intentional work: `git status --short`.

## 2. Dry-Run Verification

Run the weekly pipeline in dry-run mode first to verify configuration, watcher retries, review state, and report generation without mutating persistent upstream pointers or installed skills.

```bash
./bin/vea weekly --state-dir "$VEA_STATE_DIR" --dry-run
```

Check the command output for exit code `0` and confirm the dry run reports zero writes to `review-state.json`, proposals, or installed skills. If the CLI help differs, inspect `./bin/vea weekly --help` and use the documented dry-run flag. A dry-run failure is a blocker: investigate before any real run.

## 3. Manual Weekly Invocation

When dry-run verification passes, execute one real weekly run manually:

```bash
./bin/vea weekly --state-dir "$VEA_STATE_DIR"
```

The runner uses a single-run lock under `$VEA_STATE_DIR`; if another run is active, wait or skip rather than force-removing a fresh lock. Treat stale lock cleanup as a deliberate step (check lock PID/timestamp first).

## 4. Review Weekly Outputs

After the run, inspect the generated artifacts for the run date (`YYYY-MM-DD`):

- Report: `.vea-state/reports/weekly-YYYY-MM-DD.md`
- Structured companion (if generated): `.vea-state/reports/weekly-YYYY-MM-DD.json`
- Generated Neon prompt: `.vea-state/reports/weekly-YYYY-MM-DD-prompt.md`

Verify in the report:

1. Counts: `checked`, `unchanged`, `failed`, `pending`, `decided`, `overdue_deferred`.
2. Version state: `current_version`, `channel`, `published`, `last_adopted`.
3. Explicit `synthetic_demo: true|false` banner/field matches what was executed.
4. Failed fetches and truncated diffs are recorded with explicit classification, not silently ignored.
5. `last_seen` advanced only after successful observation; `last_reviewed` advanced only after every relevant change has a recorded disposition; `last_adopted` remains `null` for unpublished candidates.
6. Overdue `DEFER` entries in the deferred queue were surfaced even if upstream sources were unchanged.

Use the generated prompt for the human/Neon review pass, then record decisions (`ADOPT`, `REJECT`, `DEFER`, `IGNORE`). `ADOPT` only creates a local proposal under `.vea-state/proposals/`; it must never publish or overwrite a stable install. `DEFER` must include `next_review_date`.

## 5. Testing Candidate Updates

Before packaging any candidate skill change:

1. Keep rejected/deferred ideas in `registry/decisions/memory.json`, never inside `skills/memory/`.
2. Confirm synthetic evaluation cases under `evals/memory/cases/` are frozen and still pass the required gate (`registry/config.json:eval_gate`).
3. Run the deterministic fixture/replay/live evaluation arms as documented by the evaluation tooling; never treat a test double as a live model run.
4. Review candidate diffs against `docs/CONTRACTS.md` and confirm no secrets, private data, or repo-only files entered `skills/memory/`.

## 6. Packaging a Skill Candidate

Validate and build the deterministic archive, checksum, and manifest locally (no publishing):

```bash
python3 - <<'PY'
from pathlib import Path
from tools.package.bundler import build_package

result = build_package(
    Path("skills/memory"),
    version="0.1.0-experimental.2",
    channel="experimental",
    dist_dir=Path("dist"),
)
print(result["package_path"])
print(result["package_sha256"])
PY
```

Expected artifacts under `dist/`:

- `<skill_name>-<version>.tar.gz` (deterministic; unchanged skill builds to identical SHA-256)
- `<skill_name>-<version>.tar.gz.sha256`
- `<skill_name>-<version>.manifest.json` (`published: false`)

Rebuilding the same unchanged skill must yield the same package SHA-256. Packaging refuses invalid skills, forbidden files (`.env*`, `.git`, `__pycache__`, `vea.lock.json`, `*rejected*`), broken/escaping reference links, and oversized `SKILL.md`.

## 7. Clean Install Validation

Verify the package installs cleanly into a fresh temporary directory with checksum and spec validation, without leaking repository-only files:

```bash
python3 - <<'PY'
from tools.package.installer import verify_clean_install

report = verify_clean_install("dist/memory-0.1.0-experimental.2.tar.gz", expected_channel="experimental")
print(report["ok"], report["repo_only_files_found"], report["validation"]["valid"])
PY
```

Perform a local install into the isolated state directory when you want to exercise upgrade and rollback:

```bash
python3 - <<'PY'
from pathlib import Path
from tools.package.installer import install_package

report = install_package(
    "dist/memory-0.1.0-experimental.2.tar.gz",
    target_dir=Path(".vea-state/installed-skills"),
    verify_checksum=True,
    expected_channel="experimental",
)
print(report["ok"], report["installed_path"], report["backup_dir"])
PY
```

Install refuses checksum mismatches, tampered archives, path traversal members, duplicate overwrite of the same version, and downgrades unless `allow_reinstall=True` is explicitly passed. Any prior installation is snapshotted under `<target_dir>/.vea-backups/<skill_name>/<prev_version>-<timestamp>/` and recorded in `<target_dir>/.vea-install-state.json`.

## 8. Rollback

If a new local install regresses behavior, restore the previous backed-up version and verify its checksums:

```bash
python3 - <<'PY'
from pathlib import Path
from tools.package.installer import rollback_install

report = rollback_install(Path(".vea-state/installed-skills"), skill_name="memory")
print(report["ok"], report["restored_version"], report["files_verified"])
PY
```

Rollback verifies every restored file against the recorded manifest SHA-256, re-validates the skill, swaps it into place atomically, updates `.vea-install-state.json`, and cleans up the consumed backup. Confirm `restored_version` and `files_verified` in the report.

## 9. Scheduler Examples (Disabled) and Authorization Gate

Reference examples live here and are **disabled by default**:

- `ops/systemd/vea-weekly.service.disabled`
- `ops/systemd/vea-weekly.timer.disabled` (`OnCalendar=Mon *-*-* 07:00:00 Asia/Jakarta`, `Persistent=true` for at most one catch-up run)
- `ops/cron/vea-weekly.cron.disabled` (commented `CRON_TZ=Asia/Jakarta` and `0 7 * * 1` with `flock -n`; cron does not catch up missed runs — perform at most one manual catch-up via this runbook)

Before any scheduler can be enabled:

1. Obtain **explicit authorization from Rahman** to activate scheduling (and separately, before any publication or remote push).
2. Replace `{{VEA_REPO_ROOT}}` and `{{VEA_STATE_DIR}}` placeholders and review lock/log paths.
3. Only then copy/rename the chosen `.disabled` example into the user scheduler location, reload, and enable it (for systemd user units: `daemon-reload` then enable the timer; for cron: install the uncommented entry).
4. Update `registry/config.json:watch.schedule_active` only as part of that authorized change and record the authorization in the review notes.

Until that gate is satisfied, use only the manual commands in Sections 2–8. Never run `systemctl --user enable/start`, `crontab`, or publish packages on an unscheduled baseline.

For the full pre-publication authorization gates and the exact single-host enable/disable/rollback commands (labeled **INACTIVE / DO NOT RUN WITHOUT AUTHORIZATION**), see `ops/publication-checklist.md`. Attribution requirements are tracked in `ops/attribution-inventory.md`, and the local PR draft is in `ops/pr-draft-local.md`.
