from datetime import datetime, timezone
from email.message import Message
from io import BytesIO
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from clipping_v2.collection import collect, parse_feed


NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
URL = "https://example.org/feed"
DATE = "2026-12-10T11:30:00Z"
ITEM = f"<item><title>A</title><link>https://example.org/a</link><pubDate>{DATE}</pubDate></item>"
RSS = f"<rss version='2.0'><channel>{ITEM}</channel></rss>".encode()


class Response(BytesIO):
    def __init__(self, body=RSS, mime="application/rss+xml"):
        super().__init__(body)
        self.headers = Message()
        self.headers["Content-Type"] = mime
        self.headers["ETag"] = '"v1"'
        self.headers["Last-Modified"] = "Thu, 10 Dec 2026 11:30:00 GMT"


class Collection(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.state = Path(scratch.name) / "feeds.sqlite"

    def run_collection(self, sources=None):
        if sources is None:
            sources = [("fixture", "N1", "Fixture", URL, "feed", "approved")]
        return collect(self.state, sources, NOW, 5, 1)["sources"][0]

    def test_atom_alternate_and_updated_only(self):
        body = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>A</title><link rel="self" href="{URL}"/>
          <link rel="alternate" href="https://example.org/a"/>
          <updated>{DATE}</updated></entry></feed>""".encode()
        items, rejected = parse_feed(body, NOW)
        self.assertEqual(rejected, {})
        self.assertEqual(items[0]["url"], "https://example.org/a")
        self.assertIsNone(items[0]["published_at"])
        self.assertEqual(items[0]["updated_at"], "2026-12-10T11:30:00+00:00")

    def test_rdf_date_and_rejected_rss_entries(self):
        body = f"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
         {ITEM.replace('pubDate', 'dc:date')}</rdf:RDF>""".encode()
        self.assertEqual(len(parse_feed(body, NOW)[0]), 1)
        no_zone = ITEM.replace(DATE, DATE.rstrip("Z")).replace("/a", "/b")
        rss = f"<rss><channel>{ITEM}{ITEM}{no_zone}</channel></rss>".encode()
        items, rejected = parse_feed(rss, NOW)
        self.assertEqual(len(items), 1)
        self.assertEqual(rejected, {"duplicate_url": 1, "invalid_date": 1})

    @patch("clipping_v2.collection.build_opener")
    def test_conditional_requests(self, build):
        opener = build.return_value
        opener.open.return_value = Response()
        first = self.run_collection()
        self.assertEqual((first["status"], first["new_count"]), ("ok", 1))
        opener.open.side_effect = HTTPError(URL, 304, "", Message(), BytesIO())
        second = self.run_collection()
        sent = dict(opener.open.call_args.args[0].header_items())
        self.assertEqual(sent["If-none-match"], '"v1"')
        self.assertIn("If-modified-since", sent)
        self.assertEqual((second["status"], second["cached_count"], second["new_count"]), ("not_modified", 1, 0))
        self.assertNotIn("items", second)

    @patch("clipping_v2.collection.build_opener")
    def test_errors_and_deferred_requests(self, build):
        opener = build.return_value
        cases = [
            (403, None, "access_restricted", "skipped"),
            (404, None, "endpoint_unavailable", "skipped"),
            (302, None, "redirect_requires_review", "skipped"),
            (429, "60", "transient_http_error", "deferred"),
            (503, "Thu, 10 Dec 2026 12:01:00 GMT", "transient_http_error", "deferred"),
        ]
        for code, retry, expected, second in cases:
            with self.subTest(code=code):
                self.state = self.state.with_name(f"feeds-{code}.sqlite")
                headers = Message()
                if retry:
                    headers["Retry-After"] = retry
                opener.open.side_effect = HTTPError(URL, code, "", headers, BytesIO())
                actual = self.run_collection()
                self.assertEqual(actual["status"], expected)
                if retry:
                    self.assertEqual(actual["retry_at"], "2026-12-10T12:01:00+00:00")
                calls = opener.open.call_count
                self.assertEqual(self.run_collection()["status"], second)
                self.assertEqual(opener.open.call_count, calls)

    @patch("clipping_v2.collection.build_opener")
    def test_invalid_payload_and_timeout(self, build):
        opener = build.return_value
        for body, mime, expected in [
            (b"<rss><channel>", "application/rss+xml", "invalid_xml"),
            (b"<!DOCTYPE rss><rss/>", "application/rss+xml", "invalid_xml"),
            (b"<html/>", "text/html", "invalid_content_type"),
            (b"x" * 2_000_001, "application/rss+xml", "response_too_large"),
        ]:
            opener.open.return_value = Response(body, mime)
            self.assertEqual(self.run_collection()["status"], expected)
        opener.open.side_effect = socket.timeout()
        self.assertEqual(self.run_collection()["status"], "timeout")
        self.assertEqual(self.run_collection()["status"], "deferred")

    @patch("clipping_v2.collection.build_opener")
    def test_pending_source_and_legacy_database_are_safe(self, build):
        skipped = self.run_collection([("fixture", "N1", "Fixture", URL, "feed", "pending_review")])
        self.assertEqual(skipped["status"], "skipped")
        self.state = self.state.with_name("legacy.sqlite")
        with sqlite3.connect(self.state) as db:
            db.execute("CREATE TABLE news(id TEXT)")
        before = self.state.read_bytes()
        with self.assertRaisesRegex(ValueError, "banco separado"):
            self.run_collection()
        self.assertEqual(self.state.read_bytes(), before)
        build.assert_not_called()
