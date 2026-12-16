# VEA 3.2

Turn a website, launch video or writing brief into a repeatable plan, then load just the instructions your agent needs at each step.

**[Download vea.skill](https://github.com/rahmanef63/vea/raw/refs/heads/main/vea.skill)** · [Explore plans](https://vea.manef.dev/#planner) · [CLI & MCP](docs/planning.md) · [Compact mode](docs/compact.md) · [Sources](docs/resources.md)

## Quick start

With Git and Python 3.10+ run this once.

~~~sh
git clone --depth 1 https://github.com/rahmanef63/vea.git && python3 vea/vea.py plan --recipe video --renderer code
~~~

See [13 worked examples](docs/examples.md) or run `python3 vea/vea.py examples analytics`. For a single task try `python3 vea/vea.py code review`. For a site try `python3 vea/vea.py plan --recipe website`. VEA works offline. Your agent executes and checks the work. Memory requires explicit local permission.

[Install one skill](docs/guide.md) · [What we tested](docs/benchmark.md) · [VEA Lab](https://github.com/official-manef/vea-lab) · [MIT](LICENSE) · [Attribution](NOTICE)
