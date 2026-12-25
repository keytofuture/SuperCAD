# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Freeze independent screening from raw observations and compare the SAVED workbook."""
import hashlib
import json
import math
import sys
from pathlib import Path
from plan_checks import compare, point
from path_chain import verify


def text(x):
    if not isinstance(x, str) or not x.strip():
        raise ValueError("nonempty text required")
    return x.strip()


def read(file):
    return json.loads(Path(file).read_text(encoding='utf-8-sig'))


def digest(files):
    return [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files]


def number(n):
    if type(n) not in (float,int) or not math.isfinite(n):
        raise ValueError("invalid measurement")
    return n


def door(d,limits):
    # Include every leaf, small openings and oblique boundaries. Do not infer use.
    tips=d.get("tips",[])
    cuts=d.get("cuts",[])
    seen=set()
    found=[]
    notes=set()
    for cut in cuts:
        if "manual" in cut:
            notes.add("manual")
            continue
        leaf=cut["leaf"]
        tip=point(tips[leaf])
        if math.dist(tip,point(cut["tip"]))>.01:
            raise ValueError("mismatched leaf")
        shift=number(cut["shift"])
        if not shift:
            seen.add(leaf)
        for distance,tag,p,kind in cut["hits"]:
            number(distance)
            if p is None:
                notes.add("overlap")
                continue
            if distance<0:
                # Includes own wall and possible collisions, never an automatic exclusion.
                if distance+cut["depth"]>.01:
                    notes.add("inside-swing")
                continue
            if not shift and abs(distance-math.dist(tip,point(p)))>.05:
                raise ValueError("inconsistent distance")
            if kind!="normal":
                notes.add("edge-or-oblique")
            found.append((distance,text(tag),leaf,shift))
    if not tips or seen!=set(range(len(tips))) or {v[2] for v in found if v[3]==0}!=set(range(len(tips))):
        notes.add("missing-leaf-or-boundary")
    if not found:
        return None,sorted(notes|{"no-hit"}),""
    v,tag,leaf,shift=min(found)
    if not limits:
        raise ValueError("supply all plausible door-side minimum widths")
    for name,limit in limits.items():
        if number(limit)<=0:
            raise ValueError("nonpositive limit")
        if v < limit:
            notes.add("below-"+name)
    return v,sorted(notes),f"{tag} leaf={leaf} shift={shift}"


def probe(kind,d,limits):
    if kind=="door":
        return door(d,limits)
    if kind=="flight":
        samples=[]
        for cut in d.get("cuts",[]):
            a,b=cut["sides"]
            if a and b and a[0][2] is not None and b[0][2] is not None:
                samples.append((number(cut["station"]),number(a[0][0])+number(b[0][0])))
        flags=[] if len({x for x,_ in samples})>=3 else ["incomplete-sections"]
        return min((v for _,v in samples),default=None),flags,"first hits only"
    if kind=="route":
        try:
            wrong=verify(d["start"],d["edges"],d["safe"])
            if any(e["mode"]=="door" and not e.get("geometry") for e in d["edges"]):
                return None,["unverified-crossing"],""
            return None,["reverse-"+name for name in wrong],""
        except (KeyError,ValueError,TypeError,IndexError) as exc:
            return None,["broken-path"],str(exc)
    raise ValueError("unknown probe")


def freeze(inventory,observations,limits):
    expected=set()
    for obj in inventory:
        for check in obj["checks"]:
            key=text(obj["id"]),text(check)
            if key in expected:
                raise ValueError("duplicate inventory pair")
            expected.add(key)
    if not expected:
        raise ValueError("no inventory")
    result=[]
    kinds={"door":"扇端断面","flight":"扶手净宽","route":"出梯门序"}
    for obj in inventory:
        family=obj["id"].split("/")[0]
        if family in kinds and (obj["id"],kinds[family]) not in expected:
            raise ValueError("missing mandatory dimension " + obj["id"])
    for row in observations:
        key=text(row["id"]),text(row["check"])
        if key not in expected:
            raise ValueError("duplicate or foreign pair "+str(key))
        expected.remove(key)
        family=key[0].split("/")[0]
        v,flags,anchor=None,[],""
        d=row["details"]
        if kinds.get(family)==key[1]:
            v,flags,anchor=probe(family,d,limits)
        for m in d.get("comparisons",[]):
            if compare(m["low"],m["high"],m["op"],number(m["limit"]))!="meets":
                flags.append("adverse-"+text(m["case"]))
        for candidate in d.get("conflicts",[]):
            flags.append("check-"+text(candidate))
        result.append(dict(id=key[0],check=key[1],value=v,flags=flags,anchor=anchor))
    if expected:
        raise ValueError("missing observations " + str(sorted(expected)[:10]))
    return result


