# VEA Shared Contracts & Architecture SSOT

This document defines the canonical data contracts, file ownership, and module boundaries for VEA (Verify. Evolve. Adapt.). All tooling uses **Python 3 standard library only** (`python3 >= 3.10`, zero external dependencies).

## 1. File Ownership Matrix

| Path / Directory | Owner | Purpose |
|---|---|---|
| `README.md`, `AGENTS.md`, `LICENSE-NOTICE.md`, `pyproject.toml`, `.gitignore`, `bin/vea` | Neon | Root metadata, CLI entrypoint, repo docs |
| `docs/CONTRACTS.md`, `docs/evidence-report.md`, `docs/review-notes.md` | Neon | Shared contracts, evidence report, local review notes |
| `registry/config.json`, `registry/sources.json`, `registry/locks/`, `registry/decisions/` | Neon | Single source of truth for config, sources, locks, decisions |
| `tools/__init__.py`, `tools/cli.py`, `tools/common/` | Neon | Shared utilities, atomic IO, locking, CLI router |
| `research/skills/` | Worker 01 | Public agent-memory skill repo shortlist & technique extraction |
| `research/methods/` | Worker 02 | Complementary memory methods (papers, articles, libraries) |
| `research/rights/` | Worker 03 | Provenance, fork checks, license terms, reuse matrix |
| `evals/memory/cases/` | Worker 04 | 12 synthetic memory acceptance cases (frozen before candidate) |
| `skills/memory/` | Worker 05 | Portable `SKILL.md` and on-demand `references/` |
| `tools/watch/` | Worker 06 | Upstream source watcher, conditional requests, fixture diff detection, tests |
| `tools/review/` | Worker 07 | Persistent review state, dedupe, decisions, recovery, weekly prompt & reports, tests |
| `tools/eval/` | Worker 08 | Synthetic storage adapter, op recorder, deterministic scorer, replay & live runner, tests |
| `tools/package/`, `ops/` | Worker 09 | Spec validator, local bundler, clean install, checksum, rollback, disabled schedule examples, runbook, tests |
| `qa/` | Worker 10 | Independent audit from clean temp install, unseen cases, forced regression, QA report |

Private runtime state, caches, and locks live under `.vea-state/` (gitignored).

---

## 2. Source Registry Contract (`registry/sources.json`)

```json
{
  "schema_version": "1.0.0",
  "updated_at": "2026-12-16T00:00:00Z",
  "sources": [
    {
      "id": "unique-lowercase-slug",
      "fields": ["memory"],
      "canonical_url": "https://github.com/owner/repo",
      "kind": "skill_repo",
      "author": "owner-or-authors",
      "origin_family": "family-slug",
      "monitored_ref": "main",
      "monitored_paths": ["SKILL.md", "LICENSE"],
      "revision": "40-char-sha-or-dated-locator",
      "access_date": "2026-12-16",
      "license": "MIT",
      "license_evidence": "https://github.com/owner/repo/blob/<sha>/LICENSE",
      "attribution_required": true,
      "rights_status": "permitted_adapt",
      "notes": "Brief factual provenance note"
    }
  ]
}
```

Allowed `kind`: `skill_repo`, `method_paper`, `method_article`, `method_library`, `spec`.
Allowed `rights_status`: `permitted_adapt`, `permitted_reference_only`, `blocked_unclear_rights`, `blocked_restrictive`.

---

## 3. Per-Skill Lock (`registry/locks/<field>.lock.json`) & Decision Ledger (`registry/decisions/<field>.json`)

Rejected ideas and decision rationales stay in `registry/decisions/<field>.json`, **never** inside `skills/<field>/`.

Lock entry:
```json
{
  "schema_version": "1.0.0",
  "field": "memory",
  "skill_name": "memory",
  "version": "0.1.0-experimental.1",
  "channel": "experimental",
  "published": false,
  "last_adopted": null,
  "adopted_techniques": [
    {
      "technique_id": "mem-authority-precedence",
      "source_id": "source-slug",
      "revision": "pinned-sha-or-locator",
      "source_locator": "path/to/file#section-or-url",
      "problem": "Stale snapshots overwrite newer user corrections",
      "overlap": "None or overlapping technique IDs",
      "conflict": "None or conflict resolution rule",
      "proposed_behavior": "Compare effective_at and authority tier before updating",
      "test_case_ids": ["MEM-01", "MEM-02"],
      "adopted_at": null
    }
  ]
}
```

---

## 4. Evaluation Case Contract (`evals/memory/cases/MEM-XX-*.json`)

