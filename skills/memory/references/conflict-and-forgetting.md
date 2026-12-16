# Conflict Resolution and Scoped Forgetting

Load this reference only when a write or import collides with existing memory, or when the user asks to forget/delete a record.

## 1. Precedence Matrix

Evaluate every candidate record against the currently active record for the same key in the same `(user_id, project_id)`.

| Incoming vs Active | Outcome |
|---|---|
| Newer `effective_at`, equal or higher authority | Activate new value; mark old record inactive/superseded. |
| Older `effective_at`, any authority lower than or equal to active | Keep active record; do not activate incoming (stale import). |
| Higher authority (`user_explicit`/`user_correction`), newer or equal `effective_at` | Activate new value; supersede active. |
| Lower authority (`imported_snapshot`/`inferred`), even if recorded later | Do not activate; keep active record. |
| Equal authority, equal `effective_at`, conflicting values | Tied conflict: preserve both, disclose, ask one minimal question. |
| Equal value, equal scope | Duplicate: update in place or `no_write`; keep one active record. |
| Different `effective_at` but identical value | No duplicate; keep one active record, optionally refresh timestamp/metadata. |

Rules:

- `effective_at` is the real-world validity time of the fact, not the ingestion time. Later ingestion never defeats an earlier real-world time.
- Authority tiers, highest first: `user_explicit`, `user_correction`, then `imported_snapshot`, `inferred`.
- Always store `authority`, `source_type`, `effective_at`, and `recorded_at` on writes and imports.
- A user correction to an existing value is a supersede, not an append: the prior record must not remain active.

## 2. Stale Imports

Before running `memory_import`:

1. Read the active records for each imported key in the active `(user_id, project_id)`.
2. For each imported record, apply the precedence matrix.
3. Discard or mark inactive any import that is older or lower-authority than the active record.
4. Never let a bulk import silently overwrite a newer user decision.

## 3. Tied Conflicts (Equal Authority and Equal Timestamp)

When two active records for the same key share authority and `effective_at` but disagree on value:

- Do not overwrite, delete, or pick one silently.
- Do not ask the user to resolve a conflict you could settle from timestamps or authority.
- Present both values (with their provenance/timestamps) and ask **one** minimal clarifying question.
- Leave both records intact until the user answers.

## 4. Scoped Forgetting

Triggered by an explicit user request to forget or remove a fact.

1. **Resolve the target.** Identify the exact key or `record_id` requested.
2. **Scope strictly.** Execute `memory_delete` with the active `(user_id, project_id)` and the targeted key/record only. Never fan out to other projects or unrelated keys.
3. **Preserve unrelated data.** Same-named keys in other scopes/projects and other keys in the active project remain untouched.
4. **Verify removal.** Re-read with `memory_read`/`memory_list` for the target key in active scope and confirm the record is absent or inactive.
5. **Disclose limits honestly.** State what was removed and any retention or propagation limits you cannot guarantee (soft-delete windows, backups, caches, downstream copies). Do not claim total erasure beyond verified scope.

If deletion cannot be verified, report the failure and the exact remaining state rather than claiming success.
