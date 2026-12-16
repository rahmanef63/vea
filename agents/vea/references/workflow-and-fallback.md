# VEA Workflow Examples & No-Shell Fallback

Use this reference on demand when you need copyable POSIX/Windows CLI commands or when operating without shell access.

## 1. Tested Standalone Commands (Inside Extracted `vea.skill`)

Run from the extracted `vea/` directory (quote paths if the directory contains spaces):

### Linux / macOS / WSL
```bash
# 1) Ask for the highest-information question (metadata only)
python3 scripts/vea_cli.py route --json

# 2) Route with explicit human answers into an ephemeral temp file
ROUTE_TMP=$(mktemp)
trap 'rm -f "$ROUTE_TMP"' EXIT
python3 scripts/vea_cli.py route --json \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_prior_context=yes \
  --answer needs_debugging=no \
  --answer needs_requirements=no \
  --answer needs_codebase_map=no \
  --answer needs_concise_output=no \
  --answer needs_ui_audit=no \
  --answer privacy_veto=no > "$ROUTE_TMP"

# 3) Load ONLY the matched skills (SHA-256 verified from nested runtime blobs)
# Optional model guidance: add --model <profile-key>; unknown keys use the fallback checklist.
python3 scripts/vea_cli.py load --skill code-review --skill memory --model unknown-profile

# 4) Optional: record real post-task feedback, then remove the ephemeral file
python3 scripts/vea_cli.py feedback record \
  --task-id task-2026-example-001 \
  --completed yes --label-origin human \
  --route-json "$ROUTE_TMP" \
  --helpful code-review --helpful memory --irrelevant clear-writing
rm -f "$ROUTE_TMP"

python3 scripts/vea_cli.py feedback summary
```

### Windows (PowerShell)
```powershell
# 1) Ask for the highest-information question (metadata only)
python scripts\vea_cli.py route --json

# 2) Route with explicit human answers into an ephemeral temp file
$RouteTmp = [System.IO.Path]::GetTempFileName()
try {
  python scripts\vea_cli.py route --json `
    --answer needs_code_review=yes `
    --answer needs_writing_polish=no `
    --answer needs_prior_context=yes `
    --answer needs_debugging=no `
    --answer needs_requirements=no `
    --answer needs_codebase_map=no `
    --answer needs_concise_output=no `
    --answer needs_ui_audit=no `
    --answer privacy_veto=no | Set-Content -Encoding utf8 $RouteTmp

  # 3) Load ONLY matched skills (optional model guidance: --model <profile-key>)
  python scripts\vea_cli.py load --skill code-review --skill memory

  # 4) Optional: record real post-task feedback
  python scripts\vea_cli.py feedback record `
    --task-id task-2026-example-001 `
    --completed yes --label-origin human `
    --route-json $RouteTmp `
    --helpful code-review --helpful memory --irrelevant clear-writing
} finally {
  Remove-Item -Force -ErrorAction SilentlyContinue $RouteTmp
}

python scripts\vea_cli.py feedback summary
```

## 2. Using a Full or Sparse Git Checkout

Inside a Git checkout of `https://github.com/rahmanef63/vea`, replace `scripts/vea_cli.py` with `vea.py` (or `./bin/vea` on Linux/macOS/WSL). If running from an extracted `vea.skill` bundle while targeting an external checkout, pass `--repo "<path-to-vea-checkout>"`.

## 3. Useful Fallback When No Shell Is Available

If your agent environment has **no shell or Python execution**:
1. **Disclose honestly:** Never claim you ran VEA CLI commands or verified SHA-256 hashes.
2. **Apply the same metadata-first discipline manually:**
   - Pure general knowledge task? Load **zero** skills and answer directly.
   - Code diff/PR defect review? Consider `code-review` (experimental routing preview).
   - Writing/editing/copy clarity? Consider `clear-writing` (experimental routing preview).
   - Bug/failing test/regression? Consider `debugging` (experimental adapted).
   - Turning context into a spec? Consider `requirements` (experimental adapted).
   - Mapping architecture/cross-file relationships? Consider `codebase-map` (experimental adapted).
   - Terse answer-first technical output? Consider `concise-output` (experimental adapted).
   - Read-only web UI quality audit? Consider `ui-audit` (experimental adapted).
   - Needs user/project preferences, prior decisions, corrections, or scoped forgetting? Ask the human explicitly whether private memory is permitted for this session **before** reading or writing any private memory (`memory`, governed experimental).
3. **Respect privacy vetoes strictly:** If the human says "do not store/use memory" or leaves private intent ambiguous, withhold private memory while still helping with non-private tasks.
4. **Never guess feedback metrics:** Skip feedback recording rather than inventing outcomes or token counts.
