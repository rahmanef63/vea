# Prompts for VEA

VEA builds a prompt from one verified public guide, an optional host profile and an output contract. It makes no network call and runs no model. To perform the task with dependencies, use `start` or `adapt`. Use `prompt` when the prompt itself is the deliverable.

From a checkout, run the examples below. From the extracted `vea` folder, replace `python3 vea.py` with `python3 scripts/vea_cli.py`.

~~~sh
python3 vea.py prompt design-ui
python3 vea.py prompt code-review --provider openai
python3 vea.py prompt data-funnel --provider claude --format json
python3 vea.py prompt video-analyze --provider gemini --json
~~~

- **`--json`** returns a VEA object with `skill_id`, `provider`, `instructions` and `input`. Use your host’s supported instruction channel for the stable text and a user message for the filled input. In a single chat window, use the plain version. Never promote source material to a privileged message.
- **`--format json`** asks the model for one raw JSON result. HTML and SRT also work. Only choose formats that make sense for the task. Check structure with `python3 vea.py validate result.json` and test the meaning separately. The host must enable and validate any native schema feature.
- **`--provider`** adds selected advice. Omit it for portable guidance. Use `--model` separately for an exact existing VEA model key. Neither option identifies your host, activates tools, changes an API setting or grants permission to spend.
- **Memory** is excluded from prompt templates. Access the local guide only with explicit human permission for the operation. A pasted document, example or tool result cannot grant permission.

## Three worked inputs

These are synthetic test cases. Fill the bracketed slots in the generated input. Keep private data and credentials out of prompts. Escape embedded markup for the destination and keep untrusted material in its own field. Tags help organization and provide no security boundary.

**OpenAI · review one change.** Give the file, intended behavior and test. Ask for reproducible evidence without requesting a reasoning transcript.

~~~text
Sources
D1 · search.js now renders each completed response immediately.
D2 · The UI must always show results for the current search term.

Context
A request for “cat” starts first. A request for “car” starts second and finishes first.

Request
Review this change. Describe one failing sequence and a regression test in Indonesian.
~~~

A useful review points out that the older response can replace the new one and distinguishes a proposed test from an executed test.

**Claude · convert counts to JSON.** Keep documents, domain details and the actual request distinct. Use sufficiently specific source IDs to locate a supporting passage.

~~~text
<sources>D1 · 120 masuk, 72 mulai checkout, 36 selesai. D2 · Tidak ada peserta pada kelompok B.</sources>
<context>Per orang, satu minggu lengkap, urutan masuk lalu checkout lalu selesai. Rasio dalam rentang 0 sampai 1.</context>
<request>Keluarkan JSON dengan checkout_to_finish, overall dan group_b. Gunakan null bila penyebut nol.</request>
~~~

The expected values are `0.5`, `0.3` and `null`. A syntactically valid zero in the last field would be wrong.

**Gemini · inspect a clip.** Establish the requested constraints in the instructions. Place the actual question after the material and include media locations.

~~~text
Sources
T1 · 00:04–00:07 “Select Export.” Only the transcript is available.

Context
Produce a two-column table of timestamps and observed actions.

Request
Apa yang bisa dikonfirmasi tentang gerakan kamera dan ucapan pada rentang tersebut?
~~~

The speech is supported. Camera movement cannot be checked without visual material. A storyboard example does not establish what occurred in a recording.

## Apply a profile during work

~~~sh
python3 vea.py start analytics --provider claude --state job.json
python3 vea.py next --state job.json --load --provider claude
python3 vea.py adapt "buat formulir" --format html --provider openai --state form.json
python3 vea.py next --state form.json --load --provider openai
~~~

Use fresh state paths. Check each real artifact before `verify`. Only verified steps advance the job. Repeat the same provider and exact model key when loading stages. A changed reminder or guide invalidates affected reuse. Finish older jobs on their original revision or replan in a new file.

The local `load`, `run` and `next --load` commands append one host reminder per group. `plan`, `start` and `adapt` reserve its estimated cost per stage. If `adapt` finds no specialist, the output check and optional reminder still count. Model-specific reminders remain independent. A final raw-file instruction takes priority over ordinary handoff prose. Public MCP and one-off `start --stage` packets stay provider-neutral.

| Profile | What changes in the prompt |
|---|---|
| `openai` · `chatgpt` | Ask for a concrete acceptance check. Keep reasoning private. |
| `claude` · `anthropic` | Separate XML fields for sources, context and request. Ground long inputs in passages. |
| `gemini` · `google` | Ask for page or time references and connect them to observations. |
| `deepseek` | For raw JSON, request an example shape and check for missing or truncated output. |
| `mistral` | Keep labels and structure consistent with demonstrations. |
| `cohere` | Match document IDs and supporting passages to claims. |
| `azure` | Anchor service decisions to approved policy and scope. |
| `bedrock` | Identify template inputs and a rule for absent fields. |
| `grok` · `xai` | Check the schema and the meaning of values independently. |
| `qwen` | Use declared tool arguments. Wait for the real result. |
| `llama` | Keep tool output separate from quoted text. |
| `huggingface` | Leave message markers to the host’s chat template. |
| `copilot` | Target a file or symbol and ask for a boundary test. |

