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

## Goal

Convert known context into an actionable specification that names the problem, intended outcome, decisions, test boundaries, and explicit unknowns.

## Inputs & Scope

- Use when a discussion, request, or codebase review should become a spec, plan, or acceptance criteria.
- Do not interview from scratch if the context is already present; synthesize it. If material decisions are missing, separate them as open questions instead of inventing answers.
- Stay local and read-only unless the user explicitly asks to publish or edit files.

## Procedure

1. **Ground in current context.** Read the available repo/docs/conversation details and reuse the project's existing vocabulary and decisions.
2. **Locate test seams.** Prefer the highest existing seam that exercises observable behavior. If a new seam is needed, propose the smallest one; avoid designing around implementation details.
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

- If core inputs are too thin to write an honest spec, return `needs_clarification` with specific questions rather than fabricating a plan.
- If the conversation conflicts with existing repo decisions, surface the conflict and ask which source wins.
- Skip when no written specification is requested.

## Failure Checks

- Do not publish or modify an issue tracker as an implicit step.
- Do not embed fragile file paths or demo code as decisions.
- Do not turn guessed assumptions into facts.

## Trace a decision to acceptance

Assign each requirement an actor, trigger, observable outcome and excluded scope. Attach a source and a test that could fail. Split decisions a user must make from implementation choices that can be reversed locally.

**Check the result.** For a request to make search faster, keep the target unresolved until the workload, percentile and baseline are known. A passing local demo cannot establish a production target.
