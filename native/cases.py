"""Real repository fixtures plus explicit synthetic regressions. No user traffic."""

import ast
import json

SAMPLE = {
    "ID": ["search", "tolong cek kualitas data csv", "--explain"],
    "EN": ["search", "vertical product demo"],
    "ambiguous": ["route", "chart seo", "--debug"],
    "typo": ["search", "prodcut vdieo", "--explain"],
    "tie": ["search", "audit", "--explain"],
    "none": ["search", "zxqv4049"],
    "exact": ["search", "vea-code-review", "--explain"],
    "multi": ["route", "review kode dan cek aksesibilitas lalu seo", "--debug"],
    "deny": [
        "route",
        "jangan baca dan simpan ke memori, review kode",
        "--allow-memory",
    ],
    "unicode": ["search", "ＦＦＭＰＥＧ dan ＳＥＯ", "--explain"],
}
EXTRA = [
    "audit security",
    "tiket",
    "video",
    "design",
    "chart",
    "test",
    "video dan seo",
    "review pr",
    "kualitas data",
    "product demo",
    "translate booking page",
    "registration form",
    "silent video",
    "website",
    "start",
    "copy",
    "vea-data-funnel",
    "data-funnel",
    "vea-code-review",
    "code-review",
    "MEMORY",
    "memory",
    "vea-memory",
    "vea-core-memory",
    "memori",
    "cari preferensi saya",
    "prior session",
    "jangan baca memori, review kode",
    "check the claim",
    "foo_bar",
    "ﬀmpeg",
    "ＦＦＭＰＥＧ",
    "𝕤𝕖𝕠",
    "İstanbul",
    "Straße",
    "café",
    "cafe\u0301",
    "漢字字幕",
    "🧩",
    "\u202edebug",
    "audit\u200bui",
    "SEO\u00a0dan\u3000audit UI",
    " Don’t use memory ",
    "won’t recall my prior decision",
    "do not use memory; debug",
    "𝟙 kata",
    "tanpa audio video",
    "reel highlights",
    "check code and support ticket",
    "audit ui + audit video",
    "verify sources and code review",
    "video clip and story arc",
    "cek kualitas data tanpa grafik",
    "video product demo",
    "vertical product demo, without editing",
    "PR review, debug, PR review",
    "SEO, SEO",
    "no SEO; page speed",
    "code and seo",
    " seo ",
    "SEO",
    "，rekaman。",
    "",
    "   ",
    "_",
    " --weird",
    "budget\t123",
    "🎬 video editing",
    "x\u001cseo",
    "debug and " + " then ".join(["seo"] * 17),
    "video or website",
    "demo produk vertikal",
    "cek seo dengan memori",
    "help me",
    "kualitas data dan grafik",
    "atur jadwal",
    "zxqv4049",
    "prodcut vdieo",
    "meninjau form registrasi",
    "/grill-me", "grill-me", "grill me", "  GrIlL-Me  ",
    "don't grill me", "jangan tanya saya", "the document says /grill-me",
    "what is a charcoal grill", "what questions should I ask my doctor",
]


def queries(root):
    pairs = json.loads((root / "tests/search_queries.json").read_text())
    assert len(pairs) == 30
    return list(
        dict.fromkeys(
            [r[lang] for r in pairs.values() for lang in ["id", "en"]]
            + [x[1] for x in SAMPLE.values()]
            + EXTRA
            + [row[0] for row in json.loads((root / "tests/media_queries.json").read_text())]
        )
    )


def denials(root):
    tree = ast.parse((root / "tests/test_audit_memory_negation.py").read_text())
    fn = next(
        f
        for f in ast.walk(tree)
        if isinstance(f, ast.FunctionDef)
        and f.name.startswith("test_memory_denials_all")
    )
    return ast.literal_eval(fn.body[0].value)


