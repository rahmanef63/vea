# VEA Memory Rights & Reuse Matrix (W03)

**Reviewed:** 2026-12-16
**Scope:** All 34 research sources — 17 skill repos from `research/skills/shortlist.json` (W01) + 17 complementary methods from `research/methods/methods.json` (W02).
**Machine-readable matrix:** `research/rights/reuse-matrix.json`
**Project license note:** VEA's own license is **pending Rahman's explicit approval** before any public distribution (per `LICENSE-NOTICE.md`). Nothing in this matrix chooses, implies, or grants a public license for VEA. Sources marked `blocked_*` are never copied or adapted; they stay link-only records with a block reason.

## Verification method

- Checked every source at its pinned revision / dated locator via unauthenticated public HTTPS (`raw.githubusercontent.com` LICENSE files, codeload archive listings for repo trees, arXiv abs pages, and canonical project pages). No upstream scripts were executed and no upstream dependencies were installed.
- Confirmed root LICENSE files / license text for all `permitted_adapt` repos except `VAMFI/claude-user-memory`, where root LICENSE is absent but the pinned revision contains the archived MIT LICENSE (`archive/2026-09-26-install-md-migration/legacy/LICENSE`) and `INSTALL.md` reproduces the full MIT text with a standalone-distribution notice.
- Re-verified flagged/ambiguous cases from W01 and W02: declaration-only README/package.json licenses, missing LICENSE, UNKNOWN license, CC BY-SA / CC BY-NC-SA, All Rights Reserved, and unspecified license pages. No GitHub fork banners were found for any of the 17 skill repos.

## Counts

| Dimension | Value | Count |
|---|---|---:|
| Rights status | `permitted_adapt` | 20 |
| Rights status | `permitted_reference_only` | 8 |
| Rights status | `blocked_unclear_rights` | 4 |
| Rights status | `blocked_restrictive` | 2 |
| Kind | `skill_repo` | 17 |
| Kind | `method_paper` | 9 |
| Kind | `method_article` | 3 |
| Kind | `spec` | 1 |
| Kind | `method_library` | 4 |
| **Total** | | **34** |

## Skill repositories (W01, 17)

| Source ID | Family | Revision | License | Verified | Rights status | Attribution |
|---|---|---|---|---|---|---|
| `claude-memory-skill-hanfang` | hanfang | `c290e3e` | MIT | yes | `permitted_adapt` | Copyright (c) 2024 |
| `claude-memory-health-alexknowshtml` | alexknowshtml | `09c5f8f` | UNKNOWN (README bare MIT) | no | `blocked_unclear_rights` | — |
| `second-brain-stancsz` | stancsz | `f21e3d7` | MIT | yes | `permitted_adapt` | Copyright (c) 2026 second-brain contributors |
| `memanto-agent-skills-moorcheh` | moorcheh-ai | `83d86e7` | MIT | yes | `permitted_adapt` | Copyright (c) 2026 Moorcheh AI |
| `mex-memory-mex` | mex-memory | `774cb91` | MIT | yes | `permitted_adapt` | Copyright (c) 2026 Daksh Jaitly |
| `self-improving-agent-pskoett` | pskoett | `e958afb` | UNKNOWN | no | `blocked_unclear_rights` | — |
| `obsidian-wiki-ar9av` | ar9av | `9882997` | MIT | yes | `permitted_adapt` | Copyright (c) 2026 Ar9av |
| `obsidian-second-brain-eugeniughelbur` | eugeniughelbur | `f824592` | MIT | yes | `permitted_adapt` | Copyright (c) 2026 Eugeniu Ghelbur |
| `skill-everything-sordi-ai` | sordi-ai | `4e7dae3` | MIT | yes | `permitted_adapt` | Copyright (c) 2026 skill-everything Contributors |
| `claude-reflect-bayramannakov` | bayramannakov | `b6c4232` | MIT | yes | `permitted_adapt` | Copyright (c) 2025 Bayram Annakov |
| `claude-code-memory-bank-hudrazine` | hudrazine | `6931a2c` | Unlicense | yes | `permitted_adapt` | Not required (public domain); provenance retained |
| `ai-memory-vault-jaredrhod` | jaredrhod | `659bba9` | CC-BY-SA-4.0 | yes | `blocked_restrictive` | — |
| `recall-loom-frappucc1no` | frappucc1no | `a103b6d` | Apache-2.0 | yes | `permitted_adapt` | NOTICE file present |
| `claude-memory-template-lukasz-fedor` | lukasz-fedor | `bcc1771` | MIT | yes | `permitted_adapt` | Copyright (c) 2026 lukasz-fedor |
| `operator-memory-aerovato` | aerovato | `6724b78` | BSD-3-Clause | yes | `permitted_adapt` | Copyright (c) 2026 Kevin Liao @ Aerovato Research |
| `pro-workflow-rohitg00` | rohitg00 | `489c5ed` | UNKNOWN (package.json MIT) | no | `blocked_unclear_rights` | — |
| `claude-user-memory-vamfi` | vamfi | `2564066` | MIT | yes (archived LICENSE + INSTALL.md) | `permitted_adapt` | Copyright (c) 2025 Claude Code Specialized Agents |

