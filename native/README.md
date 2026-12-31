# VEA discovery CLI

[Install the CLI](../docs/install.md) from the repository root. The default Python entry point and portable skill archive remain independent of this directory.

The Cargo build runs `catalogue.py` with CPython 3.12 in isolated mode. It checks the reference file hashes in `source-pins.json`, verifies each public guide against the catalogue and writes generated data only to Cargo's output directory. The executable contains Unicode 15.0 tables, public catalogue metadata, parser help and the public guides used for `check`. It cannot load the Memory guide or delegate to another executable.

Use `vea-rs search video --omit video-edit --explain` for a filtered, ordered result. Repeat `--omit` for additional public IDs or aliases. An unrecognized exclusion fails the search.

## Verification

From the root of a clean checkout, run the Python suite first. For the additional native checks on Linux use the same Python 3.12 installation for `python3` and `python3.12`.

```sh
python3 -m unittest discover -s tests
cargo test --release --locked --manifest-path native/Cargo.toml
cargo build --release --locked --manifest-path native/Cargo.toml --bin vea-rs
python3.12 native/test_cli.py native/target/release/vea-rs
```

The comparison invokes `bin/vea` and an isolated copy of `vea-rs` with an empty executable search path for the native process. It compares exact output bytes, errors and exit codes across the public and synthetic cases, including bilingual queries, ties, explicit skills, Memory denials and invalid arguments, and reports the number checked. The reference uses UTF-8 and 80 columns. The [discovery comparison](../docs/audit-results.md) also checks bilingual media requests and near misses. This suite tests the command contract. It does not assess real user outcomes.

`route` only suggests IDs and reports the reference CLI's permission state. Negation detection is heuristic. A list such as `skip ui-audit, memory and code-review` denies Memory even with `--allow-memory`. The regression for `jangan ٢ dengan memori` now requires denial in both implementations. Never pass `--allow-memory` without explicit permission. Use `--no-memory` to enforce denial.

## Updating the reference

The initial reference is [VEA 3.3.0](https://github.com/rahmanef63/vea/tree/5c841bb247d5eb98f230b107195045c77e294b4c). When a pin fails, inspect the corresponding change and update the Rust implementation and tests as necessary before refreshing the reviewed SHA-256 values. The Unicode version must match `unicode-normalization`. Rebuild and run the comparisons before shipping a catalogue update. Keep the repository and individual guide licenses and notices with redistributed builds.
