# Catch a duplicated payment even when totals match

Use this local helper with [Data quality](../skills/vea-data-quality/SKILL.md) before a many-to-one inner join. From a source checkout, run the example with synthetic IDs.

```sh
python3 tools/check_join.py <<'JSON'
{"payments":[{"key":"A","minor":100},{"key":"B","minor":100}],"lookup":["A","A"]}
JSON
```

Both tables appear to reconcile at two payments and 200 minor units after joining. Yet payment 1 appears twice and payment 2 disappears. Expect exit 1, invalid lookup rows [1, 2], multiplied payment [1] and unmatched payment [2]. Replace the second lookup key with B to see exit 0. Never correct data just to make the check pass. Investigate the authoritative mapping.

Use UTF-8 JSON up to 1 MiB on standard input. Use two nonempty arrays as shown, integer minor units with absolute value below 2^63 and one currency. Keys are exact printable strings without outer whitespace or null. Null never matches. Missing keys and repeated or null lookup keys block the join even when unused. Repeated payment keys are allowed. Positions start at 1. Totals use decimal strings for precision. Exit 2 means invalid input. No rows are written or sent. Even aggregates can be sensitive. Use authorized de-identified inputs only.

The check predicts row count as the sum of lookup multiplicities across payments. Each payment must match exactly once. This does not check the meaning of a key, currencies, duplicate payment events or the validity of a business decision. Review those separately. The helper is a source-checkout tool outside the wheel, skill bundle and public MCP.

Run `python3 -m unittest discover -s tests -p test_check_join.py` to compare 15,625 small cases with a nested-loop join, then check input handling and the example. These cases verify the implementation within the tested domain. They do not measure model outcomes.
