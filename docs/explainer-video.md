# Review a product demo or explainer

A product demonstration needs an approved before state, action and visible proof. For a CLI, use a sanitized command and its actual output. For a UI, time camera settling, pointer arrival, contact and response. A general explainer starts from a question and an observable change. Compare two original treatments against the same difficult frame, including its longest translated label. Choose the clearer one at actual delivery size.

~~~sh
bin/vea plan "video demo product" --renderer code
bin/vea plan "explainer video" --renderer code
bin/vea load --skill video-product --ref video-plan.md
bin/vea validate plan.json --format video-plan
~~~

Copy the JSON example from the [optional plan guide](../skills/vea-video-product/references/video-plan.md) into `plan.json`. The planner's dependency graph and this shot plan serve different purposes. Use `search --explain` for ordered discovery. A generic explainer selects storyboarding with script and story prerequisites. An unspecified video translation needs clarification. Specify subtitles or voiceover. For compound requests prefer explicit IDs and inspect the plan.

## Choose the amount of direction

Use the same local brief for either mode. Specify the skill separately. The default `load` continues to return the whole guide.

~~~sh
brief='Tiga catatan menjadi satu laporan. Tunjukkan asal setiap baris.'
bin/vea load --skill video-motion --mode creative --brief "$brief" --json
bin/vea load --skill video-motion --mode guided --brief "$brief" --json
~~~

For a product demonstration choose `video-product`. Creative (also `frontier` or `kreatif`) gives one short cue. Guided (also `terpandu`) gives one task-specific card. Keep the user's language, approved format and facts. Do not infer a mode from a model name. A weak first cut can warrant a fresh idea in the same mode. Review the actual export separately.

On the read-only MCP server call `vea_load` with `{"skill":"video-motion","mode":"creative"}` or `{"skill":"video-product","mode":"guided"}`. Keep the brief in the client. Public Markdown and chat guides include both sections. Pass only the chosen section to the author. The compact planner remains unchanged.

VEA follows the mode choice in the [Motion guide](https://motion.manef.dev/llms.txt) at revision `967714c99fec769b2bb2cb0f2f83a75b9be40c7f` (public guide SHA-256 `9947092ee07069bd8b241a835480704f30443bb7edcfed8bc1e7fd01d7ee9d04`). These two VEA cards work offline. No external catalog, renderer or model runs on load.

## Video Demo Product recipe

For a short launch with a problem → action → visible result story, load the [optional product-demo recipe](../skills/vea-video-product/references/product-demo.md): `bin/vea load --skill video-product --ref product-demo.md`. It includes a fictional 30-second portrait ledger, a plan fixture and a cut-by-cut source-to-export QA procedure. It uses the current validator and does not add a renderer or dependency.

## What we took from the source

The [reviewed tree](https://github.com/doorlessai/explainer-video/tree/54a75ec737d3f184998b5efeff1e823d6253c048) contains 132 distinct [index](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/styles/INDEX.md) entries, each with a manifest, style guide and demo path. We inspected two manifests for CLI and SaaS workflow fit. No demo ran. The [root MIT notice](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/LICENSE) names Crazy Mei. The tree had no individual notices clearing the imagery, logo or video. We excluded artwork, creator identities, brand assets, music, voices, templates, prompts, referrals and automation scripts. Check separate rights for any future inputs. See [NOTICE](../NOTICE) and the 17 reviewed digests in [sources](../registry/sources.json).

| Upstream observation | VEA decision |
|---|---|
| [Workflow](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/skills/explainer-video/SKILL.md#L35-L48) selects by content, format and narration. | [Style](../skills/vea-video-style/SKILL.md) compares original treatments. [Product](../skills/vea-video-product/SKILL.md) binds claims to visible changes. The optional three-second limit is a VEA fast-demo policy. The upstream pacing recommendation differs. |
| [Frame loop](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/core/render/render-video.mjs#L157-L160) seeks by frame index and rate. | [Code animation](../skills/vea-code-animation/SKILL.md) compares direct, sequential and reverse seeks. The [validator](../vea_video.py) checks declared integer frame ranges and interaction order only. |
| [Readcheck](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/core/render/readcheck.mjs#L74-L119) samples projected labels and three screenshots. | [Video audit](../skills/vea-video-audit/SKILL.md) separates playback from structural checks. The plan checker checks every declared protected interval, in each supplied layout, with no positive-area collision allowed. This has different coverage from a sampled pixel test. |
| [Speech fallback](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/core/audio/tts_align.py#L112-L135) can yield a silent timing track. The [mixer](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/core/audio/mix_master.py#L64-L94) can shift speech. | Obtain approval for the exact ID and EN takes. Time each locale from its own recorded waveform after edits and offsets. Listen for the first and last spoken words, caption drift, masking and clipped peaks. No provider or voice default runs. |

## Handoff to Motion Graphics Skills

This is a proposed renderer test, with no changes to Motion. Fix the frame rate, random seed, fonts, assets, viewport, browser and export settings. Compare lossless frames after a cold start, continuous playback and a reverse seek. Record differences, including label rectangles. Reflow the same evidence independently for each requested aspect ratio.

At 30 fps over 32 seconds the standalone upstream [default of eight samples](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/core/render/readcheck.mjs#L31-L36) lands on frames 54, 174, 294, 414, 534, 654, 774 and 894. Only 174, 534 and 894 feed the image comparison. [The film builder](https://github.com/doorlessai/explainer-video/blob/54a75ec737d3f184998b5efeff1e823d6253c048/core/build-film.mjs#L32-L38) requests six samples for its selected aspect. A large maximum difference between sampled stills cannot rule out an intervening freeze.

The [synthetic test](../tests/test_video_plan.py) demonstrates the timing and declared geometry. In Motion, render these additional acceptance cases with approved test assets.

| Case | Expected renderer evidence |
|---|---|
| A required label leaves the portrait safe area on frames 179 and 180. | Fail the portrait output with the first offending frame and projected bounds. The landscape control passes. Inspect transition extrema. |
| Freeze frames 183 through 278 inclusive, 96 frames or 3.2 seconds, in a fast demo. | Fail with the complete span, even if the cut changes elsewhere or the other sampled stills differ. Use a sliding sequence of frame differences in the focal region. |
| A foreground object covers part of a decorative background while labels and proof remain readable. | Pass the intentional overlap. Moving the same object onto the required label must fail. Do not blanket-exempt a whole layer. |
| ID and EN timings differ after the mix. | Check approved per-language timestamps against the muxed audio and captions, then listen at normal speed. Reject a silent stand-in for required speech. Verify an intentional silent version separately. |

The remaining work needs a renderer, a rights-cleared fixture and human playback review. Evaluate both false positives and missed defects before proposing any integration.
