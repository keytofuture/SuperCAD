# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Look up clauses in notes. Candidates never become decisions automatically."""
import re, json, sys
from pathlib import Path
from clause_locator import clean

STANDARD=re.compile(r"(?<![A-Za-z0-9])((?:GBZ|GB|JGJ|DB|CJJ|JG)(?:/T)?\s*\d{2,6})(?:\s*[-—－]\s*(\d{4}))?",re.I)
SECTION=re.compile(r"(?<![\w.])([图表]?\s*(?:\d+(?:\.\d+){2,5}|[A-Z](?:\.\d+){1,5})[A-Za-z]?(?:-\d+)?)(?![\w.]|-\d)",re.ASCII)

def references(text):
    text=clean(text)
    matches=list(STANDARD.finditer(text))
    for i,m in enumerate(matches):
        end=matches[i+1].start() if i+1<len(matches) else len(text)
        group=text[m.end():end]
        sections=list(dict.fromkeys(re.sub(r"\s","",s) for s in SECTION.findall(group))) or [None]
        for clause in sections:
            yield re.sub(r"\s","",m[1].upper()),m[2],clause

def index():
    data=json.loads((Path(__file__).resolve().parents[1]/"assets"/"criteria.json").read_text(encoding="utf8"))
    records={}
    for row in data["rules"]+data["reading"]:
        source=data["sources"][row["source"]]
        ident,year,_=next(references(source["edition"]))
        k=(ident,year,row["clause"])
        entry=records.setdefault(k,dict(**source,clause=row["clause"],topics=[],templates=[]))
        entry["topics"].append(row["topic"])
        if row.get("id"):entry["templates"].append(row["id"])
    return records

def lookup(text,records):
    ans=[]
    for code,year,clause in references(text):
        hit=records.get((code,year,clause))
        ans.append(dict(code=code,year=year,clause=clause,candidate=hit,
                        status="verify_original" if hit else "needs_lookup"))
    return ans

if __name__=="__main__":
    records=index()
    rows=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    for r in rows:
        print(json.dumps(dict(id=r["id"],check=r["check"],candidates=lookup(r.get("rule",""),records)),ensure_ascii=False))
