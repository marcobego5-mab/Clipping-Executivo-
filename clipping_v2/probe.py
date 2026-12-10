"""Verifica a edição efetivamente disponível por HTTP."""

import argparse
from datetime import date, datetime, timezone
import json
from urllib.parse import urljoin
from urllib.request import urlopen

from .edition import MARKER, validate_manifest


def probe(url, expected_date):
    expected = date.fromisoformat(expected_date)
    url = url.rstrip("/") + "/"
    with urlopen(url, timeout=8) as response:
        html = response.read(100_000).decode("utf-8")
    marker = MARKER.match(html)
    if not marker or marker[1] != expected_date:
        raise ValueError("A edição esperada não está disponível na página inicial")
    with urlopen(urljoin(url, f"editions/{expected_date}/manifest.json"), timeout=8) as response:
        manifest = json.loads(response.read(150_000))
    validate_manifest(manifest, expected)
    identifier = manifest["id"]
    if identifier != marker[2]:
        raise ValueError("Manifesto da edição não corresponde ao HTML")
    verified = datetime.now(timezone.utc)
    target = datetime.fromisoformat(manifest["target_at"])
    delay = (verified - target).total_seconds()
    early = datetime.fromisoformat(manifest["published_at"]) < target or delay < 0
    return {
        "date": expected_date, "id": identifier, "verified_at": verified.isoformat(),
        "seconds_from_target": round(delay, 3), "published_early": early,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("date")
    args = parser.parse_args()
    print(json.dumps(probe(args.url, args.date), ensure_ascii=False))
