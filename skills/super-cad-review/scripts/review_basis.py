# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Join an independently inventoried rule schedule to per-object evidence."""
import argparse, json, re, hashlib, math
from clause_index import references
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from knowledge_access import require, unique

BANK=Path(__file__).resolve().parents[1]/"assets"/"criteria.json"
def read(path):return json.loads(path.read_text(encoding="utf-8-sig"))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def key(r):return (r["id"],r["check"])
def filled(row,*fields):
    return all(isinstance(row.get(k),str) and row[k].strip() for k in fields)
def codes(text):
    return set(re.findall(r"\b(?:GB|JGJ|DB|CJJ|JG|GBZ)(?:/T)?\s*\d{2,6}",re.sub(r"(?<=[^\x00-\x7f])(?=[A-Za-z])"," ",text.upper()).replace("ＧＢ","GB")))
def norms(text):
    return {re.sub(r"\s","",c) for c in codes(text)}
def candidates():
    data=read(BANK)
    rules=unique(data["rules"],"id")
    for item in rules.values():item.update(data["sources"][item["source"]])
    return rules

def compare(rule,reading):
    require(reading["unit"]==rule["unit"],"unit mismatch")
    low,high=reading["low"],reading["high"]
    n=rule["limit"]
    require(all(type(x) in (int,float) and math.isfinite(x) for x in (low,high,n))
        and low<=high,"invalid bounds")
    if rule["unit"] in ("count","bool"):
        require(all(x>=0 and int(x)==x for x in (low,high,n)),"invalid count")
    if rule["unit"]=="bool":require(max(high,n)<=1,"invalid boolean")
    if rule["id"]!="clear_loss":require(low>=0,"negative dimension")
    if rule["op"]==">=":return "P" if low>=n else "R" if high<n else "U"
    if rule["op"]=="<=":return "P" if high<=n else "R" if low>n else "U"
    if rule["op"]=="==":return "P" if low==high==n else "R" if high<n or low>n else "U"
    raise ValueError("unrecognized comparison")

def width_needed(people,metres_per_hundred):
    """One confirmed row of a density table, in mm. Caller checks rounding and flow rules."""
    from decimal import Decimal
    require(type(people)==int and people>0 and type(metres_per_hundred) in (int,float)
        and math.isfinite(metres_per_hundred) and metres_per_hundred>0,"missing population or coefficient")
    return Decimal(people)*Decimal(str(metres_per_hundred))*10

def verified(row,context,bank,live):
    require(filled(context,"region","as_of","date_basis","checked_by"),"project context incomplete")
    require(filled(row,"edition","clause","region","start","checked","text","notice","locator",
            "conditions","exceptions","review","force"),"missing clause provenance")
    require(row["status"]=="verified" and row["region"] in ("CN",context["region"],*context.get("parents",[])),
            "unresolved status or territory")
    as_of=date.fromisoformat(context["as_of"])
    checked=date.fromisoformat(row["checked"])
    require(date.fromisoformat(row["start"])<=as_of<=checked<=date.today() and
            (not row.get("end") or as_of<date.fromisoformat(row["end"])),"date outside verified interval")
    require(row["force"] in ("mandatory","requirement","recommendation","guidance"),"unknown force")
    if row.get("origin")=="hermes":
        require(live is not None,"live permission or re-read unavailable")
        evidence=live.read(row["source_id"],row["clause"])
        require(any(all(item[k]==row[k] for k in ("evidence_id","source_sha256","source_release_id"))
                    for item in evidence),"missing approved evidence")
    else:
        require(row.get("origin")=="public","unrecognized origin")
        for ref in ("text","notice"):
            u=urlsplit(row[ref])
            require(u.scheme in ("http","https") and u.hostname and not u.username and not u.password,"invalid source")
    require(row.get("role")=="body" and row.get("complete") is True,"insufficient primary context")
    if row.get("template"):
        fixed=bank[row["template"]]
        require(all(row[k]==fixed[k] for k in ("edition","clause","start")),"template version or clause mismatch")
    return row

