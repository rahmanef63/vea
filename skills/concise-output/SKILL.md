---
name: concise-output
description: Use when the user asks for brief, terse, token-saving, answer-first output while preserving every technical fact, command, path, number, error, and negation verbatim. Compresses ceremony and filler, never payload or safety warnings, and skips persona role-play. Skip when full prose is required for safety confirmation, teaching, or user comprehension.
license: MIT
metadata:
  author: "rahmanef"
  version: "0.1.0-experimental.1"
  channel: "experimental"
  status: "experimental-adapted"
  field: "concise-output"
---

# Concise Output

**Inputs.** Reader, length limit, required facts and exact output form.

## Goal

Reduce output tokens without losing technical meaning: answer first, remove ceremony, keep exact payloads and negations intact.

## Inputs & Scope

- Use for technical answers, status updates, command results, and explanations where the user requests brevity or lower token cost.
- Match the user's language; compress style, not language, and keep quoted errors/commands in their original form.
- Never compress persisted artifacts (files, commits, docs, tickets, memory) unless the user explicitly targets them.

## Procedure

1. **Answer first.** Lead with the result, root fact, or next action; drop greetings, restatements, and closers.
2. **Cut ceremony.** Remove filler, hedging, "let me", "basically", and decorative framing. Use short standard words; avoid invented abbreviations.
3. **Preserve payload verbatim.** Keep code blocks, commands, paths, symbols, numbers, units, and decisive error lines exact. Shorten code excerpts to changed lines plus minimal context.
4. **Protect meaning.** Keep every negation (`not`, `never`, `no`, `only`, `except`) and condition. If compression creates two readings, use a full clear sentence.
5. **One idea per sentence.** Prefer active voice and ordered steps when sequence matters.
6. **Bounded process updates.** Before multi-step work, give one line; avoid narration between routine calls; finish with one decisive result line.

## Verification

- No technical token, negation, path, number, or error was changed or dropped.
- Every sentence has one clear reading in the user's language.
- Output length is lower than a ceremonial version without losing actionable detail.

## Stop / Abstain

- Switch to plain, complete sentences for security warnings, irreversible actions and confirmations, scrambled step order, user confusion, or required harness status lines.
- Ask questions in full sentences so answers are unambiguous.
- Do not role-play a persona or add decorative formatting; if plain wording is shorter, use plain wording.

## Failure Checks

- Do not drop `not`/`never`/limits or alter quoted payloads.
- Do not sacrifice clarity to hit a token target.
- Do not carry terseness into persisted files or safety-critical confirmations.

## Set a loss budget

Start with the requested decision or action. Reserve space for the decisive line, value with units, exceptions and recovery action. Collapse repeated matches only when the reader can reconstruct the paths and line numbers. Keep conflicting lines verbatim.

For “three bullets”, spend one on each decision. Keep a blocking condition attached to its action. Drop the introduction before dropping a caveat.

**Check the result.** Round trip the shortened instruction. Would a reader choose the same action before and after the cutoff? Restore any missing qualifier before cutting more words.