def sheet(wb,name,fields):
    it=wb[name].values
    cols=list(next(it))
    if any(cols.count(k)!=1 for k in fields):
        raise ValueError("columns required in "+name+" "+str(fields))
    return [dict(zip(cols,row)) for row in it if any(v is not None for v in row)]


def check(rows,final,issues):
    index={}
    refs={}
    gaps=[]
    used=set()
    for r in issues:
        ref=text(r["ref"])
        if ref in refs or r["state"] not in ("R","Y","B","N"):
            raise ValueError("bad issue "+ref)
        refs[ref]=r
    for r in final:
        k=text(r["id"]),text(r["check"])
        if k in index:
            raise ValueError("duplicate workbook row "+str(k))
        index[k]=r
    for original in rows:
        k=original["id"],original["check"]
        rec=index.pop(k,None)
        if not rec:
            gaps.append([*k,"missing workbook row"])
            continue
        s=rec["state"]
        basis=rec["basis"]
        ref=rec["ref"]
        if not isinstance(basis,str) or not basis.strip() or s not in ("R","Y","N","P","U","B","X"):
            gaps.append([*k,"missing explanation or state"])
        if original["value"] is not None:
            val=rec["value"]
            if type(val) not in (int,float) or not math.isfinite(val) or abs(val-original["value"])>.011:
                gaps.append([*k,"screen value changed"])
        if s=="U":
            gaps.append([*k,"unfinished"])
        if s in ("R","Y","B") or ref:
            issue=refs.get(ref)
            if issue and "keys" in issue:
                linked=k in issue["keys"]
            else:
                linked=issue and k[0] in str(issue["id"]).split("|") and k[1] in str(issue["check"]).split("|")
            if not linked or issue["state"]!=s:
                gaps.append([*k,"missing or inconsistent formal issue"])
            else:
                used.add(ref)
        if original["flags"] and s in ("P","N","X","B"):
            reason=rec["exclusion"]
            if not isinstance(reason,str) or not reason.strip() or reason.strip() in ("无","不适用","通过","—","-","N/A"):
                gaps.append([*k,"independent exclusion proof required"])
    for k in index:
        gaps.append([*k,"unknown workbook pair"])
    for ref in refs.keys()-used:
        gaps.append([ref,"","unlinked issue"])
    return dict(ok=not gaps,count=len(rows),flagged=sum(bool(r["flags"]) for r in rows),gaps=gaps)


def main(mode,inventory,raw,rules,snapshot,workbook=None):
    files=[inventory,raw,rules]
    facts=[json.loads(line) for line in Path(raw).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    rows=freeze(read(inventory),facts,read(rules))
    lock=dict(inputs=digest(files),rows=rows)
    if mode=="freeze" and not workbook:
        with open(snapshot,"x",encoding="utf8") as f:
            json.dump(lock,f,ensure_ascii=False,allow_nan=False)
        print(json.dumps(dict(count=len(rows),flagged=sum(bool(r["flags"]) for r in rows))))
        return 0
    if mode!="verify" or not workbook or read(snapshot)!=lock:
        raise ValueError("wrong command or changed baseline")
    import openpyxl
    wb=openpyxl.load_workbook(workbook,read_only=True,data_only=True)
    try:
        output=check(rows,sheet(wb,"独立复核","id check value state ref basis exclusion".split()),
                     sheet(wb,"正式定位" if "正式定位" in wb.sheetnames else "红黄定位","ref state id check".split()))
    finally:
        wb.close()
    print(json.dumps(output,ensure_ascii=False))
    return 0 if output["ok"] else 1


if __name__=="__main__":
    try:
        sys.exit(main(*sys.argv[1:]))
    except (ValueError,KeyError,TypeError,IndexError,OSError,StopIteration) as exc:
        sys.exit("invalid audit input: "+str(exc))