def audit(folder,scope,decisions,live=None):
    errors=[]
    stats=Counter()
    ledger=folder/"basis.json"
    seal=folder/"basis.lock.json"
    bank=candidates()
    if not ledger.is_file() or not seal.is_file():
        return dict(ok=False,gaps=["missing independent rule schedule or seal"],stats={})
    snapshot=read(seal)
    if snapshot!=fingerprint(folder):
        return dict(ok=False,gaps=["review sources, scope or rule schedule changed"],stats={})
    b=read(ledger)
    refs=unique(b["refs"],"id")
    ready={}
    for rid,r in refs.items():
        if r.get("status")=="excluded" and filled(r,"exclusion"):continue
        try: ready[rid]=verified(r,b["context"],bank,live)
        except (KeyError,TypeError,ValueError,PermissionError) as e:errors.append([rid,str(e)])
    idx={key(d):d for d in decisions}
    by={key(row):row for row in scope}
    if not by or len(idx)!=len(decisions) or len(by)!=len(scope) or idx.keys()!=by.keys():
        errors.append("empty, duplicate or unmatched decision keys")
    expected={}
    used=set()
    for item in b["obligations"]:
        k=key(item)
        ids=item["refs"]
        if k in expected or k not in by or not isinstance(ids,list) or not ids or len(set(ids))!=len(ids):
            errors.append([*k,"missing, extra or repeated obligation"])
            continue
        expected[k]=set(ids)
        used.update(ids)
        if set(ids)-refs.keys():errors.append([*k,"undeclared source"])
    for rid,r in refs.items():
        if rid not in used and r.get("status")!="excluded":errors.append([rid,"unmapped obligation"])
    if not refs or not expected:errors.append("empty rule inventory")
    for k,r in by.items():
        d=idx.get(k,{})
        state=d.get("state","U")
        needed=expected.get(k,set())
        if state not in ("P","R","Y","N","B","X","U"):
            errors.append([*k,"unknown decision state"])
            continue
        if state=="U":
            stats["pending"]+=1
            continue
        rule=d.get("rule","")
        tags=norms(rule)
        named=bool(tags or re.search(r"《.+?》|第[\d.]+条|规范|强条",rule))
        if not needed and r["family"]!="code" and not named and state not in ("R","Y"):
            if state=="P" and d.get("basis_kind") not in ("drawing","company","calculation"):
                errors.append([*k,"unclassified non-code determination"])
            continue
        if state=="X":
            if r["family"]=="code" and (not needed or any(refs.get(i,{}).get("status")!="excluded" for i in needed)):
                errors.append([*k,"unmapped code exclusion"])
            continue
        if state not in ("P","R","Y"):continue
        stats["normative"]+=1
        try:
            require(needed and needed<=ready.keys(),"missing verified obligations")
            require(filled(d,"applies","rule","evidence") and isinstance(d["refs"],list)
                    and len(d["refs"])==len(needed) and set(d["refs"])==needed,
                    "rule links or applicability incomplete")
            require(tags<=set().union(*(norms(ready[i]["edition"]) for i in needed)),"unlinked standard")
            cited=[ready[i] for i in needed]
            for standard,year,section in references(rule):
                require(any(any(s==standard and (not year or yr==year) for s,yr,_ in references(x["edition"]))
                    and (not section or section==x["clause"]) for x in cited),"edition or clause differs from rule text")
            if state=="R":require(any(v["force"] in ("mandatory","requirement") for v in cited),"recommendation alone")
            readings=d.get("readings",{})
            require(not set(readings)-needed,"unlinked readings")
            outcomes=[]
            for rid in needed:
                item=ready[rid]
                if item.get("template"):
                    result=compare(bank[item["template"]],readings[rid])
                    if item["force"] in ("mandatory","requirement"):outcomes.append(result)
                    if state=="P":require(result=="P","insufficient pass evidence")
                else:
                    require(filled(d,"reasoning"),"manual rule requires calculation or reasoning")
            if state=="Y":
                require(filled(d,"signal","missing","next"),"suspicion needs a signal and an open condition")
                if outcomes and "U" not in outcomes:
                    require(filled(d,"uncertainty"),"definite measurement: explain why it cannot settle this case")
            if state=="R" and outcomes and "R" not in outcomes:
                require(any(not ready[i].get("template") and ready[i]["force"] in ("mandatory","requirement")
                            and d.get("adverse_ref")==i for i in needed),
                        "no confirmed adverse comparison")
            stats["linked"]+=1
        except (AttributeError,KeyError,TypeError,ValueError) as e:
            errors.append([*k,str(e)])
    stats.update(references=len(refs),verified=len(ready),expected_keys=len(expected))
    return dict(ok=not errors,gaps=errors,stats=dict(stats))

def fingerprint(folder):
    files=["sources.json","scope.json","basis.json"]
    if (folder/"roster.json").is_file():
        files.extend(["roster.json","roster.lock.json","building.json","network.json","frozen.json"])
    return {name:digest(folder/name) for name in files}|{"criteria":digest(BANK)}
def seal(folder):
    with (folder/"basis.lock.json").open("x",encoding="utf-8") as f:
        json.dump(fingerprint(folder),f)
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=["list","seal","audit"])
    ap.add_argument("folder",type=Path,nargs="?")
    x=ap.parse_args()
    if x.action=="list":result=candidates()
    elif x.action=="seal":seal(x.folder);result={"sealed":True}
    else:result=audit(x.folder,read(x.folder/"scope.json"),read(x.folder/"decisions.json"))
    print(json.dumps(result,ensure_ascii=False))
    if result.get("ok") is False:raise SystemExit(1)
