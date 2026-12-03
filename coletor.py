import json, sqlite3, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re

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
("N7","Agencia Brasil economia","https://agenciabrasil.ebc.com.br/rss/economia/feed.xml"),
]
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"ClippingExecutivo/0.2"})
    with urllib.request.urlopen(req,timeout=25) as r: return r.read(8000000)
def stamp(s):
    try: d=parsedate_to_datetime(s)
    except Exception:
        try: d=datetime.fromisoformat(s.replace("Z","+00:00"))
        except Exception: return None
    return d.astimezone(timezone.utc).isoformat() if d.tzinfo else None
def rss(source):
    module,name,url=source
    rows=[]
    try:
        root=ET.fromstring(get(url))
        for item in root.findall(".//item")+root.findall(".//{*}entry"):
            def val(*keys):
                for k in keys:
                    e=item.find(k)
                    if e is not None: return e.text or e.get("href","")
                return ""
            title=val("title","{*}title"); link=val("link","{*}link")
            date=stamp(val("pubDate","{*}published","{*}updated"))
            if title and link.startswith(("https://","http://")) and date: rows.append((module,name,title,link,date,"published"))
        return rows,{"source":name,"status":"ok","count":len(rows)}
    except Exception as e: return [],{"source":name,"status":"error","error":str(e)}
def gdelt():
    try:
        q=urllib.parse.urlencode({"query":"(health OR hospital OR healthcare)","mode":"artlist","format":"json","maxrecords":75,"timespan":"24h"})
        data=json.loads(get("https://api.gdeltproject.org/api/v2/doc/doc?"+q))
        rows=[]
        for a in data.get("articles",[]):
            d=datetime.strptime(a["seendate"],"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat()
            rows.append(("N5",a.get("domain","GDELT"),a["title"],a["url"],d,"indexed"))
        return rows,{"source":"GDELT health","status":"ok","count":len(rows)}
    except Exception as e: return [],{"source":"GDELT health","status":"error","error":str(e)}
def main():
    now=datetime.now(timezone.utc); cutoff=now-timedelta(days=3 if now.weekday()==0 else 1)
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
    candidates=[dict(r) for r in db.execute("SELECT * FROM news WHERE date >= ? AND date <= ? ORDER BY date DESC",(cutoff.isoformat(),now.isoformat()))]
    db.close()
    Path("latest.json").write_text(json.dumps({"cutoff":now.isoformat(),"start":cutoff.isoformat(),"audit":audit,"candidates":candidates,"warning":"Candidates only; indexed dates are not publication dates. N7 official indicators pending."},ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(audit,ensure_ascii=False))
    if not any(a["status"]=="ok" for a in audit): raise SystemExit(1)
if __name__=="__main__": main()
