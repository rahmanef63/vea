# VEA Memory Attribution Inventory

**Field:** `memory`
**Skill version:** `0.1.0-experimental.3` (`channel: experimental`, `published: false`, `last_adopted: null`)
**Sources of truth:** `LICENSE`, `NOTICE`, `registry/locks/memory.lock.json`, `registry/sources.json`, `research/rights/reuse-matrix.md`, `LICENSE-NOTICE.md`
**Project license status:** Approved **MIT License** for original work (`Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)`). Commercial use and resale are permitted with retained copyright (including source URL) and MIT permission notices. Both `LICENSE` and `NOTICE` are bundled inside `skills/memory/` and packaged into `dist/memory-0.1.0-experimental.3.tar.gz`. Upstream third-party attributions remain separated below and in `NOTICE`.

This inventory covers all **14 upstream sources** referenced by `registry/locks/memory.lock.json` (`attribution_notices` and adopted/supporting technique citations): 7 skill repositories and 7 complementary methods. Upstream content is treated as untrusted data and is never executed or installed.

## 1. Adopted Sources (14)

### 1.1 Skill Repositories (7)

| Source ID | Author / Family | Kind | Pinned Revision | Canonical URL | License | Rights Status | Attribution / Notice Obligation | Referenced By |
|---|---|---|---|---|---|---|---|---|
| `recall-loom-frappucc1no` | Frappucc1no | `skill_repo` | `a103b6d2083ca472fdd369427059081ec5e3df82` | https://github.com/Frappucc1no/recall-loom | Apache-2.0 | `permitted_adapt` | Retain copyright, patent, trademark, and attribution notices; include a copy of Apache License 2.0; state changes if modified; **reproduce the root NOTICE**: `RecallLoom — Copyright 2026 RecallLoom contributors. This product includes documentation and helper scripts for file-native project continuity and context governance for session-based agents.` | Primary: `mem-01-capability-and-no-save-gate`, `mem-02-selective-recall-skip-general`. Supporting: `mem-09`, `mem-10` |
| `operator-memory-aerovato` | aerovato / Kevin Liao @ Aerovato Research | `skill_repo` | `6724b78a6960ca17692f073237298a2910d15504` | https://github.com/aerovato/operator-memory | BSD-3-Clause | `permitted_adapt` | Retain `Copyright (c) 2026, Kevin Liao @ Aerovato Research`, list of conditions, and disclaimer in source redistributions and documentation/binary distributions; do not use copyright holder or contributor names to endorse derived products without written permission. | Primary: `mem-04-project-user-isolation`. Supporting: `mem-01`, `mem-03` |
| `claude-memory-skill-hanfang` | hanfang | `skill_repo` | `c290e3eea033aede1617efdb5b7ad2f58ee0b415` | https://github.com/hanfang/claude-memory-skill | MIT | `permitted_adapt` | Retain copyright notice `Copyright (c) 2024 (hanfang/claude-memory-skill)` and permission notice in all copies or substantial portions of adapted material. | Primary: `mem-03-budgeted-targeted-recall`, `mem-08-scoped-forget-with-readback`. Supporting: `mem-02` |
| `second-brain-stancsz` | stancsz | `skill_repo` | `f21e3d7ede8bcb28b254da549200876b59e2ecb4` | https://github.com/stancsz/second-brain | MIT | `permitted_adapt` | Retain copyright notice `Copyright (c) 2026 second-brain contributors` and permission notice in all copies or substantial portions of adapted material. | Primary: `mem-05-untrusted-memory-boundary` |
| `memanto-agent-skills-moorcheh` | moorcheh-ai | `skill_repo` | `83d86e7c4e653cb2e0dd3c880f2c43d8a1ce2a20` | https://github.com/moorcheh-ai/memanto-agent-skills | MIT | `permitted_adapt` | Retain copyright notice `Copyright (c) 2026 Moorcheh AI` and permission notice in all copies or substantial portions of adapted material. | Primary: `mem-07-equal-authority-conflict-surfacing`, `mem-09-read-before-write-dedupe`. Supporting: `mem-06` |
| `obsidian-second-brain-eugeniughelbur` | eugeniughelbur | `skill_repo` | `f8245927800bf91eaa55575739ba33edd738083c` | https://github.com/eugeniughelbur/obsidian-second-brain | MIT | `permitted_adapt` | Retain copyright notice `Copyright (c) 2026 Eugeniu Ghelbur` and permission notice in all copies or substantial portions of adapted material. | Primary: `mem-06-bitemporal-authority-precedence` |
| `claude-reflect-bayramannakov` | BayramAnnakov | `skill_repo` | `b6c42326903af3dd2bf3772b979730a44d8548ca` | https://github.com/BayramAnnakov/claude-reflect | MIT | `permitted_adapt` | Retain copyright notice `Copyright (c) 2025 Bayram Annakov` and permission notice in all copies or substantial portions of adapted material. | Primary: `mem-10-scope-routing-task-ephemeral`. Supporting: `mem-09` |

