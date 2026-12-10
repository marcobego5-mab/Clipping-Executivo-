"""Comandos locais para importar e reprocessar snapshots do protótipo."""

import argparse
import hashlib
import json
import os
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from .collection import collect


ROOT = Path(__file__).resolve().parent
MODULES = {"E", *(f"N{i}" for i in range(1, 8))}
CATALOG_FIELDS = ("id", "module", "name", "url", "kind", "status")


def timestamp(value):
    date = datetime.fromisoformat(value)
    if date.utcoffset() is None:
        raise ValueError(f"Data sem fuso horário: {value}")
    return date.astimezone(timezone.utc).isoformat()


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def catalog(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["schema_version"] != 1:
        raise ValueError("Versão do catálogo incompatível")
    entries = []
    for source in data["sources"]:
        row = tuple(source[key] for key in CATALOG_FIELDS)
        key, module, name, url, kind, status = row
        parsed = urlsplit(url)
        if (
            not key or not name or module not in MODULES
            or parsed.scheme not in {"https", "http"} or not parsed.hostname
            or kind not in {"feed", "discovery"}
            or status not in {"pending_review", "approved", "disabled"}
        ):
            raise ValueError(f"Entrada inválida no catálogo: {key}")
        entries.append(row)
    if not entries or len({r[0] for r in entries}) != len(entries) or len({r[2] for r in entries}) != len(entries):
        raise ValueError("Catálogo vazio ou com IDs/nomes duplicados")
    return sorted(entries)


def read_legacy(path):
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        return db.execute(
            "SELECT module, source, title, url, date, date_kind FROM news ORDER BY url"
        ).fetchall()


def import_snapshot(legacy, state, source_catalog):
    if state.resolve() in {legacy.resolve(), source_catalog.resolve()}:
        raise ValueError("O destino deve ser um arquivo separado")
    if state.exists() and any(os.path.samefile(state, p) for p in (legacy, source_catalog)):
        raise ValueError("O destino deve ser um arquivo separado")
    sources = catalog(source_catalog)
    rows = read_legacy(legacy)
    snapshot_id = digest((1, sources, rows))
    source_ids = {name: key for key, _, name, _, kind, _ in sources if kind == "feed"}
    discovery_id = next((key for key, _, _, _, kind, _ in sources if kind == "discovery"), None)
    # O catálogo legado contém um único mecanismo de descoberta.
    if sum(row[4] == "discovery" for row in sources) > 1:
        raise ValueError("O importador legado aceita apenas uma fonte de descoberta")

    articles = []
    observations = []
    for module, name, title, url, date, kind in rows:
        if module not in MODULES or kind not in {"published", "indexed"} or not all((name, title, url)):
            raise ValueError(f"Linha inválida no legado: {url}")
        article_id = digest(url)
        normalized = timestamp(date)
        articles.append((article_id, url))
        observations.append((
            snapshot_id, article_id,
            discovery_id if kind == "indexed" else source_ids.get(name),
            name, module, title, date,
            normalized if kind == "published" else None,
            normalized if kind == "indexed" else None,
        ))

    with closing(sqlite3.connect(state)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                    raise ValueError("O destino contém um banco que não pertence ao Clipping 2.0")
                # execute() mantém migração e importação na mesma transação.
                for statement in (ROOT / "schema.sql").read_text(encoding="utf-8").split(";"):
                    if statement.strip():
                        db.execute(statement)
                db.execute("PRAGMA user_version = 1")
            elif version != 1:
                raise ValueError(f"Versão do banco incompatível: {version}")
            inserted = db.execute(
                "INSERT INTO snapshot VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
                (snapshot_id, len(rows)),
            ).rowcount
            if inserted:
                db.executemany(
                    "INSERT INTO source VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ((snapshot_id, *source) for source in sources),
                )
                db.executemany("INSERT INTO article VALUES (?, ?) ON CONFLICT(id) DO NOTHING", articles)
                db.executemany("INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", observations)
    return {"snapshot_id": snapshot_id, "row_count": len(rows)}


def replay(state, snapshot_id, as_of):
    cutoff = timestamp(as_of)
    cutoff_date = datetime.fromisoformat(cutoff)
    uri = state.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Versão do banco incompatível")
        snapshot = db.execute("SELECT row_count FROM snapshot WHERE id = ?", (snapshot_id,)).fetchone()
        if snapshot is None:
            raise ValueError(f"Snapshot inexistente: {snapshot_id}")
        rows = db.execute(
            """SELECT article_id, url, module, source_id, source_label, title,
                      legacy_date, published_at, indexed_at
            FROM observation JOIN article ON article.id = article_id
            WHERE snapshot_id = ?
            ORDER BY url""",
            (snapshot_id,),
        )
        articles = [
            dict(row) for row in rows
            if datetime.fromisoformat(row["published_at"] or row["indexed_at"])
            <= cutoff_date
        ]
    published = sum(row["published_at"] is not None for row in articles)
    return {
        "schema_version": 1,
        "snapshot_id": snapshot_id,
        "as_of": cutoff,
        "row_count": snapshot["row_count"],
        "published_count": published,
        "indexed_count": len(articles) - published,
        "articles": articles,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    migration = commands.add_parser("import-legacy")
    migration.add_argument("--legacy", type=Path, required=True)
    migration.add_argument("--state", type=Path, required=True)
    migration.add_argument("--catalog", type=Path, default=ROOT / "sources.json")
    playback = commands.add_parser("replay")
    playback.add_argument("--state", type=Path, required=True)
    playback.add_argument("--snapshot", required=True)
    playback.add_argument("--as-of", required=True, help="Data ISO 8601 com fuso horário")
    collection = commands.add_parser("collect")
    collection.add_argument("--state", type=Path, required=True)
    collection.add_argument("--catalog", type=Path, default=ROOT / "sources.json")
    collection.add_argument("--budget", type=int, default=60)
    collection.add_argument("--timeout", type=int, default=8)
    args = parser.parse_args()
    try:
        if args.command == "import-legacy":
            result = import_snapshot(args.legacy, args.state, args.catalog)
        elif args.command == "replay":
            result = replay(args.state, args.snapshot, args.as_of)
        else:
            if not 1 <= args.budget <= 480 or not 1 <= args.timeout <= 30:
                raise ValueError("Use orçamento de 1 a 480 s e timeout de 1 a 30 s")
            result = collect(
                args.state, catalog(args.catalog), datetime.now(timezone.utc),
                args.budget, args.timeout,
            )
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Erro: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command == "collect" and not result["verified_sources"]:
        parser.exit(1)


if __name__ == "__main__":
    main()
