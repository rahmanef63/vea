# How to read VEA results

[Home](../README.md) · [Experiments and evidence](https://github.com/official-manef/vea-lab)

## CLI overhead

Run `python3 vea.py route "Review my PR"`. On Linux this produces 51 bytes of UTF-8 JSON including the newline, with no questions. The old v1 interview needed eight explicit answers. Replaying that loop over nine CLI calls printed 118,058 bytes of JSON. The v1 shortcut using AI evidence and `--stop` printed 10,542 bytes. These are stdout sizes for this case, not billed tokens or task accuracy. Hosts may filter command output.

## Why the old router is optional in Lab

On 180 synthetic holdout cases for three workflows, direct yes/no selection with the same privacy veto got 114 complete sets right. Default v1 scoring got 115. On 174 cases both returned the same set. These tests start with structured answers. They cannot evaluate how real prompts are interpreted.

## What the model tests cover

The original five-task comparison supplied the intended skill directly. DeepSeek 1214 passed 3/5 unaided and 4/5 with skill text. Neon passed 4/5 and 5/5 respectively. The gap did not close. In a separate DeepSeek follow-up a candidate checklist passed 4/4 on two new cases repeated twice. The approved version subsequently clarified authorization before access and backup. The prior 4/4 score does not measure that revision.

The legacy Memory experiment tested 12 synthetic cases three times each. Its results describe that specific protocol, not general memory quality. Live runs and retrospective rescoring must be reported separately.

## Reproduce local checks

```sh
python3 build.py --check
python3 -m unittest discover -s tests
```

The product suite checks deterministic behavior, not model intelligence. Lab holds the benchmark code and the separate model comparison. No automatic model calls run on install or during weekly source monitoring.
