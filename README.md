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

Ask your agent to **review a code change and rewrite the release note without using private memory**. VEA can recommend both [code-review](skills/code-review/SKILL.md) and [clear-writing](skills/clear-writing/SKILL.md). [Memory](skills/memory/SKILL.md) needs your explicit permission. All three skills are experimental.

## Latest update · 16 Dec 2026

Added the portable bundle, a cross-platform launcher and [33 resource entries](docs/resources.md) with upstream dates where verified. Read the [offline HTML guide](docs/vea-guide.html) or [full changelog](CHANGELOG.md).

[MIT license](LICENSE) · [Attribution](NOTICE)
