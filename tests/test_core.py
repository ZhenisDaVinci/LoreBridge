import json
import tempfile
import unittest
from pathlib import Path
from lorebridge.__main__ import snapshot, verify_snapshot, roll, read_ledger

class LoreBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "state.md"
        self.state.write_text("A harbor.", encoding="utf-8")
        (self.root / "private.md").write_text("SECRET", encoding="utf-8")
        self.config = self.root / "lorebridge.json"
        self.config.write_text(json.dumps({"campaign":"test", "allow":["state.md"]}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def event(self, dc=12):
        return roll(self.root, "test-1", "Cross?", dc, 2, "yes", "no")

    def test_handoff_and_stale(self):
        old = snapshot(self.root)
        self.assertNotIn("SECRET", json.dumps(old))
        self.assertEqual(old["version"], verify_snapshot(old, snapshot(self.root)))
        self.state.write_text("A changed harbor.", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "stale"):
            verify_snapshot(old, snapshot(self.root))

    def test_tampered_handoff(self):
        old = snapshot(self.root)
        old["documents"][0]["text"] = "tampered"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            verify_snapshot(old, snapshot(self.root))

    def test_path_escape(self):
        self.config.write_text(json.dumps({"campaign":"test", "allow":["../private.md"]}))
        with self.assertRaises(ValueError):
            snapshot(self.root)

    def test_idempotence_and_conflict(self):
        first = self.event()
        self.assertEqual(first, self.event())
        self.assertEqual(len(read_ledger(self.root/"rolls.jsonl")), 2)
        with self.assertRaisesRegex(ValueError, "different plan"):
            self.event(dc=13)

    def test_tampered_ledger(self):
        self.event()
        path = self.root/"rolls.jsonl"
        rows = path.read_text().splitlines()
        record = json.loads(rows[1])
        record["total"] += 1
        path.write_text(rows[0] + "\n" + json.dumps(record) + "\n")
        with self.assertRaisesRegex(ValueError, "hash chain"):
            read_ledger(path)

    def test_interrupted_plan(self):
        self.event()
        path = self.root/"rolls.jsonl"
        path.write_text(path.read_text().splitlines()[0] + "\n")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.event()

if __name__ == "__main__":
    unittest.main()
