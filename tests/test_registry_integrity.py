"""Offline consistency checks. Digest syntax is not a substitute for reading a pinned file."""
from datetime import date, datetime
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
RIGHTS = {"permitted_adapt", "permitted_reference_only", "blocked_restrictive",
          "blocked_unclear_rights"}
# Scope matters. A permissive label on another folder or an entire framework
# must not silently promote a link-only source into a workflow.
ADAPTABLE = {"MIT", "Apache-2.0", "BSD-3-Clause", "Unlicense", "CC BY 4.0",
             "Apache-2.0 (two directories only)", "CC-BY-4.0 (lesson material)"}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate registry key {key}")
        result[key] = value
    return result


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"), object_pairs_hook=unique_object)


class RegistryIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {r["id"]: r for r in read("registry/sources.json")["sources"]}
        cls.decisions = read("registry/adaptations.json")
        cls.notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
        cls.audit = (ROOT / "docs/audit.md").read_text(encoding="utf-8").splitlines()

    def check_path(self, path):
        for part in path.split("/"):
            self.assertNotIn(part, ("", ".", ".."), path)
            self.assertRegex(part, r"^[\w.+-]+\Z", path)

    def check_license(self, row, revision, evidence, paths):
        self.assertRegex(revision, r"^[a-f0-9]{40}\Z")
        repo = row["canonical_url"]
        if evidence == f"{repo}/tree/{revision}":
            self.assertEqual(row["rights_status"], "blocked_unclear_rights")
            return
        prefix = f"{repo}/blob/{revision}/"
        self.assertTrue(evidence.startswith(prefix), evidence)
        path = evidence[len(prefix):]
        self.assertIn(path, paths, evidence)
        if row["rights_status"] == "permitted_adapt":
            self.assertRegex(path, r"(^|/)LICENSE(\.[\w-]+)?\Z")
        return path

    def check_review(self, row, override=None):
        if override is None:
            revision = row["review_revision"]
            evidence = row.get("review_license_evidence", row["license_evidence"])
            commit, reviewed = row["review_commit_date"], row["access_date"]
            files = row["audited_files"]
            if "review_extended_utc" in row:
                self.assertLessEqual(date.fromisoformat(reviewed), date.fromisoformat(row["review_extended_utc"]))
            self.assertLessEqual(set(files), set(row["monitored_paths"]))
        else:
            revision, evidence = override["revision"], override["license_evidence"]
            commit, reviewed = override["commit_date"], override["reviewed_utc"]
            files = override["audited_files"]
        self.assertLessEqual(datetime.fromisoformat(commit.replace("Z", "+00:00")).date(),
                             date.fromisoformat(reviewed))
        self.assertTrue(files)
        for path, digest in files.items():
            self.check_path(path)
            self.assertRegex(digest, r"^[a-f0-9]{64}\Z", path)
        license_path = self.check_license(row, revision, evidence, files)
        if row["rights_status"] == "permitted_adapt":
            self.assertTrue(any(not path.split("/")[-1].startswith(("LICENSE", "NOTICE"))
                                for path in files), "missing practice evidence")
        if override is not None:
            # Per-skill repins cannot inherit a different license without a new review.
            self.assertIn(license_path, row["audited_files"])
            self.assertEqual(files[license_path], row["audited_files"][license_path])
        if row["canonical_url"] == "https://github.com/anthropics/skills":
            allowed = {"skills/frontend-design", "skills/webapp-testing"}
            self.assertEqual(row["license"], "Apache-2.0 (two directories only)")
            for path in set(files) - {"README.md"}:
                folder = "/".join(path.split("/")[:2])
                self.assertIn(folder, allowed)
                self.assertIn(f"{folder}/LICENSE.txt", files)
        return revision

    def check_source(self, row):
        self.assertIn(row["rights_status"], RIGHTS)
        self.assertIsInstance(row["attribution_required"], bool)
        if row["rights_status"] == "permitted_adapt":
            self.assertIn(row["license"], ADAPTABLE)
            self.assertIs(row["attribution_required"], row["license"] != "Unlicense")
        self.assertLessEqual(set(row["fields"]), self.decisions.keys() | {"resource-catalog"})
        date.fromisoformat(row["access_date"])
        repo, revision, evidence = row["canonical_url"], row["revision"], row["license_evidence"]
        if row["kind"] == "method_paper":
            self.assertRegex(revision, r"^arXiv:\d{4}\.\d{4,5}v[1-9]\d*\Z")
            paper = revision.removeprefix("arXiv:")
            self.assertEqual(repo, "https://arxiv.org/abs/" + paper.split("v")[0])
            self.assertIn(evidence, {f"https://arxiv.org/{fmt}/{paper}" for fmt in ("abs", "html")})
        elif row["kind"] in {"method_article", "spec"}:
            self.assertTrue(repo.startswith("https://") and revision.strip())
            if evidence != repo:
                # A live guide can point at the license of its registered source repository.
                self.assertIn(evidence, {
                    r["license_evidence"].replace("/blob/", "/").replace(
                        "https://github.com/", "https://raw.githubusercontent.com/")
                    for r in self.rows.values() if r["kind"] == "method_library"
                    and r["license"] == row["license"] and r["origin_family"] == row["origin_family"]
                })
        else:
            self.assertIn(row["kind"], {"skill_repo", "method_library"})
            self.assertRegex(repo, r"^https://github\.com/[\w.-]+/[\w.-]+\Z")
            self.check_path(repo.removeprefix("https://github.com/"))
            for path in row["monitored_paths"]:
                self.check_path(path)
            self.check_license(row, revision, evidence, row["monitored_paths"])
            if "review_revision" in row or "audited_files" in row:
                self.check_review(row)

    def check_decision(self, skill, decision):
        sources, pins = decision["sources"], decision.get("pins", {})
        self.assertTrue(decision["practice"].strip() and sources)
        self.assertEqual(len(sources), len(set(sources)))
        self.assertIsInstance(pins, dict)
        self.assertLessEqual(set(pins), set(sources))
        expected = set()
        for sid in sources:
            self.assertIn(sid, self.rows)
            row = self.rows[sid]
            self.assertEqual(row["rights_status"], "permitted_adapt")
            self.assertIn(skill, row["fields"])
            if sid in pins:
                self.assertIsInstance(pins[sid], dict)
            revision = self.check_review(row, pins.get(sid))
            link = f"{row['canonical_url']}/tree/{revision}"
            self.assertIn(link, self.notice)
            expected.add(link)
        lines = [line for line in self.audit if f"](../skills/{skill}/SKILL.md)" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn(decision["practice"], lines[0])
        self.assertEqual(set(re.findall(r"\((https://github\.com/[^)]+)\)", lines[0])), expected)

    def test_registry(self):
        self.assertEqual(self.decisions.keys(), read("graph.json").keys())
        for sid, row in self.rows.items():
            with self.subTest(source=sid):
                self.check_source(row)
        for skill, decision in self.decisions.items():
            with self.subTest(skill=skill):
                self.check_decision(skill, decision)
        prompts = read("registry/prompt-sources.json")
        self.assertEqual(prompts["use"], "reference_only")
        self.assertTrue(self.rows.keys().isdisjoint(prompts["sources"]))

    def test_duplicate_json_keys_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "duplicate registry key"):
            json.loads('{"pins":{"repo":"old","repo":"new"}}', object_pairs_hook=unique_object)

    def test_bad_source_evidence(self):
        row = self.rows["heygen-com-hyperframes"]
        files = row["audited_files"]
        for key, value in (
            ("attribution_required", False), ("license", "Unverified"), ("review_revision", "0" * 40),
            ("license_evidence", row["license_evidence"].replace("/LICENSE", "/README.md")),
            ("monitored_paths", [*files, "../LICENSE"]),
            ("audited_files", {k: v for k, v in files.items() if k != "LICENSE"}),
            ("audited_files", {"LICENSE": files["LICENSE"]}),
            ("access_date", "2000-01-01"), ("review_extended_utc", "2000-01-01"),
        ):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                self.check_source({**row, key: value})

    def test_limited_license_and_paper_versions(self):
        row = self.rows["anthropics-skills"]
        files = {**row["audited_files"], "skills/other/SKILL.md": "a" * 64}
        with self.assertRaises(AssertionError):
            self.check_source({**row, "audited_files": files, "monitored_paths": list(files)})
        paper = self.rows["memgpt-operating-system"]
        with self.assertRaises(AssertionError):
            self.check_source({**paper, "license_evidence": paper["canonical_url"]})

    def test_wrong_scope_or_orphan_pin(self):
        skill = "vea-video-motion"
        decision = self.decisions[skill]
        sid = "heygen-com-hyperframes"
        pin = decision["pins"][sid]
        files = pin["audited_files"]
        for source in ("remotion-dev-skills", "remotion-dev-remotion", sid):
            with self.subTest(source=source), self.assertRaises(AssertionError):
                self.check_decision(skill, {**decision, "sources": [*decision["sources"], source]})
        for overrides in (
            {"unlisted": pin}, {sid: None},
            {sid: {**pin, "license_evidence": self.rows[sid]["license_evidence"]}},
            {sid: {**pin, "audited_files": {**files, "LICENSE": "f" * 64}}},
            {sid: {**pin, "audited_files": {**files, "/tmp/foreign": "f" * 64}}},
        ):
            with self.subTest(pins=overrides.keys()), self.assertRaises(AssertionError):
                self.check_decision(skill, {**decision, "pins": {**decision["pins"], **overrides}})
