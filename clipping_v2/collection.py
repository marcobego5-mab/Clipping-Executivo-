"""Coleta de metadados RSS, Atom e RDF com estado HTTP por fonte."""

from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
import json
import re
import socket
import sqlite3
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET


MAX_BYTES = 2_000_000
MIME_TYPES = {
    "application/rss+xml", "application/atom+xml", "application/rdf+xml",
    "application/xml", "text/xml",
}
TRANSIENT_CODES = {408, 429, 500, 502, 503, 504}


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def parse_date(value):
    try:
        date = datetime.fromisoformat(value)
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
        except (ValueError, TypeError, IndexError, OverflowError):
            return None
    if date.utcoffset() is None:
        return None
    return date.astimezone(timezone.utc)


def public_article_url(value):
    try:
        parts = urlsplit(value)
        return bool(parts.scheme in {"http", "https"} and parts.hostname and parts.username is None)
    except ValueError:
        return False


def parse_feed(raw, now):
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)\b", raw.replace(b"\x00", b""), re.IGNORECASE):
        raise ValueError("Declaração XML externa ou personalizada")
    root = ET.fromstring(raw)
    local = root.tag.rsplit("}", 1)[-1]
    if local == "rss":
        entries = root.findall("{*}channel/{*}item")
    elif local == "feed":
        entries = root.findall("{*}entry")
    elif local == "RDF":
        entries = root.findall("{*}item")
    else:
        raise ValueError("Raiz incompatível com RSS, Atom ou RDF")

    def text(entry, *names):
        for name in names:
            field = entry.find(f"{{*}}{name}")
            if field is not None:
                value = "".join(field.itertext()).strip()
                if value:
                    return value
        return ""

    items = []
    rejected = Counter()
    seen = set()
    for entry in entries:
        title = text(entry, "title")
        if local == "feed":
            link = next((
                node.get("href", "") for node in entry.findall("{*}link")
                if node.get("rel", "alternate") == "alternate" and public_article_url(node.get("href", ""))
            ), "")
        else:
            link = text(entry, "link")
        published = text(entry, "pubDate", "published", "date")
        updated = text(entry, "updated")
        date = parse_date(published or updated)
        if not title:
            rejected["missing_title"] += 1
        elif not public_article_url(link):
            rejected["invalid_url"] += 1
        elif not date:
            rejected["invalid_date" if published or updated else "missing_date"] += 1
        elif date > now:
            rejected["future_date"] += 1
        elif link in seen:
            rejected["duplicate_url"] += 1
        else:
            seen.add(link)
            normalized_update = parse_date(updated) if updated else None
            items.append({
                "title": title,
                "url": link,
                "published_at": date.isoformat() if published else None,
                "updated_at": normalized_update.isoformat() if normalized_update else None,
            })
    return items, dict(rejected)


def retry_at(headers, now, failures):
    retry = headers.get("Retry-After", "").strip()
    if retry.isascii() and retry.isdigit() and len(retry) <= 10:
        return now + timedelta(seconds=int(retry))
    date = parse_date(retry) if retry else None
    if date is not None and date > now:
        return date
    return now + timedelta(minutes=min(120, 2 ** min(failures, 7)))


