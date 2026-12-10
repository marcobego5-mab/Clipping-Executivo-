import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from clipping_v2.__main__ import ROOT, catalog


REPO = ROOT.parent


class Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Path(scratch.name) / "audited.sqlite"
        with cls.fixture.open("wb") as out:
            subprocess.run(
                ["git", "show", "8ec81668d5f7482d534db35c7e6fbb8276ddce73:news.sqlite"],
                cwd=REPO, stdout=out, check=True, timeout=15,
            )

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name)
        self.state = self.path / "state.sqlite"
        self.legacy = self.fixture

    def cli(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, "-m", "clipping_v2", *map(str, args), "--state", str(self.state)],
            cwd=REPO, text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result.stdout if success else result.stderr

    def migrate(self):
        return self.cli("import-legacy", "--legacy", self.legacy)

    def replay(self, snapshot, cutoff):
        return self.cli("replay", "--snapshot", snapshot, "--as-of", cutoff)

    def test_catalog_matches_legacy_configuration(self):
        from coletor import SOURCES

        entries = catalog(ROOT / "sources.json")
        self.assertEqual(len(entries), 46)
        self.assertEqual({row[1:4] for row in entries if row[4] == "feed"}, set(SOURCES))
        self.assertEqual({row[5] for row in entries}, {"pending_review"})

    def test_snapshot_replay_and_idempotency(self):
        before = hashlib.sha256(self.legacy.read_bytes()).hexdigest()
        first = self.migrate()
        snapshot = json.loads(first)["snapshot_id"]
        replay = self.replay(snapshot, "2026-12-10T08:26:01Z")
        self.assertEqual(self.migrate(), first)
        self.assertEqual(self.replay(snapshot, "2026-12-10T05:26:01-03:00"), replay)
        data = json.loads(replay)
        self.assertEqual((data["row_count"], data["published_count"], data["indexed_count"]), (5637, 4968, 669))
        self.assertEqual(len({row["article_id"] for row in data["articles"]}), 5637)
        self.assertTrue(all((row["published_at"] is None) != (row["indexed_at"] is None) for row in data["articles"]))
        self.assertTrue(all(row["source_id"] == "gdelt-health" for row in data["articles"] if row["indexed_at"]))
        self.assertEqual(
            json.loads(self.replay(snapshot, "2026-11-10T00:00:00Z"))["articles"], []
        )
        with sqlite3.connect(self.state) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone(), (5637,))
            self.assertEqual(db.execute("SELECT count(*) FROM snapshot").fetchone(), (1,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(hashlib.sha256(self.legacy.read_bytes()).hexdigest(), before)

    def test_rejects_legacy_as_destination(self):
        self.state = self.legacy
        error = self.cli("import-legacy", "--legacy", self.legacy, success=False)
        self.assertIn("arquivo separado", error)

    def test_invalid_input_preserves_previous_snapshot(self):
        snapshot = json.loads(self.migrate())["snapshot_id"]
        first = self.replay(snapshot, "2026-12-10T08:26:01Z")
        self.legacy = self.path / "invalid.sqlite"
        with sqlite3.connect(self.legacy) as db:
            db.execute("CREATE TABLE news (module, source, title, url, date, date_kind)")
            db.execute(
                "INSERT INTO news VALUES (?, ?, ?, ?, ?, ?)",
                ("N1", "Fixture", "Notícia", "https://example.org/1", "2026-12-09", "published"),
            )
        error = self.cli("import-legacy", "--legacy", self.legacy, success=False)
        self.assertIn("sem fuso", error)
        self.assertEqual(self.replay(snapshot, "2026-12-10T08:26:01Z"), first)


    def test_constraint_failure_rolls_back_partial_import(self):
        snapshot = json.loads(self.migrate())["snapshot_id"]
        self.legacy = self.path / "duplicates.sqlite"
        with sqlite3.connect(self.legacy) as db:
            db.execute("CREATE TABLE news (module, source, title, url, date, date_kind)")
            db.executemany(
                "INSERT INTO news VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("N1", "Fixture", title, "https://example.org/1", "2026-12-09T00:00:00Z", "published")
                    for title in ("Primeira", "Segunda")
                ],
            )
        self.assertIn("UNIQUE constraint failed", self.cli("import-legacy", "--legacy", self.legacy, success=False))
        with sqlite3.connect(self.state) as db:
            self.assertEqual(db.execute("SELECT id FROM snapshot").fetchall(), [(snapshot,)])
            self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone(), (5637,))
            self.assertEqual(db.execute("SELECT count(*) FROM article").fetchone(), (5637,))


if __name__ == "__main__":
    unittest.main()
