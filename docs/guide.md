# Using VEA

[Compose a VEA 3 plan](planning.md) · [See the v2 walkthrough](quickstart.gif)

[Home](../README.md) · [Resources](resources.md) · [Benchmark](benchmark.md)

## Start with Memory

A teammate asks which database you chose last week. Without a scoped memory tool, tell them that you cannot retrieve the decision. With a tool and explicit permission, read only the relevant project record, report conflicting evidence and avoid saving anything the user has not authorized.

- **Native client** — Copy a single folder such as [memory](../skills/memory) into the client's skill directory. Keep the bundled notices and [root license](../LICENSE). The host controls discovery and permissions. Native installs bypass the CLI.
- **Portable client** — Import [vea.skill](../vea.skill) if supported, or extract the ZIP and use the included `vea/SKILL.md`. Run `python3 scripts/vea_cli.py` from the extracted vea directory in place of `python3 vea.py`. All 32 workflows ship as local assets. Only selected instructions enter the command output.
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

Prefer native descriptions or `list` and then `load --skill ID`. The optional `route` command only suggests IDs. It missed six of ten exact sets during testing. Both `load` and `run` require explicit IDs. The latter also accepts a task to check for Memory denial. Pass `-` to read a short, non-sensitive task from stdin. The matcher uses English and Indonesian phrases, so a paraphrase, quotation or negation can be misread. Explicit IDs override matching. A task with no match needs no extra workflow. Use `--debug` for method and version.

## Consent

An `ask` state withholds Memory while other skills can proceed. Only after the person agrees to the requested scope, pass `--allow-memory`. Explicit `--no-memory` always wins. Direct loading of withheld Memory exits 3. Input errors exit 2. A caller can set flags, so the host must verify consent independently and enforce tool permissions. VEA never accesses a user's memory store. Do not send private records as task text.

```sh
python3 vea.py load --skill memory --allow-memory --ref privacy-and-isolation.md
```

## Model guidance

```sh
python3 vea.py load --skill concise-output --model ollama-cloud/deepseek-v4.1-flash:1214
```

The key only selects local text. Five workflows have general checklists. One exact profile adds planning checks for DeepSeek 1214 on data removal requests. Unknown models get only the general checklist when available. Hosts remain responsible for model choice. See the [evidence limits](benchmark.md).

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

To preserve the terminal entry point, install from an audited checkout in a virtual environment with `python3 -m pip install .`, then run `vea list`. Building the wheel uses setuptools. Running from a clone or extracted archive needs only Python. No package registry release is required.
