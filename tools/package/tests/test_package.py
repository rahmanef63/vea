"""Unit tests for VEA packaging, validation, clean install, rollback, and ops."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.package.bundler import (  # noqa: E402
    ChecksumError,
    PackagingError,
    build_package,
    verify_package_checksum,
)
from tools.package.installer import (  # noqa: E402
    InstallError,
    PathTraversalError,
    compare_versions,
    install_package,
    rollback_install,
    verify_clean_install,
)
from tools.package.validator import (  # noqa: E402
    FrontmatterError,
    SkillValidationError,
    parse_frontmatter,
    validate_skill_dir,
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snapshot_tree(root: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            result[path.relative_to(root).as_posix()] = path.read_bytes()
    return result


def make_skill(
    base: Path,
    name: str = "memory",
    version: str = "0.1.0-experimental.1",
    *,
    body: str | None = None,
    references: dict[str, str] | None = None,
    extra_frontmatter: dict[str, str] | None = None,
    overrides: dict[str, str | None] | None = None,
    extra_files: dict[str, str] | None = None,
    raw_skill_md: str | None = None,
) -> Path:
    skill_dir = base / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    if raw_skill_md is not None:
        (skill_dir / "SKILL.md").write_text(raw_skill_md, encoding="utf-8")
        return skill_dir

    fields: dict[str, str | None] = {
        "name": name,
        "description": "Synthetic memory skill used only for packaging tests.",
    }
    if extra_frontmatter:
        fields.update(extra_frontmatter)
    if overrides:
        for key, value in overrides.items():
            if value is None:
                fields.pop(key, None)
            else:
                fields[key] = value

    lines = ["---"]
    for key, value in fields.items():
        if value is None:
            continue
        lines.append(f"{key}: {value}")
    lines.extend(
        [
            "metadata:",
            f'  version: "{version}"',
            '  owner: "vea-tests"',
            "---",
        ]
    )
    if body is None:
        body = (
            f"# Memory Skill {version}\n\n"
            "Read [techniques](references/techniques.md) before writing memory.\n"
        )
    (skill_dir / "SKILL.md").write_text("\n".join(lines) + "\n" + body, encoding="utf-8")

    refs = (
        references
        if references is not None
        else {"references/techniques.md": f"Techniques {version}\n"}
    )
    for rel, content in refs.items():
        target = skill_dir.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    for rel, content in (extra_files or {}).items():
        target = skill_dir.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return skill_dir


class FrontmatterParserTests(unittest.TestCase):
    def test_parses_scalars_quotes_comments_and_metadata(self) -> None:
        text = (
            "---\n"
            "# comment\n"
            "name: memory\n"
            'description: "Quoted: description \\"with escapes\\""\n'
            "license: 'MIT'\n"
            "compatibility: needs python3\n"
            "allowed-tools: Read Write\n"
            "metadata:\n"
            "  version: \"0.1.0-experimental.1\"\n"
            "  owner: 'vea tests'\n"
            "  note: plain value # trailing comment\n"
            "---\n"
            "Body link [x](references/a.md)\n"
        )
        fm, body = parse_frontmatter(text)
        self.assertEqual(fm["name"], "memory")
        self.assertEqual(fm["description"], 'Quoted: description "with escapes"')
        self.assertEqual(fm["license"], "MIT")
        self.assertEqual(fm["allowed-tools"], "Read Write")
        self.assertEqual(
            fm["metadata"],
            {
                "version": "0.1.0-experimental.1",
                "owner": "vea tests",
                "note": "plain value",
            },
        )
        self.assertIn("references/a.md", body)

    def test_missing_closing_delimiter_raises(self) -> None:
        with self.assertRaises(FrontmatterError):
            parse_frontmatter("---\nname: memory\n")

    def test_missing_opening_delimiter_raises(self) -> None:
        with self.assertRaises(FrontmatterError):
            parse_frontmatter("# No frontmatter\n")

    def test_deeper_nesting_raises(self) -> None:
        with self.assertRaises(FrontmatterError):
            parse_frontmatter(
                "---\nname: memory\nmetadata:\n  key:\n    nested: value\n---\nbody\n"
            )


class ValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_valid_skill_passes(self) -> None:
        skill = make_skill(self.tmp)
        report = validate_skill_dir(skill)
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["skill_name"], "memory")
        self.assertEqual(report["line_count"], 10)
        self.assertGreater(report["estimated_tokens"], 0)
        self.assertEqual(
            report["frontmatter"]["metadata"]["version"], "0.1.0-experimental.1"
        )

    def test_missing_skill_md_fails(self) -> None:
        empty = self.tmp / "memory"
        empty.mkdir()
        report = validate_skill_dir(empty)
        self.assertFalse(report["valid"])
        self.assertTrue(any("SKILL.md" in e for e in report["errors"]))

    def test_no_frontmatter_fails(self) -> None:
        skill = make_skill(self.tmp, raw_skill_md="# Just markdown\n")
        report = validate_skill_dir(skill)
        self.assertFalse(report["valid"])
        self.assertTrue(any("frontmatter" in e.lower() for e in report["errors"]))

    def test_missing_description_fails(self) -> None:
        skill = make_skill(self.tmp, overrides={"description": None})
        report = validate_skill_dir(skill)
        self.assertFalse(report["valid"])
        self.assertTrue(any("description" in e for e in report["errors"]))

    def test_bad_name_patterns_fail(self) -> None:
        uppercase = make_skill(self.tmp / "u", name="Memory")
        report = validate_skill_dir(uppercase)
        self.assertFalse(report["valid"])
        self.assertTrue(any("does not match regex" in e for e in report["errors"]))

        double_hyphen = make_skill(self.tmp / "d", name="mem--ory")
        report2 = validate_skill_dir(double_hyphen)
        self.assertFalse(report2["valid"])
        self.assertTrue(any("does not match regex" in e for e in report2["errors"]))

    def test_folder_name_mismatch_fails(self) -> None:
        skill = make_skill(self.tmp / "folder", name="memory")
        renamed = skill.rename(skill.parent / "other")
        report = validate_skill_dir(renamed)
        self.assertFalse(report["valid"])
        self.assertTrue(any("parent directory" in e for e in report["errors"]))

    def test_unknown_frontmatter_field_fails(self) -> None:
        skill = make_skill(self.tmp, extra_frontmatter={"author": "someone"})
        report = validate_skill_dir(skill)
        self.assertFalse(report["valid"])
        self.assertTrue(any("not allowed" in e for e in report["errors"]))

    def test_long_compatibility_and_non_string_metadata_fail(self) -> None:
        skill = make_skill(
            self.tmp / "long",
            overrides={"compatibility": "x" * 501},
        )
        report = validate_skill_dir(skill)
        self.assertFalse(report["valid"])
        self.assertTrue(any("compatibility" in e for e in report["errors"]))

        bad_meta = make_skill(
            self.tmp / "meta",
            overrides={
                "name": "memory",
                "description": "Synthetic skill",
            },
            raw_skill_md=(
                "---\n"
                "name: memory\n"
                "description: Synthetic skill\n"
                "metadata:\n"
                "  version: 1\n"
                "---\n"
                "# Body\n"
            ),
        )
        report2 = validate_skill_dir(bad_meta)
        self.assertFalse(report2["valid"])
        self.assertTrue(any("must be a string" in e for e in report2["errors"]))

    def test_forbidden_files_fail(self) -> None:
        for label, rel in (
            ("env", ".env"),
            ("envfile", ".env.local"),
            ("lock", "vea.lock.json"),
            ("rejected", "rejected-ideas.md"),
            ("git", ".git/config"),
            ("pycache", "__pycache__/x.pyc"),
        ):
            with self.subTest(label):
                skill = make_skill(self.tmp / label)
                target = skill / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("forbidden\n", encoding="utf-8")
                report = validate_skill_dir(skill)
                self.assertFalse(report["valid"])
                self.assertTrue(any("Forbidden" in e for e in report["errors"]))

    def test_broken_and_escaping_reference_links_fail(self) -> None:
        broken = make_skill(
            self.tmp / "broken",
            body="See [missing](references/missing.md).\n",
        )
        report = validate_skill_dir(broken)
        self.assertFalse(report["valid"])
        self.assertTrue(any("missing file" in e for e in report["errors"]))

        escaping = make_skill(
            self.tmp / "escape",
            body="See [outside](../outside.md).\n",
        )
        report2 = validate_skill_dir(escaping)
        self.assertFalse(report2["valid"])
        self.assertTrue(any("escapes" in e for e in report2["errors"]))

        absolute = make_skill(
            self.tmp / "absolute",
            body="See [abs](/etc/passwd).\n",
        )
        report3 = validate_skill_dir(absolute)
        self.assertFalse(report3["valid"])
        self.assertTrue(any("absolute" in e for e in report3["errors"]))

        too_deep = make_skill(
            self.tmp / "deep",
            references={"references/sub/deep.md": "deep\n"},
            body="See [deep](references/sub/deep.md).\n",
        )
        report4 = validate_skill_dir(too_deep)
        self.assertFalse(report4["valid"])
        self.assertTrue(any("one level deep" in e for e in report4["errors"]))

    def test_over_500_lines_fails(self) -> None:
        body = "".join(f"Line {i}\n" for i in range(520))
        skill = make_skill(self.tmp, body=body)
        report = validate_skill_dir(skill)
        self.assertFalse(report["valid"])
        self.assertTrue(any("maximum allowed is 500" in e for e in report["errors"]))

    def test_token_estimate_warning_but_valid(self) -> None:
        body = "x" * 21000 + "\n"
        skill = make_skill(self.tmp, body=body)
        report = validate_skill_dir(skill)
        self.assertTrue(report["valid"], report["errors"])
        self.assertTrue(any("tokens" in w for w in report["warnings"]))


class BundlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_deterministic_package_checksum_and_manifest(self) -> None:
        skill = make_skill(self.tmp / "src")
        # Extra top-level file is warned about and not packaged.
        (skill / "notes.txt").write_text("not packaged\n", encoding="utf-8")

        dist1 = self.tmp / "dist1"
        first = build_package(skill, "0.1.0-experimental.1", "experimental", dist_dir=dist1)
        second = build_package(skill, "0.1.0-experimental.1", "experimental", dist_dir=dist1)
        self.assertEqual(first["package_sha256"], second["package_sha256"])

        dist2 = self.tmp / "dist2"
        third = build_package(skill, "0.1.0-experimental.1", "experimental", dist_dir=dist2)
        self.assertEqual(first["package_sha256"], third["package_sha256"])
        self.assertEqual(
            Path(first["package_path"]).read_bytes(),
            Path(third["package_path"]).read_bytes(),
        )

        archive = Path(first["package_path"])
        checksum_path = Path(first["checksum_path"])
        manifest_path = Path(first["manifest_path"])
        self.assertTrue(archive.name == "memory-0.1.0-experimental.1.tar.gz")
        self.assertTrue(checksum_path.name == archive.name + ".sha256")
        self.assertTrue(manifest_path.name == "memory-0.1.0-experimental.1.manifest.json")

        checksum_text = checksum_path.read_text(encoding="utf-8")
        self.assertEqual(
            checksum_text, f"{first['package_sha256']}  {archive.name}\n"
        )
        self.assertEqual(
            verify_package_checksum(archive), first["package_sha256"]
        )

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["skill_name"], "memory")
        self.assertEqual(manifest["version"], "0.1.0-experimental.1")
        self.assertEqual(manifest["channel"], "experimental")
        self.assertIs(manifest["published"], False)
        self.assertEqual(manifest["package_sha256"], first["package_sha256"])
        self.assertTrue(manifest["spec_validation"]["passed"])
        paths = [entry["path"] for entry in manifest["files"]]
        self.assertEqual(paths, ["SKILL.md", "references/techniques.md"])
        for entry in manifest["files"]:
            file_bytes = (skill / entry["path"]).read_bytes()
            self.assertEqual(entry["sha256"], sha256_bytes(file_bytes))
            self.assertEqual(entry["size"], len(file_bytes))

        with tarfile.open(archive, "r:gz") as tar:
            names = tar.getnames()
            self.assertEqual(names, ["SKILL.md", "references/techniques.md"])
            for member in tar.getmembers():
                self.assertEqual(member.mtime, 0)
                self.assertEqual(member.uid, 0)
                self.assertEqual(member.gid, 0)
                self.assertEqual(member.mode, 0o644)
            # gzip header mtime must be zero for deterministic output.
            raw = archive.read_bytes()
            self.assertEqual(raw[4:8], b"\x00\x00\x00\x00")

    def test_bundler_refuses_invalid_skill(self) -> None:
        skill = make_skill(self.tmp)
        (skill / ".env").write_text("SECRET=not-real\n", encoding="utf-8")
        with self.assertRaises(SkillValidationError):
            build_package(skill, "0.1.0-experimental.1", dist_dir=self.tmp / "dist")
        self.assertFalse((self.tmp / "dist" / "memory-0.1.0-experimental.1.tar.gz").exists())

    def test_bundler_rejects_bad_channel_and_published(self) -> None:
        skill = make_skill(self.tmp)
        with self.assertRaises(PackagingError):
            build_package(skill, "0.1.0-experimental.1", channel="nightly", dist_dir=self.tmp / "dist")
        with self.assertRaises(PackagingError):
            build_package(
                skill, "0.1.0-experimental.1", published=True, dist_dir=self.tmp / "dist"
            )


class InstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.src = self.tmp / "src"
        self.v1_skill = make_skill(self.src / "v1", version="0.1.0-experimental.1")
        self.pkg1 = build_package(
            self.v1_skill,
            "0.1.0-experimental.1",
            "experimental",
            dist_dir=self.tmp / "dist",
        )
        self.v2_skill = make_skill(
            self.src / "v2",
            version="0.1.0-experimental.2",
            references={"references/techniques.md": "Techniques v2 with new guidance\n"},
            body=(
                "# Memory Skill v2\n\n"
                "Read [techniques](references/techniques.md) and apply v2 rules.\n"
            ),
        )
        self.pkg2 = build_package(
            self.v2_skill,
            "0.1.0-experimental.2",
            "experimental",
            dist_dir=self.tmp / "dist",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_verify_clean_install(self) -> None:
        report = verify_clean_install(
            self.pkg1["package_path"], expected_channel="experimental"
        )
        self.assertTrue(report["ok"], report)
        self.assertTrue(report["clean_temporary_install"])
        self.assertTrue(report["temporary_directory_removed"])
        self.assertEqual(report["repo_only_files_found"], [])
        self.assertEqual(report["missing_expected_files"], [])
        self.assertEqual(report["forbidden_files_found"], [])
        self.assertTrue(report["checksums_verified"])
        self.assertTrue(report["validation"]["valid"])
        self.assertEqual(
            report["installed_files"], ["SKILL.md", "references/techniques.md"]
        )
        self.assertTrue(report["install_state_valid"])
        self.assertEqual(
            report["install_state"]["skills"]["memory"]["current_version"],
            "0.1.0-experimental.1",
        )

    def test_bundled_license_and_notice_packaged_and_installed(self) -> None:
        skill = make_skill(self.src / "with-notices", version="0.1.0-experimental.3")
        (skill / "LICENSE").write_text("MIT License\nCopyright (c) 2026 Rahmanef\n", encoding="utf-8")
        (skill / "NOTICE").write_text("NOTICE: https://github.com/rahmanef63/vea\n", encoding="utf-8")
        val = validate_skill_dir(skill)
        self.assertTrue(val["valid"], val)
        self.assertEqual(val["warnings"], [])
        pkg = build_package(skill, "0.1.0-experimental.3", "experimental", dist_dir=self.tmp / "dist")
        report = verify_clean_install(pkg["package_path"], expected_channel="experimental")
        self.assertTrue(report["ok"], report)
        self.assertEqual(
            report["installed_files"],
            ["LICENSE", "NOTICE", "SKILL.md", "references/techniques.md"],
        )
        self.assertTrue(report["install_state_valid"])
        self.assertEqual(
            report["install_state"]["skills"]["memory"]["current_version"],
            "0.1.0-experimental.3",
        )

    def test_install_upgrade_rollback_roundtrip(self) -> None:
        target = self.tmp / "target"
        first = install_package(
            self.pkg1["package_path"],
            target,
            verify_checksum=True,
            expected_channel="experimental",
        )
        self.assertTrue(first["ok"])
        self.assertIsNone(first["previous_version"])
        self.assertIsNone(first["backup_dir"])
        installed = Path(first["installed_path"])
        v1_snapshot = snapshot_tree(installed)
        self.assertEqual(
            v1_snapshot,
            snapshot_tree(self.v1_skill),
        )

        second = install_package(
            self.pkg2["package_path"],
            target,
            verify_checksum=True,
            expected_channel="experimental",
        )
        self.assertTrue(second["ok"])
        self.assertEqual(second["previous_version"], "0.1.0-experimental.1")
        backup_dir = Path(second["backup_dir"])
        self.assertTrue(backup_dir.is_dir())
        self.assertEqual(
            backup_dir.parent, target / ".vea-backups" / "memory"
        )
        self.assertTrue(backup_dir.name.startswith("0.1.0-experimental.1-"))
        self.assertEqual(snapshot_tree(backup_dir), v1_snapshot)
        self.assertEqual(
            snapshot_tree(installed),
            snapshot_tree(self.v2_skill),
        )
        state = json.loads((target / ".vea-install-state.json").read_text(encoding="utf-8"))
        rec = state["skills"]["memory"]
        self.assertEqual(rec["current_version"], "0.1.0-experimental.2")
        self.assertEqual(len(rec["backups"]), 1)
        self.assertEqual(len(rec["history"]), 2)

        with self.assertRaises(InstallError):
            install_package(self.pkg2["package_path"], target)
        with self.assertRaises(InstallError):
            install_package(self.pkg1["package_path"], target)

        rollback = rollback_install(target, "memory")
        self.assertTrue(rollback["ok"])
        self.assertEqual(rollback["restored_version"], "0.1.0-experimental.1")
        self.assertEqual(rollback["rolled_back_from"], "0.1.0-experimental.2")
        self.assertEqual(rollback["files_verified"], 2)
        self.assertTrue(rollback["manifest_verified"])
        self.assertTrue(rollback["validation"]["valid"])
        self.assertEqual(snapshot_tree(installed), v1_snapshot)

        state_after = json.loads(
            (target / ".vea-install-state.json").read_text(encoding="utf-8")
        )
        rec_after = state_after["skills"]["memory"]
        self.assertEqual(rec_after["current_version"], "0.1.0-experimental.1")
        self.assertEqual(rec_after["backups"], [])
        self.assertEqual(
            [h["action"] for h in rec_after["history"]],
            ["install", "install", "rollback"],
        )
        with self.assertRaises(InstallError):
            rollback_install(target, "memory")

    def test_reinstall_same_version_requires_flag_and_preserves_backup(self) -> None:
        target = self.tmp / "target"
        install_package(self.pkg1["package_path"], target)
        with self.assertRaises(InstallError):
            install_package(self.pkg1["package_path"], target)
        reinstalled = install_package(
            self.pkg1["package_path"], target, allow_reinstall=True
        )
        self.assertTrue(reinstalled["reinstalled"])
        self.assertIsNotNone(reinstalled["backup_dir"])
        self.assertTrue(Path(reinstalled["backup_dir"]).is_dir())
        rollback = rollback_install(target)
        self.assertTrue(rollback["ok"])
        self.assertEqual(rollback["restored_version"], "0.1.0-experimental.1")

    def test_tampered_archive_and_checksum_are_rejected(self) -> None:
        tampered_dir = self.tmp / "tampered"
        tampered_dir.mkdir()
        archive = Path(self.pkg1["package_path"])
        copy_archive = tampered_dir / archive.name
        original = archive.read_bytes()
        copy_archive.write_bytes(original[:-1] + bytes([original[-1] ^ 0xFF]))
        copy_checksum = tampered_dir / (archive.name + ".sha256")
        copy_checksum.write_text(
            Path(self.pkg1["checksum_path"]).read_text(encoding="utf-8"), encoding="utf-8"
        )
        copy_manifest = tampered_dir / Path(self.pkg1["manifest_path"]).name
        copy_manifest.write_text(
            Path(self.pkg1["manifest_path"]).read_text(encoding="utf-8"), encoding="utf-8"
        )
        with self.assertRaises(ChecksumError):
            install_package(copy_archive, self.tmp / "target")

        # Also reject a tampered tar when the sidecar is updated but manifest hash isn't.
        copy_checksum.write_text(
            f"{sha256_bytes(copy_archive.read_bytes())}  {copy_archive.name}\n",
            encoding="utf-8",
        )
        with self.assertRaises(ChecksumError):
            install_package(copy_archive, self.tmp / "target")

        # Tampered checksum sidecar itself is rejected.
        copy_checksum.write_text("0" * 64 + f"  {copy_archive.name}\n", encoding="utf-8")
        with self.assertRaises(ChecksumError):
            verify_package_checksum(copy_archive, copy_checksum)

    def test_missing_checksum_rejected_when_required(self) -> None:
        lone = self.tmp / "lone"
        lone.mkdir()
        archive = Path(self.pkg1["package_path"])
        copy_archive = lone / archive.name
        copy_archive.write_bytes(archive.read_bytes())
        copy_manifest = lone / Path(self.pkg1["manifest_path"]).name
        copy_manifest.write_text(
            Path(self.pkg1["manifest_path"]).read_text(encoding="utf-8"), encoding="utf-8"
        )
        with self.assertRaises(ChecksumError):
            install_package(copy_archive, self.tmp / "target", verify_checksum=True)

    def test_expected_channel_mismatch_rejected(self) -> None:
        with self.assertRaises(InstallError):
            install_package(
                self.pkg1["package_path"], self.tmp / "target", expected_channel="stable"
            )

    def _write_malicious_package(self, member_name: str) -> tuple[Path, Path]:
        evil_dir = self.tmp / f"evil-{abs(hash(member_name))}"
        evil_dir.mkdir(parents=True, exist_ok=True)
        archive = evil_dir / "memory-0.1.0-experimental.1.tar.gz"
        skill_bytes = (self.v1_skill / "SKILL.md").read_bytes()
        with tarfile.open(archive, "w:gz") as tar:
            for rel, data in (
                ("SKILL.md", skill_bytes),
                (member_name, b"escaped\n"),
            ):
                info = tarfile.TarInfo(name=rel)
                info.size = len(data)
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(data))
        digest = sha256_bytes(archive.read_bytes())
        checksum = evil_dir / (archive.name + ".sha256")
        checksum.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
        manifest = json.loads(
            Path(self.pkg1["manifest_path"]).read_text(encoding="utf-8")
        )
        manifest["package_sha256"] = digest
        manifest["files"] = [
            {
                "path": "SKILL.md",
                "size": len(skill_bytes),
                "sha256": sha256_bytes(skill_bytes),
            }
        ]
        manifest_path = evil_dir / "memory-0.1.0-experimental.1.manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return archive, checksum

    def test_path_traversal_tar_member_rejected(self) -> None:
        escape_target = self.tmp / "escape.txt"
        archive, _ = self._write_malicious_package("../escape.txt")
        target = self.tmp / "traversal-target"
        with self.assertRaises(PathTraversalError):
            install_package(archive, target)
        self.assertFalse(escape_target.exists())
        self.assertFalse((target / "escape.txt").exists())

    def test_absolute_path_tar_member_rejected(self) -> None:
        absolute_member = str(self.tmp / "absolute-escape.txt")
        archive, _ = self._write_malicious_package(absolute_member)
        target = self.tmp / "abs-target"
        with self.assertRaises(PathTraversalError):
            install_package(archive, target)
        self.assertFalse(Path(absolute_member).exists())

    def test_version_compare(self) -> None:
        self.assertEqual(compare_versions("0.1.0-experimental.1", "0.1.0-experimental.1"), 0)
        self.assertLess(
            compare_versions("0.1.0-experimental.1", "0.1.0-experimental.2"), 0
        )
        self.assertGreater(
            compare_versions("0.1.0", "0.1.0-experimental.9"), 0
        )

    def test_experimental_upgrade_rollback_preserves_dist_and_stable_channel(self) -> None:
        exp_dist = self.tmp / "delivery-dist"
        pkg1 = build_package(
            self.v1_skill,
            "0.1.0-experimental.1",
            "experimental",
            dist_dir=exp_dist,
        )
        pkg1_paths = [
            Path(pkg1["package_path"]),
            Path(pkg1["checksum_path"]),
            Path(pkg1["manifest_path"]),
        ]
        pkg1_before = {path.name: path.read_bytes() for path in pkg1_paths}

        pkg2 = build_package(
            self.v2_skill,
            "0.1.0-experimental.2",
            "experimental",
            dist_dir=exp_dist,
        )
        self.assertEqual(
            {path.name: path.read_bytes() for path in pkg1_paths}, pkg1_before
        )
        self.assertEqual(verify_package_checksum(pkg1["package_path"]), pkg1["package_sha256"])
        pkg2_paths = [
            Path(pkg2["package_path"]),
            Path(pkg2["checksum_path"]),
            Path(pkg2["manifest_path"]),
        ]
        pkg2_before = {path.name: path.read_bytes() for path in pkg2_paths}

        stable_skill = make_skill(
            self.tmp / "stable-src",
            version="0.1.0",
            references={"references/techniques.md": "Stable channel baseline\n"},
        )
        stable_dist = self.tmp / "stable-dist"
        stable_pkg = build_package(
            stable_skill,
            "0.1.0",
            "stable",
            dist_dir=stable_dist,
        )
        stable_dist_snapshot = snapshot_tree(stable_dist)
        stable_target = self.tmp / "stable-target"
        stable_installed = install_package(
            stable_pkg["package_path"],
            stable_target,
            verify_checksum=True,
            expected_channel="stable",
        )
        self.assertTrue(stable_installed["ok"])
        self.assertEqual(stable_installed["channel"], "stable")
        stable_snapshot_before = snapshot_tree(stable_target)
        stable_state_before = (stable_target / ".vea-install-state.json").read_bytes()

        exp_target = self.tmp / "exp-target"
        first = install_package(
            pkg1["package_path"],
            exp_target,
            expected_channel="experimental",
        )
        self.assertTrue(first["ok"])
        installed_path = Path(first["installed_path"])
        v1_snapshot = snapshot_tree(installed_path)

        second = install_package(
            pkg2["package_path"],
            exp_target,
            expected_channel="experimental",
        )
        self.assertTrue(second["ok"])
        self.assertEqual(second["previous_version"], "0.1.0-experimental.1")
        self.assertEqual(
            snapshot_tree(installed_path), snapshot_tree(self.v2_skill)
        )
        self.assertEqual(
            {path.name: path.read_bytes() for path in pkg1_paths}, pkg1_before
        )

        rollback = rollback_install(exp_target, "memory")
        self.assertTrue(rollback["ok"])
        self.assertEqual(rollback["restored_version"], "0.1.0-experimental.1")
        self.assertEqual(rollback["rolled_back_from"], "0.1.0-experimental.2")
        self.assertEqual(rollback["files_verified"], 2)
        self.assertEqual(snapshot_tree(installed_path), v1_snapshot)

        # Prior dist artifacts and the new v2 artifacts remain untouched.
        self.assertEqual(
            {path.name: path.read_bytes() for path in pkg1_paths}, pkg1_before
        )
        self.assertEqual(
            {path.name: path.read_bytes() for path in pkg2_paths}, pkg2_before
        )
        self.assertEqual(
            verify_package_checksum(pkg1["package_path"]), pkg1["package_sha256"]
        )
        self.assertEqual(
            verify_package_checksum(pkg2["package_path"]), pkg2["package_sha256"]
        )

        # Experimental upgrade/rollback never modifies the stable channel.
        self.assertEqual(snapshot_tree(stable_target), stable_snapshot_before)
        self.assertEqual(
            (stable_target / ".vea-install-state.json").read_bytes(),
            stable_state_before,
        )
        self.assertEqual(snapshot_tree(stable_dist), stable_dist_snapshot)
        stable_state = json.loads(
            (stable_target / ".vea-install-state.json").read_text(encoding="utf-8")
        )
        stable_record = stable_state["skills"]["memory"]
        self.assertEqual(stable_record["current_version"], "0.1.0")
        self.assertEqual(stable_record["channel"], "stable")
        self.assertEqual(stable_record["backups"], [])

        exp_state = json.loads(
            (exp_target / ".vea-install-state.json").read_text(encoding="utf-8")
        )
        exp_record = exp_state["skills"]["memory"]
        self.assertEqual(exp_record["current_version"], "0.1.0-experimental.1")
        self.assertEqual(exp_record["channel"], "experimental")


class OpsTests(unittest.TestCase):
    def test_ops_files_exist_disabled_and_placeholder_safe(self) -> None:
        ops = REPO_ROOT / "ops"
        expected_files = [
            ops / "weekly-runbook.md",
            ops / "systemd" / "vea-weekly.service.disabled",
            ops / "systemd" / "vea-weekly.timer.disabled",
            ops / "cron" / "vea-weekly.cron.disabled",
        ]
        for path in expected_files:
            with self.subTest(path.name):
                self.assertTrue(path.is_file(), f"missing ops file: {path}")
                text = path.read_text(encoding="utf-8")
                self.assertIn("Asia/Jakarta", text)
                self.assertIn("07:00", text)
                self.assertNotIn("/home/", text)
                self.assertIn("{{VEA_REPO_ROOT}}", text)
        for path in (
            ops / "systemd" / "vea-weekly.service.disabled",
            ops / "systemd" / "vea-weekly.timer.disabled",
            ops / "cron" / "vea-weekly.cron.disabled",
        ):
            self.assertTrue(path.name.endswith(".disabled"))
            self.assertIn("DISABLED", path.read_text(encoding="utf-8"))

        service = (ops / "systemd" / "vea-weekly.service.disabled").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "{{VEA_REPO_ROOT}}/bin/vea weekly --state-dir {{VEA_STATE_DIR}}", service
        )
        self.assertIn("flock -n", service)
        self.assertIn(">>", service)

        timer = (ops / "systemd" / "vea-weekly.timer.disabled").read_text(
            encoding="utf-8"
        )
        self.assertIn("OnCalendar=Mon *-*-* 07:00:00 Asia/Jakarta", timer)
        self.assertIn("Persistent=true", timer)

        cron = (ops / "cron" / "vea-weekly.cron.disabled").read_text(encoding="utf-8")
        self.assertIn("# CRON_TZ=Asia/Jakarta", cron)
        self.assertIn("0 7 * * 1", cron)
        self.assertIn("flock -n", cron)
        self.assertIn("catch-up", cron.lower())

        runbook = (ops / "weekly-runbook.md").read_text(encoding="utf-8")
        for needle in (
            "./bin/vea weekly",
            "--dry-run",
            ".vea-state/reports/weekly-YYYY-MM-DD.md",
            "weekly-YYYY-MM-DD-prompt.md",
            "Packaging",
            "Clean Install",
            "Rollback",
            "explicit authorization",
        ):
            self.assertIn(needle, runbook)

    def test_no_hardcoded_home_paths_anywhere_in_ops(self) -> None:
        ops = REPO_ROOT / "ops"
        for path in ops.rglob("*"):
            if path.is_file():
                self.assertNotIn("/home/", path.read_text(encoding="utf-8"), str(path))

    def test_cycle2_delivery_markdown_deliverables_exist_and_sanitized(self) -> None:
        ops = REPO_ROOT / "ops"
        deliverables = [
            ops / "weekly-runbook.md",
            ops / "publication-checklist.md",
            ops / "attribution-inventory.md",
            ops / "pr-draft-local.md",
        ]
        for path in deliverables:
            with self.subTest(path.name):
                self.assertTrue(path.is_file(), f"missing ops deliverable: {path}")
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.strip(), f"empty ops deliverable: {path}")
                self.assertNotIn("/home/", text)
                self.assertNotIn("/Users/", text)
                self.assertNotRegex(text, r"(?i)[A-Za-z]:\\Users\\")

        secret_patterns = [
            r"gh[pousr]_[A-Za-z0-9]{20,}",
            r"github_pat_[A-Za-z0-9_]{20,}",
            r"sk-[A-Za-z0-9]{20,}",
            r"AKIA[0-9A-Z]{16}",
            r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----",
            r"(?i)(?:api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}",
            r"(?i)authorization\s*:\s*bearer\s+\S+",
            r"(?i)bearer\s+[A-Za-z0-9_\-\.]{20,}",
        ]
        for path in ops.rglob("*"):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for pattern in secret_patterns:
                with self.subTest(path=str(path.relative_to(ops)), pattern=pattern):
                    self.assertIsNone(
                        re.search(pattern, text),
                        f"secret-like pattern {pattern!r} found in {path}",
                    )

    def test_publication_checklist_has_required_gates_and_authorization_commands(self) -> None:
        checklist = (REPO_ROOT / "ops" / "publication-checklist.md").read_text(
            encoding="utf-8"
        )
        lowered = checklist.lower()
        for needle in (
            "LICENSE-NOTICE.md",
            "rahmanef/vea",
            "rahman@local.invalid",
            "rahmanef63",
            "official-manef",
            "hr-careers",
            "refs/t3/",
            ".vea-state/",
            "dist/",
            "2 completed calibration cycles",
            "INACTIVE / DO NOT RUN WITHOUT AUTHORIZATION",
            "systemctl --user enable --now vea-weekly.timer",
            "systemctl --user disable --now vea-weekly.timer",
            "crontab ~/vea-crontab.backup",
            "Persistent=true",
            "Asia/Jakarta",
            "07:00",
        ):
            with self.subTest(needle):
                self.assertIn(needle, checklist)
        self.assertIn("zero critical failures", lowered)

    def test_attribution_inventory_covers_all_lock_sources_and_blocked_sources(self) -> None:
        lock = json.loads(
            (REPO_ROOT / "registry" / "locks" / "memory.lock.json").read_text(
                encoding="utf-8"
            )
        )
        sources_doc = json.loads(
            (REPO_ROOT / "registry" / "sources.json").read_text(encoding="utf-8")
        )
        inventory = (REPO_ROOT / "ops" / "attribution-inventory.md").read_text(
            encoding="utf-8"
        )
        referenced_ids = sorted(
            {
                notice["source_id"]
                for notice in lock.get("attribution_notices", [])
            }
        )
        self.assertEqual(len(referenced_ids), 14)
        for source_id in referenced_ids:
            with self.subTest(source=source_id):
                self.assertIn(source_id, inventory)

        blocked = [
            source
            for source in sources_doc["sources"]
            if source["rights_status"].startswith("blocked")
        ]
        self.assertEqual(len(blocked), 6)
        for status in ("blocked_unclear_rights", "blocked_restrictive"):
            self.assertIn(status, inventory)
        for source in blocked:
            with self.subTest(blocked=source["id"]):
                self.assertIn(source["id"], inventory)
                self.assertIn(source["canonical_url"], inventory)

        for needle in (
            "RecallLoom — Copyright 2026 RecallLoom contributors",
            "BSD-3-Clause",
            "CC BY 4.0",
            "permitted_reference_only",
            "Apache-2.0",
            "MIT",
        ):
            self.assertIn(needle, inventory)

    def test_pr_draft_is_local_sanitized_and_has_rollback_and_evidence_link(self) -> None:
        draft = (REPO_ROOT / "ops" / "pr-draft-local.md").read_text(encoding="utf-8")
        for needle in (
            "feat/vea-memory",
            "main",
            "docs/evidence-report.md",
            "LOCAL DRAFT ONLY",
            "Rollback",
            "rollback",
            "DO NOT PUSH",
        ):
            self.assertIn(needle, draft)
        self.assertNotIn("/home/", draft)
        self.assertNotRegex(draft, r"eval-live-[A-Za-z0-9_-]+\.json")

    def test_scheduler_examples_remain_disabled_with_isolated_monday_schedule(self) -> None:
        systemd_dir = REPO_ROOT / "ops" / "systemd"
        cron_dir = REPO_ROOT / "ops" / "cron"
        systemd_files = sorted(p.name for p in systemd_dir.iterdir() if p.is_file())
        cron_files = sorted(p.name for p in cron_dir.iterdir() if p.is_file())
        self.assertTrue(systemd_files)
        self.assertTrue(cron_files)
        for name in systemd_files + cron_files:
            with self.subTest(file=name):
                self.assertTrue(
                    name.endswith(".disabled"),
                    f"active scheduler file must not exist: {name}",
                )

        timer = (systemd_dir / "vea-weekly.timer.disabled").read_text(encoding="utf-8")
        self.assertIn("OnCalendar=Mon *-*-* 07:00:00 Asia/Jakarta", timer)
        self.assertIn("Persistent=true", timer)
        self.assertIn("DISABLED", timer)

        cron = (cron_dir / "vea-weekly.cron.disabled").read_text(encoding="utf-8")
        self.assertIn("# CRON_TZ=Asia/Jakarta", cron)
        self.assertIn("0 7 * * 1", cron)
        self.assertIn("flock -n", cron)
        self.assertIn("DISABLED", cron)

        cfg = json.loads(
            (REPO_ROOT / "registry" / "config.json").read_text(encoding="utf-8")
        )
        watch = cfg["watch"]
        self.assertIs(watch["schedule_active"], False)
        self.assertEqual(watch["timezone"], "Asia/Jakarta")
        self.assertEqual(watch["schedule_cron"], "0 7 * * 1")
        self.assertEqual(
            watch["schedule_systemd_oncalendar"], "Mon *-*-* 07:00:00 Asia/Jakarta"
        )


if __name__ == "__main__":
    unittest.main()
