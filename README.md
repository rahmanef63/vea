# VEA

Give your agent eight focused workflows, from recalling a project decision with permission to finding the cause of a failing test.

**[Download vea.skill](https://github.com/rahmanef63/vea/raw/refs/heads/main/vea.skill)** · [Use one skill](docs/guide.md) · [Sources](docs/resources.md) · [VEA Lab](https://github.com/official-manef/vea-lab)

## Quick start

Import the archive into a compatible client, or try the offline CLI with Git and Python 3.10+.

```sh
git clone --depth 1 https://github.com/rahmanef63/vea.git && python3 vea/vea.py load --skill code-review
```

Use `python3 vea/vea.py list` to see all eight descriptions. Load only the IDs that fit your task.

![20-second demo. Optional routing preview. A PR review goes from eight questions to one request. Related skills can be combined and Memory waits for permission.](docs/quickstart.gif)

## What's new in v2

Native skills work on their own. The CLI loads explicit IDs. English and Indonesian phrase suggestions are experimental. It prints instructions and never calls a model. Memory needs explicit permission. [Migration and limits](docs/guide.md) · [Live comparison](https://vea.manef.dev/) · [Benchmark](docs/benchmark.md) · [MIT](LICENSE) · [Attribution](NOTICE)
