import json, sqlite3, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re, time, unicodedata, html
from difflib import SequenceMatcher
from urllib.error import HTTPError

SOURCES = [
("N1","Agencia Brasil politica","https://agenciabrasil.ebc.com.br/rss/politica/feed.xml"),
("N1","G1 politica","https://g1.globo.com/rss/g1/politica/"),
("N2","BBC World","https://feeds.bbci.co.uk/news/world/rss.xml"),
("N2","Guardian World","https://www.theguardian.com/world/rss"),
("N3","G1 economia","https://g1.globo.com/rss/g1/economia/"),
("N4","G1 Sao Paulo","https://g1.globo.com/rss/g1/sao-paulo/"),
("N5","Agencia Brasil saude","https://agenciabrasil.ebc.com.br/rss/saude/feed.xml"),
("N5","WHO","https://www.who.int/rss-feeds/news-english.xml"),
("N6","BBC Science","https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
("N6","MIT Technology Review","https://www.technologyreview.com/feed/"),
("N3","Agencia Brasil economia","https://agenciabrasil.ebc.com.br/rss/economia/feed.xml"),
("N1","G1 geral","https://g1.globo.com/rss/g1/"),
("N1","Agencia Brasil geral","https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml"),
("N1","Agencia Brasil justica","https://agenciabrasil.ebc.com.br/rss/justica/feed.xml"),
("N1","Senado","https://www12.senado.leg.br/noticias/feed"),
("N2","BBC Brasil","https://feeds.bbci.co.uk/portuguese/rss.xml"),
("N2","Al Jazeera","https://www.aljazeera.com/xml/rss/all.xml"),
("N2","France 24","https://www.france24.com/en/rss"),
("N2","DW","https://rss.dw.com/rdf/rss-en-all"),
("N2","SCMP","https://www.scmp.com/rss/91/feed"),
("N3","Guardian Business","https://www.theguardian.com/business/rss"),
("N3","BBC Business","https://feeds.bbci.co.uk/news/business/rss.xml"),
("N3","InfoMoney","https://www.infomoney.com.br/feed/"),
("N3","NeoFeed","https://neofeed.com.br/feed/"),

("N4","Agencia SP","https://www.agenciasp.sp.gov.br/feed/"),
("N5","STAT","https://www.statnews.com/feed/"),
("N5","BMJ","https://www.bmj.com/rss/current.xml"),
("N5","Ministerio da Saude","https://www.gov.br/saude/pt-br/assuntos/noticias/RSS"),
("N1","Camara","https://www.camara.leg.br/noticias/rss/"),
("N1","Poder360","https://www.poder360.com.br/feed/"),
("N4","CNN Brasil SP","https://www.cnnbrasil.com.br/tudo-sobre/sao-paulo/feed/"),
("N5","Anvisa","https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/RSS"),
("E","Estadao editoriais","https://www.estadao.com.br/opiniao/rss/"),
("E","Folha opiniao","https://feeds.folha.uol.com.br/opiniao/rss091.xml"),
("N5","Fierce Healthcare","https://www.fiercehealthcare.com/rss/xml"),
("N5","Healthcare IT News","https://www.healthcareitnews.com/home/feed"),
("N5","Fiocruz","https://portal.fiocruz.br/rss.xml"),
("N6","Ars Technica","https://feeds.arstechnica.com/arstechnica/index"),
("N6","Nature","https://www.nature.com/nature.rss"),
("N6","IEEE Spectrum","https://spectrum.ieee.org/feeds/feed.rss"),
("N7","Federal Reserve","https://www.federalreserve.gov/feeds/press_all.xml"),
("N7","IBGE","https://agenciadenoticias.ibge.gov.br/agencia-noticias.html?format=feed&type=rss"),
("N7","ECB","https://www.ecb.europa.eu/rss/press.html"),
("E","Guardian editorials","https://www.theguardian.com/profile/editorial/rss"),
("E","Japan Times editorials","https://www.japantimes.co.jp/feed/editorials/"),
]
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"ClippingExecutivo/0.2"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req,timeout=20) as r: return r.read(8000000)
        except HTTPError as e:
            if e.code != 429 or attempt: raise
            try: delay=int(e.headers.get("Retry-After","15"))
            except ValueError: delay=15
            if delay>30: raise
            time.sleep(max(1,delay))
def stamp(s):
    try: d=parsedate_to_datetime(s)
    except Exception:
        try: d=datetime.fromisoformat(s.replace("Z","+00:00"))
        except Exception: return None
    return d.astimezone(timezone.utc).isoformat() if d.tzinfo else None
def clean_url(url):
    p=urllib.parse.urlsplit(url)
    q=[(k,v) for k,v in urllib.parse.parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith(("utm_","at_")) and k.lower() not in ("fbclid","gclid")]
    return urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,urllib.parse.urlencode(q),""))
