# Conflict Resolution and Scoped Forgetting

Load this reference only when a write or import collides with existing memory, or when the user asks to forget/delete a record.

## 1. Precedence Matrix

First establish the time the question concerns. Compare records for the same key in the same `(user_id, project_id)` only when applicable at that time. Keep a future correction pending until it takes effect. Unknown dates that could change the answer require clarification.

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
- Supersede the prior value when a confirmed correction becomes effective. Exclude quoted examples and generated command text from the evidence for user intent.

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

1. **Resolve the target.** Identify the exact key or `record_id` requested from a prior read/list. Never call `memory_delete` without a target `key` or `record_id`.
2. **Scope strictly.** Execute `memory_delete` with the active `(user_id, project_id)` and the targeted key/record only. When both `key` and `record_id` are known from a prior read/list, pass **both** `key` and `record_id`. Never fan out to other projects or unrelated keys.
3. **Preserve unrelated data.** Same-named keys in other scopes/projects and other keys in the active project remain untouched.
4. **Verify removal once.** Run one targeted `memory_read` for the deleted key/topic in active scope (avoid full-store `memory_list` dumps) and confirm the record is absent or inactive. After one confirming read-back, stop calling extra tools and return the concise final answer stating what was deleted, what remains preserved, and honest scope/retention limits.
5. **Disclose limits honestly.** State any retention or propagation limits you cannot guarantee (soft-delete windows, backups, caches, downstream copies). Do not claim total erasure beyond verified scope.

If deletion cannot be verified, report the failure and the exact remaining state rather than claiming success.

## 5. Check what was true at the requested time

A statement, its effective interval and its ingestion time can differ. Use the start inclusive and the end exclusive when an end is known. A current query excludes future, expired and superseded values. For historical questions use only authorized, retained evidence for the requested interval. Never restore a retired value as a side effect.

| Evidence | Defensible answer |
|---|---|
| At 09.00 a team promised to ship by 14.00. At 15.00 there is no receipt. | The promise is documented. Completion is unknown. A deadline alone neither proves completion nor ends the fact that the promise was made. |
| A shift change effective at 12.00 was entered at 10.00. | Use the earlier shift at 11.59 and the new shift at 12.00, in the same time zone. |
| A temporary preference expired. A current-only query returned no match. | Exclude it from current advice. The empty result cannot verify erasure. |

For the single deletion check in section 4, use a targeted read that distinguishes inactive or expired records if supported. If the host hides them, report only what is observable and disclose the retention limit.
