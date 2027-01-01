import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lorebridge.context import (compare_snapshots, digest, init_project,
                                render_markdown, snapshot, validate_snapshot,
                                verify_snapshot)


class ProjectContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "notes"
        self.root.mkdir()
        self.config = {"project": "Example project", "profiles": {
            "default": {"goals": ["goals.md"], "current": ["state.md"],
                        "decisions": ["decisions.md"]},
            "reviewer": {"goals": ["goals.md"], "evidence": ["evidence.md"]}}}
        self.write_config()
        for name, text in {"goals": "Deliver a tool.", "state": "Work in progress.",
                           "decisions": "Keep the public interface.",
                           "evidence": "Tests passed.",
                           "private": "PRIVATE_MARKER"}.items():
            (self.root / (name + ".md")).write_text(text, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def write_config(self):
        (self.root / "lorebridge.json").write_text(json.dumps(self.config), encoding="utf-8")

    def test_profile_isolation_and_determinism(self):
        first = snapshot(self.root)
        self.assertEqual(first, snapshot(self.root))
        self.assertEqual(first["schema"], 2)
        self.assertEqual(first["profile"], "default")
        reviewer = snapshot(self.root, "reviewer")
        self.assertEqual([x["path"] for x in reviewer["documents"]],
                         ["goals.md", "evidence.md"])
        self.assertNotIn("PRIVATE_MARKER", json.dumps(reviewer))
        self.assertNotIn("Work in progress", json.dumps(reviewer))
        with self.assertRaisesRegex(ValueError, "unknown profile"):
            snapshot(self.root, "nobody")
        with self.assertRaisesRegex(ValueError, "different project or profile"):
            compare_snapshots(first, reviewer)

    def test_conflict_report(self):
        old = snapshot(self.root)
        (self.root / "state.md").write_text("Changed.", encoding="utf-8")
        default = self.config["profiles"]["default"]
        default.pop("decisions")
        default["evidence"] = ["evidence.md"]
        default["next"] = default.pop("goals")
        self.write_config()
        current = snapshot(self.root)
        report = compare_snapshots(old, current)
        self.assertEqual(report["status"], "stale")
        self.assertEqual(report["changed"], ["state.md"])
        self.assertEqual(report["added"], ["evidence.md"])
        self.assertEqual(report["removed"], ["decisions.md"])
        self.assertEqual(report["reclassified"], ["goals.md"])
        self.assertNotIn("Changed.", json.dumps(report))
        with self.assertRaisesRegex(ValueError, "stale"):
            verify_snapshot(old, current)

    def test_reject_tampered_document_even_with_rehashed_package(self):
        package = snapshot(self.root)
        package["documents"][0]["text"] = "Changed maliciously"
        with self.assertRaisesRegex(ValueError, "handoff fingerprint"):
            validate_snapshot(package)
        package["version"] = digest({k: v for k, v in package.items() if k != "version"})
        with self.assertRaisesRegex(ValueError, "document fingerprint"):
            validate_snapshot(package)

    def test_path_safety(self):
        for path in ("../goals.md", "/goals.md", "C:\\goals.md",
                     "state.md:other", ".secret.md", "./state.md", "foo//goal.md",
                     "NUL.md", "COM1.md"):
            with self.subTest(path=path):
                self.config["profiles"]["default"]["goals"] = [path]
                self.write_config()
                with self.assertRaises(ValueError):
                    snapshot(self.root)

    def test_duplicates(self):
        self.config["profiles"]["default"]["next"] = ["goals.md"]
        self.write_config()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            snapshot(self.root)

    def test_link_rejected(self):
        outside = Path(self.temp.name) / "outside.md"
        outside.write_text("PRIVATE_MARKER", encoding="utf-8")
        try:
            (self.root / "linked.md").symlink_to(outside)
        except OSError:
            self.skipTest("symlinks unavailable on this host")
        self.config["profiles"]["default"]["goals"] = ["linked.md"]
        self.write_config()
        with self.assertRaises(ValueError):
            snapshot(self.root)

    def test_limits(self):
        (self.root / "state.md").write_bytes(b"x" * (128 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "size limit"):
            snapshot(self.root)

    def test_safe_render_and_unicode(self):
        (self.root / "state.md").write_text("Unicode ☀\n```\n# a document", encoding="utf-8")
        package = snapshot(self.root)
        result = render_markdown(package)
        self.assertIn("Unicode ☀", result)
        self.assertIn("````text", result)
        self.assertIn(package["version"], result)
        self.assertNotIn("PRIVATE_MARKER", result)

    def test_init_does_not_overwrite(self):
        destination = self.root / "new"
        init_project(destination, "New project")
        self.assertEqual(len(snapshot(destination)["documents"]), 8)
        with self.assertRaises(FileExistsError):
            init_project(destination, "Do not replace")
        self.assertEqual(snapshot(destination)["project"], "New project")

    def test_legacy_schema_and_hash_are_unchanged(self):
        (self.root / "lorebridge.json").write_text(json.dumps({
            "campaign": "Legacy", "allow": ["state.md"]}))
        content = {"schema": 1, "campaign": "Legacy", "documents": [{
            "path": "state.md", "text": "Work in progress.",
            "sha256": hashlib.sha256(b"Work in progress.").hexdigest()}]}
        self.assertEqual(snapshot(self.root), {"version": digest(content), **content})

    def test_cli_end_to_end(self):
        def cli(*args):
            return subprocess.run([sys.executable, "-m", "lorebridge", "--root",
                                   str(self.root), *args], capture_output=True)
        result = cli("handoff", "--profile", "reviewer")
        self.assertEqual(result.returncode, 0, result.stderr)
        artifact = self.root / "export.json"
        artifact.write_bytes(result.stdout)
        self.assertEqual(cli("check", str(artifact)).returncode, 0)
        self.assertIn(b"## Evidence", cli("render", str(artifact)).stdout)
        (self.root / "evidence.md").write_text("New test result.", encoding="utf-8")
        self.assertEqual(cli("check", str(artifact)).returncode, 2)
        self.assertEqual(json.loads(cli("diff", str(artifact)).stdout)["changed"],
                         ["evidence.md"])

    def test_cli_output_does_not_overwrite(self):
        def cli(*args):
            return subprocess.run([sys.executable, "-m", "lorebridge", "--root",
                                   str(self.root), *args], capture_output=True)
        packet = self.root / "handoff.json"
        rendered = self.root / "handoff.md"
        self.assertEqual(cli("handoff", "--output", str(packet)).returncode, 0)
        initial = packet.read_bytes()
        self.assertEqual(cli("handoff", "--output", str(packet)).returncode, 2)
        self.assertEqual(packet.read_bytes(), initial)
        self.assertEqual(cli("render", str(packet), "--output", str(rendered)).returncode, 0)
        initial = rendered.read_bytes()
        self.assertEqual(cli("render", str(packet), "--output", str(rendered)).returncode, 2)
        self.assertEqual(rendered.read_bytes(), initial)


if __name__ == "__main__":
    unittest.main()
