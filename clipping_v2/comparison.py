"""Compara a edição publicada e uma fila editorial experimental."""

import argparse
from collections import defaultdict
from datetime import date
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

from .collection import parse_date
from .edition import BRASILIA, SOURCES, atomic_write, choose, near_duplicate, title_key, validate_manifest


RULESET = "impacto-executivo-v1"
FISCAL_PATHS = {
    "camara-aprova-projeto-de-pacote-fiscal-do-governo": "Aprovação na Câmara",
    "relator-exclui-taxacao-de-alta-renda-do-agro-de-pacote-fiscal": "Exclusão da taxação de alta renda do agro",
}
RULES = (
    (100, r"\b(aprova|aprovou|exclui|promulga|sanciona|publica|regulamenta)\b.*\b(pacote fiscal|reforma tributaria|cbs|taxacao|regulamento)\b",
     "Decisão fiscal ou regulatória com consequência expressa na manchete"),
    (95, r"\bcopom (mantem|eleva|reduz|corta)\b",
     "Decisão do Banco Central sobre juros básicos"),
    (80, r"\b(aprova|sanciona|promulga)\b.*\b(imprescritiveis|imposto|lei|regulamento)\b",
     "Avanço legislativo com consequência jurídica expressa"),
    (85, r"\b(em alta|surto|epidemia|contaminacao|intoxicad[oa]|alerta sanitario)\b",
     "Risco de saúde pública"),
    (75, r"\b(libera|paga|entra em vigor|reajusta)\b.*\b(familias|bolsa familia|vale recarga|beneficio)\b",
     "Medida econômica com efeito imediato para beneficiários"),
    (70, r"\b(selic|copom)\b",
     "Repercussão econômica ou de mercado ligada à política monetária"),
    (60, r"\b(cresce|cai|recua|sobe)\b",
     "Variação de dado ou tendência"),
    (10, r"\b(papai noel|visita|cerimonia|homenagem)\b",
     "Agenda institucional ou evento de alcance restrito"),
)


