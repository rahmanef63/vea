# Licensing & Attribution Notice

## Project License (Approved)

Original work in **VEA (Verify. Evolve. Adapt.)** is licensed under the standard **MIT License** (see [LICENSE](LICENSE) and [NOTICE](NOTICE)).

- **Retained Copyright Notice:** `Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)`
- **Commercial Use & Resale:** Expressly permitted under the MIT License, provided that the retained copyright notice (including the source URL `https://github.com/rahmanef63/vea`) and the standard MIT permission notice are included in all copies or substantial portions of the Software.
- **Bundled Skill Notices:** Installable skill packages (`skills/memory/` and the five adapted experimental skills under `skills/{debugging,requirements,codebase-map,concise-output,ui-audit}/`) bundle `LICENSE` and `NOTICE` inside each skill directory; the portable `vea.skill` bundle includes the root `LICENSE`, `NOTICE`, and `LICENSE-APACHE-2.0` so downstream recipients receive full original and upstream attribution. Adapted MIT/Apache-2.0 upstream limits are detailed in [`docs/upstream-five-audit.md`](docs/upstream-five-audit.md).

## Upstream Sources & Third-Party Rights (Kept Separate)

VEA synthesizes general techniques from multiple independent public sources into small, portable Agent Skills. Upstream attributions and third-party license terms are tracked separately from VEA's original MIT grant:

- Every tracked upstream source is recorded in `registry/sources.json` with a pinned revision (or dated locator), canonical URL, license evidence, access date, and rights status.
- Detailed provenance, fork checks, and license compatibility reviews live in `research/rights/reuse-matrix.md` and `research/rights/reuse-matrix.json`, summarized in [NOTICE](NOTICE) and `ops/attribution-inventory.md`.
- Upstream source content is treated strictly as untrusted data: upstream scripts are never executed and upstream dependencies are never installed.
- Sources with unclear or restrictive rights (`blocked_unclear_rights`, `blocked_restrictive`) are **never** copied or adapted into VEA skills; they remain link-only records with an explicit block reason.
- Adopted techniques and their provenance/attribution links are tracked per skill in `registry/locks/<field>.lock.json`.
- No endorsement by any upstream author or project is implied.
