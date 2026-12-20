"""Exercise both entry points on public fixtures. Run with Python 3.12 on Linux."""

from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from cases import checks, fixtures, regressions

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "bin" / "vea"


def invoke(tool, argv, stdin=""):
    path = (
        f"{Path(sys.executable).parent}:/usr/bin:/bin"
        if tool == REFERENCE
        else "/absent"
    )
    result = subprocess.run(
        [tool, *argv],
        input=stdin.encode(),
        capture_output=True,
        cwd=work,
        env={"PATH": path, "LC_ALL": "C.UTF-8", "COLUMNS": "80"},
        timeout=12,
    )
    return result.returncode, result.stdout, result.stderr


def inputs():
    yield from fixtures(ROOT)
    for group, argv in regressions():
        yield "extra-" + group, argv, ""
    for group, argv in checks(ROOT):
        yield "check-" + group, argv, ""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3.12 native/test_cli.py PATH_TO_VEA_RS")
    counts = Counter()
    with tempfile.TemporaryDirectory() as work:
        binary = Path(work) / "vea-rs"
        shutil.copy2(sys.argv[1], binary)
        for group, args, stdin in inputs():
            expected = invoke(REFERENCE, args, stdin)
            actual = invoke(binary, args, stdin)
            if actual != expected or expected[0] not in (0, 2):
                raise AssertionError(
                    (group, repr(args)[:120], str(expected)[:160], str(actual)[:160])
                )
            if group == "denials" or args[1:2] in (
                ["do not ۳ with memory"],
                ["no ١, memory"],
            ):
                result = json.loads(actual[1])
                if result["memory"] != "denied" or "memory" in result["selected_ids"]:
                    raise AssertionError("Memory denial lost")
            counts[group] += 1
        for cmd in (
            "load",
            "run",
            "install",
            "feedback",
            "update",
            "mcp",
            "start",
            "plan",
            "dispatch",
        ):
            code, out, err = invoke(
                binary, [cmd, "--skill", "memory", "--allow-memory"]
            )
            if code != 2 or out or not err:
                raise AssertionError(f"Unexpected support for {cmd}")
        if list(Path(work).iterdir()) != [binary]:
            raise AssertionError("Unexpected write in the working directory")
    print(counts.total(), "CLI comparisons passed.", dict(counts))
