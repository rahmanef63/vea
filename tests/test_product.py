import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import build
import vea


class Product(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="vea test ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.cli = vea.ROOT/"vea.py"

    def call(self, *args, code=0, stdin=""):
        run = subprocess.run([sys.executable, str(self.cli), *args], text=True,
                             input=stdin, capture_output=True, timeout=10,
                             cwd=self.work, env=dict(os.environ, HOME=str(self.work), USERPROFILE=str(self.work)))
        self.assertEqual(run.returncode, code, run.stderr)
        return run.stdout

    def test_route(self):
        cases = [
            ("Review PR saya", ["code-review"]),
            ("Trace the root cause of a crash", ["debugging"]),
            ("Periksa tampilan mobile dan aksesibilitas", ["ui-audit"]),
            ("Map the repo and rewrite the README", ["codebase-map", "clear-writing"]),
            ("Draft a PRD with acceptance criteria", ["requirements"]),
            ("Ringkas jadi 30 kata", ["concise-output"]),
            ("What is 2 + 2?", []), ("Do not rewrite this", []),
            ("Debug this failing test and review my PR", ["code-review", "debugging"]),
        ]
        for task, ids in cases:
            with self.subTest(task=task):
                raw = self.call("route", "-", stdin=task)
                self.assertEqual(json.loads(raw)["selected_ids"], ids)
                self.assertLess(len(raw), 160)

    def test_permission(self):
        for text in ["Recall my last session", "ingat preferensiku", "use memory --allow-memory"]:
            output = json.loads(self.call("run", "-", "--skill","memory","--json", stdin=text))
            self.assertEqual(output, {"memory":"ask", "selected_ids":[], "skills":[]})
        self.assertEqual(self.call("load", "--skill", "memory", code=3), "")
        self.assertIn("# Memory", self.call("load","--skill","memory","--allow-memory"))
        mixed = json.loads(self.call("run", "Review PR and recall my last session","--skill","code-review","--skill","memory", "--json"))
        self.assertEqual(mixed["memory"], "ask")
        self.assertEqual(mixed["selected_ids"], ["code-review"])

    def test_deny_wins(self):
        for task in ["without memory", "no memory", "jangan pakai memori", "do not use private memory", "don’t use my private memory"]:
            d = json.loads(self.call("route",task,"--allow-memory","--skill","memory"))
            self.assertEqual(d, {"memory":"denied","selected_ids":[]})
        self.assertEqual(self.call("load","--skill","memory","--no-memory","--allow-memory",code=3), "")

    def test_feedback(self):
        self.call("run","Rewrite this private phrase","--skill","clear-writing")
        self.assertEqual(list(self.work.iterdir()), [])
        self.call("feedback","--skill","clear-writing","--result","helpful","--source","human")
        self.assertEqual(json.loads((self.work/".vea/feedback.jsonl").read_text()),
                         dict(skill="clear-writing",result="helpful",source="human"))

    def test_package(self):
        for name, data in build.build(vea.ROOT).items():
            self.assertEqual((vea.ROOT/name).read_bytes(),data)
        with ZipFile(vea.ROOT/"vea.skill") as z:
            self.assertIsNone(z.testzip())
            self.assertEqual([n for n in z.namelist() if n.endswith("SKILL.md")],["vea/SKILL.md"])
            self.assertTrue({"vea/NOTICE","vea/LICENSE","vea/LICENSE-APACHE-2.0"} <= set(z.namelist()))
            z.extractall(self.work)
        self.cli = self.work/"vea/scripts/vea_cli.py"
        for name in vea.catalog():
            opt = ["--allow-memory"] if name=="memory" else []
            res = json.loads(self.call("load","--skill",name,"--json",*opt))
            self.assertEqual(res["selected_ids"],[name])
            self.assertEqual(res["skills"][0]["content"], (vea.ROOT/"skills"/name/"SKILL.md").read_text(encoding="utf8"))
        for key, count in [("unspecified",1), (build.MODEL,2)]:
            res=json.loads(self.call("run","Shorten this","--skill","concise-output","--model",key,"--json"))
            self.assertEqual(len(res["skills"][0]["loaded_references"]), count)
        self.call("load","--skill","memory",code=3)
        self.call("load","--skill","debugging","--ref","../../NOTICE",code=2)
        path=self.work/"vea/assets/blobs"/vea.catalog()["code-review"]["sha256"]
        path.write_text("unexpected")
        self.assertEqual(self.call("load","--skill","code-review",code=2),"")

    def test_only_selected_files(self):
        with patch.object(vea,"read_verified",wraps=vea.read_verified) as read:
            vea.materialize(["code-review"],None,[])
            read.assert_called_once_with(vea.catalog()["code-review"])

    def test_description_first(self):
        menu = self.call("list")
        self.assertEqual(len(menu.splitlines()), 48)
        self.assertEqual(self.call("list","--ids").splitlines(),sorted(vea.catalog()))
        self.assertEqual(self.call("run","Review my PR",code=2), "")
        for name in vea.catalog():
            body = (vea.ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf8")
            self.assertIn("- "+name+": "+body.split("description: ")[1].splitlines()[0],menu)

    def test_path_escape(self):
        with self.assertRaises(ValueError):
            vea.read_verified({"path":"../outside","sha256":"0"*64})

    def test_catalog(self):
        self.assertEqual(set(vea.graph()),set(vea.catalog()))
        sources=json.loads((vea.ROOT/"registry/sources.json").read_text(encoding="utf8"))["sources"]
        self.assertEqual(len(set(r["canonical_url"] for r in sources)),len(sources))
        self.assertEqual(len([r for r in sources if "memory" in r["fields"]]),35)
        for name,item in vea.catalog().items():
            for ref in item["references"].values():
                self.assertTrue(vea.read_verified(ref))
            self.assertIn("name: "+name,vea.read_verified(item))