def digest(document):
    return sha256(json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def score(item):
    title = title_key(item["title"])
    for points, pattern, reason in RULES:
        if re.search(pattern, title):
            return points, reason
    return 40, "Contexto e acompanhamento do tema"


def fiscal_case(item):
    slug = item["url"].rsplit("/", 1)[-1]
    return (
        item["source_id"] == "ebc-politica"
        and slug in FISCAL_PATHS
        and title_key(item["title"]) == slug.replace("-", " ")
        and parse_date(item["published_at"]).astimezone(BRASILIA).date() == date(2026, 12, 9)
    )


def rank(items):
    groups = []
    fiscal = None
    for item in sorted(items, key=lambda row: (row["published_at"], row["url"]), reverse=True):
        points, reason = score(item)
        entry = {**item, "score": points, "reason": reason}
        matching = next(
            (group for group in groups if any(link["url"] == item["url"] for link in group["links"])),
            None,
        )
        if matching:
            continue
        if fiscal_case(item):
            entry["development"] = FISCAL_PATHS[item["url"].rsplit("/", 1)[-1]]
            if fiscal is None:
                fiscal = {"title": "Pacote fiscal do governo", "links": [], "relation": "desdobramentos do mesmo projeto"}
                groups.append(fiscal)
            fiscal["links"].append(entry)
            continue
        matching = next(
            (group for group in groups if group is not fiscal and all(near_duplicate(item, link) for link in group["links"])),
            None,
        )
        if matching:
            matching["links"].append(entry)
        else:
            groups.append({"title": item["title"], "links": [entry], "relation": "manchete da fonte"})

    for group in groups:
        if group is fiscal and len(group["links"]) == 1:
            group["title"] = group["links"][0]["title"]
            group["relation"] = "manchete da fonte"
        links = group["links"]
        group["score"] = max(link["score"] for link in links)
        group["published_at"] = max(link["published_at"] for link in links)
    groups.sort(key=lambda g: (-g["score"], -parse_date(g["published_at"]).timestamp(), g["links"][0]["url"]))
    for position, group in enumerate(groups, 1):
        best = next(link for link in group["links"] if link["score"] == group["score"])
        group["rank"] = position
        group["selected"] = position <= 12
        group["reason"] = best["reason"]
        group["tie_break"] = "Data de publicação mais recente; URL em ordem lexical em empate de data"
    return groups


def build(report, original):
    day = date.fromisoformat(original["date"])
    validate_manifest(original, day)
    if digest(report) != original["collection_sha256"]:
        raise ValueError("O relatório não corresponde à coleta associada à edição publicada")
    replay = choose(report, day, parse_date(original["published_at"]))
    if replay["items"] != original["items"]:
        raise ValueError("A curadoria anterior não reproduziu a edição publicada")
    start = parse_date(original["from"])
    cutoff = parse_date(original["cutoff"])
    items = []
    raw = 0
    for source in report["sources"]:
        entries = source.get("items", source.get("cached_items", []))
        raw += len(entries)
        if source["source_id"] not in SOURCES or source["status"] not in {"ok", "not_modified"}:
            continue
        for item in entries:
            published = parse_date(item["published_at"]) if item["published_at"] else None
            if published and start < published <= cutoff and item["url"].startswith("https://agenciabrasil.ebc.com.br/"):
                items.append({
                    "title": item["title"],
                    "url": item["url"],
                    "published_at": published.isoformat(),
                    "source": "Agência Brasil",
                    "source_id": source["source_id"],
                    "module": SOURCES[source["source_id"]],
                })
    if raw != 30:
        raise ValueError(f"A coleta original deveria conter 30 itens, encontrou {raw}")
    return {
        "date": day.isoformat(), "ruleset": RULESET,
        "collection_sha256": original["collection_sha256"], "original_id": original["id"],
        "collected": raw, "eligible": len(items), "outside_window_or_ineligible": raw - len(items),
        "original": replay["items"], "proposed": rank(items),
    }


def render(data):
    sections = defaultdict(list)
    for item in data["original"]:
        sections[item["module"]].append(item)

    def link(item):
        return f'<a href="{escape(item["url"])}">{escape(item["title"])}</a>'

    before = []
    for key, label in (("N1", "Política"), ("N3", "Economia"), ("N5", "Saúde")):
        rows = "".join(f"<li>{link(item)}</li>" for item in sections[key])
        before.append(f"<h3>{label}</h3><ul>{rows}</ul>")
    after = []
    for group in data["proposed"]:
        if not group["selected"]:
            continue
        evidence = group["links"]
        title = escape(group["title"]) if len(evidence) > 1 else link(evidence[0])
        related = "".join(
            f'<li>{escape(item.get("development", ""))} · {link(item)}</li>'
            for item in evidence
        ) if len(evidence) > 1 else ""
        after.append(
            f'<li><strong>{title}</strong><small>{escape(group["reason"])} · {group["score"]} pontos</small>'
            + (f"<ul>{related}</ul>" if related else "") + "</li>"
        )
    return f"""<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Comparação editorial · Clipping Executivo</title>
<style>
body{{margin:0;background:#f7f6f0;color:#172722;font:1rem/1.55 system-ui}}
main{{max-width:76rem;margin:auto;padding:2.5rem 1.2rem}}
h1,h2,h3{{font-family:Georgia,serif;line-height:1.16}}h1{{font-size:clamp(2rem,6vw,3.5rem)}}
a{{color:#155d46}}.columns{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2rem}}
section{{border-top:1px solid #bdc9c1}}li{{margin:.8rem 0}}small{{display:block;color:#475850}}
@media(max-width:44rem){{.columns{{grid-template-columns:1fr}}}}
</style>
<main><h1>Comparação editorial</h1>
<p>Edição de 10/12/2026 · {data['collected']} itens coletados · {data['eligible']} aptos no recorte original</p>
<p>A proposta ordena por impacto e usa a data de publicação em caso de empate.
O pacote fiscal reúne a aprovação na Câmara e a alteração sobre tributação do agro, com links próprios.</p>
<p><a href="../../editions/{escape(data['date'])}/">Abrir edição publicada</a> · <a href="manifest.json">Consultar manifesto</a></p>
<div class="columns">
<section><h2>Versão publicada</h2><p>Até quatro manchetes recentes por editoria.</p>{''.join(before)}</section>
<section><h2>Curadoria proposta</h2><p>Até 12 assuntos de maior impacto, com seus motivos de seleção.</p><ol>{''.join(after)}</ol></section>
</div><p>Fonte das manchetes: Agência Brasil. Comparação de homologação.</p></main></html>
"""


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--collection", type=Path, required=True)
    args.add_argument("--original", type=Path, required=True)
    args.add_argument("--output", type=Path, required=True)
    options = args.parse_args()
    report = json.loads(options.collection.read_text(encoding="utf-8"))
    original = json.loads(options.original.read_text(encoding="utf-8"))
    data = build(report, original)
    options.output.mkdir(parents=True, exist_ok=True)
    atomic_write(options.output / "index.html", render(data))
    atomic_write(options.output / "manifest.json", json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: data[key] for key in ("date", "collected", "eligible", "collection_sha256")}))


if __name__ == "__main__":
    main()
