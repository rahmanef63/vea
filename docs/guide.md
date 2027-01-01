# Using VEA

[Install CLI](install.md) · [Compose a VEA 3 plan](planning.md) · [See the v2 walkthrough](quickstart.gif)

[Home](../README.md) · [Resources](resources.md) · [Shared agents](agents.md) · [Benchmark](benchmark.md)

## Run a task

~~~sh
python3 vea.py start "Buat website dengan SEO dan storytelling"
python3 vea.py start video --silent --renderer code --stage 1 --window 2400
python3 vea.py start analytics --state job.json
python3 vea.py next --state job.json --load
python3 vea.py check data-funnel
python3 vea.py validate output.json
~~~

The last command requires your own file. Validate checks structure locally, without executing files or uploading content. It accepts UTF-8 files up to 8 MiB. HTML requires a standalone root, title and closing tag. JSON rejects repeated keys and nonstandard constants. The SRT profile requires sequential numbers, positive intervals and no overlap. These checks cannot verify meaning, accessibility, rendering or sync with actual media. Review the result before recording a pass.

For a compact machine-readable preview use `start website --json`. With a fresh state file, `next --load` reads only unfinished work in the next stage. Repeat the same model key and optional provider when planning and loading. [Continue, verify or repair](planning.md).

## Prepare a prompt

Use `python3 vea.py prompt design-ui --provider gemini` for a reusable guide with input slots. Add `--json` to separate the instructions and input. [Provider profiles and worked examples](prompts.md) explain how to adapt the host instructions while keeping sources separate. The generator runs offline and accepts public skills only.

## Creative storytelling

For a deliberate narrative turn in English or Indonesian, use the [creative guide](../skills/vea-write-storytelling/references/creative-storytelling.md). The optional mode includes a fictional Indonesian scene, an estimated timeline and a quieter alternative. It does not add a step to the planner.

~~~sh
python3 vea.py load --skill cerita-kreatif --skill antislop
python3 vea.py prompt creative-storytelling
python3 vea.py load --skill write-storytelling --ref creative-storytelling.md
python3 vea.py search "callback dalam cerita" --explain
~~~

The names `creative-storytelling` and `cerita-kreatif` add the same reference to an explicit CLI `load`, `run` or `prompt`. Use `--skill storytelling` or `--skill write-storytelling` for the short guide. A word inside a brief cannot load the extra file. Discovery, plans and ordinary MCP calls still use the base workflow. For copy use `copywriting` or `write-copy`. Both `anti-slop` and `antislop` select `write-humanize`. It checks that a purposeful return still works after editing.

For a social video try `python3 vea.py load --skill cerita-kreatif --skill video-script --skill antislop`. Aim to make the problem clear in under 3 seconds at a natural pace. Skip the introduction and reserve jargon for a specialist audience. Time the recording separately from a draft estimate.

A synthetic example to try in the prompt is “Buat sketsa fiksi tentang petugas yang mengadakan rapat untuk mengurangi jumlah rapat. Kembalikan satu detail dari awal saat menutup adegan. Tulis narasi bersih.” Then try a serious source with no humor requested. Preserve genuine uncertainty and do not introduce a comic twist by default.

## Prototype an existing site

Use [Reincarnation](../skills/reincarnation/SKILL.md) for a new design direction. To stop at one self-contained HTML file, use the prototype alias. It includes the [award studies](../skills/reincarnation/references/award-studies.md), concept scorecard and [delivery checks](../skills/reincarnation/references/prototype-only.md).

~~~sh
python3 vea.py load --skill reincarnation-prototype
python3 vea.py run --skill reinkarnasi-prototipe "Rombak tampilan situs lama, mockup HTML saja"
python3 vea.py prompt reincarnation-prototype --format html
~~~

These commands print instructions for an agent. Give it the authorized site or screens, the main action and the style details to preserve. The CLI does not render a page or modify an app. Use the exact aliases above with `load --skill`, `run --skill` or `prompt` to include all three references offline. Planning commands, `adapt` and MCP use the base workflow. Their budgets exclude optional reference text. An HTML-only brief ends at the mockup. To study the winners without choosing prototype mode, use `python3 vea.py load --skill reincarnation --ref award-studies.md`.

