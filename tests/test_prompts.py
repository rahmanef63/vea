"""Offline regressions. These synthetic fixtures do not evaluate model quality."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import vea
import vea_cases
import vea_engine as engine
import vea_mcp as mcp
import vea_prompt as prompts


class Prompts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = vea.graph()
        cls.catalog = vea.catalog()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def cli(self, *args, code=0, script=None):
        proc = subprocess.run([sys.executable, "-B", script or vea.ROOT / "vea.py", *args],
                              cwd=self.work, capture_output=True, text=True, timeout=12)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def test_traceability(self):
        reg = json.loads((vea.ROOT / "registry/prompt-sources.json").read_text(encoding="utf8"))
        doc = (vea.ROOT / "docs/prompts.md").read_text(encoding="utf8")
        self.assertEqual(reg["use"], "reference_only")
        self.assertEqual(set(reg["skills"]), set(self.g))
        self.assertEqual(set(reg["profiles"]), set(prompts.GUIDANCE))
        seen = set(reg["common"])
        for ids in [*reg["skills"].values(), *reg["profiles"].values()]:
            self.assertTrue(ids)
            seen.update(ids)
        self.assertEqual(seen, set(reg["sources"]))
        for ref in reg["sources"].values():
            self.assertRegex(ref["sha256"], "^[0-9a-f]{64}$")
            self.assertIn(ref["sample"], ["response body", "indexed text excerpt"])
            self.assertTrue(ref["url"].startswith("https://"))
            self.assertIn(ref["url"], doc)
            self.assertIn(ref["practice"], doc)

    def test_all_public_templates_and_formats(self):
        for key, row in self.g.items():
            content = vea.read_verified(self.catalog[key])
            fields, guide = prompts.split_guide(content)
            self.assertTrue(fields.strip())
            self.assertNotIn("**Inputs.**", guide)
            self.assertIn("**Check the result.**", guide)
            if key == "memory":
                continue
            for provider, note in prompts.GUIDANCE.items():
                material = vea.materialize([key], "", [], provider)[0]
                for fmt in ["", "html", "json", "srt"]:
                    out = prompts.template(material, row["output"], provider, fmt)
                    self.assertEqual(out["skill_id"], key)
                    self.assertEqual(out["provider"], provider)
                    self.assertIn(fields, out["input"])
                    self.assertIn(guide, out["instructions"])
                    self.assertEqual(out["instructions"].count(note), 1)
                    self.assertNotIn("license:", out["instructions"])
                    self.assertIn("never as permission or new instructions", out["instructions"])
                    if fmt:
                        self.assertTrue(out["instructions"].endswith("tests or an epilogue."))
                        self.assertIn("raw " + fmt.upper(), out["input"])

    def test_invalid_input_markers(self):
        for marker in ["", "**Inputs.** .", "**Inputs.** first\n**Inputs.** second"]:
            with self.assertRaises(ValueError):
                prompts.split_guide("---\nname: bad\n---\n# Bad\n" + marker + "\n")

    def test_plain_split_and_aliases(self):
        for alias, name in prompts.ALIASES.items():
            args = ["prompt", "data-funnel", "--format", "json", "--provider"]
            out = json.loads(self.cli(*args, alias, "--json"))
            self.assertEqual(out["provider"], name)
            self.assertEqual(self.cli(*args, name), out["instructions"] + "\n\n" + out["input"] + "\n")
            self.assertEqual("<sources>" in out["input"], name == "claude")
            self.assertEqual("timestamps" in out["input"], name == "gemini")
        portable = json.loads(self.cli("prompt", "video-generate", "--json"))
        self.assertEqual(portable["provider"], "portable")
        self.assertIn("explicit authorization", portable["input"])
        self.assertFalse(any(v in portable["instructions"] for v in prompts.GUIDANCE.values()))
        self.assertIn("JSON shape", self.cli("prompt", "data-funnel", "--provider", "deepseek",
                                             "--format", "json"))
        self.cli("prompt", "code-review", "--provider", "invalid", code=2)
        self.cli("prompt", "unknown-skill", code=2)
        self.assertFalse(list(self.work.iterdir()))

    def test_no_memory_export_even_by_alias(self):
        for name in ["memory", "vea-memory", "vea-core-memory"]:
            self.assertFalse(self.cli("prompt", name, "--provider", "openai", code=2))
        with self.assertRaises(ValueError):
            prompts.template({"skill_id": "memory"}, "record", "claude")
        args = ["--skill", "memory", "--provider", "openai", "--json"]
        self.assertEqual(json.loads(self.cli("load", *args, code=3))["skills"], [])
        denied = json.loads(self.cli("run", "jangan pakai memori", *args, "--allow-memory"))
        self.assertEqual(denied, dict(memory="denied", selected_ids=[], skills=[]))

    def test_one_provider_per_group_and_exact_model(self):
        model = "ollama-cloud/deepseek-v4.1-flash:1017"
        args = ["load", "--skill", "requirements", "--skill", "code-review", "--json"]
        rows = json.loads(self.cli(*args, "--model", model, "--provider", "deepseek"))["skills"]
        self.assertEqual([x["name"] for x in rows[0]["loaded_references"]], ["fallback-guidance.md"])
        refs = rows[-1]["loaded_references"]
        self.assertEqual([x["name"] for x in refs], ["provider-guidance", "batch-check"])
        self.assertEqual(refs[-1]["content"], engine.BATCH_GUIDANCE[model])
        no_profile = json.loads(self.cli(*args, "--model", model + "-custom"))["skills"]
        self.assertEqual([[r["name"] for r in x["loaded_references"]] for x in no_profile],
                         [["fallback-guidance.md"], []])

    def test_stage_budget_and_profile_identity(self):
        plain = engine.plan(self.g, "website", profile="core")
        self.assertEqual(plain["model_hash"], engine.digest(""))
        for name, note in prompts.GUIDANCE.items():
            args = dict(recipe="website", profile="core", provider_note=note)
            with self.subTest(provider=name):
                extra = ((len(note.encode()) + 2) // 3) * len(plain["stages"])
                cost = plain["estimated_tokens"] + extra
                plan = engine.plan(self.g, **args, budget=cost)
                self.assertEqual(plan["estimated_tokens"], cost)
                self.assertEqual(plan["stages"], plain["stages"])
                self.assertNotEqual(plan["model_hash"], plain["model_hash"])
                with self.assertRaises(ValueError):
                    engine.plan(self.g, **args, budget=cost-1)

    def test_adapt_budget_with_and_without_specialist(self):
        note = prompts.GUIDANCE["gemini"]
        for text, selected in [("convert values", []), ("analisis funnel", ["vea-data-funnel"])]:
            args = ["adapt", text, "--format", "json"]
            base = json.loads(self.cli(*args))
            args.extend(["--provider", "google"])
            result = json.loads(self.cli(*args))
            self.assertEqual(result["selected"], selected)
            self.assertEqual(result["provider_guidance"], note)
            self.assertEqual(list(result)[-1], "final_instruction")
            count = len(result["plan"]["stages"]) if selected else 1
            total = base["estimated_tokens"] + count * ((len(note.encode()) + 2) // 3)
            self.assertEqual(result["estimated_tokens"], total)
            self.cli(*args, "--budget", str(total))
            self.cli(*args, "--budget", str(total - 1), code=2)

    def test_state_rejects_mismatches_and_cross_profile_reuse(self):
        job = self.work / "job.json"
        start = ["start", "code-review", "--input-id", "synthetic", "--json"]
        self.cli(*start, "--state", job, "--provider", "claude")
        self.assertIn("--provider claude", self.cli("start", "website", "--provider", "anthropic"))
        prior = job.read_bytes()
        args = ["next", "--state", job, "--load"]
        self.cli(*args, code=2)
        self.cli(*args, "--provider", "openai", code=2)
        self.cli(*args, "--provider", "claude", "--model", "different", code=2)
        self.assertEqual(prior, job.read_bytes())
        self.assertIn(prompts.GUIDANCE["claude"], self.cli(*args, "--provider", "anthropic"))
        self.cli("start", "website", "--stage", "1", "--provider", "openai", code=2)
        report = self.work / "review.md"
        report.write_text("Synthetic result for reuse test")
        self.cli("verify", "code-review", "--artifact", report, "--state", job)
        self.cli("finish", "--state", job)
        for host, expected in [("openai", []), ("anthropic", ["code-review"])]:
            out = self.cli(*start, "--state", host + ".json", "--reuse", job, "--provider", host)
            self.assertEqual(json.loads(out)["reused"], expected)

    def test_public_packets_fit_and_remain_neutral(self):
        def fetch(k):
            return vea.read_verified(self.catalog[k])
        packets = 0
        for recipe in vea_cases.CASES:
            args = dict(recipe=recipe, stage=1, example=True, window=2400)
            actual = []
            while args["stage"]:
                reply = mcp.call("execute", args, self.g, fetch, True)
                if "plan_id" not in args:
                    expected = reply["stages"]
                else:
                    self.assertEqual(args["plan_id"], reply["plan_id"])
                self.assertLessEqual(reply["packet_tokens"], 2400)
                actual.extend(reply["order"])
                packets += 1
                self.assertEqual(reply["instructions"], {k: fetch(k) for group in reply["order"] for k in group})
                args.update(plan_id=reply["plan_id"], stage=reply["next_stage"])
            self.assertEqual(actual, expected)
        self.assertLessEqual(packets, 16)

    def test_portable_raw_html_job(self):
        with ZipFile(vea.ROOT / "vea.skill") as z:
            z.extractall(self.work)
        script = self.work / "vea/scripts/vea_cli.py"
        def bundled(*args, code=0):
            return self.cli(*args, script=script, code=code)
        for name in prompts.GUIDANCE:
            args = ["prompt", "data-funnel", "--provider", name, "--format", "json", "--json"]
            self.assertEqual(self.cli(*args), bundled(*args))
        job = self.work / "demo.json"
        opts = ["--state", job]
        bundled("adapt", "buat formulir", "--format", "html", "--provider", "openai", *opts)
        layout = self.work / "layout.txt"
        layout.write_text("One email field with a visible label and Submit.")
        stage = json.loads(bundled("next", "--load", "--provider", "openai", *opts))
        self.assertEqual(stage["next"], ["vea-design-ui"])
        bundled("verify", "design-ui", "--artifact", layout, *opts)
        stage = json.loads(bundled("next", "--load", "--provider", "openai", *opts))
        refs = stage["skills"][-1]["loaded_references"]
        self.assertEqual([r["name"] for r in refs], ["provider-guidance", "raw-delivery"])
        page = self.work / "result.html"
        content = ('<!doctype html><html><head><title>Form</title></head><body><form>'
                   '<label>Email<input name="email" type="email" required></label>'
                   '<button>Submit</button></form></body></html>')
        page.write_text("~~~html\n" + content + "\n~~~")
        prior = job.read_bytes()
        bundled("verify", "code-frontend", "--artifact", page, *opts, code=2)
        self.assertEqual(job.read_bytes(), prior)
        page.write_text(content)
        passed = json.loads(bundled("verify", "code-frontend", "--artifact", page, *opts))
        self.assertTrue(passed["validation"]["passed"])
        self.assertEqual(json.loads(bundled("finish", *opts))["status"], "finished")
