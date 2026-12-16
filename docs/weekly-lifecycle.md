# Weekly Upstream Evolution & Local Monitoring Lifecycle

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Probability Math](probability-math.md) · [Caching & Loading](caching-and-loading.md) · [Extending VEA](extending-vea.md) · [Future MCP](future-mcp.md)

VEA treats upstream evolution as an auditable, human-gated loop: a new upstream commit triggers **review**, never blind adoption, and a weekly run ending with zero skill changes is a normal, valid outcome.

---

## 1. Lifecycle Stages

1. **Watch (`tools/watch/`):**
   - Monitors all **39 eligible public sources** in [`registry/sources.json`](../registry/sources.json): the **34 governed Memory refs kept distinct** (`fields: ["memory"]`) plus **5 adapted experimental-skill upstreams** (`debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`), deduplicating fetches per unique `(canonical_url, monitored_ref)`.
   - The single existing Monday WSL systemd service runs `bin/vea weekly --live --state-dir %h/.local/state/vea` with default `--field memory`; watcher selection loads all registered sources regardless of field, so all 39 are checked by that existing scheduled CLI. No second scheduler is added.
   - Uses conditional HTTP headers (`ETag` / `If-Modified-Since` -> `304 not_modified`), normalized HTML semantic hashing (preventing false positives from dynamic script nonces or rotating edge `Last-Modified` headers), bounded retries, and strict change classification (`unchanged`, `cosmetic_only`, `relevant_update`, `license_or_attribution_change`, `history_rewritten`, `diff_truncated`, `unknown_fetch_failed`).
   - Failed or HTTP 403/429 rate-limited checks are **never** disguised as `unchanged` and **never** advance `last_seen`.
   - Review ingestion resolves each result's source ID through the registry `fields[0]` to the target skill ID (`debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`, or `memory` for Memory refs), so pending items route changes to the correct skill for local human review only. No automatic ADOPT, publication, commit, or model call occurs.
2. **Review State (`tools/review/`):**
   - Tracks three strictly separated pointers: `last_seen`, `last_reviewed`, and per-skill `last_adopted` (only advanced on explicit release).
   - Deduplicates pending items by `source::revision::skill::technique`, supersedes stale undecided revisions for the same `(source, skill, technique)` to prevent queue growth, surfaces overdue `DEFER` items, recovers from corrupt state/stale locks, and enforces single-run locking (`FileLock`).
3. **Local Reports Only:**
   - Writes Markdown + JSON reports and review prompts strictly outside Git (e.g., `.vea-state/reports/` or `~/.local/state/vea/reports/`).
   - Never pushes, opens PRs, publishes packages, or mutates `skills/memory/` automatically.
4. **Verification, Packaging & Rollback (`tools/eval/`, `tools/package/`):**
   - Candidate improvements must pass static validation, deterministic fixtures, trace replay, regression tests, QA, and two complete comparable live calibration cycles under unrelaxed gates before any `stable` channel promotion.
   - Prior `dist/` tarballs and checksums are preserved untouched so local installs can roll back byte-for-byte via `./bin/vea rollback`.

---

## 2. Offline Dry Runs vs Opt-In Local Monitoring

Repository scheduler templates ([`ops/systemd/vea-weekly.timer.disabled`](../ops/systemd/vea-weekly.timer.disabled), [`ops/systemd/vea-weekly.service.disabled`](../ops/systemd/vea-weekly.service.disabled), [`ops/cron/vea-weekly.cron.disabled`](../ops/cron/vea-weekly.cron.disabled)) ship **disabled by default** (`registry/config.json:watch.schedule_active: false`) so fresh clones never auto-activate timers.

```bash
# Offline read-only dry run (zero writes to state, cache, or reports):
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/dry-check --date 2026-12-16 --dry-run

# Offline persistent local test run (two consecutive identical runs -> zero duplicates):
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/local-demo --date 2026-12-16
./bin/vea weekly --fixtures relevant_update --state-dir .vea-state/local-demo --date 2026-12-16
```

For full manual operator procedures, approval gates, and single-host opt-in timer commands (Monday `07:00 Asia/Jakarta`, local reports only), see [`ops/weekly-runbook.md`](../ops/weekly-runbook.md) and [`ops/publication-checklist.md`](../ops/publication-checklist.md).