## Start with Memory

A teammate asks which database you chose last week. Without a scoped memory tool, tell them that you cannot retrieve the decision. With a tool and explicit permission, read only the relevant project record, report conflicting evidence and avoid saving anything the user has not authorized.

- **Native client** — Copy a single folder such as [memory](../skills/memory) into the client's skill directory. Keep the bundled notices and [root license](../LICENSE). The host controls discovery and permissions. Native installs bypass the CLI.
- **Portable client** — Import [vea.skill](../vea.skill) if supported, or extract the ZIP and use the included `vea/SKILL.md`. Run `python3 scripts/vea_cli.py` from the extracted vea directory in place of `python3 vea.py`. All 49 workflows ship as local assets. Only selected instructions enter the command output.
- **Terminal** — Clone this repository and run the commands below. On Windows use `py -3` in place of `python3`. No dependencies, network or API key required after download.

```powershell
git clone --depth 1 https://github.com/rahmanef63/vea.git
if ($LASTEXITCODE -eq 0) { py -3 vea/vea.py route "Review my PR" }
```

## Pick a workflow

```sh
python3 vea.py list
python3 vea.py route "Review PR saya dan debug failing test"
python3 vea.py run --skill clear-writing "Rewrite this announcement" --json
python3 vea.py load --skill debugging --skill code-review
python3 vea.py route "Recall my last session"
python3 vea.py run --skill code-review "Review PR saya" --no-memory
```

Prefer native descriptions or `list` and then `load --skill ID`. Every public workflow also accepts its short display ID, the canonical key without the `vea-` prefix: for example `video-caption`, `code-frontend`, `growth-seo` and `data-funnel`. Exact short IDs, canonical keys and aliases resolve through the same index, so `load --skill video-caption`, `start video-caption --profile core` and `search --explain video-caption` all select `vea-video-caption`. Phrases are not IDs; use `search` or `route` for natural language. The optional `route` command only suggests IDs. The historical phrase-only prototype missed six of ten exact sets. Current discovery adds ranked public cues. Both `load` and `run` require explicit IDs. The latter also accepts a task to check for Memory denial. Pass `-` to read a short, non-sensitive task from stdin. The matcher uses English and Indonesian phrases, so a paraphrase, quotation or negation can be misread. Explicit IDs override matching. A task with no match needs no extra workflow. Use `--debug` for method and version.

## Consent

An `ask` state withholds Memory while other skills can proceed. Only after the person agrees to the requested scope, pass `--allow-memory`. Explicit `--no-memory` always wins. A Memory prohibition in the task text also wins, including coordinated verbs such as `jangan baca dan simpan ke memori`, `do not read and write memory` and `avoid using memory`; ambiguous Memory mentions are withheld rather than answered with private guidance. An unrelated negation such as `review kode tanpa CSS` is not Memory permission. Direct loading of withheld Memory exits 3. Input errors exit 2. A caller can set flags, so the host must verify consent independently and enforce tool permissions. VEA never accesses a user's memory store. Do not send private records as task text. The denial matcher covers common English and Indonesian forms, not every language or paraphrase.

```sh
python3 vea.py load --skill memory --allow-memory --ref privacy-and-isolation.md
```

For an optional interaction comparison, load [one Design UI reference](open-ui-references.md) with `vea load --skill vea-design-ui --ref open-ui.md`.

## Model guidance

```sh
python3 vea.py load --skill concise-output --model ollama-cloud/deepseek-v4.1-flash:1214
```

The key only selects local text. Five workflows have general checklists. Flash 1214 adds guidance on data removal and raw HTML delivery in the respective workflows. Flash 1017 adds a batch reminder. Unknown models get only the general checklist when available. Hosts remain responsible for model choice. See the [evidence limits](benchmark.md).

## Optional feedback