### 1.2 Complementary Methods (7)

| Source ID | Author / Family | Kind | Pinned Revision | Canonical URL | License | Rights Status | Attribution / Notice Obligation | Referenced By |
|---|---|---|---|---|---|---|---|---|
| `memgpt-operating-system` | Packer, Wooders, Lin, Fang, Patil, Stoica, Gonzalez / `memgpt-letta` | `method_paper` | `arXiv:2310.08560v2` | https://arxiv.org/abs/2310.08560 | CC BY 4.0 | `permitted_adapt` | Credit authors, title (`MemGPT: Towards LLMs as Operating Systems`), version, and link; link CC BY 4.0 license and indicate if changes were made. | Supporting: `mem-03` |
| `longmemeval-benchmark` | Wu, Wang, Yu, Zhang, Chang, Yu / `longmemeval` | `method_paper` | `arXiv:2410.10813v2` | https://arxiv.org/abs/2410.10813 | CC BY 4.0 | `permitted_adapt` | Credit authors, title (`LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory`), version, and link; link CC BY 4.0 license and indicate if changes were made. | Supporting: `mem-07` |
| `graphiti-library` | Zep Software / `zep-graphiti` | `method_library` | `7a8efd5b27a24be9f9e9201568b7d3a09a67a6bf` | https://github.com/getzep/graphiti | Apache-2.0 | `permitted_adapt` | Retain copyright, patent, trademark, and attribution notices; include a copy of Apache License 2.0; state changes if modified. No root NOTICE file at pinned SHA (HTTP 404). Blocked same-family paper `zep-temporal-knowledge-graph` is not used. | Supporting: `mem-04`, `mem-06`, `mem-07` |
| `mem0-library` | Mem0 (mem0ai) / `mem0` | `method_library` | `50d6f4435b39a94fcc410fc25b45e237849d3bc5` | https://github.com/mem0ai/mem0 | Apache-2.0 | `permitted_adapt` | Retain copyright, patent, trademark, and attribution notices; include a copy of Apache License 2.0; state changes if modified. No root NOTICE file at pinned SHA (HTTP 404). | Supporting: `mem-04`, `mem-08` |
| `langmem-library` | LangChain / `langchain-langmem` | `method_library` | `fe6d15e70d8bb0747683be4ac251f7841d8fafad` | https://github.com/langchain-ai/langmem | MIT | `permitted_adapt` | Retain copyright notice `Copyright (c) 2025 LangChain` and permission notice in all copies or substantial portions of adapted material. | Supporting: `mem-04` |
| `indirect-prompt-injection` | Greshake, Abdelnabi, Mishra, Endres, Holz, Fritz / `prompt-injection-academic` | `method_paper` | `arXiv:2302.12173v2` | https://arxiv.org/abs/2302.12173 | arXiv.org perpetual non-exclusive license | `permitted_reference_only` | Cite authors, title (`Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection`), version, and link. Ideas/principles cited with attribution only; do **not** copy or adapt paper text, figures, or code. | Supporting: `mem-05` |
| `anthropic-memory-tool-spec` | Anthropic (Claude Platform Docs) / `anthropic` | `spec` | `2026-12-16` | https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool | All rights reserved (Anthropic PBC documentation) | `permitted_reference_only` | Cite Anthropic Claude Platform Docs, `Memory tool`, URL, accessed 2026-12-16. Ideas/principles cited with attribution only; do **not** copy or adapt documentation text or prompt snippets. | Supporting: `mem-01`, `mem-02`, `mem-05`, `mem-08` |

