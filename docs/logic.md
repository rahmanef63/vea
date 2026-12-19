# How VEA chooses and delivers skills

[Quick start](../README.md) · [Planner](planning.md) · [Compact MCP](compact.md) · [Reference code](../vea_engine.py)

## Find a public skill

An exact ID or alias wins. Otherwise [discovery](../vea_rank.py) normalizes Unicode, splits the English or Indonesian query and discards repeated words. A word scores its strongest match in the description (1), tags (3), name or alias (5), or curated cue (6). A rare term such as “takarir” should matter more than a shared term such as “video”.

For N public guides in scope, df(t) counts guides containing t, Q is the set of query terms, M the matching subset, and L the longest matching cue in words.

~~~text
rarity(t) = floor(100 × (N + 1) / (df(t) + 1))
rank = floor(|M| × sum(weight(t) × rarity(t) for t in M) / |Q|) + 200 × (N + 1) × L
~~~

Break ties by canonical ID. `vea search "kualitas data csv" --explain` shows the terms and score. For task hints, require a cue. When cues compete within a clause, the winner needs a longer phrase and at least 1.25 times the runner-up score. Otherwise the cue matcher abstains. Explicit recipes, legacy phrase rules and clear recipe matches can still apply. Treat these as search scores. They have no probability interpretation. Use explicit flags for critical requirements and exclusions.

## Build a plan

`vea start website --profile core --skill growth-seo` requires SEO even under a tight budget. The planner enumerates allowed optional subsets and renderers, closes their required dependencies, and discards conflicts or blocked skills. A valid plan has to fit the lower of the explicit budget and 20% of the context. A budget failure reports the estimated minimum. Changing budget cannot authorize Memory.

~~~text
cost(S) = sum(guide estimates + selected profile references) + batch reminder once
          + stages × provider reminder estimate
score(S) = fit + active enhancement links − stages − generation risk
           − sum(ceil(guide cost / 200)) − pair charge
pair charge = k × (k − 1) / 2
~~~

The optional local provider reminder costs ceil(UTF-8 bytes / 3) per stage returned by `next --load`. An `adapt` result with no skills counts it once. If the flag is absent, the cost is zero and the existing model digest rule applies. When present, the exact key and reminder text are hashed together. This prevents a changed profile from silently reusing work. These estimates cover guide payloads. They exclude the editable input and packaging of a standalone `prompt` template.

Here k counts selected optional candidates. Three extras cost three coordination points, four cost six. Core considers only required work. Balanced applies the pair charge. Full removes it but still optimizes cost. A generated video brief incurs six risk points. Video captions carry eight optional points to retain an accessible repair path. Pin them explicitly if required. These are policy decisions. The guide length proxy was [measured separately](benchmark.md).

Break score ties by cost, skill count and sorted IDs. The scheduler respects requirements, precedence and validation edges. Concurrency is limited to four. Verification order survives batching. Reuse requires a finished compatible job, matching input ID, model, profile, recipe, exclusions, graph and dependency hashes. Change the input ID when the work changes.

## Send fewer tool calls

By default execute returns one stage. Set a window for a larger read. The total budget still covers the full plan. A window limits the estimated uncached guide text per call. It excludes JSON, tool schemas, the conversation and model output. A stage cannot be split across calls.

For a suffix beginning at stage i, consider every consecutive block ending immediately before j whose uncached cost B fits the window. Starting from zero calls and zero peak for the empty suffix, compute the lexicographic minimum.

~~~text
D(i) = min over j of (1 + calls(j), max(B(i,j), peak(j)), −j)
~~~

The first term minimizes calls. The second favors the smallest peak. Remaining ties favor more early work. Complexity is quadratic in the remaining stage count with linear auxiliary storage. The [tests](../tests/test_v33.py) compare this result against every partition of 486 small inputs.

A verified local cache hit has zero transport cost. Never claim a hit for content you do not have. Changes to guide hashes invalidate old plan IDs. The cache does not store user text on the server. Local artifact reuse and instruction caching are separate operations.