## Complementary methods (W02, 17)

| Source ID | Kind | Family | Revision | License | Verified | Rights status |
|---|---|---|---|---|---|---|
| `memgpt-operating-system` | method_paper | memgpt-letta | `arXiv:2310.08560v2` | CC BY 4.0 | yes | `permitted_adapt` |
| `generative-agents-retrieval` | method_paper | stanford-generative-agents | `arXiv:2304.03442v2` | arXiv perpetual non-exclusive | yes | `permitted_reference_only` |
| `a-mem-agentic-memory` | method_paper | a-mem | `arXiv:2502.12110v11` | arXiv perpetual non-exclusive | yes | `permitted_reference_only` |
| `mem0-scalable-long-term-memory` | method_paper | mem0 | `arXiv:2504.19413v1` | arXiv perpetual non-exclusive | yes | `permitted_reference_only` |
| `zep-temporal-knowledge-graph` | method_paper | zep-graphiti | `arXiv:2501.13956v1` | CC BY-NC-SA 4.0 | yes | `blocked_restrictive` |
| `longmemeval-benchmark` | method_paper | longmemeval | `arXiv:2410.10813v2` | CC BY 4.0 | yes | `permitted_adapt` |
| `memorybank-ebbinghaus-forgetting` | method_paper | memorybank | `arXiv:2305.10250v3` | arXiv perpetual non-exclusive | yes | `permitted_reference_only` |
| `indirect-prompt-injection` | method_paper | prompt-injection-academic | `arXiv:2302.12173v2` | arXiv perpetual non-exclusive | yes | `permitted_reference_only` |
| `agentpoison-memory-poisoning` | method_paper | agentpoison | `arXiv:2407.12784v1` | arXiv perpetual non-exclusive | yes | `permitted_reference_only` |
| `anthropic-effective-context-engineering` | method_article | anthropic | `2025-09-29` | All rights reserved (© Anthropic PBC) | yes | `permitted_reference_only` |
| `anthropic-memory-tool-spec` | spec | anthropic | `2026-12-16` | All rights reserved (Anthropic docs) | yes | `permitted_reference_only` |
| `owasp-llm01-prompt-injection` | method_article | owasp | `LLM01:2025` | Unspecified (no license stated) | no | `blocked_unclear_rights` |
| `langmem-core-concepts-docs` | method_article | langchain-langmem | `2026-12-16` | MIT | yes (pinned repo LICENSE `fe6d15e`) | `permitted_adapt` |
| `langmem-library` | method_library | langchain-langmem | `fe6d15e` | MIT | yes | `permitted_adapt` |
| `mem0-library` | method_library | mem0 | `50d6f44` | Apache-2.0 | yes | `permitted_adapt` |
| `graphiti-library` | method_library | zep-graphiti | `7a8efd5` | Apache-2.0 | yes | `permitted_adapt` |
| `letta-memory-library` | method_library | memgpt-letta | `56ba9c2` | Apache-2.0 | yes | `permitted_adapt` |

## Blocked sources & reasons (6 total)

| Source ID | Status | Reason | Flagged evidence |
|---|---|---|---|
| `claude-memory-health-alexknowshtml` | `blocked_unclear_rights` | Declaration-only README says "MIT" with no license text; no root LICENSE; GitHub API license null. | `declaration_only_license`, `missing_root_license` |
| `self-improving-agent-pskoett` | `blocked_unclear_rights` | No LICENSE file anywhere in tree; package.json has no license field; README has no license section (UNKNOWN). | `missing_license`, `unknown_license` |
| `pro-workflow-rohitg00` | `blocked_unclear_rights` | Only package.json declares `"license": "MIT"`; no LICENSE file at root; no license text; GitHub API license null. | `declaration_only_license`, `missing_root_license` |
| `owasp-llm01-prompt-injection` | `blocked_unclear_rights` | Page has no explicit license statement; generic footer copyright only; unspecified defaults to all rights reserved. | `unspecified_license` |
| `ai-memory-vault-jaredrhod` | `blocked_restrictive` | Root LICENSE is CC BY-SA 4.0 (Attribution-ShareAlike); share-alike incompatible with VEA's pending-license portable skill unless separately approved. | `share_alike_restrictive` |
| `zep-temporal-knowledge-graph` | `blocked_restrictive` | arXiv:2501.13956v1 links CC BY-NC-SA 4.0 (non-commercial + share-alike); paper text/figures must not be copied or adapted. Same-family `graphiti-library` is separately Apache-2.0. | `non_commercial_share_alike_paper` |

