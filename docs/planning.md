# VEA 3 · Plan, run and repair

From a checkout replace `vea` with `python3 vea.py`. An extracted bundle uses `python3 scripts/vea_cli.py`. See [installation](guide.md).

~~~sh
vea list video
vea search "youtube shorts"
vea info vea-code-ui
vea install vea-code-ui vea-growth-seo --to ./agent-skills
vea update vea-design-ui --to ./agent-skills
vea video clip
vea plan --recipe website --exclude vea-growth-seo
vea plan --recipe video --renderer code --exclude video-voice --budget 5500
vea plan --recipe shorts
vea plan --skill write-storytelling --skill write-copy --skill write-humanize
vea plan "Create a 30 second product launch video"
~~~

A pack is a filter. A recipe describes required outcomes and optional help. Original IDs remain valid. For example, vea-code-review maps to code-review, vea-code-ui to vea-design-ui and vea-code-seo to vea-growth-seo. Use list to discover IDs and info to inspect relationships. Install also accepts `--pack video`. Update refreshes a clean managed folder from the current local checkout. Inspect the upstream revision before updating. Native skills rely on the host for consent.

For a local host profile, run `vea start analytics --provider openai --state job.json` and `vea next --state job.json --load --provider openai`. Repeat the same provider and model key on every load. Public packets stay independent of provider settings. [Prompt examples and limits](prompts.md).

## What runs together

~~~mermaid
flowchart TD
  B[Brief] --> S[Story]
  S --> C[Page copy]
  S --> V[Video script]
  C --> H[Voice edit]
  V --> H
  H --> U[UI and SEO]
  H --> T[Storyboard]
  U --> F[Frontend]
  T --> A[Animation]
  A --> E[Edit and captions]
  F --> Q[Review]
  E --> Q
  Q -->|Pass| D[Done]
  Q -->|Timing issue| E
  Q -->|Layout issue| U
~~~

The diagram shows two possible paths. The CLI emits exact dependencies. Use separate jobs for separate deliverables. A node appears at most once per plan. Use separate output files within a parallel stage. Set `--renderer code` for local animation or `generate` for a generator brief. A brief grants no permission to spend money. A supplied task string only suggests a preset through a small EN/ID matcher. It can miss duration or compound requests. Accepted silent-video phrases are `silent`, `tanpa suara`, `tanpa audio`, `no audio` and `without audio`; they exclude `video-voice` and `audio-sfx` while keeping `video-caption` when requested. Other negations and contradictions fail closed with exit 2 and point to `--exclude`, `--skill`, `--recipe` or structured flags; no state is written on that error. `route` abstains on a denied cue and keeps clear positive clauses. Carry the original constraints into the agent. Prefer explicit IDs and exclusions.

## How a plan wins

See [the scoring and batching formulas](logic.md). Use `--profile core` to skip optional additions. Use `full` to remove the default pair charge.

For each recipe enumerate optional subsets and rendering alternatives. Expand requires up to five levels. Reject missing prerequisites, cycles, exclusions, conflicts, denied Memory and over-budget plans. Precedes and validates order selected work. Replaces marks alternative renderers. Shares describes useful handoffs. Repairs identifies direct repair targets. Enhances gives one point per active link.

The integer utility is the sum of optional priorities and active enhancement points minus the balanced pair charge, stage count, a six-point external generation penalty and the sum of each skill's estimated cost rounded up in 200-token units. Resolve ties by lower cost, fewer skills and lexicographically sorted IDs. Ready steps are sorted into groups of at most four. See [weights](../vea_engine.py) and [relations](../graph.json). Search is exhaustive over these candidates only. The weights are policy choices. Quality remains unknown until measured. Scores do not predict task success.

Estimate each guide at 218 per 1,000 UTF-8 bytes and each reference at one per three bytes, rounded up per file. This fits a frozen o200k sample. Check the host tokenizer when limits are strict. The cap is the lesser of the requested budget and 20% of the provided context size (default 128000). Costs include applicable automatic references. They exclude agent messages, output and manually added references. Model keys select local guidance only. Unknown profiles use available fallback instructions. Expect the same plan for identical structured inputs, catalog and runtime. Generative outputs can vary.

## Checkpoints

~~~sh
vea plan --recipe review --input-id revision-42 --state review.json
vea next --state review.json
vea load --skill code-review
# After the host writes and checks review.md
vea verify code-review --artifact review.md --state review.json
vea finish --state review.json
vea plan --recipe review --input-id revision-42 --reuse review.json --state second.json
~~~

Choose a fresh private path per job. Use one writer at a time. Resume displays the next steps. State retains hashes, IDs, scores and planning metadata. Every read validates the checkpoint shape and invariants: known steps only, prerequisite closure, recomputed step keys, nonempty SHA-256 output shapes, bounded failure, attempt, repair and score fields, a consistent finished flag, and for raw delivery a passing structure receipt whose scope, format and SHA-256 match the recorded output. Optional fields absent from a valid 3.3 checkpoint, such as `scores`, are accepted. Malformed or tampered state exits 2 with a controlled error and is not rewritten; no traceback or checkpoint content is echoed. Hashes detect mismatches against the bundled graph and metadata; they are not signatures and do not prove authenticity, correctness or business truth. The host must verify the files still match the recorded digests before relying on reused checks. Set input-id to a fingerprint covering source files, rubric, constraints, model settings and tool versions. Change it whenever inputs change. Use only trusted checkpoints. Reuse requires a finished job with matching keys. Memory is excluded from reuse.

~~~sh
vea verify video-audit --fail --score 65 --state video.json
vea repair --target video-caption --state video.json
vea resume --state video.json
~~~

A failed check can reopen itself or a declared cause and all dependents. An unrelated branch keeps its evidence. The host assigns scores using a fixed rubric. A gain below three points on consecutive failures, two retries of the same failed check or three repairs across a job stops automation. A changed brief needs a fresh plan. Verification records the host's judgment and a nonempty file digest. It does not judge the file. Feedback stays opt-in and never alters a plan.

## MCP

For local stdio point your client at an absolute path.

~~~json
{"mcpServers":{"vea":{"command":"python3","args":["/absolute/path/to/vea/vea.py","mcp"]}}}
~~~

For Streamable HTTP use https://vea.manef.dev/api/mcp in a compatible client. Both transports expose vea_examples, vea_list, vea_info, vea_plan and vea_load. Try vea_plan with `{"recipe":"video","renderer":"code"}`. Use only public IDs and parameters. Hosting providers may log traffic. The service accepts no Memory consent, local paths for loading, command execution or state changes. Private workflows stay in the local CLI. HTTP serves JSON responses without a long-lived event stream.

See [compact mode](compact.md) for two-tool MCP, staged reads and a host adapter for programmatic tool calling.
