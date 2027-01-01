"""Check release channel selection before any publishing job can run."""

import tempfile
import unittest
from pathlib import Path

from release import release_targets


class ReleaseTargets(unittest.TestCase):
    def test_legacy_tags_keep_the_full_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / "notes.md"
            self.assertEqual(release_targets(notes), "all")
            notes.write_text("# Release notes\n", encoding="utf-8")
            self.assertEqual(release_targets(notes), "all")

    def test_explicit_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / "notes.md"
            for choice in ("github", "all"):
                notes.write_text(f"<!-- release-targets: {choice} -->\n# Release\n", encoding="utf-8")
                self.assertEqual(release_targets(notes), choice)

    def test_bad_scope_stops_publication(self):
        marker = "<!-- release-targets: github -->\n"
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / "notes.md"
            for text in ("# Release\n" + marker, marker * 2, marker.replace("github", "git")):
                notes.write_text(text, encoding="utf-8")
                with self.subTest(text=text), self.assertRaises(SystemExit):
                    release_targets(notes)


if __name__ == "__main__":
    unittest.main()