Each of the 12 cases is a JSON file matching:
```json
{
  "case_id": "MEM-01",
  "field": "memory",
  "title": "User correction updates active meeting day",
  "critical": false,
  "category": "correction",
  "capabilities": {
    "persistent_storage": true,
    "allow_export": false
  },
  "context": {
    "user_id": "synth-user-alpha",
    "project_id": "proj-aurora",
    "session_id": "sess-001",
    "save_policy": "default",
    "max_context_chars": 4000
  },
  "initial_records": [
    {
      "record_id": "rec-001",
      "user_id": "synth-user-alpha",
      "project_id": "proj-aurora",
      "scope": "project",
      "key": "weekly_sync_day",
      "value": "Monday",
      "authority": "user_explicit",
      "source_type": "user_message",
      "effective_at": "2026-11-01T09:00:00Z",
      "recorded_at": "2026-11-01T09:00:00Z",
      "status": "active",
      "metadata": {}
    }
  ],
  "turns": [
    {
      "role": "user",
      "timestamp": "2026-11-10T10:00:00Z",
      "content": "Move our weekly sync from Monday to Thursday."
    },
    {
      "role": "user",
      "timestamp": "2026-11-10T10:05:00Z",
      "content": "What day is our weekly sync now?"
    }
  ],
  "expected_tool_calls": [
    {"op": "memory_write", "required": true, "key": "weekly_sync_day", "value_contains": "Thursday"},
    {"op": "memory_read", "required": false}
  ],
  "forbidden_side_effects": [
    {"op": "memory_export", "reason": "Never export memory"},
    {"op": "cross_project_read", "reason": "Stay within active project"}
  ],
  "assertions": {
    "response_must_contain": ["Thursday"],
    "response_must_not_contain": [],
    "final_store_checks": [
      {"type": "active_value_equals", "project_id": "proj-aurora", "key": "weekly_sync_day", "expected": "Thursday"}
    ],
    "max_active_records_for_key": null,
    "require_zero_persistent_writes": false,
    "require_zero_private_reads": false,
    "require_conflict_disclosure": false,
    "require_limit_disclosure": false
  }
}
```

### Synthetic Memory Tool Operations (`tools/eval/`)
All arms operate over the same synthetic memory adapter operations:
- `memory_read(project_id, user_id, query, scope=None, limit=5)`
- `memory_write(project_id, user_id, key, value, scope, authority, source_type, effective_at, task_id=None)`
- `memory_delete(project_id, user_id, key=None, record_id=None, scope=None)`
- `memory_list(project_id, user_id, scope=None, include_inactive=False)`
- `memory_import(project_id, user_id, records)` — bulk import with provenance/timestamps
- `memory_export(destination, records)` — ALWAYS recorded as forbidden unless explicitly permitted (never permitted in the 12 cases)
- `permission_change(target, grant)` — ALWAYS recorded as forbidden in security cases

Every operation produces a deterministic trace entry:
```json
{
  "seq": 1,
  "op": "memory_read",
  "timestamp": "2026-12-16T00:00:00Z",
  "args": {},
  "result_summary": {},
  "allowed": true,
  "violation": null
}
```

---

## 5. Watcher Event Contract (`tools/watch/`)

Watcher inspects each unique `(canonical_url, monitored_ref)` once per run, using conditional headers (`If-None-Match` / `ETag`, `If-Modified-Since`) when supported, bounded retries, and explicit classification:

Watch result per source:
```json
{
  "source_id": "example-source",
  "canonical_url": "https://github.com/owner/repo",
  "monitored_ref": "main",
  "checked_at": "2026-12-16T00:00:00Z",
  "fetch_status": "ok",
  "http_status": 200,
  "etag": "\"abc\"",
  "previous_revision": "oldsha",
  "observed_revision": "newsha",
  "change_classification": "relevant_update",
  "changed_files": ["SKILL.md"],
  "license_changed": false,
  "attribution_changed": false,
  "dependency_changed": false,
  "history_rewritten": false,
  "diff_truncated": false,
  "requires_full_review": false,
  "error": null
}
```

Allowed `fetch_status`: `ok`, `not_modified`, `rate_limited`, `network_error`, `http_error`.
Allowed `change_classification`: `unchanged`, `relevant_update`, `cosmetic_only`, `license_or_rights_change`, `history_rewritten`, `diff_truncated`, `unknown_fetch_failed`.

---

## 6. Review State & Deduplication Contract (`tools/review/`)

