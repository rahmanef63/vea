"""Export VEA metadata into Cargo's OUT_DIR using the pinned Python reference."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]


def verified(rel, digest):
    path = ROOT / rel
    print(f"cargo:rerun-if-changed=../{rel}")
    if path.resolve(strict=True) != path or not path.is_relative_to(ROOT):
        raise ValueError(f"Unexpected asset path: {rel}")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(
            f"Unexpected content for {rel}. Review the native catalogue pins."
        )
    return raw


def ranges(predicate):
    numbers = (i for i in range(0x110000) if predicate(chr(i)))
    for _, group in itertools.groupby(
        enumerate(numbers), key=lambda pair: pair[1] - pair[0]
    ):
        run = [n for _, n in group]
        yield [run[0], run[-1]]


def metadata(vea, graph, names):
    engine = vea.engine
    rank = engine.ranker
    rows = []
    for key, item in sorted(graph.items()):
        cues = rank.CUES.get(key.removeprefix("vea-"), "").split("|")
        fields = [
            item["description"],
            " ".join(item["tags"]),
            " ".join([key, *item["aliases"]]),
            " ".join(cues),
        ]
        edges = {
            k: item.get(k, [])
            for k in ("requires", "precedes", "validates", "enhances", "conflicts")
        }
        rows.append(
            dict(
                key=key,
                packs=item["packs"],
                fields=fields,
                cues=cues,
                names=rank.names(key, item),
                veto=rank.veto_terms(key),
                cost=item["cost"],
                **edges,
            )
        )
    recipes = []
    for key, pattern in engine.PATTERNS.items():
        required, weights = engine.RECIPES[key]
        recipes.append(
            [
                key,
                pattern,
                [engine.resolve(graph, s) for s in required.split()],
                {engine.resolve(graph, w): n for w, n in weights.items()},
            ]
        )
    # Match Python word boundaries and case folding independently of rustc's Unicode version.
    fold = {
        chr(i): chr(i).casefold()
        for i in range(0x110000)
        if chr(i) != chr(i).casefold()
    }
    return dict(
        names=names,
        modes=sorted(name for row in graph.values() for name in engine.mode_aliases(row)),
        veto_names=rank.veto_names(graph),
        rows=rows,
        recipes=recipes,
        patterns=list(vea.RULES.items()),
        stop=sorted(rank.STOP | {"vea"}),
        generic_only=sorted(rank.GENERIC_ONLY),
        hints=rank.SEARCH_HINTS,
        media=rank.MEDIA_RULES,
        negative=rank.NEG,
        post_negative=rank.POST_NEG,
        existing=rank.EXISTING,
        following_veto=rank.FOLLOWING_VETO,
        sentence=vea.MEMORY_SENTENCE.pattern,
        search_context=rank.SEARCH_CONTEXT.pattern,
        data_defect=rank.DATA_DEFECT.pattern,
        list_item=rank.LIST_ITEM,
        list_actions=sorted(rank.LIST_ACTIONS),
        list_sep=sorted(rank.LIST_SEP),
        list_verbs=sorted(rank.LIST_VERBS),
        overhaul=rank.OVERHAUL,
        surface=rank.SURFACE,
        prototype_only=rank.PROTOTYPE_ONLY.pattern,
        prototype_nouns=rank.PROTOTYPE_NOUN.split("|"),
        clause=rank.CLAUSE.pattern,
        silent=rank.SILENT.pattern,
        noun=vea.MEMORY_NOUN.pattern,
        action=vea.MEMORY_ACTION.pattern,
        token=vea.MEMORY_TOKEN.pattern,
        boundary=vea.MEMORY_CLAUSE.pattern,
        parts=vea.MEMORY_TOKENS.pattern,
        coord=sorted(vea.MEMORY_COORD),
        version=vea.VERSION,
        fold=fold,
        alnum=list(ranges(str.isalnum)),
        decimal=list(ranges(str.isdecimal)),
        parallel=engine.LIMITS["parallel"],
    )


def parser_help(vea, names):
    parser = argparse.ArgumentParser(prog="vea.py")
    parser.add_argument("--version", action="version", version=vea.VERSION)
    sub = parser.add_subparsers(dest="cmd", required=True)
    vea.configure(sub)
    for cmd in ("list", "feedback", "route", "load", "run"):
        child = sub.add_parser(cmd, allow_abbrev=False)
        if cmd == "route":
            child.add_argument("task", nargs="?", default="")
            child.add_argument("--task", dest="query")
            child.add_argument("--skill", action="append", choices=names, default=[])
            child.add_argument(
                "--allow-memory",
                action="store_true",
                help="Only after explicit human permission",
            )
            for option in ("--no-memory", "--json", "--debug"):
                child.add_argument(option, action="store_true")
    result = {"root": parser.format_usage(), "choices": ", ".join(names)}
    result["decimal"] = list(ranges(str.isdecimal))
    result["nonprintable"] = list(ranges(lambda c: not c.isprintable()))
    for cmd in ("search", "route"):
        child = sub.choices[cmd]
        result[cmd] = child.format_help()
        result[cmd + "_usage"] = child.format_usage()
    return result


def literal(value):
    if any(ord(c) < 32 for c in value):
        raise ValueError("Control character in catalogue metadata")
    return json.dumps(value, ensure_ascii=False)


def checks(vea, graph, usage, out):
    # Only public guide files are opened. The Memory entry exists for CLI denials.
    result = [
        "const ROOT: &str = " + json.dumps(usage.rstrip()) + ";",
        "static GUIDES: &[Guide] = &[",
    ]
    catalog = vea.catalog()
    for i, (key, row) in enumerate(sorted(graph.items())):
        names = ", ".join(map(literal, [row["id"], *row["aliases"], *vea.engine.mode_aliases(row)]))
        body, output = "None", ""
        if key != "memory":
            item = catalog[key]
            if item["path"] != f"skills/{key}/SKILL.md":
                raise ValueError(f"Unexpected path for {key}")
            leaf = f"guide-{i}.md"
            (out / leaf).write_bytes(verified(item["path"], item["sha256"]))
            body = f'Some(include_str!("{leaf}"))'
            output = row["output"]
        result.append(
            f"Guide {{ key: {literal(key)}, names: &[{names}], "
            f"output: {literal(output)}, body: {body} }},"
        )
    (out / "assets.rs").write_text("\n".join([*result, "];", ""]), encoding="utf8")


def main(out):
    if sys.version_info[:2] != (3, 12) or unicodedata.unidata_version != "15.0.0":
        raise SystemExit(
            "The optional native build needs Python 3.12 and Unicode 15.0.0"
        )
    pins = json.loads(Path(__file__).with_name("source-pins.json").read_bytes())
    for filename, digest in pins.items():
        verified(filename, digest)
    sys.path.insert(0, str(ROOT))
    import vea

    graph = vea.graph()
    names = vea.engine.index(graph)
    if "memory" not in graph or any(
        not key.isascii() or key.lower() != key for key in names
    ):
        raise ValueError("Unexpected VEA catalogue")
    data = metadata(vea, graph, names)
    help_text = parser_help(vea, names)
    (out / "catalogue.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    (out / "parser.json").write_text(
        json.dumps(help_text, ensure_ascii=False), encoding="utf8"
    )
    checks(vea, graph, help_text["root"], out)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