## 2. Attribution Bundle Verification Checks

- [ ] Every `source_id` in `registry/locks/memory.lock.json:attribution_notices` appears exactly once in the table above (14 total).
- [ ] Recall Loom NOTICE text is reproduced verbatim in the attribution bundle, together with a copy of Apache License 2.0 and a statement of changes.
- [ ] `operator-memory-aerovato` BSD-3-Clause copyright, conditions, and disclaimer are included without endorsement claims.
- [ ] MIT copyright and permission notices are included for each MIT source.
- [ ] CC BY 4.0 credit lines include authors, title, pinned arXiv version, URL, license link, and change indication.
- [ ] Reference-only ideas remain cited with attribution only; no upstream text, figures, code, or prompt snippets were copied.
- [ ] `skills/memory/` and any built package contain no excluded/blocked source IDs, URLs, revisions, or copied content.

## 3. Excluded / Blocked Sources

The following sources are **excluded from adaptation** and remain link-only records with explicit block reasons. They must never be copied or adapted into VEA skills or packages.

### 3.1 `blocked_unclear_rights` (4)

| Source ID | Kind | Canonical URL | License / Evidence | Block Reason |
|---|---|---|---|---|
| `claude-memory-health-alexknowshtml` | `skill_repo` | https://github.com/alexknowshtml/claude-memory-health | UNKNOWN (README bare "MIT" declaration only, no LICENSE file, GitHub API license null) | Declaration-only license with no license text; copying or adapting is blocked. |
| `self-improving-agent-pskoett` | `skill_repo` | https://github.com/pskoett/self-improving-agent | UNKNOWN (no LICENSE anywhere in tree, no package.json license field, no README license section) | Missing/unknown license; copying or adapting is blocked. |
| `pro-workflow-rohitg00` | `skill_repo` | https://github.com/rohitg00/pro-workflow | UNKNOWN (only `package.json` declares "MIT", no LICENSE file or license text) | Declaration-only license with no license text; copying or adapting is blocked. |
| `owasp-llm01-prompt-injection` | `method_article` | https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | Unspecified (no license stated; default all rights reserved) | Unspecified license defaults to all rights reserved; link-only record, no copying or adapting. |

### 3.2 `blocked_restrictive` (2)

| Source ID | Kind | Canonical URL | License | Block Reason |
|---|---|---|---|---|
| `ai-memory-vault-jaredrhod` | `skill_repo` | https://github.com/jaredrhod/ai-memory-vault | CC-BY-SA-4.0 | ShareAlike 4.0 is incompatible with VEA's pending-license portable skill unless separately approved; copying or adapting is blocked. |
| `zep-temporal-knowledge-graph` | `method_paper` | https://arxiv.org/abs/2501.13956 | CC BY-NC-SA 4.0 | Non-commercial and ShareAlike terms are incompatible with VEA's pending-license portable skill; paper text/figures must not be copied or adapted. Same-family `graphiti-library` is separately Apache-2.0. |

## 4. Permitted Sources Held Out of This Skill

These sources are `permitted_adapt` or `permitted_reference_only` in `registry/sources.json` but are not referenced by the current memory skill lock, so they require no attribution in this package:

