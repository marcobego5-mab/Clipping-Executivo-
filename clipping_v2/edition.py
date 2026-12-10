"""Curadoria de metadados e publicação atômica de edições estáticas."""

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from fcntl import LOCK_EX, flock
import hashlib
from html import escape, unescape
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import unicodedata
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

from .collection import RejectRedirects, parse_date, public_article_url


BRASILIA = ZoneInfo("America/Sao_Paulo")
CUTOFF = time(8)
TARGET = time(8, 15)
SECTIONS = {"N1": "Política", "N3": "Economia", "N5": "Saúde"}
SOURCES = {"ebc-politica": "N1", "ebc-economia": "N3", "ebc-saude": "N5"}
VERIFIED = {"ok", "empty", "not_modified"}
FEDERAL_HOLIDAYS = {(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)}
GOOD_FRIDAY = {2025: (4, 18), 2026: (4, 3), 2027: (3, 26)}
SERIES = "https://dadosabertos.bcb.gov.br/dataset/432-taxa-de-juros---meta-selic-definida-pelo-copom"
BCB = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados"
MARKER = re.compile(r'^<!doctype html>\n<!-- clipping:(\d{4}-\d{2}-\d{2}):([a-f0-9]{64}) -->')


def business_day(day):
    if day.year not in GOOD_FRIDAY:
        raise ValueError("Calendário de homologação disponível para 2026 e 2027")
    return day.weekday() < 5 and (day.month, day.day) not in FEDERAL_HOLIDAYS | {GOOD_FRIDAY[day.year]}


def window(day):
    if day.year < 2026 or not business_day(day):
        raise ValueError("Dia sem edição no calendário da homologação")
    previous = day - timedelta(days=1)
    while not business_day(previous):
        previous -= timedelta(days=1)
    return tuple(datetime.combine(d, CUTOFF, BRASILIA).astimezone(timezone.utc) for d in (previous, day))


def title_key(title):
    value = unicodedata.normalize("NFKD", unescape(title).casefold())
    value = "".join(letter for letter in value if not unicodedata.combining(letter))
    return " ".join(re.findall(r"\w+", value))


def near_duplicate(left, right):
    a = title_key(left["title"])
    b = title_key(right["title"])
    if left["url"] == right["url"]:
        return True
    if left["module"] != right["module"]:
        return False
    if abs((parse_date(left["published_at"]) - parse_date(right["published_at"])).total_seconds()) > 86400:
        return False
    # Valores, unidades textuais e entidades distintas ficam em grupos separados.
    tokens = r"\d+(?:[.,]\d+)*%?"
    if re.findall(tokens, left["title"]) != re.findall(tokens, right["title"]):
        return False
    entities = r"(?<!\w)(?:[A-ZÁ-Ú]{2,}|[A-ZÁ-Ú][a-zà-ú]+)(?!\w)"
    if set(re.findall(entities, left["title"])) != set(re.findall(entities, right["title"])):
        return False
    return bool(a and (a == b or (min(len(a), len(b)) >= 45 and SequenceMatcher(None, a, b).ratio() >= 0.94)))


def selic(cutoff, now):
    # A série contém o valor vigente por dia. Usar apenas dias civis completos.
    last = cutoff.astimezone(BRASILIA).date() - timedelta(days=1)
    query = urlencode({
        "formato": "json",
        "dataInicial": (last - timedelta(days=7)).strftime("%d/%m/%Y"),
        "dataFinal": last.strftime("%d/%m/%Y"),
    })
    url = f"{BCB}?{query}"
    try:
        request = Request(url, headers={"User-Agent": "ClippingExecutivo/2.0", "Accept": "application/json"})
        with build_opener(RejectRedirects()).open(request, timeout=8) as response:
            payload = response.read(16001)
            if len(payload) > 16000 or response.headers.get_content_type() != "application/json":
                raise ValueError("Resposta BCB fora do contrato")
        rows = json.loads(payload)
        observations = []
        for row in rows:
            period = datetime.strptime(row["data"], "%d/%m/%Y").date()
            value = Decimal(row["valor"])
            if last - timedelta(days=7) <= period <= last and value.is_finite() and 0 <= value <= 100:
                observations.append((period, value))
        period, value = max(observations)
        if sum(d == period for d, _ in observations) != 1:
            raise ValueError("Data duplicada na série SGS")
        return {
            "status": "ok", "label": "Meta Selic", "series": "BCB/SGS 432",
            "value": format(value, "f"), "unit": "% a.a.", "period": period.isoformat(),
            "retrieved_at": now.isoformat(), "revision": "não informada pela API",
            "source": SERIES, "request_url": url,
        }
    except (OSError, URLError, HTTPException, ValueError, KeyError, TypeError, InvalidOperation):
        return {"status": "unavailable", "series": "BCB/SGS 432", "source": SERIES, "request_url": url}