def fetch(url, previous, now, timeout, deadline):
    headers = {"User-Agent": "ClippingExecutivo/2.0", "Accept": ", ".join(sorted(MIME_TYPES))}
    if previous:
        for column, header in (("etag", "If-None-Match"), ("modified", "If-Modified-Since")):
            if previous[column]:
                headers[header] = previous[column]
    try:
        opener = build_opener(RejectRedirects())
        with opener.open(Request(url, headers=headers), timeout=timeout) as response:
            if response.headers.get_content_type() not in MIME_TYPES:
                return {"status": "invalid_content_type"}
            body = bytearray()
            while monotonic() < deadline:
                chunk = response.read1(min(65536, MAX_BYTES + 1 - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > MAX_BYTES:
                    return {"status": "response_too_large"}
            else:
                return {"status": "timeout"}
            try:
                items, rejected = parse_feed(bytes(body), now)
            except (ET.ParseError, ValueError, OverflowError):
                return {"status": "invalid_xml"}
            return {
                "status": "ok" if items else "empty",
                "items": items, "rejected": rejected,
                "etag": response.headers.get("ETag"),
                "modified": response.headers.get("Last-Modified"),
            }
    except HTTPError as error:
        with closing(error):
            code = error.code
            if code == 304 and previous and (previous["etag"] or previous["modified"]):
                return {"status": "not_modified", "http_status": code}
            if code in TRANSIENT_CODES:
                failures = (previous["failures"] if previous else 0) + 1
                return {
                    "status": "transient_http_error", "http_status": code,
                    "retry_at": retry_at(error.headers, now, failures).isoformat(),
                }
            if code in {401, 403, 451}:
                status = "access_restricted"
            elif code in {404, 410}:
                status = "endpoint_unavailable"
            elif 300 <= code < 400:
                status = "redirect_requires_review"
            else:
                status = "http_error"
            return {"status": status, "http_status": code}
    except (URLError, OSError, HTTPException) as error:
        reason = error.reason if isinstance(error, URLError) else error
        return {"status": "timeout" if isinstance(reason, socket.timeout) else "transport_error"}


def collect(state, sources, now, budget, timeout, host_delay=0):
    deadline = monotonic() + budget
    report = []
    with closing(sqlite3.connect(state)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute("BEGIN IMMEDIATE")
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
            if tables - {"feed_state"}:
                raise ValueError("Use um banco separado para o estado da coleta")
            db.execute("""CREATE TABLE IF NOT EXISTS feed_state (
                source_id TEXT, url TEXT, etag TEXT, modified TEXT, items TEXT NOT NULL,
                failures INTEGER NOT NULL, retry_at TEXT, status TEXT NOT NULL,
                revision INTEGER NOT NULL, PRIMARY KEY (source_id, url)
            )""")
        deferred_hosts = {}
        last_request = {}
        for saved in db.execute("SELECT url, retry_at FROM feed_state WHERE retry_at IS NOT NULL"):
            host = urlsplit(saved["url"]).hostname
            until = parse_date(saved["retry_at"])
            if until > deferred_hosts.get(host, now):
                deferred_hosts[host] = until
        for key, module, name, url, kind, status in sources:
            result = {"source_id": key, "module": module, "name": name}
            if status != "approved" or kind != "feed":
                report.append({**result, "status": "skipped", "reason": status if kind == "feed" else "unsupported_kind"})
                continue
            previous = db.execute(
                "SELECT * FROM feed_state WHERE source_id = ? AND url = ?", (key, url)
            ).fetchone()
            remaining = deadline - monotonic()
            if remaining <= 0:
                report.append({**result, "status": "budget_exhausted"})
                continue
            if previous and previous["status"] in {"access_restricted", "endpoint_unavailable", "redirect_requires_review"}:
                report.append({**result, "status": "skipped", "reason": previous["status"]})
                continue
            host = urlsplit(url).hostname
            until = deferred_hosts.get(host)
            if until:
                report.append({**result, "status": "deferred", "retry_at": until.isoformat()})
                continue

            delay = last_request.get(host, float("-inf")) + host_delay - monotonic()
            if delay >= remaining:
                report.append({**result, "status": "budget_exhausted"})
                continue
            if delay > 0:
                sleep(delay)
            last_request[host] = monotonic()
            outcome = fetch(url, previous, now, min(deadline - monotonic(), timeout), deadline)
            success = outcome["status"] in {"ok", "empty", "not_modified"}
            failures = 0 if success else (previous["failures"] if previous else 0) + 1
            if outcome["status"] in {"timeout", "transport_error"}:
                outcome["retry_at"] = retry_at({}, now, failures).isoformat()
            if outcome.get("retry_at"):
                deferred_hosts[host] = parse_date(outcome["retry_at"])
            cached = json.loads(previous["items"]) if previous else []
            items = outcome.get("items", cached)
            etag = outcome.pop("etag", previous["etag"] if previous else None)
            modified = outcome.pop("modified", previous["modified"] if previous else None)
            revision = previous["revision"] if previous else 0
            with db:
                updated = db.execute("""INSERT INTO feed_state VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_id, url) DO UPDATE SET
                        etag=excluded.etag, modified=excluded.modified, items=excluded.items,
                        failures=excluded.failures, retry_at=excluded.retry_at,
                        status=excluded.status, revision=excluded.revision
                    WHERE feed_state.revision = ?""",
                    (key, url, etag, modified, json.dumps(items, ensure_ascii=False),
                     failures, outcome.get("retry_at"), outcome["status"], revision + 1, revision),
                ).rowcount
            if updated:
                if outcome["status"] == "not_modified":
                    outcome["cached_items"] = cached
                cached_urls = {item["url"] for item in cached}
                report.append({
                    **result, **outcome, "cached_count": len(items),
                    "new_count": sum(item["url"] not in cached_urls for item in outcome.get("items", [])),
                })
            else:
                report.append({**result, "status": "concurrent_update"})
    checked = sum(row["status"] in {"ok", "empty", "not_modified"} for row in report)
    eligible = sum(row[4:] == ("feed", "approved") for row in sources)
    return {
        "schema_version": 1, "checked_at": now.isoformat(),
        "eligible_sources": eligible, "verified_sources": checked, "sources": report,
    }