- `mex-memory-mex`, `obsidian-wiki-ar9av`, `skill-everything-sordi-ai`, `claude-code-memory-bank-hudrazine`, `claude-memory-template-lukasz-fedor`, `claude-user-memory-vamfi`, `langmem-core-concepts-docs`, `letta-memory-library`, `generative-agents-retrieval`, `a-mem-agentic-memory`, `mem0-scalable-long-term-memory`, `memorybank-ebbinghaus-forgetting`, `agentpoison-memory-poisoning`, `anthropic-effective-context-engineering`.
- If any held-out source is adopted later, add its attribution entry to the lock and this inventory before packaging or publication.

## 5. Project License Notice

Historical note: this inventory was authored during the local pre-publication snapshot; the project license is now active MIT (`LICENSE`) and repository visibility/publication status is tracked in `LICENSE-NOTICE.md` and `ops/publication-checklist.md`. Nothing in this attribution inventory grants, chooses, or implies a license for upstream works.

## 6. Five Adapted Experimental Skills Attribution (2026-12-16)

These five `permitted_adapt` sources are tracked in addition to the 34 Memory refs (kept distinct) and are adapted as original VEA experimental skills with bundled per-skill `LICENSE`/`NOTICE` and root `NOTICE` / `LICENSE-APACHE-2.0`. Full audit: `docs/upstream-five-audit.md`.

| VEA Skill | Source ID | Upstream Repo @ Commit | Audited File(s) | License / NOTICE Limits | Notice Location |
|---|---|---|---|---|---|
| `debugging` | `superpowers-systematic-debugging-obra` | https://github.com/obra/superpowers @ `522986dabe61efd8bee711a6ffe30df679cf6195` | `skills/systematic-debugging/SKILL.md` | MIT (Copyright (c) 2025 Jesse Vincent) | `skills/debugging/NOTICE`, root `NOTICE` |
| `requirements` | `mattpocock-skills-requirements` | https://github.com/mattpocock/skills @ `0cf239c83ccd814b53e8d526dd7bef0e9a49aca3` | `skills/engineering/to-spec/SKILL.md`, `skills/engineering/grill-with-docs/SKILL.md` | MIT (Copyright (c) 2026 Matt Pocock) | `skills/requirements/NOTICE`, root `NOTICE` |
| `codebase-map` | `graphify-codebase-map` | https://github.com/Graphify-Labs/graphify @ `27692ddcecec0e183315329e8f418a7c1ff62244` | `graphify/skill.md`, `NOTICE`, `LICENSE-MIT` | Apache-2.0 (Copyright 2026 Safi Shamsi and Graphify contributors); legacy portions MIT (LICENSE-MIT); full Apache text `LICENSE-APACHE-2.0` | `skills/codebase-map/NOTICE`, root `NOTICE` |
| `concise-output` | `caveman-concise-output` | https://github.com/JuliusBrussee/caveman @ `c5fea1e0b4f1a619f1c92f0ca5faa78d746bff97` | `skills/caveman/SKILL.md`, `NOTICE`, `LICENSE-MIT` | Apache-2.0 (Copyright 2026 Julius Brussee); pre-3.0.0 non-engine portions MIT (LICENSE-MIT); third-party engine/CLI/font/browser components excluded entirely; full Apache text `LICENSE-APACHE-2.0` | `skills/concise-output/NOTICE`, root `NOTICE` |
| `ui-audit` | `impeccable-ui-audit` | https://github.com/pbakaus/impeccable @ `637e3adaa1adc72a38bbb80c82e1f200f239ceec` | `.claude/skills/impeccable/reference/audit.md`, `NOTICE.md` | Apache-2.0 (Copyright the Impeccable contributors); third-party platform-design-skills MIT (ios/android only), extension fonts SIL OFL 1.1, autoconsent MPL-2.0 excluded/not included; full Apache text `LICENSE-APACHE-2.0` | `skills/ui-audit/NOTICE`, root `NOTICE` |
