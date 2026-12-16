# VEA Skills & Verified External Resources

This page separates **first-party VEA skills** (8 total), **VEA's 39 monitored upstream sources** (the 34 governed Memory refs kept distinct plus 5 adapted experimental-skill sources), and a **dated external reference catalog** (checked `2026-12-16`).

---

## 1. First-Party VEA Skills

| Skill | Source / Artifact | Version | Governance & Scope |
|---|---|---|---|
| `vea` | [`vea.skill`](../vea.skill) / [`agents/vea/SKILL.md`](../agents/vea/SKILL.md) | `0.1.0-experimental.3` | Portable router meta-skill with standalone stdlib CLI & on-demand hash-verified blobs (bundle schema `1.1.1`) |
| `memory` | [`skills/memory/SKILL.md`](../skills/memory/SKILL.md) | `0.1.0-experimental.3` | Governed experimental skill (12 frozen eval cases, Cycles 1–3, MIT + bundled `NOTICE`) |
| `clear-writing` | [`skills/clear-writing/SKILL.md`](../skills/clear-writing/SKILL.md) | `0.1.0-preview.1` | Experimental routing preview (original prose; no behavioral eval yet) |
| `code-review` | [`skills/code-review/SKILL.md`](../skills/code-review/SKILL.md) | `0.1.0-preview.1` | Experimental routing preview (original prose; no behavioral eval yet) |
| `debugging` | [`skills/debugging/SKILL.md`](../skills/debugging/SKILL.md) | `0.1.0-experimental.1` | Experimental adapted (original prose, MIT+NOTICE, deterministic + bounded live benchmark, optional model guidance) |
| `requirements` | [`skills/requirements/SKILL.md`](../skills/requirements/SKILL.md) | `0.1.0-experimental.1` | Experimental adapted (original prose, MIT+NOTICE, deterministic + bounded live benchmark, optional model guidance) |
| `codebase-map` | [`skills/codebase-map/SKILL.md`](../skills/codebase-map/SKILL.md) | `0.1.0-experimental.1` | Experimental adapted (original prose, Apache-2.0 upstream NOTICE + bundled MIT/Apache license texts, benchmarks) |
| `concise-output` | [`skills/concise-output/SKILL.md`](../skills/concise-output/SKILL.md) | `0.1.0-experimental.1` | Experimental adapted (original prose, Apache-2.0 upstream NOTICE; persona/engine excluded, benchmarks) |
| `ui-audit` | [`skills/ui-audit/SKILL.md`](../skills/ui-audit/SKILL.md) | `0.1.0-experimental.1` | Experimental adapted (original prose, Apache-2.0 upstream NOTICE; third-party assets excluded, benchmarks) |

---

## 2. Monitored Upstream Registry (39 Sources — 34 Memory Refs Kept Distinct + 5 Adapted Skills)

VEA's single active weekly watcher and attribution ledger track **39 public sources**:

- **34 governed Memory references** (`fields: ["memory"]`) remain distinct and unchanged in count/content for the Memory field.
- **5 adapted experimental-skill upstreams** (`debugging`, `requirements`, `codebase-map`, `concise-output`, `ui-audit`) are tracked with pinned commits and route detected changes to their respective skill IDs for local human review only (no auto-adoption, publication, or model calls).

Artifacts:

- Machine-readable source register: [`registry/sources.json`](../registry/sources.json)
- Five-skill upstream audit: [`docs/upstream-five-audit.md`](upstream-five-audit.md)
- Rights & reuse audit matrix: [`research/rights/reuse-matrix.md`](../research/rights/reuse-matrix.md)
- Adopted techniques lock & decision ledger: [`registry/locks/memory.lock.json`](../registry/locks/memory.lock.json), [`registry/decisions/memory.json`](../registry/decisions/memory.json)
- Separated upstream license & attribution notices: [`NOTICE`](../NOTICE), [`LICENSE-APACHE-2.0`](../LICENSE-APACHE-2.0)

---

