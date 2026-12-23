"""Public technical pointers are separate from sources adapted into VEA skills."""
from datetime import date, datetime
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROJECTS = """remotion-dev/remotion motion-canvas/motion-canvas motiondivision/motion
franciscop/ola juliangarnier/anime ManimCommunity/manim jeremyckahn/shifty
jonobr1/two.js airbnb/lottie-web CreateJS/TweenJS lume/lume mattdesl/gifenc
konvajs/konva blender/blender""".split()


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


class AnimationReferenceCatalog(unittest.TestCase):
    def test_registry_counts_match_rows(self):
        register = read("registry/sources.json")
        rows, counts = register["sources"], register["counts"]
        self.assertEqual(counts["total"], len(rows))
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        self.assertEqual(len({r["canonical_url"].casefold() for r in rows}), len(rows))
        self.assertEqual(counts["skill_repos"], sum(r["kind"] == "skill_repo" for r in rows))
        self.assertEqual(counts["methods"], sum(r["kind"] != "skill_repo" for r in rows))
        for status in {r["rights_status"] for r in rows}:
            self.assertEqual(counts[status], sum(r["rights_status"] == status for r in rows))

    def test_pinned_pointers_are_not_adaptations(self):
        rows = {r["canonical_url"]: r for r in read("registry/sources.json")["sources"]}
        adapted = {sid for d in read("registry/adaptations.json").values() for sid in d["sources"]}
        guide = (ROOT / "docs/animation-references.md").read_text(encoding="utf-8")
        graph = read("graph.json")
        for slug in PROJECTS:
            with self.subTest(slug=slug):
                url = "https://github.com/" + slug
                row = rows[url]
                self.assertEqual(row["rights_status"], "permitted_reference_only")
                self.assertEqual(row["kind"], "method_library")
                self.assertNotIn(row["id"], adapted)
                self.assertEqual(row["author"], slug.split("/")[0])
                skills = set(row["fields"]) - {"resource-catalog"}
                self.assertTrue(skills and skills <= graph.keys())
                sha = row["revision"]
                self.assertRegex(sha, r"^[0-9a-f]{40}$")
                self.assertEqual(sha, row["review_revision"])
                self.assertIn(f"[{slug}]({url}/tree/{sha})", guide)
                self.assertLessEqual(datetime.fromisoformat(row["review_commit_date"].replace("Z", "+00:00")).date(),
                                     date.fromisoformat(row["access_date"]))
                self.assertEqual(set(row["monitored_paths"]), set(row["audited_files"]))
                self.assertIn("readme.md", {p.lower() for p in row["monitored_paths"]})
                prefix = f"{url}/blob/{sha}/"
                self.assertTrue(row["license_evidence"].startswith(prefix))
                self.assertIn(row["license_evidence"][len(prefix):], row["audited_files"])
                for digest in row["audited_files"].values():
                    self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertNotEqual(rows["https://github.com/remotion-dev/skills"]["id"],
                            rows["https://github.com/remotion-dev/remotion"]["id"])