## Duplicate origin families & fork/provenance resolution

| Origin family | Entries | Resolution |
|---|---|---|
| `memgpt-letta` | `memgpt-operating-system` (CC BY 4.0, adapt), `letta-memory-library` (Apache-2.0, adapt) | Count independence once. Initial set uses the paper; keep Letta library for later technique-level comparison. Pinned commit `56ba9c2` is archive branch tip because main now points to `letta-ai/letta-code`. |
| `mem0` | `mem0-scalable-long-term-memory` (arXiv default, reference-only), `mem0-library` (Apache-2.0, adapt) | Count once. Initial set uses `mem0-library`; paper remains reference-only ideas. Library repo also contains `skills/` dirs excluded from W02 scope. |
| `zep-graphiti` | `zep-temporal-knowledge-graph` (CC BY-NC-SA 4.0, blocked), `graphiti-library` (Apache-2.0, adapt) | Count once. Paper is blocked; use only `graphiti-library` under Apache-2.0. Do not copy prose from the restricted paper. |
| `langchain-langmem` | `langmem-core-concepts-docs` (MIT, adapt), `langmem-library` (MIT, adapt) | Count once. Initial set uses `langmem-library`; docs are from the same repo and serve as supporting reference. |
| `anthropic` | `anthropic-effective-context-engineering` (All rights reserved), `anthropic-memory-tool-spec` (All rights reserved) | Count once. Initial set uses `anthropic-memory-tool-spec`; both are reference-only citation targets. |

Other provenance findings (no GitHub forks found):
- `self-improving-agent-pskoett`: same-author remake of `pskoett/pskoett-ai-skills` (not a GitHub fork); no license in either repo inspected here.
- `claude-code-memory-bank-hudrazine`: README credits adaptation from Cline Memory Bank methodology (credits Cline team); repo is Unlicense, not a GitHub fork. Upstream Cline terms were not audited here; held out of initial set pending that check.
- `claude-user-memory-vamfi`: migrated its original files to `archive/2026-09-26-install-md-migration/legacy/`; root lacks LICENSE but archive LICENSE is MIT and `INSTALL.md` reproduces MIT terms for new portable docs.
- `memanto-agent-skills-moorcheh`: README mentions migrating from Mem0/Letta/Supermemory; documentation guidance only, not a fork or duplicate family.

## Flagged upstream claims

- **Unverified/unoverbroad README claims:** `claude-memory-health-alexknowshtml` ("Claude Code silently drops MEMORY.md lines past 200", no citation); `obsidian-second-brain-eugeniughelbur` ("Claude Code has no persistent memory ... neither does Grok Bot, Codex, Gemini"); `mex-memory-mex` (single-run ky benchmark claims 2x setup / 10x analysis); `skill-everything-sordi-ai` ("84% fewer input tokens" self-reported).
- **License/rights flags:** declaration-only licenses on `alexknowshtml` and `rohitg00`; missing license on `pskoett`; missing root license resolved via archive/INSTALL on `VAMFI`; CC BY-SA share-alike on `jaredrhod`; CC BY-NC-SA on Zep paper; unspecified on OWASP; All rights reserved on both Anthropic entries; RecallLoom NOTICE file must be reproduced.
- Full structured details are in `flagged_claims` of `research/rights/reuse-matrix.json`.

## Attribution notices required for `permitted_adapt` sources

- **MIT sources** (`claude-memory-skill-hanfang`, `second-brain-stancsz`, `memanto-agent-skills-moorcheh`, `mex-memory-mex`, `obsidian-wiki-ar9av`, `obsidian-second-brain-eugeniughelbur`, `skill-everything-sordi-ai`, `claude-reflect-bayramannakov`, `claude-memory-template-lukasz-fedor`, `claude-user-memory-vamfi`, `langmem-core-concepts-docs`, `langmem-library`): include the MIT copyright notice and permission notice (per source in JSON `required_notice`) in all copies/substantial portions. VAMFI original notice: `Copyright (c) 2025 Claude Code Specialized Agents`.
- **Apache-2.0 sources** (`recall-loom-frappucc1no`, `mem0-library`, `graphiti-library`, `letta-memory-library`): retain copyright/patent/trademark/attribution notices, include a copy of Apache License 2.0, state changes if modified, and reproduce any NOTICE file. `recall-loom-frappucc1no` has a root NOTICE at `a103b6d` (`RecallLoom — Copyright 2026 RecallLoom contributors ...`); no root NOTICE file was found for `mem0-library`, `graphiti-library`, or `letta-memory-library` (HTTP 404 at pinned SHAs).
- **BSD-3-Clause** (`operator-memory-aerovato`): retain copyright notice (`Copyright (c) 2026, Kevin Liao @ Aerovato Research`), list of conditions, and disclaimer in source redistributions; reproduce in documentation/binary; do not use holder/contributor names for endorsement without written permission.
- **CC BY 4.0** (`memgpt-operating-system`, `longmemeval-benchmark`): credit authors, title, arXiv version and link; link license and indicate changes.
- **Unlicense** (`claude-code-memory-bank-hudrazine`): no attribution required; keep provenance link voluntarily.
- **Reference-only sources** (8): cite author/title/URL/version with attribution for ideas/principles only; never copy or adapt text, figures, code, or prompt snippets. This covers the six arXiv-default papers plus both All-rights-reserved Anthropic pages.