def rss(source):
    module,name,url=source
    rows=[]
    try:
        raw=get(url)
        try: root=ET.fromstring(raw)
        except ET.ParseError:
            raw=re.sub(rb"&([A-Za-z][A-Za-z0-9]+);",lambda m: m.group(0) if m.group(1) in (b"amp",b"lt",b"gt",b"quot",b"apos") else html.unescape(m.group(0).decode()).encode("utf-8") if html.unescape(m.group(0).decode())!=m.group(0).decode() else b"&amp;"+m.group(1)+b";",raw)
            root=ET.fromstring(raw)
        for item in root.findall(".//{*}item")+root.findall(".//{*}entry"):
            def val(*keys):
                for k in keys:
                    e=item.find(k)
                    if e is None and not k.startswith("{"): e=item.find("{*}"+k)
                    if e is not None: return e.text or e.get("href","")
                return ""
            title=val("title","{*}title"); link=val("link","{*}link")
            date=stamp(val("pubDate","{*}published","{*}date","{*}updated"))
            if title and link.startswith(("https://","http://")) and date: rows.append((module,name,title,clean_url(link),date,"published"))
        return rows,{"source":name,"status":"ok" if rows else "empty","count":len(rows)}
    except Exception as e: return [],{"source":name,"status":"error","error":str(e)}
def gdelt():
    try:
        q=urllib.parse.urlencode({"query":"(health OR hospital OR healthcare)","mode":"artlist","format":"json","maxrecords":75,"timespan":"24h"})
        data=json.loads(get("https://api.gdeltproject.org/api/v2/doc/doc?"+q))
        rows=[]
        for a in data.get("articles",[]):
            d=datetime.strptime(a["seendate"],"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat()
            rows.append(("N5",a.get("domain","GDELT"),a["title"],clean_url(a["url"]),d,"indexed"))
        return rows,{"source":"GDELT health","status":"ok","count":len(rows)}
    except Exception as e: return [],{"source":"GDELT health","status":"error","error":str(e)}
def norm(t):
    return " ".join(re.findall(r"\w+",unicodedata.normalize("NFKD",t.casefold()).encode("ascii","ignore").decode()))
def classify(row):
    if row["module"]=="E": return "E"
    t=norm(row["title"])
    if re.search(r"\b(hospital|hospitais|healthcare|health|saude|medicina|medicare|nhs|anvisa|sus|vaccine|vacina|patient|paciente)\b",t): return "N5"
    if re.search(r"\b(ceo|merger|acquisition|aquisicao|fusao|empresa|empresas|earnings|lucro|ipo)\b",t): return "N3"
    return row["module"]
def cluster(rows):
    groups=[]
    for row in rows:
        row["url"]=clean_url(row["url"])
        row["module"]=classify(row)
        t=norm(row["title"])
        match=next((g for g in groups if t and (row["url"]==g["url"] or t==g["_norm"] or (len(t)>45 and SequenceMatcher(None,t,g["_norm"]).ratio()>=.91))),None)
        if match:
            match["related"].append({k:row[k] for k in ("source","title","url","date","date_kind")})
        else:
            groups.append(dict(row,_norm=t,related=[]))
    for g in groups:
        g.pop("_norm")
        g["evidence"]="candidate_only"
    return groups
def main():
    now=datetime.now(timezone.utc); local=now.astimezone(timezone(timedelta(hours=-3))); cutoff=now-timedelta(days=3 if local.weekday()==0 else 1); editorial_cutoff=now-timedelta(days=3)
    db=sqlite3.connect("news.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS news(module TEXT,source TEXT,title TEXT,url TEXT PRIMARY KEY,date TEXT,date_kind TEXT)")
    with ThreadPoolExecutor(max_workers=6) as pool: results=list(pool.map(rss,SOURCES))
    results.append(gdelt())
    audit=[]
    for rows,status in results:
        audit.append(status)
        db.executemany("INSERT OR IGNORE INTO news VALUES(?,?,?,?,?,?)",rows)
    db.execute("DELETE FROM news WHERE date < ?",((now-timedelta(days=30)).isoformat(),))
    db.commit(); db.row_factory=sqlite3.Row
    candidates=[dict(r) for r in db.execute("SELECT * FROM news WHERE date >= ? AND date <= ? ORDER BY date DESC",(editorial_cutoff.isoformat(),now.isoformat())) if r["module"]=="E" or r["date"]>=cutoff.isoformat()]; raw_count=len(candidates); candidates=cluster(candidates)
    db.close()
    Path("latest.json").write_text(json.dumps({"cutoff":now.isoformat(),"start":cutoff.isoformat(),"audit":audit,"raw_count":raw_count,"cluster_count":len(candidates),"candidates":candidates,"warning":"Candidates only; indexed dates are not publication dates. N7 official numeric indicators pending. E editorial candidates require verification. Source URLs are provisional until audited."},ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(audit,ensure_ascii=False))
    if not any(a["status"]=="ok" for a in audit): raise SystemExit(1)
if __name__=="__main__": main()