```sh
python3 vea.py feedback --skill debugging --result helpful --source human
```

Use only with permission after an actual outcome. Results are helpful, missed or unhelpful. Use agent for inferred feedback. Each record in `~/.vea/feedback.jsonl` contains only the ID, outcome and source. Delete the file to clear it. No automatic uploads, telemetry, calibration or changes to future answers.

## Moving from v1

The v1 interview, probability scores, calibration, weekly jobs, evidence reports and research now belong to [VEA Lab](https://github.com/official-manef/vea-lab). Replace answer flags with short tasks or explicit IDs. Existing v1 state is untouched. For reproducible old integrations, pin [the last v1 commit](https://github.com/rahmanef63/vea/tree/7e659b336116ec206e82e889836e0cce59715faf). No compatibility with v1 feedback schemas is implied.

For a smaller checkout, use Git sparse checkout with only the selected native folder. The CLI uses local files directly, with no duplicate disk cache. SHA-256 detects mismatches against the bundled catalog. It cannot authenticate a modified catalog and payload together. Pin a trusted revision independently.

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/rahmanef63/vea.git vea
git -C vea sparse-checkout set skills/memory
```

## Optional Python installation

[Follow the installation steps](install.md) for a virtual environment, Windows commands or the optional Rust CLI.

To preserve the terminal entry point, install from an audited checkout in a virtual environment with `python3 -m pip install .`, then run `vea list`. Building the wheel uses setuptools. Running from a clone or extracted archive needs only Python. No package registry release is required.

## Raw delivery

Use this local workflow for one raw HTML, JSON or SRT artifact. In the portable bundle replace `vea` with `python3 scripts/vea_cli.py`.

~~~sh
vea adapt "conversion funnel" --format json --state job.json
vea next --state job.json --load
# Produce output.json and independently check the funnel math first.
vea verify data-funnel --state job.json --artifact output.json
vea finish --state job.json
~~~

Preview without state first. Tasks with no clear specialist use just the final instruction. Run `vea validate FILE` or pipe UTF-8 to `vea validate - --format json`. Validation reads at most 8 MiB plus one byte. Exit 2 means failure. Review errors locally, correct the candidate and retry. A failed final check leaves the checkpoint untouched. Only the final step of an adaptive plan enforces the declared format even if the file has a different extension. Existing plans keep their original checks.

Give a short positive brief. Use `--skill ID` to pin required work, `--exclude ID` for exclusions and `--budget N` for estimated guide and final reminder tokens. Explicit IDs replace inference. Dependencies and the final reminder must fit. Memory requires a separate authorized local plan. Repeat the same exact `--model` on adapt and next. Recognized keys are `ollama-cloud/deepseek-v4.1-flash:1017`, `ollama-cloud/deepseek-v4.1-flash:1214` and `gemini-4-neon-high`. Other keys use generic output checks. No provider is contacted.

The strict HTML subset requires one html root, explicit closing tags on non-void elements and one nonempty title. JSON rejects duplicate keys and nonfinite numbers. SRT requires sequential nonoverlapping cues. Check requirements, calculations and displayed behavior separately. The CLI reads data without executing it. Keep reports and verification receipts separate from raw output.

## Grill Me: opt-in plan interview

For a plan that needs pressure-testing, use the existing `requirements` workflow in its named interview mode. The interactive conversation happens in your agent; VEA's offline CLI only selects and prints a checked guide.

```sh
vea search /grill-me --explain
vea route /grill-me --json
vea load --skill grill-me
vea run --skill grill-me 'Decide who may export our CSV report'
```

`/grill-me`, `grill-me` and the whole phrase `grill me` are exact selectors, not keyword triggers. Pass a brief separately with `run --skill grill-me`. In a host that does not register slash commands, use the CLI form. `load --skill requirements` alone keeps the ordinary spec workflow; it does not request an interview or automatically load the optional interview reference. A plan or `start` selects the base workflow; use the explicit `load` or `run` form above to include the interview guide. See the [procedure and worked example](../skills/requirements/references/grill-me.md).
