# VEA

VEA helps you find, combine and check AI agent skills. Search in English or Indonesian. Use exact IDs for requirements that must hold.

**[Install CLI](docs/install.md)** · [Download vea.skill](https://github.com/rahmanef63/vea/raw/refs/heads/main/vea.skill) · [Browse skills](https://vea.manef.dev/) · [Connect MCP](docs/make.md)

Try `python3 vea.py search "kualitas data csv" --explain` for an ordered shortlist. Plain search returns a mapping. To exclude a guide from every result, try `python3 vea.py search "video" --omit video-edit --explain`. Check the chosen guide with `python3 vea.py check data-quality`. A suggestion never grants permission.

## Get a finished file

VEA can make an invoice PDF, a landing page or an editable pitch deck. Connect the MCP server, then say what you need, such as “@vea buat invoice untuk PT Arunika”. Your agent fills in the facts. Code applies the design, calculates the totals and checks the file.

~~~sh
python3 vea.py make invoice --guide
python3 vea.py make invoice --spec maker/skills/invoice/example.json
~~~

[Set up the MCP server](docs/make.md) · [Invoice example](maker/skills/invoice/example.pdf) · [Landing page example](maker/skills/landing-page/example.html) · [Deck example](maker/skills/pitch-deck/example.pptx)

## Use one agent in every project

Paste this into an AI app that can open links. Nothing to install.

~~~text
Follow https://vea.manef.dev/agents/seo.md. Task: check the title and speed of my home page.
~~~

To share the SEO agent between projects, keep it once in a hub. A new version reaches every project and leaves each project's context as it is. [Choose an agent and set up a hub](docs/agents.md).

## Make a reusable prompt

For a story, sketch or narrated video try [creative storytelling](docs/guide.md#creative-storytelling) with `python3 vea.py prompt cerita-kreatif`. Keep intentional callbacks when editing with `antislop`.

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
| What is it? | A planner with 48 public guides and a local, permission-gated Memory guide. |
| Who uses it? | People and AI agents that work across several disciplines. |
| When should I use it? | When a task needs multiple steps. For one job, load one skill directly. |
| Where does it run? | Offline in the CLI or skill bundle. Public guides are also available through MCP. |
| Why use it? | Keep unrelated instructions out of context and check each deliverable before moving on. |
| How does it work? | VEA fits skills to your budget and orders dependencies. Your agent does the work. Memory needs explicit local permission. |

[CLI and Windows](docs/guide.md) · [Examples](docs/examples.md) · [How planning works](docs/logic.md) · [Check a data join](docs/check-join.md) · [Tests](docs/benchmark.md) · [Sources](docs/resources.md) · [License](LICENSE)
