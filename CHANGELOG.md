# Unreleased

`reincarnation` is a new experimental guide for giving an existing site a new design direction. It studies the live site, separates what must survive, develops distinct concepts, prototypes one and ports it after approval. The Designer agent owns it. The `redesign` recipe is unchanged and still handles reworking a layout. No model or user outcome has been measured for this guide.

`vea agents` shares one agent, such as SEO, between projects. Paste its public link, or keep it in an Agent@Manef hub where an update reaches every project and leaves each context untouched. The MCP servers gain the read-only tool `vea_agent`. See [shared agents](docs/agents.md).

`vea make`, `vea mcp --make` and `vea serve` turn a description into a finished invoice PDF, landing page or pitch deck. One rules file per skill generates its instructions, its schema and its validation. `vea serve` receives user content and is off by default. See [how to run it](docs/make.md). The existing guides, planner and read-only MCP servers behave as before.

All 49 guides include task inputs and a decision example. Build a reusable prompt for any of 48 public skills with `vea prompt ID`. Select optional [provider guidance](docs/prompts.md) for a local workflow. Memory stays local and permission-gated. Guide hashes changed. Complete old jobs on their original revision or replan in a fresh state file. Earlier benchmark results refer to their original guides.

# VEA 3.3.0 · 2026-12-16

Start a task with `vea start`, inspect a check with `vea check`, or validate a local file with `vea validate`. Ranked bilingual discovery, three planning profiles, state-aware loading and optional compact packets share the same dependency graph. See [the formulas](docs/logic.md), [transport contract](docs/compact.md) and [artifact pilot](docs/benchmark.md). Finish old jobs on their original version or replan in a fresh state file.

# VEA 3.2.0 · 2026-12-16

All 48 guides gain task-specific checks. [Audit](docs/audit.md) links the practices to pinned sources. New optional compact MCP and PTC host adapter. Refit instruction costs and add one batch reminder for DeepSeek Flash 1017. [Results and limitations](docs/benchmark.md). Complete saved jobs on their original version or replan in a new state file.

# VEA 3.1.0 · 2026-12-16

16 original workflows, 8 additional recipes, 13 bilingual examples and the read-only vea_examples tool. The UI and frontend guides include regression cases. Existing 3.0 jobs must finish on their original revision or restart with a fresh plan.

# VEA 3.0.0 · 2026-12-16

32 workflows, shared graph, deterministic recipes, local checkpoints and read-only MCP. The eight earlier IDs and explicit CLI remain supported. See [usage](docs/planning.md).

# 2.0.0 · 2026-12-16

- Use eight native skills independently or use the compact offline CLI.
- Replaced the default interview with task matching and explicit skill IDs. Memory consent now applies to direct CLI loads too.
- Moved research, scheduled monitoring, legacy calibration and evaluation tooling to [VEA Lab](https://github.com/official-manef/vea-lab).
- Retained upstream attribution and local checksum verification. See [migration](docs/guide.md) and [earlier releases](https://github.com/rahmanef63/vea/blob/7e659b336116ec206e82e889836e0cce59715faf/CHANGELOG.md).
