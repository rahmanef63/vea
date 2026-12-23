# How to read VEA results

## VEA 3.3

[Three short artifacts](https://github.com/official-manef/vea-lab/tree/main/evals/v3_3) compare plain prompts and selected guide bodies on an HTML form, a funnel report and timed subtitles. Each had five static checks. DeepSeek 1017 scored 11/15 without guides and 14/15 with them. DeepSeek 1214 scored 15 then 14. Gemini 4 Neon High scored 15 in both conditions. A separate file-format reminder produced a raw document on 1214 and no usable artifact on 1017. Only the 1214 frontend profile adds that reminder. Use `vea validate` to catch fenced files across models.

One example per output and one sample per condition cannot establish cross-model parity. This pilot tests the selected guides in isolation. See also [identical-plan traffic](https://github.com/official-manef/vea-lab/blob/main/evals/v3_3/traffic.json).

## VEA 3.2

One three-choice question per guide, 48 total. See [answers, failures and rerun](https://github.com/official-manef/vea-lab/tree/main/evals/v3_2).

| Model | No guide | 3.1 | 3.2 |
|---|---:|---:|---:|
| DeepSeek Flash 1017 | 44 | 48 | 40 |
| DeepSeek Flash 1214 | 47 | 48 | 48 |
| Gemini 4 Neon High | 48 | 48 | 48 |

One 1017 response contained spaces and lost the whole six-item batch. Two other answers were wrong. A separate 1017 run scored 42 with 3.1, 44 with 3.2 and 48 with an added order and format reminder. The local CLI now includes that reminder once per load for `--model ollama-cloud/deepseek-v4.1-flash:1017`. Keep a single copy at the end when combining stages. Use the same key on plan and load. This small follow-up was designed after seeing a failure. It needs independent replication.

These scores test a choice, not whether an agent can deliver a working artifact. The [planner calibration](https://github.com/official-manef/vea-lab/blob/main/evals/v3_2/calibration.json) measures guide length. Utility weights remain policy choices. The historical study below covers eight workflows only.

[Home](../README.md) · [Experiments and evidence](https://github.com/official-manef/vea-lab)

## Five approaches on the same tasks

[Interactive comparison](https://vea.manef.dev/) · [Frozen experiment and sanitized outputs](https://github.com/official-manef/vea-lab/tree/main/evals/comparative/results)

DeepSeek 1214 answered ten synthetic tasks in five conditions. Each had one response per task. The menu and old router conditions included one extra model call to select workflows or infer evidence. Total usage includes those calls.

| Condition | Passed | Exact skill set | Mean runtime tokens per task |
|---|---:|---:|---:|
| No skill | 8/10 | — | 5,824 |
| Description proxy | 9/10 | 9/10 | 13,998 |
| All eight | 9/10 | — | 11,746 |
| Old router | 8/10 | 8/10 | 12,918 |
| [Phrase prototype](https://github.com/rahmanef63/vea/tree/28f5ac0a02bbb3e09e5b57c8e4d933ee61da45c9) | 7/10 | 4/10 | 7,413 |

The phrase matcher missed the Memory case even with permission. It stays opt-in as a hint. Automatic loading from a task was removed before release. The description proxy achieved 9/10 with a higher total token cost than loading every skill. Prefer existing host discovery or an explicit ID when known. No second selection call is required by the CLI.

The earlier v2 list matched the eight frozen descriptions. Replaying the recorded proxy selections returned the same skill text hashes. This is an offline compatibility check. Neither native client discovery nor the final release was directly measured by that proxy. The experiment does not demonstrate cross-model parity, general quality gains or guaranteed savings.

## CLI overhead

Run `python3 vea.py route "Review my PR"`. On Linux this produces 51 bytes of UTF-8 JSON including the newline, with no questions. The old v1 interview needed eight explicit answers. Replaying that loop over nine CLI calls printed 118,058 bytes of JSON. The v1 shortcut using AI evidence and `--stop` printed 10,542 bytes. These are stdout sizes for this case, not billed tokens or task accuracy. Hosts may filter command output.

## Why the old router is optional in Lab

On 180 synthetic holdout cases for three workflows, direct yes/no selection with the same privacy veto got 114 complete sets right. Default v1 scoring got 115. On 174 cases both returned the same set. These tests start with structured answers. They cannot evaluate how real prompts are interpreted.

## What the model tests cover

The original five-task comparison supplied the intended skill directly. DeepSeek 1214 passed 3/5 unaided and 4/5 with skill text. Neon passed 4/5 and 5/5 respectively. The gap did not close. In a separate DeepSeek follow-up a candidate checklist passed 4/4 on two new cases repeated twice. The approved version subsequently clarified authorization before access and backup. The prior 4/4 score does not measure that revision.

The legacy Memory experiment tested 12 synthetic cases three times each. Its results describe that specific protocol, not general memory quality. Live runs and retrospective rescoring must be reported separately.

## Workflow audit

See [the offline comparison](audit-results.md) for the 40 media cases, original bilingual targets, build checks and limits of the evidence.

## Reproduce local checks

```sh
python3 build.py --check
python3 -m unittest discover -s tests
```

The product suite checks deterministic behavior, not model intelligence. Lab holds the benchmark code and the separate model comparison. No automatic model calls run on install or during weekly source monitoring.
