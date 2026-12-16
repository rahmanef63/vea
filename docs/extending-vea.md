# Extending VEA with a New Skill Field

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Probability Math](probability-math.md) · [Caching & Loading](caching-and-loading.md) · [Weekly Lifecycle](weekly-lifecycle.md) · [Future MCP](future-mcp.md)

VEA is architected so every new skill field reuses the exact same registry, provenance/rights matrix, frozen evaluation suite, deterministic router, selective loader, and packaging pipeline without modifying core tooling.

---

## 1. End-to-End Checklist for Adding `<new_field>`

1. **Register the field in [`registry/config.json`](../registry/config.json):**
   - Add `fields.<new_field>` with `skill_name`, `skill_dir`, `lock_path`, `decisions_path`, `cases_dir`, `current_version` (start on `channel: "experimental"`, `published: false`).
2. **Audit upstream sources in [`registry/sources.json`](../registry/sources.json):**
   - Pin exact 40-char GitHub commit SHAs or dated/versioned public locators.
   - Verify license evidence strictly (`permitted_adapt`, `permitted_reference_only`, `blocked_unclear_rights`, `blocked_restrictive`). Never adopt blocked sources.
3. **Create the decision & lock ledgers (kept outside `skills/`):**
   - `registry/locks/<new_field>.lock.json` (adopted candidate techniques, exact evidence URLs, attribution notices, `last_adopted: null`, `published: false`).
   - `registry/decisions/<new_field>.json` (`ADOPT`, `REJECT`, `DEFER` with `next_review_date`, `IGNORE`).
4. **Freeze synthetic acceptance cases:**
   - Add `evals/<new_field>/cases/` using 100% synthetic users, projects, and domains (`*.example.test`) plus a SHA-256 `suite-index.json`.
5. **Author the portable skill under `skills/<new_field>/`:**
   - Keep `SKILL.md` concise (Agent Skills spec compliant, `<= 500` lines, target `< 200`), provider-agnostic, with on-demand `references/*.md` (one level deep), bundled `LICENSE`, and `NOTICE`.
   - For adapted upstream references, write fresh original prose only, keep exact upstream file/commit/license/NOTICE limits in `docs/upstream-five-audit.md` and `NOTICE`, and never copy upstream code/scripts/assets/branding as endorsement.
   - Add a concise `references/fallback-guidance.md`; add optional model guidance only for mistakes repeatedly observed for an exact model + case, evidenced on held-out prompts, and never as brand stereotypes. Core `SKILL.md` must remain sufficient without guidance.
   - Never place `vea.lock.json`, rejected/deferred ideas, credentials, or repo-only files inside `skills/<new_field>/`.
6. **Register lightweight routing metadata in [`registry/router.json`](../registry/router.json):**
   - Compute exact `sha256sum skills/<new_field>/SKILL.md` (and any `references/*.md`).
   - Add `skill_id`, `prior` in `(0, 1)`, `requires_private_memory` (`true` or `false`), and explicit per-question `likelihoods` (`p_given_pos`, `p_given_neg` in `(0, 1)`).
   - Add new simple/detailed questions if needed, keeping low-burden high-information questions in `tier: "simple"` and finer discriminators in `tier: "detailed"`. Keep question budgets large enough to ask every simple skill question plus safety gates so no skill is missed due to budget truncation.
   - Optional `model_guidance: {"fallback": "<ref>", "profiles": {"<exact-model-key>": "<ref>"}}` references must point to registered SHA-verified `references` files; `load --model <key>` is a local lookup key only and never selects or invokes a model.
7. **Validate, test, evaluate, and package:**
   ```bash
   ./bin/vea validate --field <new_field>
   python3 -m unittest discover -s tools -t . -p "test_*.py" -v
   ./bin/vea route --json
   ./bin/vea load --skill <new_field>
   ./bin/vea package --field <new_field> --version 0.1.0-experimental.1 --output-dir dist
   ./bin/vea install --package dist/<new_field>-0.1.0-experimental.1.tar.gz --channel experimental --verify-clean
   ```

---

## 2. Routing Metadata Authoring Rules

- **Never put full skill prose inside `registry/router.json`:** Keep `summary` to 1–2 sentences so routing remains O(metadata) without loading `SKILL.md`.
- **Keep probabilities strictly inside `(0, 1)`:** Never use `0.0` or `1.0` in `prior`, `p_given_pos`, or `p_given_neg` (use hard vetoes in `kind: "veto"` questions for absolute blocks instead of infinite log-odds).
- **Separate safety gates from odds:** Any skill accessing private user/project data must set `"requires_private_memory": true` so both `privacy_veto` and AI-evidence human confirmation apply automatically.
- **Keep multi-skill tests synthetic until real skills ship:** Mark any test-only catalog with `"synthetic": true` and keep it inside test fixtures rather than `registry/router.json`.
