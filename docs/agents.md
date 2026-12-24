# Share one agent between projects

An agent is a role with a fixed way of working, such as SEO. VEA ships 11 of them. Each of the 47 public skills belongs to exactly one agent, and the build stops if that is no longer true.

| Agent | Result |
|---|---|
| `lead` | A scoped brief, one owner for each part and a combined result |
| `seo` | Pages that people can find and open quickly |
| `writer` | Copy, stories, edits and translations |
| `designer` | Screens, visual systems and interface audits |
| `developer` | Code, reviews and fixes |
| `analyst` | A checked dataset that answers one decision |
| `researcher` | Interviews, findings and checked facts |
| `video` | A video from idea to export |
| `sales` | Discovery and proposals |
| `support` | Triaged tickets and replies |
| `teacher` | Lessons and assessments |

## Paste a link

Nothing to install. Paste this into an AI app that can open links, then replace the task.

~~~text
Follow https://vea.manef.dev/agents/seo.md. Task: check the title and speed of my home page.
~~~

The link holds the complete agent. If the app cannot open links, open the address yourself and paste the text. With the VEA MCP server connected, `@vea use the SEO agent` returns the same text.

## Use it in several projects

You need Git, Python 3.10+ and a checkout of VEA. Choose one folder as the hub. It holds each shared agent once and one context for each project.

~~~sh
python3 vea.py agents add seo --project toko-kopi --hub ../agent-hub --repo ../toko-kopi
python3 vea.py agents add seo --project toko-kopi --hub ../agent-hub --repo ../toko-kopi --apply
~~~

The first command lists the files and writes nothing. The second one writes them.

~~~text
agent-hub/
  cores/seo/charter.md, methods/     the shared agent, refreshed by VEA
  cores/seo/rules.md                 your own rules for every project
  instances/seo-toko-kopi/context.md facts of one project
toko-kopi/
  .claude/agents/seo.md              a short pointer to the files above
~~~

Fill in `context.md`, then repeat the command for the next project. The pointer is for Claude Code by default. Use `--app opencode` for OpenCode, or `--app other` and mention `agents/seo.md` in your project's `AGENTS.md`.

### Update the agent everywhere

| You want to | Do this |
|---|---|
| Change a rule in every project | Edit `cores/seo/rules.md` |
| Get the newest VEA agent | Run `git pull --ff-only`, then `python3 vea.py agents update --hub ../agent-hub` and repeat with `--apply` |
| Change one project | Edit only its `context.md` |

The pointer asks the agent to open the core and the context before every task, so projects need no change. A session that is already running may keep the text it has read. Start a new task or ask it to read the files again.

An update never writes to `instances/` or to your `rules.md`. It stops if you changed a VEA file by hand, so move those changes to `rules.md`.

### Keep it free of copies

~~~sh
python3 vea.py agents check --hub ../agent-hub
~~~

This reports old cores, missing files, empty contexts and paragraphs that appear in two places. It compares exact text, so a reworded copy is not found.

### Add your own agent

~~~sh
python3 vea.py agents add cashier --charter cashier.md --project toko-kopi --hub ../agent-hub --apply
~~~

VEA never updates an agent that you wrote. Edit its charter in the hub and every project follows.

### Cloud apps

An app that cannot open the hub on your computer cannot read its context. Leave out `--hub` to keep the context in the project and point to the public link instead.

~~~sh
python3 vea.py agents add seo --project toko-kopi --repo ../toko-kopi --apply
~~~

This follows every VEA release without a review by you. A hub changes only when you run `update`.

## Agent@Manef

A hub is an [Agent@Manef](https://github.com/official-manef/agent-at-manef) workspace with [scoped context](https://github.com/official-manef/agent-at-manef/blob/3fcae90/docs/scoped-context.md), schema 2. VEA adds and refreshes cores. Agent@Manef reads, saves and renders them.

~~~sh
python -m agent_at_manef context resolve --workspace ../agent-hub --project toko-kopi --role seo
~~~

Agents sit side by side. The reporting line is a field in [agents.json](../agents.json), not a folder. A pointer grants no access, and the app still decides what an agent may do. Keep clients that must not see each other in separate hubs. Never put credentials in a hub.

## What was tested

[Synthetic tests](../tests/test_agents.py) change a core used by two projects and compare every file. Both contexts, `rules.md` and both project folders stay byte for byte the same. Agent@Manef at `3fcae90` read all 11 agents from a generated hub. Whether an AI app opens the pointer before each task depends on that app and was not measured.