def choose(report, day, now):
    start, cutoff = window(day)
    checked_at = parse_date(report["checked_at"])
    if (
        report["schema_version"] != 1 or checked_at is None
        or not cutoff - timedelta(hours=1) <= checked_at <= now
        or now - checked_at > timedelta(hours=2)
    ):
        raise ValueError("Relatório inválido ou fora da janela de frescor")
    verified = set()
    candidates = []
    for source in report["sources"]:
        key = source["source_id"]
        if key not in SOURCES or source["status"] not in VERIFIED:
            continue
        verified.add(key)
        items = source.get("cached_items" if source["status"] == "not_modified" else "items", [])
        for item in items:
            published = parse_date(item["published_at"]) if item["published_at"] else None
            url = item["url"]
            if not published or not start < published <= cutoff or not public_article_url(url):
                continue
            if urlsplit(url).hostname != "agenciabrasil.ebc.com.br":
                continue
            title = " ".join(unescape(item["title"]).split())
            if title:
                candidates.append({
                    "title": title, "url": url, "published_at": published.isoformat(),
                    "source": "Agência Brasil", "source_id": key, "module": SOURCES[key],
                })
    selected = []
    counts = Counter()
    for item in sorted(candidates, key=lambda x: (x["published_at"], x["source_id"], x["url"]), reverse=True):
        if counts[item["module"]] < 4 and not any(near_duplicate(item, prior) for prior in selected):
            selected.append(item)
            counts[item["module"]] += 1
    if len(verified) < 2 or len(counts) < 2:
        raise ValueError("Cobertura insuficiente: são necessários dois feeds verificados e duas editorias com itens")
    return {
        "schema_version": 1, "date": day.isoformat(), "from": start.isoformat(),
        "cutoff": cutoff.isoformat(), "checked_at": checked_at.isoformat(),
        "target_at": datetime.combine(day, TARGET, BRASILIA).isoformat(),
        "verified_sources": sorted(verified), "items": selected,
        "sections_without_items": sorted(SECTIONS.keys() - counts.keys()),
        "qualification": "homologação",
    }


def render(data, *, archive=False):
    day = date.fromisoformat(data["date"])
    rows = []
    for key, label in SECTIONS.items():
        items = [
            f'<li><a href="{escape(x["url"])}">{escape(x["title"])}</a>'
            f'<small>{escape(x["source"])} · {parse_date(x["published_at"]).astimezone(BRASILIA):%d/%m %H:%M}</small></li>'
            for x in data["items"] if x["module"] == key
        ]
        body = "<ul>" + "".join(items) + "</ul>" if items else "<p>Sem itens verificados no recorte.</p>"
        rows.append(f"<section><h2>{label}</h2>{body}</section>")
    indicator = data["indicator"]
    if indicator["status"] == "ok":
        value = escape(indicator["value"].replace(".", ","))
        period = date.fromisoformat(indicator["period"])
        rows.append(f'<section><h2>Indicador</h2><p>Meta Selic: {value}% a.a. em {period:%d/%m/%Y}. '
                    f'<a href="{SERIES}">Banco Central · SGS 432</a></p></section>')
    else:
        rows.append("<section><h2>Indicador</h2><p>Meta Selic indisponível nesta edição.</p></section>")
    manifest_link = "manifest.json" if archive else f"editions/{day}/manifest.json"
    return f"""<!doctype html>
<!-- clipping:{day}:{data['id']} -->
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Clipping Executivo · {day:%d/%m/%Y}</title>
<style>
body{{background:#f7f6f0;color:#172722;font:1rem/1.55 system-ui;margin:0}}main{{max-width:48rem;margin:auto;padding:3rem 1.2rem}}
h1,h2{{font-family:Georgia,serif;line-height:1.1}}h1{{font-size:clamp(2.2rem,7vw,4rem);margin:.6rem 0}}h2{{font-size:1.65rem}}
section{{border-top:1px solid #bdc9c1;margin-top:1.6rem}}ul{{list-style:none;padding:0}}li{{margin:1rem 0}}a{{color:#155d46}}
small{{display:block;color:#475850}}footer{{margin-top:2rem}}
</style>
<main><header><small>Homologação · Horário de Brasília</small><h1>Clipping Executivo</h1>
<p>Edição de <time datetime="{day}">{day:%d/%m/%Y}</time> · corte editorial às 08h00</p></header>
{''.join(rows)}
<footer><a href="{manifest_link}">Manifesto da edição</a></footer></main></html>
"""


def atomic_write(path, content):
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            file.write(content.encode("utf-8"))
            file.flush()
            os.fchmod(file.fileno(), 0o644)
            os.fsync(file.fileno())
        temp.replace(path)
    finally:
        if "temp" in locals():
            temp.unlink(missing_ok=True)


def manifest_id(data):
    record = {key: value for key, value in data.items() if key != "id"}
    canonical = json.dumps(record, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_manifest(data, day):
    if data["date"] != day.isoformat() or data["id"] != manifest_id(data):
        raise ValueError("Manifesto inválido para a data solicitada")


def publish(site, data, day, now, *, rollback=False):
    target = datetime.combine(day, TARGET, BRASILIA)
    if not rollback and now < target:
        raise ValueError("Publicação anterior a 08h15 de Brasília")
    site.mkdir(parents=True, exist_ok=True)
    with (site / ".publish.lock").open("a") as lock:
        flock(lock, LOCK_EX)
        current_path = site / "index.html"
        current = MARKER.match(current_path.read_text(encoding="utf-8")) if current_path.exists() else None
        if current_path.exists() and not current:
            raise ValueError("O destino contém um site externo ao Clipping 2.0")
        if current and current[1] > day.isoformat() and not rollback:
            raise ValueError("Uma edição mais recente já está ativa")
        edition = site / "editions" / day.isoformat()
        manifest = edition / "manifest.json"
        if manifest.exists():
            data = json.loads(manifest.read_text(encoding="utf-8"))
            validate_manifest(data, day)
        else:
            if data is None:
                raise ValueError("Manifesto da edição indisponível")
            edition.mkdir(parents=True, exist_ok=True)
            data = {**data, "published_at": now.isoformat(), "late": now > target}
            data["id"] = manifest_id(data)
        if not manifest.exists():
            atomic_write(edition / "index.html", render(data, archive=True))
            atomic_write(manifest, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        if not current or current[2] != data["id"]:
            atomic_write(current_path, render(data))
    return {"date": day.isoformat(), "id": data["id"], "published_at": data["published_at"], "late": data["late"]}
