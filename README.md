# VEA · Verify. Evolve. Adapt.

VEA helps agents choose which skills to load. It reads a small catalog first, asks about the task, then recommends zero, one or several skills.

[Download vea.skill](https://github.com/rahmanef63/vea/raw/refs/heads/main/vea.skill) · [Guide](docs/guide.md) · [Resources](docs/resources.md) · [Changelog](CHANGELOG.md)

## Quick install

**For agents** — Import [vea.skill](vea.skill) in a compatible client, or unzip it into your agent’s skills directory. The bundle includes [instructions](agents/vea/SKILL.md) and a Python runner. No Git checkout required.

**For the terminal** — With Git and Python 3.10+, run one line to clone VEA and start the interactive guide. No extra packages required.

Linux, macOS or WSL

```sh
git clone --depth 1 https://github.com/rahmanef63/vea.git vea && python3 vea/vea.py route --interactive
```

Windows PowerShell

```powershell
git clone --depth 1 https://github.com/rahmanef63/vea.git vea; if ($LASTEXITCODE -eq 0) { py -3 vea\vea.py route --interactive }
```

Use `--json` instead of `--interactive` for agents. To download only selected skills, follow the [sparse checkout guide](docs/caching-and-loading.md#4-minimal-two-step-sparse-checkout).

## Try it

Ask your agent to **review a code change, diagnose a failing test, or tighten output without using private memory**. VEA can recommend among [code-review](skills/code-review/SKILL.md), [clear-writing](skills/clear-writing/SKILL.md), [debugging](skills/debugging/SKILL.md), [requirements](skills/requirements/SKILL.md), [codebase-map](skills/codebase-map/SKILL.md), [concise-output](skills/concise-output/SKILL.md), and [ui-audit](skills/ui-audit/SKILL.md). [Memory](skills/memory/SKILL.md) needs your explicit permission. All eight skills are experimental.

Optional on-demand model guidance: `load --skill <id> --model <profile-key>` (a local lookup key only; unknown keys use the fallback checklist). [Model guidance](docs/model-guidance.md) · [Five-skill audit](docs/upstream-five-audit.md).

## Latest update · 16 Dec 2026

Added five adapted experimental skills (original prose, audits, notices, benchmarks), model-guidance support, and weekly monitoring for 39 sources (34 Memory refs + 5 adapted). Read the [offline HTML guide](docs/vea-guide.html), [resources](docs/resources.md), or [full changelog](CHANGELOG.md).

[MIT license](LICENSE) · [Attribution](NOTICE)
