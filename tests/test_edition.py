from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from clipping_v2.edition import choose, near_duplicate, publish, window


DAY = date(2026, 12, 10)
NOW = datetime(2026, 12, 10, 11, 15, tzinfo=timezone.utc)


def report():
    return {
        "schema_version": 1,
        "checked_at": "2026-12-10T11:14:00Z",
        "sources": [
            {
                "source_id": "ebc-politica", "status": "ok",
                "items": [{
                    "title": "Notícia & destaque",
                    "url": "https://agenciabrasil.ebc.com.br/politica/a",
                    "published_at": "2026-12-10T10:00:00Z",
                }],
            },
            {
                "source_id": "ebc-economia", "status": "not_modified",
                "cached_items": [{
                    "title": "Decisão econômica",
                    "url": "https://agenciabrasil.ebc.com.br/economia/a",
                    "published_at": "2026-12-10T10:01:00Z",
                }],
            },
            {"source_id": "ebc-saude", "status": "access_restricted"},
        ],
    }


class Edition(unittest.TestCase):
    def test_monday_holiday_and_cutoff(self):
        self.assertEqual(window(date(2026, 12, 14))[0].isoformat(), "2026-12-11T11:00:00+00:00")
        self.assertEqual(window(date(2026, 12, 28))[0].isoformat(), "2026-12-24T11:00:00+00:00")
        self.assertEqual(window(date(2026, 1, 2))[0].isoformat(), "2025-12-31T11:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "Dia sem"):
            window(date(2026, 12, 25))

    def test_partial_coverage_and_cached_items(self):
        edition = choose(report(), DAY, NOW)
        self.assertEqual(edition["sections_without_items"], ["N5"])
        self.assertEqual(len(edition["items"]), 2)
        self.assertEqual(edition["items"][0]["source_id"], "ebc-economia")

    def test_old_or_unverified_items_are_excluded(self):
        doc = report()
        doc["sources"][0]["items"][0]["published_at"] = "2026-12-10T11:00:01Z"
        with self.assertRaisesRegex(ValueError, "Cobertura insuficiente"):
            choose(doc, DAY, NOW)
        doc["sources"] = []
        with self.assertRaisesRegex(ValueError, "Cobertura insuficiente"):
            choose(doc, DAY, NOW)
        doc["checked_at"] = "2026-12-10T09:00:00Z"
        with self.assertRaisesRegex(ValueError, "janela de frescor"):
            choose(doc, DAY, NOW)

    def test_numeric_and_entity_guards(self):
        base = {"module": "N3", "published_at": "2026-12-10T10:00:00Z", "url": "https://example.org/a"}
        title = "Banco Central mantém a taxa de juros em 15% nesta quarta-feira"
        left = {**base, "title": title}
        right = {**base, "url": "https://example.org/b", "title": title + "."}
        self.assertTrue(near_duplicate(left, right))
        self.assertFalse(near_duplicate(left, {**right, "title": title.replace("15%", "16%")}))
        self.assertFalse(near_duplicate(left, {**right, "title": title.replace("Banco Central", "Federal Reserve")}))

    def test_early_failure_retry_and_rollback_preserve_site(self):
        def data(day):
            return {**choose(report(), DAY, NOW), "date": day.isoformat(), "indicator": {"status": "unavailable"}}

        following = date(2026, 12, 11)
        next_run = datetime(2026, 12, 11, 11, 15, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            with self.assertRaisesRegex(ValueError, "anterior"):
                publish(site, data(DAY), DAY, NOW.replace(minute=14))
            result = publish(site, data(DAY), DAY, NOW)
            self.assertFalse(result["late"])
            baseline = (site / "index.html").read_bytes()
            self.assertIn(b"Not\xc3\xadcia &amp; destaque", baseline)
            self.assertEqual(result, publish(site, data(DAY), DAY, NOW.replace(minute=25)))
            with patch("clipping_v2.edition.atomic_write", side_effect=OSError("falha de disco")):
                with self.assertRaises(OSError):
                    publish(site, data(following), following, next_run)
            self.assertEqual((site / "index.html").read_bytes(), baseline)
            publish(site, data(following), following, next_run)
            with self.assertRaisesRegex(ValueError, "mais recente"):
                publish(site, data(DAY), DAY, next_run)
            self.assertEqual(publish(site, None, DAY, next_run, rollback=True), result)
            self.assertEqual((site / "index.html").read_bytes(), baseline)
