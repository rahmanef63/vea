# Future MCP Integration Roadmap (`manef.dev`) — Planned / Not Implemented

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Probability Math](probability-math.md) · [Caching & Loading](caching-and-loading.md) · [Extending VEA](extending-vea.md) · [Weekly Lifecycle](weekly-lifecycle.md)

> **Status: PLANNED / NOT IMPLEMENTED.** VEA ships **zero** MCP server code, zero network daemons, and zero third-party packages today. All current routing and selective loading work offline through pure Python 3 stdlib CLI commands (`./bin/vea route` and `./bin/vea load`).

---

## 1. Why CLI-First Now, Optional MCP Later

- Keeping VEA as a pure-stdlib deterministic CLI guarantees zero runtime dependencies, instant auditability, offline reproducibility, and portability across every terminal, IDE, CI job, and agent harness.
- Because `./bin/vea route --json` and `./bin/vea load --skill <id>` already speak strict versioned JSON (`schema_version: "1.0.0"`) with explicit safety fields (`permissions_granted: false`, `skills_executed: false`, `conversation_persisted: false`), a future read-only MCP adapter (planned under `manef.dev`) can wrap them cleanly without changing VEA's core math, catalog, or security invariants.

---

## 2. Planned Tool Mapping (Future `manef.dev` Gateway)

| Planned MCP Tool *(Not Implemented)* | Underlying VEA CLI Contract *(Implemented Today)* | Safety Invariants Preserved |
|---|---|---|
| `vea_route_skills` | `./bin/vea route --json [--mode ...] [--answer ...] [--ai-evidence ...] [--stop]` | Metadata-only index; never reads `SKILL.md` bodies; explicit `privacy_veto` & human confirmation for private skills |
| `vea_load_skill` | `./bin/vea load --skill <id> [--include-reference <name>]` | Trusted catalog IDs only; SHA-256 verified; bounded local cache; zero arbitrary paths; zero implicit downloads; no execution |

---

## 3. Non-Goals (Now and Future)

- VEA will **never** use an MCP wrapper to auto-grant host permissions, auto-execute skill code, bypass human confirmation of private intent, or persist user conversations into the skill cache.
- VEA will remain fully functional via local CLI even if no MCP server is ever enabled.
