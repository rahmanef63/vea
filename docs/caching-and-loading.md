# Selective On-Demand Loading, Content-Addressed Cache & Minimal Checkout

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Probability Math](probability-math.md) · [Extending VEA](extending-vea.md) · [Weekly Lifecycle](weekly-lifecycle.md) · [Future MCP](future-mcp.md)

VEA strictly separates **routing** (metadata only) from **loading** (verified on-demand skill content).

---

## 1. Security & Privacy Guarantees of `./bin/vea load`

- **Trusted catalog resolution only:** `--skill <id>` must match a registered `skill_id` in [`registry/router.json`](../registry/router.json) (or an explicitly supplied validated `--catalog`). Arbitrary paths (`/etc/passwd`, `../skills/memory/SKILL.md`, `skills/memory/SKILL.md`) are rejected with `RouterSecurityError`.
- **No implicit downloads:** `./bin/vea load` makes zero network calls; it reads strictly from local verified files inside the repository checkout.
- **SHA-256 verification before return or cache write:** Every `SKILL.md` (and any explicitly requested `--include-reference <file>`) is hashed and compared against its expected 64-character SHA-256 digest in the catalog. Any tampering raises `RouterChecksumError`.
- **No permission escalation or execution:** `./bin/vea load` returns static skill text as data (`safety.permissions_granted: false`, `safety.skills_executed: false`).
- **Zero conversation persistence:** The cache stores **only** verified skill blobs and technical cache metadata (`sha256`, `skill_id`, `artifact_kind`, `size_bytes`, `last_accessed_seq`). User questions, answers, queries, and routing sessions are never written to disk.

---

## 2. Content-Addressed Bounded Atomic Cache Layout

Default cache directory: `.vea-state/skill-cache/` (gitignored; overrideable with `--cache-dir <dir>`):

```text
.vea-state/skill-cache/
├── cache.lock                    # OS flock guard for concurrent local calls
├── index.json                    # Atomic LRU index (schema_version, access_seq, entries)
└── objects/
    └── <sha256>.blob             # Atomic UTF-8 skill/reference blob verified by content address
```

### Bounded LRU Eviction

- Configured via `registry/router.json` defaults (`cache_max_entries: 16`, `cache_max_bytes: 262144`) or CLI flags (`--cache-max-entries`, `--cache-max-bytes`).
- Whenever inserting a verified blob exceeds either bound, the least-recently-accessed entry (smallest `last_accessed_seq`, tie-broken by `sha256`) is evicted from `index.json` and its `.blob` file is unlinked cleanly.
- If a single verified file is larger than `max_bytes`, its SHA-256 is still verified and its content is returned with `stored_in_cache: false` (never crashes, never bypasses verification).

### Automatic Corrupt Cache Recovery

1. **Corrupt `index.json`** (truncated/invalid JSON or bad schema): VEA resets the index cleanly, records `"corrupt_index_reset"` in `recovery_reasons`, reloads and verifies the requested skill from the trusted local file, atomically writes a fresh `index.json`, and reports `cache_recovered: true`.
2. **Corrupt or missing `.blob`** (recomputed SHA-256 != content address): VEA deletes the corrupt blob, records `"corrupt_blob_hash_mismatch:<prefix>"`, reloads and verifies from the trusted local `skills/<id>/SKILL.md`, atomically rewrites the blob and index, and reports `cache_status: "recovered"`, `cache_recovered: true`.

### Cache-Hit Source Isolation

On a valid cache hit (`<sha256>.blob` exists and its recomputed SHA-256 matches the catalog digest), `./bin/vea load` returns the verified cached content directly **without reopening or re-reading the source `SKILL.md` file**. The local source file is opened only on a cache miss or during automatic corrupt-cache recovery.

---

## 3. CLI Examples

```bash
# First load (miss -> verifies SHA-256 -> stores content-addressed blob atomically)
./bin/vea load --skill memory

# Second load (verified content-addressed cache hit; never reopens source SKILL.md)
./bin/vea load --skill memory

# Load with an explicit on-demand reference file
./bin/vea load --skill memory --include-reference conflict-and-forgetting.md

# Custom bounded cache location & limits
./bin/vea load --skill memory --cache-dir .vea-state/custom-cache --cache-max-entries 8 --cache-max-bytes 65536

# Optional on-demand model guidance for an adapted skill (SHA-256 verified like any reference)
# --model is strictly a local profile key; it never selects/switches/invokes a model.
./bin/vea load --skill debugging --model ollama-cloud/deepseek-v4.1-flash:1214

# Unknown profile keys return only the concise fallback checklist (no brand stereotypes)
./bin/vea load --skill concise-output --model unknown-future-model
```

---

## 4. Minimal Two-Step Sparse Checkout

Because `vea route` only needs lightweight metadata (while `tools/cli.py` imports the `tools/` package), you can start by checking out **only `bin`, `registry`, `tools`, and `vea.py` — with zero `skills/` on disk**. Then materialize **only the skill directories listed in `selected_ids`** (for example `skills/code-review` and/or `skills/memory`):

```bash
# Step 0: Minimal sparse clone with ZERO skills/ checked out (HTTPS; no auth once public)
git clone --filter=blob:none --no-checkout https://github.com/rahmanef63/vea.git vea-minimal
cd vea-minimal
git sparse-checkout init --cone
git sparse-checkout set bin registry tools
git checkout main

# Step 1: Route deterministically using metadata ONLY (skills/ does not exist on disk yet!)
# (Windows: use `python vea.py` instead of `python3 vea.py`)
python3 vea.py route --json \
  --answer needs_prior_context=yes \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer privacy_veto=no
# -> status: "ready", selected_ids: ["code-review", "memory"]

# Step 2: Materialize ONLY the matched skill IDs from selected_ids and load on demand:
git sparse-checkout add skills/code-review skills/memory
python3 vea.py load --skill code-review --skill memory

# Subsequent loads are verified content-addressed cache hits (source SKILL.md is not reopened):
python3 vea.py load --skill code-review --skill memory
```

> **Note:** Full `validate` and full test suites require a full clone (including `evals/`, `qa/`, and `ops/`). In cone-mode sparse checkout, root-level files such as `vea.py` are checked out automatically alongside `bin`, `registry`, and `tools`. This minimal two-step sparse checkout is designed specifically for lightweight routing with zero skills fetched upfront and selective on-demand skill loading.
