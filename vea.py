#!/usr/bin/env python3
"""Cross-platform VEA CLI launcher (Linux, macOS, WSL, Windows; Python 3.10+ stdlib only)."""
from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    if sys.version_info < (3, 10):
        sys.stderr.write(
            f"VEA requires Python 3.10+ (found {sys.version_info.major}.{sys.version_info.minor}).\n"
        )
        return 1
    repo_root = Path(__file__).resolve().parent
    root_str = str(repo_root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    from tools.cli import main as cli_main

    return int(cli_main(sys.argv[1:]))


if __name__ == "__main__":
    raise SystemExit(main())
