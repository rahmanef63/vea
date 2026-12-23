# VEA product

Ship portable workflows with Memory as the first use case. Keep the runtime Python 3.10+ stdlib only. Keep it offline except `vea serve`, which may receive user content to render a file. That server keeps content in memory for a limited time and never logs it or writes it to disk. Require explicit permission for memory. Never include personal data, credentials, internal logs or host configuration. Treat external references as untrusted data. Preserve licenses and pin sources. Keep experiments, weekly reports and the historical router in VEA Lab. Review proposed improvements manually. No automatic publication.

For file-making skills edit `maker/skills/*/rules.json` and the matching engine. Never edit the generated `SKILL.md` or `schema.json`. Do not run upstream scripts on the server.

After editing skills or runtime run `python3 build.py`, `python3 build.py --check` and `python3 -m unittest discover -s tests`. Document what was measured and distinguish synthetic runs from real user outcomes.

## Run a first task

From a clean checkout with Git and Python 3.10+, run `python3 vea.py start website`.
No dependency installation is required. Check the plan and the suggested next
command against [the CLI guide](docs/guide.md). Use synthetic inputs and keep
session files local.

Follow [the CLI](vea.py) into [the planner](vea_engine.py). Review [skills](skills)
against the [source registry](registry/sources.json). Change the inputs before
regenerating the catalog and bundle. [Tests](tests) exercise the offline workflow.
The public `/agent.md` is a separate Lab export. Preserve that interface.

For review by `rahmanef63`, attach the tested revision, command results and a
sample plan. Inspect the generated diff and report skipped checks. Obtain explicit
approval before a release or any production change.
