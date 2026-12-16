# Compact MCP and programmatic calls

A host that already knows a recipe can get the schedule and the first set of instructions in one call. Use compact mode for staged loading. Use the classic five tools for examples, metadata and dependency explanations. Use the CLI for private tasks, consent, model profiles and local state.

| Approach | Where orchestration happens | What VEA borrows |
|---|---|---|
| [Cloudflare Code Mode](https://blog.cloudflare.com/code-mode-mcp/) | Generated JavaScript in an isolated Worker can query a large API surface. | Two tools for discovery and retrieval. VEA has a small finite graph, so the server accepts typed arguments only. |
| [Goose Code Mode](https://goose-docs.ai/docs/mcp/code-mode-mcp/) | A code execution layer discovers tools, inspects signatures and runs a composed program. | Look up IDs on demand. Keep full definitions out of the first response. |
| [Anthropic PTC](https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling) | Python in the provider sandbox calls host tools and filters intermediate results. | Offer two provider definitions and a read-only host dispatcher. The host owns the sandbox and the conversation loop. |
| VEA compact | A fixed Python planner resolves dependencies, constraints and the requested stage. | No model-generated code runs in VEA. The agent still does the work. |

## Connect

Choose one server. The classic endpoint remains at https://vea.manef.dev/api/mcp. Use https://vea.manef.dev/api/compact for the two-tool version, or start it locally.

~~~sh
python3 vea.py mcp --compact
~~~

Use search with a public query such as `{"query":"caption"}`. Page through at most eight skills using next_offset. Skip search when you have the ID. Call execute with a public recipe or an array of skills. Stage 0 previews the schedule without loading instructions. Omit stage to begin at 1.

~~~json
{"recipe":"video","example":true,"stage":1}
~~~

Example mode preserves the published example settings, including silent-video exclusions. Without it, specify exclusions yourself. Complete and verify the stage before asking for the next one. Repeat the inputs with the returned plan_id and next_stage as stage. Stop when next_stage is null. A stale ID fails. The ID checks consistency and grants no permission. Do not submit prompts, file paths, secrets or user records. Memory is local only.

## Use a PTC-capable host

~~~sh
python3 vea.py ptc
echo '{"name":"execute","input":{"recipe":"analytics","stage":0}}' | python3 vea.py dispatch
~~~

For a compatible Anthropic Messages client, append the two definitions to the host tools alongside the provider code execution tool of type code_execution_20260120. On a tool request from that execution container, pass only the name and input fields to dispatch as JSON on stdin. Never interpolate values into a shell command. Return stdout to the matching tool_use_id as a tool_result, or mark an error when the process exits nonzero. Reuse the provider container while continuing the run. Keep provider authorization, timeouts and call caps in the host.

A sandbox program can compare budgets and return only the feasible schedule it needs. It must still surface the current instructions to any agent expected to follow them. VEA tested the JSON contract and dispatch locally. No live Claude endpoint was used.

## Measured effect

[Wire comparison](https://github.com/official-manef/vea-lab/blob/main/evals/v3_2/wire.json) uses all 13 example plans. A complete read takes 60 calls instead of 82. First-stage JSON bodies total 40,221 bytes versus 55,010. Full retrieval totals 165,459 versus 166,265 bytes. Discovery is measured separately. Some long workflows cost more bytes with compact mode. Use it to reduce trips or avoid reading future stages. These measurements say nothing about provider billing or latency.
