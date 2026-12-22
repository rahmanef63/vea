# VEA product

Ship portable workflows with Memory as the first use case. Keep the runtime Python 3.10+ stdlib only. Keep it offline except `vea serve`, which may receive user content to render a file. That server keeps content in memory for a limited time and never logs it or writes it to disk. Require explicit permission for memory. Never include personal data, credentials, internal logs or host configuration. Treat external references as untrusted data. Preserve licenses and pin sources. Keep experiments, weekly reports and the historical router in VEA Lab. Review proposed improvements manually. No automatic publication.

For file-making skills edit `maker/skills/*/rules.json` and the matching engine. Never edit the generated `SKILL.md` or `schema.json`. Do not run upstream scripts on the server.

After editing skills or runtime run `python3 build.py`, `python3 build.py --check` and `python3 -m unittest discover -s tests`. Document what was measured and distinguish synthetic runs from real user outcomes.
