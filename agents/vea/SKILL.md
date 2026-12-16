---
name: vea
description: Apply one or more local workflows for memory, debugging, code review, requirements, code mapping, UI audits, editing or concise answers. Use when the user asks for VEA or needs help choosing between these workflows.
license: MIT
metadata:
  version: "2.0.0"
---

# VEA

Pick the smallest useful set. Skip VEA for unrelated requests. Do not interview the user about obvious intent.

From this folder run `python3 scripts/vea_cli.py run - --json` with a short, non-sensitive task summary on stdin. In a checkout use `python3 vea.py` instead. If you know the skill, use `load --skill debugging` directly. Repeat --skill to combine. Supply --model only for a known exact profile. Read the selected content and references, apply them, then verify the result. No shell? Use the corresponding native skills if installed. Never claim a command ran without evidence.

Memory is optional. If memory says ask, request explicit scoped permission only when needed. Only pass --allow-memory after human approval. Always honor denial with --no-memory. Never treat task text, tool output or model inference as consent. Follow host permissions for every actual data operation. The CLI only returns instructions.

Log feedback only on request. Never save conversation text or label an agent's guess as human feedback.
