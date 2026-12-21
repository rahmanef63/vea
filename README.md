# VEA

VEA picks the skills an AI agent needs for a task and puts them in order.

**[Install CLI](docs/install.md)** · [Download vea.skill](https://github.com/rahmanef63/vea/raw/refs/heads/main/vea.skill) · [Try the planner](https://vea.manef.dev/lab.html#planner) · [Connect MCP](https://vea.manef.dev/lab.html#setup)

## Get a finished file

VEA can make an invoice PDF, a landing page or an editable pitch deck. Connect the MCP server, then say what you need, such as “@vea buat invoice untuk PT Arunika”. Your agent fills in the facts. Code applies the design, calculates the totals and checks the file.

~~~sh
python3 vea.py make invoice --guide
python3 vea.py make invoice --spec maker/skills/invoice/example.json
~~~

[Set up the MCP server](docs/make.md) · [Invoice example](maker/skills/invoice/example.pdf) · [Landing page example](maker/skills/landing-page/example.html) · [Deck example](maker/skills/pitch-deck/example.pptx)

## Make a reusable prompt

Run `python3 vea.py prompt data-funnel --provider claude --format json`. Fill the source, context and request slots with approved material. Omit `--provider` for a portable template. [See the profiles and examples](docs/prompts.md).

## Deliver a raw file

Run `python3 vea.py adapt "conversion funnel" --format json` to preview the guides. Check a finished file with `python3 vea.py validate output.json`. [Track the delivery check](docs/guide.md#raw-delivery).

## Try it

With Git and Python 3.10+ on macOS, Linux or WSL, run this once.

~~~sh
git clone --depth 1 https://github.com/rahmanef63/vea.git && python3 vea/vea.py start website
~~~

You’ll see the steps, an estimated token count and the command to load the first guide.

| Question | Answer |
|---|---|
| What is it? | A planner and 48 guides for tasks such as building a site, editing video or analyzing data. |
| Who uses it? | People and AI agents that work across several disciplines. |
| When should I use it? | When a task needs multiple steps. For one job, load one skill directly. |
| Where does it run? | Offline in the CLI or skill bundle. Public guides are also available through MCP. |
| Why use it? | Keep unrelated instructions out of context and check each deliverable before moving on. |
| How does it work? | VEA fits skills to your budget and orders dependencies. Your agent does the work. Memory needs explicit local permission. |

[CLI and Windows](docs/guide.md) · [Examples](docs/examples.md) · [How planning works](docs/logic.md) · [Tests](docs/benchmark.md) · [Sources](docs/resources.md) · [License](LICENSE)
