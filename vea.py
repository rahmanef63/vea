"""VEA v2. Offline, stateless selection and explicit access to local skill text."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
if ROOT.name == "scripts" and (ROOT.parent / "assets/catalog.json").is_file():
    ROOT = ROOT.parent / "assets"
VERSION = "2.0.0"
RULES = {
    "memory": r"remember|recall|forget|prior (?:session|decision)|my (?:usual|preferences?)|last (?:session|conversation)|memor(?:y|i)|ingat(?:kan)?|lupakan|preferensi(?:ku)?|sesi sebelumnya|keputusan (?:sebelumnya|kemarin)",
    "code-review": r"code review|review (?:my |this |the |a |kode |kodeku )?(?:pr|diff|pull request|patch|code|kode|perubahan)|pull request|audit (?:kode|code)|pr review|find (?:bugs|defects) in",
    "debugging": r"debug(?:ging)?|diagnos(?:e|is|ing)|root cause|crash(?:es|ed)?|traceback|stack trace|(?:test|build|ci|tes|uji) (?:is )?(?:fail\w*|gagal)|failing (?:test|build)|reproduce|penyebab|telusuri (?:bug|error)|(?:fix|perbaiki) (?:the |this )?(?:bug|error)",
    "requirements": r"requirements?|product spec|spec(?:ification|s)?|user stor(?:y|ies)|prd|acceptance criteria|kriteria penerimaan|spesifikasi|kebutuhan (?:produk|fitur)",
    "codebase-map": r"dependency (?:map|graph)|call graph|architecture|entry points?|codebase|map (?:the |this )?(?:repo|flow|dependencies|project)|peta(?:kan)? (?:alur|repo|dependensi|kode)|arsitektur|alur kode|struktur (?:repo|proyek)",
    "ui-audit": r"accessibility|a11y|wcag|ui audit|ux audit|(?:audit|review|evaluate|assess|periksa|cek) (?:my |this |the )?(?:ui|ux|interface|layout|page|landing page|screen|design|form|tampilan|desain)|aksesibilitas|kontras warna",
    "clear-writing": r"rewrite|reword|rephrase|proofread|polish|edit (?:this|the|my|copy)|improve (?:the )?(?:writing|clarity)|tulis ulang|rapi(?:kan|hin)|perjelas|sunting|perbaiki (?:tulisan|kalimat|teks)",
    "concise-output": r"concis\w*|brief(?:ly)?|shorten|summari[sz]e|summary|tl[; ]?dr|ringkas\w*|singkat\w*|padatkan|persingkat|(?:under|within|max|maksimal) \d+ (?:words|kata)",
}
DENY = r"(?:no|without|never use|avoid|do not (?:use|read|access)|don't (?:use|read|access)|tanpa|jangan (?:pakai|baca|akses|gunakan|ingat)|do not recall|never recall) (?:(?:my|private|personal|persistent|the|any|stored|saved|prior) ){0,5}(?:memory|memori|prior context|riwayat)"
NEGATIVE = r"(?:do not|don't|skip|without|no|jangan|tanpa|tidak perlu)(?: a| any| the| perlu| lakukan)? $"


def catalog():
    return json.loads((ROOT / "catalog.json").read_text(encoding="utf8"))


def select(task, ids, allow, deny, debug=False):
    text = " ".join(task.lower().replace("’", "\x27").split())
    if len(text) > 32000:
        raise ValueError("Use a short task description (up to 32000 characters).")
    selected = list(dict.fromkeys(ids))
    if not selected:
        for name, pattern in RULES.items():
            for match in re.finditer(r"\b(?:" + pattern + r")\b", text):
                if not re.search(NEGATIVE, text[max(0, match.start()-32):match.start()]):
                    selected.append(name)
                    break
    private = "memory" in selected
    blocked = deny or bool(re.search(r"\b(?:" + DENY + r")\b", text))
    state = "denied" if blocked else "unused"
    if private:
        if blocked or not allow:
            selected.remove("memory")
            if not blocked:
                state = "ask"
        else:
            state = "allowed"
    result = {"selected_ids": selected, "memory": state}
    if debug:
        result["method"] = "explicit" if ids else "en-id-phrase-match"
        result["version"] = VERSION
    return result


def read_verified(entry):
    path = (ROOT / entry["path"]).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Invalid asset path")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError("Asset checksum mismatch. Restore the pinned version.")
    return raw.decode("utf8")


def materialize(names, model, refs):
    index = catalog()
    rows = []
    if refs and len(names) != 1:
        raise ValueError("Use --ref with exactly one permitted skill.")
    for name in names:
        item = index[name]
        extra = list(refs)
        if model:
            extra.extend(item.get("fallback", []))
            extra.extend(item.get("profiles", {}).get(model, []))
        loaded = []
        for key in dict.fromkeys(extra):
            if key not in item["references"]:
                raise ValueError("Unknown reference for " + name)
            loaded.append({"name": key, "content": read_verified(item["references"][key])})
        rows.append({"skill_id": name, "content": read_verified(item), "loaded_references": loaded})
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description="VEA • Local agent skills")
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").add_argument("--ids", action="store_true")
    feedback = sub.add_parser("feedback", help="Opt-in local outcome logging")
    feedback.add_argument("--skill", choices=RULES, required=True)
    feedback.add_argument("--result", choices=["helpful", "missed", "unhelpful"], required=True)
    feedback.add_argument("--source", choices=["human", "agent"], required=True)
    for name in ("route", "load", "run"):
        q = sub.add_parser(name, allow_abbrev=False, help={"run":"Print explicitly selected instructions for a task", "route":"Experimental suggestions only", "load":"Print named skills"}[name])
        if name != "load":
            q.add_argument("task", nargs="?", default="")
            q.add_argument("--task", dest="query")
        q.add_argument("--skill", action="append", choices=RULES, required=name!="route", default=[])
        q.add_argument("--allow-memory", action="store_true", help="Only after explicit human permission")
        q.add_argument("--no-memory", action="store_true")
        q.add_argument("--json", action="store_true")
        q.add_argument("--debug", action="store_true")
        if name != "route":
            q.add_argument("--model", help="Exact local profile key")
            q.add_argument("--ref", "--include-reference", action="append", default=[])
    args = p.parse_args(argv)
    if args.cmd == "list":
        if args.ids:
            print("\n".join(sorted(RULES)))
        else:
            for name, row in sorted(catalog().items()):
                print(f"- {name}: {row['description']}")
        return 0
    if args.cmd == "feedback":
        path = Path.home() / ".vea" / "feedback.jsonl"
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with path.open("a", encoding="utf8") as f:
            print(json.dumps({"skill":args.skill,"result":args.result,"source":args.source}), file=f)
        return 0
    if getattr(args,"query",None) is not None and args.task:
        p.error("Supply only one task.")
    task = getattr(args, "query", None) or getattr(args, "task", "")
    if task == "-":
        task = sys.stdin.read(32001)
    if not args.skill and not task.strip():
        p.error("Supply a task, '-' for stdin or --skill ID.")
    result = select(task, args.skill, args.allow_memory, args.no_memory, args.debug)
    if args.cmd != "route":
        result["skills"] = materialize(result["selected_ids"], args.model, args.ref)
    if args.json or args.cmd == "route" or args.debug:
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    else:
        if result["memory"] == "ask":
            print("Memory withheld. Ask the user for permission.", file=sys.stderr)
        for row in result["skills"]:
            print(row["content"])
            for ref in row["loaded_references"]:
                print(ref["content"])
    return 3 if args.cmd=="load" and "memory" in args.skill and result["memory"]!="allowed" else 0


def cli():
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError) as exc:
        print("VEA:", exc, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    cli()