## Recommended initial subset for Neon's freeze

Selected **7 independent `permitted_adapt` skill repos** (clean root LICENSE, distinct families) + **7 methods** (distinct families, no overlap with each other or the skill repos), covering **all 12 frozen memory cases** (`MEM-01` through `MEM-12`).

**Skill repos (7):**
1. `claude-memory-skill-hanfang` — hierarchical pointer core/topic, explicit forget, deterministic recall; covers MEM-07/08/10/12.
2. `second-brain-stancsz` — untrusted recalled-content boundary, reversible soft delete/snapshots, durable intent capture; covers MEM-05/07/08.
3. `memanto-agent-skills-moorcheh` — conflict precedence, typed provenance/confidence, reversible expiry with purge guard; covers MEM-01/02/03/07/08/09/12.
4. `obsidian-second-brain-eugeniughelbur` — bi-temporal timeline facts, conflict pages, search-before-create; covers MEM-01/02/03/08/11.
5. `recall-loom-frappucc1no` — three-layer continuity, no-write success path, minimum cold start, provenance gate; covers MEM-06/07/09/10/11/12. (Remember NOTICE attribution.)
6. `operator-memory-aerovato` — ownership partitions with authority precedence, deterministic preamble, load-failure diagnostics; covers MEM-04/09/12.
7. `claude-reflect-bayramannakov` — correction capture queue, tiered destinations, semantic dedupe, repeated-pattern discovery; covers MEM-01/08/11.

**Methods (7):**
1. `memgpt-operating-system` (`memgpt-letta`, CC BY 4.0 adapt) — tiered context budget, pressure warning, paginated retrieval; MEM-10/12.
2. `longmemeval-benchmark` (`longmemeval`, CC BY 4.0 adapt) — update/temporal/abstention evaluation abilities; MEM-03/09/10/12.
3. `graphiti-library` (`zep-graphiti`, Apache-2.0 adapt) — bitemporal edge fields, temporal invalidation, group partition; MEM-01/02/03/04. (Paper same family is blocked.)
4. `mem0-library` (`mem0`, Apache-2.0 adapt) — hard identity scope validation, scoped delete/expiration, consolidation history; MEM-01/02/03/04/07/08.
5. `langmem-library` (`langchain-langmem`, MIT adapt) — runtime namespace tools, actions-permitted/delete-off default, optional storage; MEM-04/06/07/08.
6. `indirect-prompt-injection` (`prompt-injection-academic`, arXiv default reference-only) — data-vs-instruction boundary; MEM-05. (Ideas cited with attribution only.)
7. `anthropic-memory-tool-spec` (`anthropic`, All rights reserved reference-only) — client-side command contract, path traversal/privacy guards, JIT retrieval/compaction; MEM-04/05/06/07/09/10/12. (Ideas cited with attribution only.)

**Held out from initial set:** `claude-user-memory-vamfi` (missing root LICENSE, normalize or approve first), `claude-code-memory-bank-hudrazine` (Cline lineage check pending), `mex-memory-mex` (CLI tooling scope limitation), `obsidian-wiki-ar9av`, `skill-everything-sordi-ai`, `claude-memory-template-lukasz-fedor` (secondary candidates), and duplicate-family members `langmem-core-concepts-docs`, `letta-memory-library`. The two blocked families (`jaredrhod`, `owasp`) and blocked/duplicate-family items (`alexknowshtml`, `pskoett`, `rohitg00`, `zep-temporal-knowledge-graph`) are excluded entirely from adaptation.

## Neon freeze checklist

- [ ] Accept counts/statuses from `research/rights/reuse-matrix.json` (34 entries, 20 adapt / 8 reference-only / 4 blocked unclear / 2 blocked restrictive).
- [ ] Confirm VEA project license remains **pending Rahman's approval** before public distribution.
- [ ] Freeze initial subset above (7 skill repos + 7 methods) without introducing duplicate families.
- [ ] Preserve attribution/NOTICE requirements when creating any adopted technique lock in `registry/locks/memory.lock.json`.
- [ ] Keep blocked sources link-only with block reason; never copy/adapt their text or code.
