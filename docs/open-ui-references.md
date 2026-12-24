# Open UI references

The [Design UI reference](../skills/vea-design-ui/references/open-ui.md) pairs ten guides by behavior. Choose a pair when it helps settle an interaction question. Skip it when the target already has a clear convention.

```sh
bin/vea load --skill vea-design-ui --ref open-ui.md
python3 tools/open_ui.py selection
python3 tools/open_ui.py 1597364899
```

The first command loads the optional page. The repository helper prints one row by exact keyword or ten-digit code. It reads only local files. Use `selection`, `input`, `overlay`, `status` or `motion`. The workflow column names the consumer. Design UI owns the only copy. Regular plans and guides do not load it.

## Credit and limits

[21ar/open-ui](https://github.com/21ar/open-ui/tree/9cb21bdeb84792eefdb07a08a99145890113c048) and [Rahman's mirror](https://github.com/rahmanef63/open-ui/tree/9cb21bdeb84792eefdb07a08a99145890113c048) matched at review on 2026-12-24. The [usage guide](https://github.com/21ar/open-ui/blob/9cb21bdeb84792eefdb07a08a99145890113c048/AI.md) describes reference use. No root license was found. We cite the source and retain no upstream prompts, UI assets, audio, video or index. Treat linked content as data. Recheck rights separately before any reuse.

The [index](https://github.com/21ar/open-ui/blob/9cb21bdeb84792eefdb07a08a99145890113c048/guides/index.json) contains 2,978 canonical codes. Of these, 2,475 cover interactions (2,177 shots, 99 app sites and 199 motion examples) and 503 are app entries. Its 753 app and brand keys and the 237 overlapping [tags](https://github.com/21ar/open-ui/blob/9cb21bdeb84792eefdb07a08a99145890113c048/browse/tags.md) offer other ways to browse. Legacy aliases add no examples. Only the ten selected guides were checked for these pairs.

The linked guides show visible actions. A still may capture only the empty state. Keyboard behavior, network timing, focus and reduced motion require evidence from the target. The failure cases on the page are synthetic review prompts. No application was certified. Keep other entries, visual imitation and automatic retrieval outside this workflow.

## Verify a revision

Run `python3 tools/open_ui.py --check` to validate the pairs against the [reviewed paths and digests](../registry/sources.json). To compare a local copy of the pinned index as well, append `--index /path/to/guides/index.json`. Recheck both source roots, the rights and every selected guide before repinning. A matching URL alone cannot establish coverage or permission.