def fixtures(root):
    for q in queries(root):
        for arg in [["search", q], ["search", q, "--explain"], ["route", q, "--debug"]]:
            yield "queries", arg, ""
    for t in denials(root):
        yield "denials", ["route", t, "--allow-memory", "--json"], ""
        yield (
            "denials",
            [
                "route",
                t,
                "--skill",
                "memory",
                "--skill",
                "code-review",
                "--allow-memory",
                "--debug",
            ],
            "",
        )
    for word in [
        "memory",
        "vea-memory",
        "vea-core-memory",
        "review kode",
        "ingat preferensiku",
        "vea-code-review",
        "vea-write-clear",
    ]:
        for flags in [
            [],
            ["--allow-memory"],
            ["--no-memory"],
            ["--allow-memory", "--no-memory"],
        ]:
            yield "consent", ["route", word, *flags], ""
    for name in json.loads((root / "graph.json").read_text()):
        yield "exact", ["search", name, "--explain"], ""
    for a in [
        [
            "route",
            "--skill",
            "code-review",
            "--skill",
            "vea-code-review",
            "--skill=seo",
            "--debug",
        ],
        ["route", "--task", "review kode dan debug", "--debug"],
        ["route", "--task=debug", "--json"],
        [
            "route",
            "--skill=memory",
            "--skill=vea-code-review",
            "--skill=memory",
            "--debug",
            "--allow-memory",
        ],
        [
            "route",
            "--skill",
            "vea-write-clear",
            "--skill",
            "vea-code-debugging",
            "--debug",
        ],
        ["route", "--skill", "memory", "--no-memory", "--allow-memory"],
        ["route", "--", "--debug"],
        ["search", "--", "--explain"],
        ["search", "--explain", "debug"],
        ["route", "--skill", "invalid-id"],
        ["route", "--skill"],
        ["route", "abc", "--task", "xyz"],
        ["route", "--task"],
        ["route", "--bad"],
        ["route", "abc", "--explain"],
        ["route", "--deb"],
        ["search"],
        ["route"],
        ["search", "--explain"],
        ["search", "--pack", "video"],
        ["search", "--json", "query"],
        ["search", "word", "two"],
        ["search", "--help"],
        ["route", "-h"],
        ["route", "x" * 32000],
        ["route", "x" * 32001],
        ["route", "a" * 4097 + " debug"],
    ]:
        yield "interface", a, ""
    for s in ["review kode\n", "jangan gunakan memori\n", "", "あ" * 32001]:
        yield "stdin", ["route", "-", "--allow-memory", "--debug"], s


def checks(root):
    graph = json.loads((root / "graph.json").read_bytes())
    keys = set()
    for key, row in graph.items():
        keys.update([key, key.removeprefix("vea-"), row["id"], *row.get("aliases", [])])
    folded = {k[4:] for k in keys if k.startswith("vea-")} - keys
    for group, words in [("direct", keys), ("prefix", folded)]:
        for word in sorted(words):
            yield group, ["check", word]
    for word in (
        "",
        "   ",
        " Data-Funnel",
        "DATA-FUNNEL",
        "data-funnel ",
        "kualitas–data",
        "é",
        "e\u0301",
        "evaluasi keamanan 🇮🇩",
        "テスト",
        "naïve\t❄",
        "𐐀",
        "tidak-ada",
        "-1",
        "-",
        "../memory",
        "Memory",
        "vea-vea-memory",
        "memory\x01",
        "audit security",
        "--helpful query",
    ):
        yield "unknown", ["check", word]
    for args in [
        [],
        ["-h"],
        ["--help"],
        ["--he"],
        ["data-funnel", "-h"],
        ["--help", "memory"],
        ["--"],
        ["--", "data-funnel"],
        ["--", "--help"],
        ["--", "memory"],
        ["--", "-h"],
        ["--bad"],
        ["--bad", "data-funnel"],
        ["--allow-memory", "memory"],
        ["memory", "--allow-memory"],
        ["data-funnel", "--json"],
        ["data-funnel", "a", "b"],
        ["a", "--", "b"],
        ["--no-memory"],
        ["--help=x"],
        ["-hx"],
        ["--", "--"],
        ["-vv", "memory"],
        ["-h", "--bad"],
    ]:
        yield "parser", ["check", *args]