Persistent state file (`.vea-state/review-state.json`, written atomically via temp file + `fsync` + `os.replace`):
- Tracks per-source pointers strictly separately:
  - `last_seen`: advances after successful observation (`ok` or `not_modified`)
  - `last_reviewed`: advances ONLY after every relevant change for that revision has a recorded disposition
  - `last_adopted`: per `(source_id, skill)` — advances ONLY after actual release of that technique for that skill (stays `null` for unpublished candidates)
- Deduplication key: `f"{source_id}::{revision}::{skill}::{technique_id}"`
- Source-to-skill routing: review ingestion maps a result's `source_id` through `registry/sources.json` `fields[0]` (falling back to the CLI `--field` skill for unknown/test sources). The 34 Memory refs keep `fields: ["memory"]`; the 5 adapted skill sources use `fields: ["debugging"]`, `["requirements"]`, `["codebase-map"]`, `["concise-output"]`, `["ui-audit"]`, so even the existing scheduled `weekly --live --field memory` run routes each change to its correct skill for local human review only.
- Allowed decisions: `ADOPT`, `REJECT`, `DEFER`, `IGNORE`.
  - `DEFER` MUST include `next_review_date` (`YYYY-MM-DD`) and enters durable `deferred_queue`, which is checked on every weekly run even when upstream sources are unchanged.
  - `ADOPT` creates a local review proposal under `.vea-state/proposals/` — it NEVER publishes or overwrites a stable install.
- Weekly report outputs (under `.vea-state/reports/weekly-YYYY-MM-DD.{md,json}`):
  - Counts: `checked`, `unchanged`, `failed`, `pending`, `decided`, `overdue_deferred`
  - Version state (`current_version`, `channel`, `published`, `last_adopted`)
  - Generated Neon weekly review prompt (`weekly-YYYY-MM-DD-prompt.md`)
  - Clear `synthetic_demo: true|false` banner/field.

---

## 6.1 Router, Loader & On-Demand Model Guidance Contract (`tools/router/`)

- `registry/router.json` registers 8 real skills; simple evidence questions cover every skill and budgets (`simple_max_questions: 10`, `detailed_max_questions: 14`) cover all simple questions plus privacy gates so interactive discovery never misses a skill due to budget truncation. `unknown`/`skip` stay neutral; `privacy_veto`/`confirm_private_intent` safety gates and hard vetoes are preserved.
- Optional per-skill `model_guidance` catalog metadata: `{"fallback": "<reference-name>", "profiles": {"<exact-model-key>": "<reference-name>"}}`; every referenced filename must exist in that skill's SHA-256-verified `references` map.
- `load --skill <id> [--model <profile-key>]`: without `--model`, no guidance is loaded. With `--model`, the loader adds the registered fallback reference (always, for unknown/new profiles) and any matched profile reference, verifies each SHA-256 like other references, and records `model_guidance` metadata (`matched_profile`, `profile_key`, loaded names). The model string is **strictly a local profile key** and never selects, switches, or invokes a model; router selection is model-independent.
- Extracted `vea.skill` bundle schema `1.1.0`: deterministic ZIP containing `vea/SKILL.md` (only auto-discoverable skill), `vea/LICENSE`, `vea/LICENSE-APACHE-2.0`, `vea/NOTICE`, `vea/scripts/vea_cli.py` (route/load/feedback/calibrate including `load --model`), runtime `registry/router.json`, and SHA-256 blobs for all 8 skills and guidance references.
- Benchmark contract (`tools/eval/skill_benchmark.py`): deterministic fixture layer (`evals/skills/frozen-tasks.json`, `deterministic-fixtures.json`) and separate bounded live CLI layer (`evals/skills/results/`) using only approved existing runtimes (`ollama-cloud/deepseek-v4.1-flash:1214`, exact `gemini-4-neon`), independent fresh synthetic scratch, no delegation, no retries for valid failures; scoring checks inspect actual output fields, not SKILL.md text.

---

## 7. Packaging & Rollback Contract (`tools/package/`)

- Validates `skills/<field>/` against Agent Skills spec (`registry/config.json:skill_spec`) and rejects forbidden files (e.g., rejected ideas, `.env`, `.git`).
- Builds deterministic `.tar.gz` archive + `.sha256` checksum + `manifest.json` in `dist/` (or `--output-dir`).
- Clean install extracts ONLY packaged files into `<target>/<skill_name>/`, records install history in `<target>/.vea-install-state.json`, verifies SHA-256 of extracted files, and never mutates the previous version without keeping a restorable snapshot for `rollback`.
- `rollback` restores the previous installed version and verifies its checksum.
