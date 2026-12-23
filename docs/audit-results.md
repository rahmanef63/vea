# Initial workflow audit results

This page records the original measurements in [PR #22](https://github.com/rahmanef63/vea/pull/22). The [candidate review](skill-audit.md#candidate-review) tracks subsequent source decisions and tests.

Reviewed on 2026-12-23 against [main at 0ab28624](https://github.com/rahmanef63/vea/tree/0ab286244e7320d970345c81eb5ede36e19ef86a). See the [workflow and source matrix](skill-audit.md), [machine-readable evidence](../registry/skill-audit.json) and [explainer review](explainer-video.md).

## What changed

All 48 active workflows have a documented procedure and a failure check. Six also have a tested implementation for a specific part of the procedure. These cover Memory permission, HTML checks, subtitle timing, interaction order, scene coverage and planned holds or protected areas. The other 42 are procedural. No finished artifact earned a benchmark score. The matrix links each claim to the guide, its upstream revisions, any tested subset and a proposed acceptance case.

Sixteen guides changed. Examples include checking a dependency edge across revisions, reconciling totals after a join, testing expanded localized labels and preserving the order of a camera move, click and visible response. The workflow IDs, graph file and generated maker guides are unchanged.

The baseline had no Doorless entry. We added a pinned method review to the existing video workflows. `bin/vea validate plan.json --format video-plan` now checks frame ranges, interaction order, declared changes, protected areas and optional cue tracks offline. The three-second hold limit applies only to the fast-demo profile. [Tests](../tests/test_video_plan.py) exercise both the source CLI and the extracted portable archive. A plan can pass while the final export still has an unreadable title or missing speech. No templates, renderer, media or third-party scripts were installed.

## Provenance

The [register](../registry/sources.json) grew from 85 to 86 sources, comprising 50 skill repositories and 36 methods. The [adaptation map](../registry/adaptations.json) links workflows to 28 repositories and five methods through 105 links. Nineteen permitted sources have no active mapping. Twenty-five remain reference-only, including the [14 animation projects](animation-references.md). Seven have unclear rights and two have restrictive terms. Keep all nine out of adaptations.

Public checks matched 193 registered SHA-256 digests across 54 sources, including eight files on two workflow-specific revisions. The total includes 17 reviewed Doorless files and 20 additional practice files for 13 sources where the old evidence was too general. The other 32 source rows have primary evidence without file digests. Checks cover the named files only. Review separate permissions for media, marks, voices and other inputs.

Of 23 separate prompt documentation samples, three matched, 14 returned different bytes, five had indexed excerpts only and one returned HTTP 403. A byte difference may reflect markup. Review the relevant passages with authorized access before updating those snapshots. The audit and vendor documents stay outside default guide loads.

## Offline comparison

Both revisions used the same [harness](../tests/compare_discovery.py), [existing bilingual cases](../tests/search_queries.json) and [40 media cases](../tests/media_queries.json). The latter are synthetic development fixtures used to design the change. They include generic presentations, UI audits, translation, product demos and explainers. Future estimates of generalization need independent requests.

| Check | Main | Candidate |
|---|---:|---:|
| Existing search target first | 59/60 | 59/60 |
| Existing target in first two | 60/60 | 60/60 |
| Media search first choice or abstention | 21/40 | 40/40 |
| Media route exact IDs with Memory unused | 17/40 | 40/40 |
| Media plan includes target with correct demo inclusion, or requests clarification | 17/40 | 40/40 |
| Python tests | 114 passed | 130 passed |
| Rust unit tests | 4 passed | 4 passed |
| Exact Python and Rust CLI comparisons | 912/912 | 1,065/1,065 |

Replaying the original 912 native invocations across revisions changed three outputs, all for `video product demo`. Plain and explained search narrow the list. Route selects the product workflow and plan still expands its prerequisites. The unresolved first-place miss is the two-part audio query `narasi dan efek suara`. Multi-intent ranking remains heuristic. Add independently labeled compound requests before broadening it.

The expanded parity suite covers 120 additional media invocations and 33 argument cases. It compares exit status and exact stdout and stderr bytes, including JSON, ties and errors. Python handles planning and validation. The timing sample alternated revision order for 140 paired search and route calls per revision on Linux with CPython 3.12.16 and Rust 1.88.0. Median elapsed time including process startup was 83.64 to 81.17 ms for Python and 12.96 to 12.72 ms for Rust. A single run is insufficient to establish a speed change.

| Resource | Main | Candidate |
|---|---:|---:|
| Sum of all 48 guide cost estimates | 20,549 | 20,614 |
| Sum excluding Memory | 18,922 | 18,987 |
| Product guide | 285 | 295 |
| Balanced video plan | 4,689 | 4,724 |
| Portable archive in bytes | 448,580 | 461,868 |
| Guide and reference blobs | 57 | 58 |

These are catalogue estimates. The optional video plan reference costs 822 more when requested. All 13 built-in recipes retained their stages under default budgets. Recheck tight custom budgets and start a fresh plan when a previous digest no longer matches. No paid model or media provider ran.

## Reproduce

Use two clean trusted checkouts. Follow [native setup](../native/README.md) in each. Use CPython 3.12 for both Python commands. Run the first five commands in each checkout and the last two from the candidate.

~~~sh
python3 build.py --check
python3 -m unittest discover -s tests
cargo test --release --locked --manifest-path native/Cargo.toml
cargo build --release --locked --manifest-path native/Cargo.toml --bin vea-rs
python3.12 native/test_cli.py native/target/release/vea-rs
python3 tools/audit_matrix.py --check
python3.12 tests/compare_discovery.py /path/to/baseline .
~~~

A fresh build and `--check` agreed on all 12 generated outputs. Building the native release again with a separate `CARGO_TARGET_DIR` produced the same 50 generated files and identical executable bytes in this environment.

| Candidate file | SHA-256 |
|---|---|
| `vea.skill` | `f354215ffa7a4d1934538d01eaf1fa8a3d03a5eb0c99da9dd5eb37154d36cc56` |
| `vea-rs` | `c277a3181609b88df0fb82ed35a7afc7fc5797f99c219513ee186b5301099d37` |

For further review, run the proposed acceptance case in each matrix row against a new example before claiming an outcome improvement. Require a pinned practice, license evidence and a distinct failure check before promoting an unused source. For pixel and audio checks, follow the [renderer handoff](explainer-video.md#handoff-to-motion-graphics-skills) with rights-cleared assets and approved narration.