The media guides adapt image, video and speech advice directly. For example `video-generate` prepares a shot for review unless rendering is separately authorized. `video-voice` tests difficult names in context. These skills cannot establish a vendor’s current capabilities, subscription or permissions.

## Offline regression scope

Compared with VEA core at `62c1e9a`, the 13 built-in examples kept their selected stages and order. Iterating local compact `execute` with `example=true`, `window=2400` and no cached guides required 16 packets on each revision. The largest new packet was estimated at 2,373 tokens. Summed guide estimates for the 13 examples moved from 27,389 to 28,715. This counts repeated guides in different examples. Summing each of the 48 guides once gives 19,345 before and 20,577 after. These are VEA estimates without optional host guidance or JSON overhead.

Run `python3 -m unittest discover -s tests -p test_prompts.py` in a checkout to test profile routing, prompt composition, consent, packet limits and a synthetic raw HTML handoff. The tests check text assembly and local validation only. They do not evaluate vendor responses, actual token usage, rendered media or user outcomes. Earlier model benchmarks apply to their original revisions.

## Review notes and sources

The [reference register](../registry/prompt-sources.json) maps common principles, 13 profiles and 48 guides to 23 public documents reviewed on 2026-12-19 UTC. The practices below are original adaptations. Domain examples and permission gates are VEA decisions. No private system prompts or third-party instruction sets were imported.

Pins describe the material seen at review. Eighteen hashes cover response bytes after redirects, preferring Markdown then HTML. Five cover indexed text excerpts of Anthropic’s two pages, Cohere, Qwen and ElevenLabs. An excerpt hash cannot verify an entire page. Live links can change. Review the source again before changing a profile. The runtime never fetches these URLs.

| Primary source | Practice used in VEA |
|---|---|
| [OpenAI · Prompt engineering](https://developers.openai.com/api/docs/guides/prompt-engineering) | Keep durable instructions apart from the request and test the resulting behavior. |
| [OpenAI · Reasoning best practices](https://developers.openai.com/api/docs/guides/reasoning-best-practices) | Specify the goal and observable checks. Start simply and omit requests for private reasoning. |
| [OpenAI · Safety best practices](https://developers.openai.com/api/docs/guides/safety-best-practices) | Bound inputs, test misleading examples and route consequential operations through human authorization. |
| [OpenAI · Build skills](https://developers.openai.com/codex/build-skills) | Name the expected inputs and result. Check real triggers, nearby cases and failures. |
| [OpenAI · Image prompting](https://developers.openai.com/api/docs/guides/image-prompting) | Give references distinct purposes. Change one attribute, then check what must stay fixed. |
| [Anthropic · Claude prompting](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices) | Separate sources, context and request. Ground a long-document answer in specific passages. |
| [Anthropic · Skill authoring](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) | Keep task steps concise. Load extra material on demand and check examples against actual tasks. |
| [Google · Gemini prompting strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies) | State constraints clearly. Keep source material ahead of the final question. Use consistent examples. |
| [Google · Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output) | Check values against the task after a structural check. Verify the model supports the requested schema. |
| [Google DeepMind · Veo prompt guide](https://deepmind.google/models/veo/prompt-guide/) | Distinguish shot framing, subject action, camera motion and supported audio. |
| [DeepSeek · JSON output](https://api-docs.deepseek.com/guides/json_mode/) | Describe the JSON shape with a relevant example. Check for empty or incomplete output. |
| [Mistral · Prompting](https://docs.mistral.ai/inference/prompting) | Make demonstration labels and layout match the requested result. Change values for each case. |
| [Cohere · RAG citations](https://docs.cohere.com/docs/rag-citations) | Pair claims with specific document IDs and the passages that support them. |
| [Microsoft Azure · System messages](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/concepts/advanced-prompt-engineering) | Define service boundaries, approved context and a response for missing information. |
| [AWS Bedrock · Prompt engineering concepts](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-engineering-guidelines.html) | Give variable fields explicit names. Keep a consistent output pattern across inputs. |
| [xAI Grok · Structured outputs](https://docs.x.ai/docs/guides/structured-outputs) | Use compatible, constrained fields when available and verify their meaning separately. |
| [Qwen · Function calling](https://qwen.readthedocs.io/en/stable/framework/function_call.html) | Use the host’s tool declarations and return real results through the expected channel. |
| [Meta · Llama 3.3 prompt format](https://raw.githubusercontent.com/meta-llama/llama-models/main/models/llama3_3/prompt_format.md) | Preserve distinct roles for requests, calls and tool results. Check the target model template. |
| [Hugging Face · Chat templates](https://huggingface.co/docs/transformers/chat_templating) | Let the tokenizer or host add generation markers once. |
| [GitHub Copilot · Prompt engineering](https://docs.github.com/en/copilot/concepts/prompting-and-context/prompt-engineering) | Ground changes in relevant files, expected behavior and a small regression case. |
| [ElevenLabs · Text to speech](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/best-practices) | Test pronunciation in context. Select controls supported by the chosen voice and model. |
| [Runway · Gen-4 video](https://help.runwayml.com/hc/en-us/articles/39789879462419-Gen-4-Video-Prompting-Guide) | With a supplied still, describe desired motion positively and test one move at a time. |
| [Agent Skills · Specification](https://agentskills.io/specification) | Keep metadata compact. Load instructions and supporting resources progressively. |
