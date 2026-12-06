"""The agents' handoff tool (tools/handoff.py): what it reads from the notes and what it refuses to let into a repository."""
import importlib.util
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
spec = importlib.util.spec_from_file_location("handoff", os.path.join(ROOT, "tools", "handoff.py"))
handoff = importlib.util.module_from_spec(spec)
spec.loader.exec_module(handoff)


class Entries(unittest.TestCase):
    def test_entry_header(self):
        self.assertEqual(handoff.parse_entry_header("## 2026-11-19 — claude — A title"), ("2026-11-19", "claude", "A title"))
        self.assertEqual(handoff.parse_entry_header("## not an entry"), (None, None, None))

    def test_status_file_has_what_the_tool_reads(self):
        updated, by = handoff.last_updated()
        self.assertTrue(updated and by in handoff.AGENTS)
        self.assertTrue(handoff.status_section("Next step"))


class Secrets(unittest.TestCase):
    def test_what_must_not_get_in(self):
        for line in ("echo 'hunter2hunter2' | sudo -S true", "password: Tr0ub4dor3", "ghp_" + "a" * 36, "-----BEGIN RSA PRIVATE KEY-----", "x " + "Ab1" * 12):
            self.assertTrue(handoff.scan_text("x.md", line), line)

    def test_what_may(self):
        for line in ("The password is never written down.", "commit 6318421fa0bd03fb4d2c1c4be6dd3e49cfe6f301", "password 1234 team-allow-secret"):
            self.assertFalse(handoff.scan_text("x.md", line), line)

    def test_notes_are_clean(self):
        notes = ["AGENTS.md", "CLAUDE.md"] + sorted("team/" + n for n in os.listdir(handoff.TEAM) if n.endswith(".md"))
        self.assertEqual(handoff.scan_secrets(notes), [])


if __name__ == "__main__":
    unittest.main()
