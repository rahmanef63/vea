# VEA — Verify. Evolve. Adapt.

**VEA** helps a human or AI agent pick **only the local skills a task actually needs** — zero, one, or several — using metadata-only adaptive questions, transparent Bayesian odds, an explicit human privacy veto, and SHA-256-verified on-demand loading. Pure Python 3.10+ standard library (zero `pip install`, no PyPI/Bun package yet).

## Quick Install & First Route

Requires **Git** and **Python 3.10+**. No `curl | sh`, no root, no system changes, and no auth required once the repository is public.

**Linux / macOS / WSL:**
```bash
git clone --depth 1 https://github.com/rahmanef63/vea.git vea && python3 vea/vea.py route --json
```

**Windows (PowerShell or CMD):**
```powershell
git clone --depth 1 https://github.com/rahmanef63/vea.git vea && python vea\vea.py route --json
```

Want zero `skills/` checked out until routing selects a match? See the [minimal sparse-checkout guide](docs/caching-and-loading.md#4-minimal-two-step-sparse-checkout).

## First Routing Example

```bash
cd vea

# 1) Route using metadata only (returns status: "ready", selected_ids: ["code-review", "memory"])
python3 vea.py route --json \
  --answer needs_code_review=yes \
  --answer needs_writing_polish=no \
  --answer needs_prior_context=yes \
  --answer privacy_veto=no

# 2) Load ONLY the matched skills (SHA-256 verified + bounded local cache)
python3 vea.py load --skill code-review --skill memory
```

## Portable Skill Bundle (`vea.skill`)

Download or extract [`vea.skill`](vea.skill) (canonical plain source: [`agents/vea/SKILL.md`](agents/vea/SKILL.md)) to use VEA as an Agent Skill in any fresh folder — it bundles `vea/SKILL.md`, `LICENSE`, `NOTICE`, a standalone Python CLI (`vea/scripts/vea_cli.py`), the routing catalog, and hash-verified skill blobs loaded **only on demand** (so non-selected skills are never exposed by default).

```bash
python3 -m zipfile -e vea.skill ./vea-bundle
python3 ./vea-bundle/vea/scripts/vea_cli.py route --json
```

## Available Skills

| Skill | Version | Status | Private Memory | Load |
|---|---|---|---|---|
| `vea` | `0.1.0-experimental.1` | Portable router meta-skill ([`vea.skill`](vea.skill) / [`agents/vea/SKILL.md`](agents/vea/SKILL.md)) | No | Extract `vea.skill` |
| `memory` | `0.1.0-experimental.3` | Governed experimental (12 frozen eval cases) | **Yes** | `python3 vea.py load --skill memory` |
| `clear-writing` | `0.1.0-preview.1` | Experimental routing preview (unverified) | No | `python3 vea.py load --skill clear-writing` |
| `code-review` | `0.1.0-preview.1` | Experimental routing preview (unverified) | No | `python3 vea.py load --skill code-review` |

## Latest Update (`2026-12-16`)

Added cross-platform launcher [`vea.py`](vea.py) (Linux/macOS/WSL/Windows), deterministic standalone [`vea.skill`](vea.skill) bundle + [`agents/vea/SKILL.md`](agents/vea/SKILL.md), training-derived default routing threshold (`0.55`, with `--scoring-policy baseline` preserving `0.65`), post-task feedback & opt-in human calibration, and the dated reference catalog in [`docs/resources.md`](docs/resources.md). Full history: [`CHANGELOG.md`](CHANGELOG.md).

## Documentation & Resources

- **Full Guide & Architecture Diagrams:** [`docs/guide.md`](docs/guide.md) | Offline single-file HTML: [`docs/vea-guide.html`](docs/vea-guide.html)
- **CLI Walkthrough & Math:** [`docs/router-walkthrough.md`](docs/router-walkthrough.md) | [`docs/probability-math.md`](docs/probability-math.md) | [`docs/feedback-and-calibration.md`](docs/feedback-and-calibration.md)
- **Resources & Upstream Registers:** [`docs/resources.md`](docs/resources.md) (first-party skills + 34-source governed Memory upstream register + dated external reference catalog)
- **License & Attribution:** MIT License ([`LICENSE`](LICENSE), [`NOTICE`](NOTICE)) — commercial use and resale permitted with retained copyright `Copyright (c) 2026 Rahmanef (VEA, https://github.com/rahmanef63/vea)` and permission notice.
