---
name: requirements
description: Use when turning an existing conversation, idea, or codebase understanding into a written specification with problem statement, user stories, implementation decisions, test seams, and out-of-scope boundaries. Synthesizes what is already known without inventing facts or publishing side effects. Skip when the task is direct code editing, bug diagnosis, or a request for no written requirements artifact.
license: MIT
metadata:
  author: "rahmanef"
  version: "0.1.0-experimental.1"
  channel: "experimental"
  status: "experimental-adapted"
  field: "requirements"
---

# Requirements

**Inputs.** User goal, affected actor, constraints and evidence of success.

## Goal

Turn existing evidence into a testable specification.

## Inputs & Scope

- Use when a discussion, request, or codebase review should become a spec, plan, or acceptance criteria.
- Use existing context first. List unresolved decisions as open questions.
- Stay local and read-only unless the user explicitly asks to publish or edit files.

## Procedure

1. Use the vocabulary and decisions in the conversation, repository and docs.
2. Test observable behavior at the highest existing boundary. Propose a minimal seam only if needed.
3. **Write the spec with fixed sections:**
   - Problem statement from the user's perspective.
   - Proposed solution from the user's perspective.
   - Numbered user stories in "As a ..., I want ..., so that ..." form, covering the meaningful paths.
   - Implementation decisions (modules, interfaces, schema/API contracts, interactions). Omit brittle file paths and working code unless a compact decision-bearing shape is essential.
   - Testing decisions: observable behavior, affected modules, and existing test prior art.
   - Out of scope.
   - Open questions and assumptions that could change the plan.
4. **Check completeness.** Every user story must trace to a decision or explicit out-of-scope note; every unresolved contradiction must appear under open questions.
5. **Return the artifact.** Do not publish to an issue tracker, create labels, or call external services unless separately authorized.

## Verification

- The spec includes all sections and no invented requirements.
- User stories have actor/action/benefit and cover primary, error, and boundary paths where relevant.
- Testing decisions describe observable behavior and a concrete seam.
- Unknowns and out-of-scope boundaries are explicit.

## Stop / Abstain

- If evidence is too thin for a spec, return `needs_clarification` with specific questions. Do not invent a plan.
- If the conversation and repo disagree, name the conflict and ask which source wins.
- Skip unless asked for a written spec or an opt-in [Grill Me decision brief](references/grill-me.md).

## Failure Checks

- Do not publish or modify an issue tracker as an implicit step.
- Do not embed fragile file paths or demo code as decisions.
- Do not turn guessed assumptions into facts.

## Trace a decision to acceptance

Assign each requirement an actor, trigger, observable outcome and excluded scope. Attach a source and a test that could fail. Split decisions a user must make from implementation choices that can be reversed locally.

For “prevent duplicates”, give the expected record count after a second submission. Mark an unconfirmed count as proposed.

**Check the result.** For a request to make search faster, keep the target unresolved until the workload, percentile and baseline are known. A passing local demo cannot establish a production target.