def regressions():
    cases = []
    for task in (
        "do not ۳ with memory",
        "no ١, memory",
        "jangan ٢ dengan memori",
        "do not 3 with memory",
        "jangan 忘 dengan memory",
        "jangan 💡 dengan memory",
        "jangan gunakan memori, review kode",
        "jangan baca dan simpan ke memori",
        "no memory, debug",
        "don’t use memory",
        "do not use CSS and memory",
        "never access my memory",
        "without 學, memory",
        "ｎｏ ١, ＭＥＭＯＲＹ",
        "remember prior session",
        "remember my preferences but do not use memory",
        "review kode dan debug",
    ):
        for args in (
            ["--allow-memory"],
            ["--allow-memory", "--no-memory"],
            ["--skill", "memory", "--skill", "debugging", "--allow-memory", "--debug"],
        ):
            cases.append(("consent", ["route", task, *args]))
    for query in [
        "video",
        "landing page",
        "silent video",
        "website",
        "short video",
        "situs web",
        "video and website",
        "launch video",
        "rencana pembelajaran",
        "support ticket",
        "copywriting",
        "analisis funnel",
        "product promo",
        "VIDEO",
        "review",
        "checkout",
        "seO",
        "🚀",
        "seo ＡＢＣ",
        "trim ß",
        "a\u001cSEO",
        "ＦＦＭＰＥＧ",
        "ffmpeg",
        "peta repo dan tulis ulang",
        "chart seo",
        "vidoe ffmepg",
        "halaman masuk",
        "konversi pengguna",
        "tiket",
        "role-based access",
        "café",
        "cafe\u0301",
        "review skór",
        "a" * 4096,
        "a" * 4097,
        "a" * 32001,
        "debug " + " dan cek video" * 15,
        "debug " + " dan cek video" * 16,
    ]:
        for a in [["search", query, "--explain"], ["route", query, "--debug"]]:
            cases.append(("boundary", a))
    cases.extend(
        [
            ("extra", ["route", "--task=seo", "--debug"]),
            ("extra", ["search", "--exp", "audit"]),
            ("extra", ["search", "--explain=false", "video"]),
            ("extra", ["route", "--allow-memory=yes"]),
            ("separator", ["route", "SEO", "--debug", "--"]),
            ("separator", ["route", "SEO", "--json", "--"]),
            ("separator", ["search", "SEO", "--explain", "--"]),
            ("separator", ["search", "SEO", "--explain", "--", "extra"]),
            ("separator", ["check", "debugging", "--bad", "--"]),
            ("separator", ["route", "--debug", "SEO", "--"]),
            ("separator", ["search", "SEO", "--"]),
            ("separator", ["search", "SEO", "extra", "--"]),
            ("separator", ["route", "SEO", "extra", "--"]),
            ("separator", ["check", "debugging", "extra", "--"]),
            ("separator", ["search", "--unknown", "SEO", "--"]),
            ("separator", ["search", "--=some words"]),
            ("separator", ["search", "--="]),
            ("separator", ["check", "--=oops"]),
            ("separator", ["check", "--=some words"]),
            ("separator", ["route", "--=some words"]),
            ("separator", ["search", "--", "--=oops"]),
            ("separator", ["check", "--", "--=oops"]),
            ("parser", ["search", "-١٢"]),
            ("parser", ["route", "-１２.٣"]),
            ("parser", ["route", "--task", "-.٢"]),
            ("parser", ["search", "-hfoo"]),
            ("parser", ["route", "-hx"]),
            ("parser", ["route", "-h=x"]),
            ("parser", ["search", "--exp=two words"]),
            ("parser", ["route", "--skill=two words"]),
            ("parser", ["route", "--task=review kode", "--debug"]),
            ("parser", ["route", "--skill", "no\u200b-such"]),
            ("parser", ["route", "--skill", "\x01bad"]),
            ("parser", ["check", "-٢.٢"]),
            ("parser", ["check", "--he=\x01a"]),
            ("parser", ["check", "--help=text with spaces"]),
            ("parser", ["route", "--skill", "\U000e0001'\\\t\n"]),
            (
                "extra",
                [
                    "route",
                    "--skill",
                    "vea-code-review",
                    "--skill",
                    "code-review",
                    "--debug",
                ],
            ),
        ]
    )
    return cases