## 3. External Reference Catalog (Snapshot: 2026-12-16)

> **Reference-only notice:** The 33 external entries below were verified by repository/HEAD/README snapshot on **2026-12-16**. They are **NOT** auto-installed by VEA and **NOT** vetted or behaviorally evaluated by VEA as third-party tools; inspect each upstream repository, license, and script yourself before running any third-party install command. **Exception recorded here:** five entries marked **[adapted in VEA]** (Matt Pocock Skills, Superpowers, Graphify, Caveman, Impeccable) are now additionally tracked at pinned commits in `registry/sources.json`, audited in [upstream-five-audit.md](upstream-five-audit.md), and adapted as original experimental VEA skills; their remaining upstream setup commands are still reference-only and must not be run blindly. The other 28 entries remain reference-only and are not tracked on VEA's weekly schedule.

### A. Agent Workflows, Engineering & Toolkits

| Name | Repository | Use | Latest Upstream Update (at check) | Optional Upstream Setup (Do Not Run Blindly) |
|---|---|---|---|---|
| Matt Pocock Skills **[adapted in VEA: `requirements`]** | [mattpocock/skills](https://github.com/mattpocock/skills) | Engineering workflows | [2026-12-16](https://github.com/mattpocock/skills/commit/0cf239c83ccd814b53e8d526dd7bef0e9a49aca3) | `claude plugin install mattpocock-skills@claude-plugins-official` |
| Superpowers **[adapted in VEA: `debugging`]** | [obra/superpowers](https://github.com/obra/superpowers) | Development workflow | [2026-12-12](https://github.com/obra/superpowers/commit/522986dabe61efd8bee711a6ffe30df679cf6195) | `/plugin install superpowers@claude-plugins-official` |
| Karpathy Skills | [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) | Community coding guidance, not an author release | [2026-04-20](https://github.com/multica-ai/andrej-karpathy-skills/commit/2c606141936f1eeef17fa3043a72095b4765b9c2) | 1. `/plugin marketplace add forrestchang/andrej-karpathy-skills`<br>2. `/plugin install andrej-karpathy-skills@karpathy-skills` |
| Anthropic Skills | [anthropics/skills](https://github.com/anthropics/skills) | Skill examples and document plugins | [2026-12-04](https://github.com/anthropics/skills/commit/c82f95bc9d46711013adb11f692bcd915f559ce0) | 1. `/plugin marketplace add anthropics/skills`<br>2. `/plugin install example-skills@anthropic-agent-skills` |
| Ponytail | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | Simpler implementations | [2026-12-14](https://github.com/DietrichGebert/ponytail/commit/c01848810e995f356b91dfcf5d1d24fa8c5dda67) | 1. `/plugin marketplace add DietrichGebert/ponytail`<br>2. `/plugin install ponytail@ponytail` |
| Agent Skills *(possible match — Vercel candidate)* | [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) | Frontend practices; generic name (verify intended upstream) | [2026-12-11](https://github.com/vercel-labs/agent-skills/commit/18e8440f8e9eebe072fe1617bf19af957e942a97) | `npx skills add vercel-labs/agent-skills` |
| ECC | [affaan-m/ECC](https://github.com/affaan-m/ECC) | Agent configuration toolkit | [2026-12-15](https://github.com/affaan-m/ECC/commit/bf100d562a6643406a67a0ec3c63a6b68058112f) | `npx ecc-universal@2.2.3 setup` |
| gstack | [garrytan/gstack](https://github.com/garrytan/gstack) | Engineering workflow | [2026-12-16](https://github.com/garrytan/gstack/commit/f584113a26e7fab12c35f13cdd686295d38dd15d) | See upstream README setup instructions |
| GSD Core | [open-gsd/gsd-core](https://github.com/open-gsd/gsd-core) | Project workflow (migrated from `gsd-build/get-shit-done`) | [2026-12-16](https://github.com/open-gsd/gsd-core/commit/bdc0c5d96edb08be5ad98279449fdf6d5b65ccbf) | `npx @opengsd/gsd-core@latest` |
| BMAD | [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | Planning | [2026-12-13](https://github.com/bmad-code-org/BMAD-METHOD/commit/466d3822ba28eeff215d08a52500b2aa4df06cf3) | `npx bmad-method` |

### B. Codebase Understanding, Research & Context Efficiency

| Name | Repository | Use | Latest Upstream Update (at check) | Optional Upstream Setup (Do Not Run Blindly) |
|---|---|---|---|---|
| Graphify **[adapted in VEA: `codebase-map`]** | [Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify) | Graph-based navigation | [2026-12-13](https://github.com/Graphify-Labs/graphify/commit/27692ddcecec0e183315329e8f418a7c1ff62244) | `uv tool install graphifyy` |
| Agent Reach | [Panniantong/Agent-Reach](https://github.com/Panniantong/Agent-Reach) | Web connectors (see upstream `docs/install.md`; avoid same-name PyPI package) | [2026-12-12](https://github.com/Panniantong/Agent-Reach/commit/3bf3f00078d32d023b3ee150906e7cd006312e8a) | See upstream `docs/install.md` |
| Understand Anything | [KnowifyLab/Understand-Anything](https://github.com/KnowifyLab/Understand-Anything) | Interactive codebase maps | [2026-12-16](https://github.com/KnowifyLab/Understand-Anything/commit/a9074a57b2d763637a5e3c5fab3f2900fb0eeac2) | 1. `/plugin marketplace add KnowifyLab/Understand-Anything`<br>2. `/plugin install understand-anything` |
| Last 30 Days | [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill) | Recent research | [2026-12-15](https://github.com/mvanhorn/last30days-skill/commit/736e2ea715d52645f14542f448980166d49d5a05) | 1. `/plugin marketplace add mvanhorn/last30days-skill`<br>2. `/plugin install last30days` |
| Career Ops | [career-ops-hq/career-ops](https://github.com/career-ops-hq/career-ops) | Career research | [2026-12-16](https://github.com/career-ops-hq/career-ops/commit/c07297e41ca9f612fa5bcb4c990f80e02dd1c2fe) | `npx @santifer/career-ops init` |
| Rhea *(possible match — candidate)* | [brianrhea/skills](https://github.com/brianrhea/skills) | Customer research by Brian Rhea (verify attribution & intended match) | [2026-12-05](https://github.com/brianrhea/skills/commit/225f77d7a9f96e40981cb16bad197411ed241681) | `npx skills add brianrhea/skills` |
| Caveman **[adapted in VEA: `concise-output`]** | [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) | Concise output | [2026-12-08](https://github.com/JuliusBrussee/caveman/commit/c5fea1e0b4f1a619f1c92f0ca5faa78d746bff97) | `npx @caveman-ai/cli@latest` |
| Headroom | [headroomlabs-ai/headroom](https://github.com/headroomlabs-ai/headroom) | Context compression | [2026-12-15](https://github.com/headroomlabs-ai/headroom/commit/7969f3b16b657f5a7538a089eeca218f8643fc9e) | `pip install headroom-ai` |
| Claude Man | *Unresolved* | Unresolved: no confirmed token-optimization project (do not substitute unrelated homonyms) | — | None |

### C. UI, Design, Diagrams & Slides

| Name | Repository | Use | Latest Upstream Update (at check) | Optional Upstream Setup (Do Not Run Blindly) |
|---|---|---|---|---|
| UI UX Pro Max | [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | UI systems | [2026-12-16](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/commit/220148514edcea428b28176f25f9b5e47c702db2) | 1. `/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill`<br>2. `/plugin install ui-ux-pro-max@ui-ux-pro-max-skill` |
| Taste Skill | [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | Frontend direction | [2026-11-26](https://github.com/Leonxlnx/taste-skill/commit/952435f63acece7d2fcb4b4d3c1786c1c43603e0) | `npx skills add https://github.com/Leonxlnx/taste-skill --skill design-taste-frontend` |
| Archify | [tt-a1i/archify](https://github.com/tt-a1i/archify) | Architecture diagrams | [2026-12-15](https://github.com/tt-a1i/archify/commit/694919b8b402137380e97b4f65f0f9ae244cf622) | `npx skills use tt-a1i/archify@archify --agent codex` |
| Impeccable **[adapted in VEA: `ui-audit`]** | [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | UI critique | [2026-12-16](https://github.com/pbakaus/impeccable/commit/637e3adaa1adc72a38bbb80c82e1f200f239ceec) | `npx impeccable install` |
| PPT Master | [hugohe3/ppt-master](https://github.com/hugohe3/ppt-master) | Slide generation | [2026-12-15](https://github.com/hugohe3/ppt-master/commit/a8b61392b25a3478748f7ea44f9452bf5bd67ee8) | See upstream README setup instructions |
| Diagram Design | [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) | Editorial visuals | [2026-12-16](https://github.com/cathrynlavery/diagram-design/commit/f2013f5efdaedc65706aaf4fecedce7687c1223e) | `npx skills add cathrynlavery/diagram-design` |

### D. Video, Motion & Procedural Animation

| Name | Repository | Use | Latest Upstream Update (at check) | Optional Upstream Setup (Do Not Run Blindly) |
|---|---|---|---|---|
| OpenMontage | [OpenMontageInc/OpenMontage](https://github.com/OpenMontageInc/OpenMontage) | Video assembly | [2026-12-15](https://github.com/OpenMontageInc/OpenMontage/commit/5e978c76d30dd8f209f27ef332be02099ec2807e) | See upstream README Install & Run |
| HyperFrames | [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) | HTML video | [2026-12-16](https://github.com/heygen-com/hyperframes/commit/9b51463f5cf4b8b86a0fb14a887553d8941152cf) | `npx skills add heygen-com/hyperframes` |
| OpenMotion | [nexu-io/openmotion](https://github.com/nexu-io/openmotion) | Video editing | [2026-12-16](https://github.com/nexu-io/openmotion/commit/77490055247ea9da97e675603e7ab4223aaab595) | `npx skills add nexu-io/openmotion --skill openmotion` |
| Animate | [cth9191/animate](https://github.com/cth9191/animate) | Procedural animation | [2026-10-05](https://github.com/cth9191/animate/commit/7e5eb56feb2dd573f890e1b7b34748af43d58263) | 1. `/plugin marketplace add cth9191/animate`<br>2. `/plugin install animate@animate` |
| Reanimate | [NiazMorshed2007/reanimate](https://github.com/NiazMorshed2007/reanimate) | Study motion with authorized material | [2026-10-31](https://github.com/NiazMorshed2007/reanimate/commit/3f7a55a2986a84ca2173e86ee9127eefe31d046d) | `npx skills add NiazMorshed2007/reanimate -g` |

### E. Writing, Communication & Marketing

| Name | Repository | Use | Latest Upstream Update (at check) | Optional Upstream Setup (Do Not Run Blindly) |
|---|---|---|---|---|
| Humanizer | [blader/humanizer](https://github.com/blader/humanizer) | Writing edits | [2026-12-13](https://github.com/blader/humanizer/commit/a7d8ee075f06e624024beac0d4485b179a5e16ab) | `npx skills add blader/humanizer` |
| I Have ADHD | [ayghri/i-have-adhd](https://github.com/ayghri/i-have-adhd) | Accessible communication (see upstream `INSTALL.md`) | [2026-12-10](https://github.com/ayghri/i-have-adhd/commit/658a9d0ff51e087300d864d8fa3569426337f997) | See upstream `INSTALL.md` |
| Marketing Skills | [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) | Marketing workflows | [2026-12-14](https://github.com/coreyhaines31/marketingskills/commit/913b9028f33948979784d5fe012f604d42eb9b7c) | `npx skills add coreyhaines31/marketingskills` |
