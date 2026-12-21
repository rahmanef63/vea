# Install the VEA CLI

Use `vea` to find skills, plan a workflow or check a local file. It runs offline after installation. No API key or model account is required.

| Command | What you get | Requirements |
|---|---|---|
| [`vea`](#install-vea) | The full CLI, including `start`, `prompt`, `adapt` and `validate` | Git, Python 3.10+ with `venv` and pip |
| [`vea-rs`](#optional-rust-cli) | An optional native binary for `search`, `route` and `check` | Linux x86-64 tested. Building requires CPython 3.12 and Rust 1.88+ |

## Install vea

Clone the [official repository](https://github.com/rahmanef63/vea). If you already have a checkout, open its root directory and skip this step.

```sh
git clone --depth 1 https://github.com/rahmanef63/vea.git
cd vea
```

**macOS, Linux or WSL**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
vea --version
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\vea.exe --version
```

The current version prints `3.3.0`. Keep the environment active or use the full path to its executable. In a new shell, activate it again with `. .venv/bin/activate`. In PowerShell you can use `.\.venv\Scripts\vea.exe` in place of `vea` without activating anything.

**Already offline?** From an existing checkout run `python3 vea.py start website` or `py -3 vea.py start website` on Windows. Running from source needs only the Python standard library. Installing with pip may download build tools.

## Try a task

```sh
vea search "vertical product demo" --explain
vea route "review kode dan cek aksesibilitas" --debug
vea check data-funnel
vea start website
```

The first search should rank `vea-video-product` first. The route suggests skills. The check prints the output and acceptance criteria for one public guide. The last command shows the website workflow. [More examples](examples.md) · [CLI guide](guide.md)

## Optional Rust CLI

From the same checkout on Linux, use a current stable Rust toolchain with Cargo and a C linker. The build uses `python3.12` to prepare the pinned catalogue and Unicode tables. If that interpreter is elsewhere, set `VEA_BUILD_PYTHON` to its path. The first build may download locked crates.

```sh
cargo install --locked --path native --bin vea-rs
vea-rs search "audit" --explain
vea-rs route "review kode dan cek aksesibilitas" --debug
vea-rs check data-funnel
```

Cargo normally installs to `~/.cargo/bin`. If the shell cannot find the command, try `~/.cargo/bin/vea-rs --help`. The executable runs without Python, the checkout or a network connection. Rebuild it after updating the checkout to refresh its embedded catalogue.

`vea-rs` is opt-in. It leaves `vea` in place and rejects unsupported commands. It cannot load Memory, run skills or write feedback. A route is a suggestion only. Use `--no-memory` to explicitly exclude Memory. Never infer permission from a routing result.

## Update or remove

For a clean checkout on `main`, run `git pull --ff-only` and repeat the relevant install command. Review changes before rebuilding. To remove the Python command, run `python -m pip uninstall vea` in its virtual environment. For the optional binary use `cargo uninstall vea-discovery`.

[Back to VEA](../README.md) · [Browse the skill library](https://vea.manef.dev/)
