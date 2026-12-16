---
name: vea
description: Use when a user or AI agent needs to decide which local skills (zero, one, or several) apply to a task before loading any skill body into context, or needs to load only selected SHA-256-verified skills and record optional local-only post-task feedback. Enforces metadata-only adaptive routing, human vs AI evidence discounting, explicit human privacy clearance, and hard privacy vetoes. Skip when the user already named a single known local skill to read directly, when a task is purely general knowledge with zero skill selection needed, or when routing VEA itself.
license: MIT (see bundled LICENSE and NOTICE)
metadata:
  author: "rahmanef"
  version: "0.1.0-experimental.2"
  channel: "experimental"
  field: "router"
  source: "https://github.com/rahmanef63/vea"
---

# VEA — Portable Skill Router

Route tasks using lightweight metadata **first**, then load **only** the explicitly matched local skills after hash verification.

## 1. Non-Negotiable Boundaries
- **Never recursively route VEA:** `vea` is the meta-router, never a candidate skill to route again.
- **Metadata first, bodies last:** Run `route` before opening any candidate skill file. Never read unselected skill files into context.
- **No automatic permissions or execution:** VEA only recommends and loads verified Markdown text. It never executes skills, grants tool/file/network permissions, downloads packages, or persists conversation text.
- **No fabricated execution:** Never invent CLI outputs, hashes, or load results. If no shell/Python runtime is available, use the honest no-shell fallback in `references/workflow-and-fallback.md`.
- **No guessed feedback:** Only call `feedback record` after a task finishes with actual observed outcomes and an honest `--label-origin` (`human` or `agent`).

## 2. Locate the VEA Launcher
Pick the first launcher available in your environment (Python 3.10+ stdlib only, zero `pip install`):
1. **Extracted `vea.skill` bundle** (standalone, zero checkout needed):
   - Linux/macOS/WSL: `python3 scripts/vea_cli.py ...`
   - Windows: `python scripts\vea_cli.py ...`
2. **VEA Git checkout:**
   - Linux/macOS/WSL: `python3 vea.py ...` (or `./bin/vea ...`)
   - Windows: `python vea.py ...`

Replace `<VEA>` below with whichever launcher you located. Always quote paths if the folder contains spaces.

## 3. Adaptive Routing Loop (Human vs AI Evidence)
1. Start with metadata-only routing:
   ```bash
   <VEA> route --json
   ```
2. Inspect `status`:
   - `"ask"` -> present `next_question` (`prompt`, `choices`, `unknown`, `skip`) to the human.
   - `"ready"` -> proceed to Step 4 using `selected_ids`.
   - `"none"` -> load **zero** skills and answer normally.
3. Supply answers honestly by source:
   - Use `--answer <id>=<value>` **only** for explicit human answers (`1.00x` weight).
   - Use `--ai-evidence <id>=<value>` for AI-observed cues (automatically discounted `0.60x`).
   - Pass `--mode detailed` when a finer question budget (up to 14; simple allows 10) is needed; pass `--stop` to finalize immediately.

## 4. Privacy Veto & Human Clearance Gate
- Private-memory skills (`requires_private_memory: true`, such as `memory`) require **explicit human clearance**: either `--answer privacy_veto=no` or `--answer confirm_private_intent=yes`.
- `--ai-evidence privacy_veto=no` **never** counts as human clearance.
- `--answer privacy_veto=yes` applies a hard veto to private-memory skills regardless of score while keeping non-private skills (`code-review`, `clear-writing`, `debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`) selectable.
- If privacy remains unresolved, skipped, unknown, stopped, or budget-exhausted, private skills are safely withheld (`selected_ids` excludes them).

## 5. Selective SHA-256 Verified Loading
Only when `status == "ready"` and `selected_ids` is non-empty, load **only** those IDs:
```bash
<VEA> load --skill code-review --skill memory
```
- The loader verifies each file's SHA-256 digest against the trusted catalog and serves repeat calls from a bounded local cache.
- To load an optional reference for a matched skill (for example `memory`), pass `--ref <name>` explicitly.
- To add optional on-demand model guidance for the adapted skills, pass `--model <profile-key>` (for example the exact model identifier used in evaluation). This string is only a local metadata lookup key: it never selects, switches, or invokes a model. Unknown keys return the concise fallback checklist; core skill content never depends on it.

## 6. Optional Local-Only Post-Task Feedback
Only after the task finishes and real outcomes are known, save the route JSON to an **ephemeral** temporary file, pass it to `feedback record` with an opaque `--task-id`, and delete the temporary file immediately (so raw answers are never left on disk; stored records retain only `route_fingerprint`, scores, and outcome labels):
- See `references/workflow-and-fallback.md` for copy-paste POSIX and Windows PowerShell ephemeral commands, plus the no-shell fallback protocol.
