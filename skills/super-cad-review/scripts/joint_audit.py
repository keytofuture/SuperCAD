# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Audit one project. Never export a partial result as a completed review."""
import argparse
import json
import sys
from pathlib import Path
from collections import Counter
from joint_scope import reconcile_inputs, validate_source_key, discover_tree, within_root
import building, obligation_check, housing_scope, tower_audit
from independent_scan import freeze, digest, check
from full_review import audit
from review_basis import audit as audit_basis
from check_coverage import check_coverage, BASE, ALLOWED
from tempfile import TemporaryDirectory

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def table(p):
    return [json.loads(x) for x in p.read_text(encoding="utf-8-sig").splitlines() if x.strip()]

def file_set(folder,source):
    manifest=read(folder/"sources.json")
    if not isinstance(manifest,dict) or not manifest:
        raise ValueError("empty or invalid source manifest")
    source=Path(source)
    if not source.is_dir():
        raise ValueError("missing input directory: "+str(source))
    root=source.resolve()
    names=sorted(manifest)
    files=[]
    for name in names:
        validate_source_key(name)
        path=source.joinpath(*name.split("/"))
        if not within_root(path.resolve(strict=False),root):
            raise ValueError("source path escapes input directory: "+name)
        if not path.is_file():
            raise ValueError("missing input: "+name)
        files.append(path)
    found=discover_tree(source)
    keys={key for key,_ in found}
    extra=keys-set(manifest)
    if extra:raise ValueError("unregistered inputs: "+str(sorted(extra)))
    return files

def coverage_summary(inventory, decisions, frozen_keys):
    # Project only the legacy checker fields. Never truncate the evidence ledger.
    rows=[{k:d[k] for k in BASE|ALLOWED[d["state"]] if k in d}
          for d in decisions if (d["id"],d["check"]) in frozen_keys]
    with TemporaryDirectory() as name:
        f=Path(name)/"coverage.json"
        f.write_text(json.dumps(rows,ensure_ascii=False),encoding="utf8")
        return check_coverage(str(inventory),str(f))["stats"]

def validate(folder, inputs, live=None):
    files=[folder/x for x in ("inventory.json","raw.jsonl","limits.json")]
    inventory=read(files[0])
    observations=table(files[1])
    frozen=freeze(inventory,observations,read(files[2]))
    if read(folder/"frozen.json")!=dict(inputs=digest(files),rows=frozen):
        raise ValueError("changed independent baseline")
    scope=read(folder/"scope.json")
    decisions=read(folder/"decisions.json")
    issues=read(folder/"issues.json")
    meta=reconcile_inputs(folder,inputs,scope,frozen)
    result=audit(scope,decisions,issues)
    gaps=result["gaps"]
    result["basis"]=audit_basis(folder,scope,decisions,live)
    gaps.extend(result["basis"]["gaps"])
    def key(r):return r["id"],r["check"]
    index={key(r):r for r in decisions}
    byscope={key(r):r for r in scope}
    sources=read(folder/"sources.json")
    try:
        result["housing"]=housing_scope.audit(read(folder/"roster.json"),scope,decisions,
                                             read(folder/"network.json"),read(folder/"basis.json"))
    except (OSError, ValueError) as exc:
        result["housing"]={"gaps":[["missing residential register or network",str(exc)]]}
    gaps.extend(result["housing"]["gaps"])
    for name in sources:
        if Path(name).suffix.lower()==".dwg" and not any(name in row["sources"] and row["family"]=="frame" for row in scope):
            gaps.append("no frame inventory for "+name)
    families=("frame","space","opening","partition","circulation","vertical","interface","code","specialty","accessibility","detail")
    if result["housing"].get("mode")=="special":
        families=("frame",)
    for family in families:
        if not meta["families"].get(family):gaps.append("unaccounted family "+family)
    for row in scope:
        k=key(row)
        d=index.get(k,{})
        if row["family"]=="company" and d.get("state") not in ("X","U"):
            if not d.get("children") or any(tuple(z) not in index or tuple(z)==k or byscope.get(tuple(z),{}).get("family")=="company" for z in d["children"]):
                gaps.append([*k,"missing child checks"])
        if d.get("state") in ("P","R","Y") and row["family"]=="code" and not (d.get("refs") or d.get("citation")):
            gaps.append([*k,"missing code edition/source"])
    try:
        result["coordination"]=tower_audit.audit(read(folder/"roster.json"),scope,decisions)
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        gaps.append(["level and interface register",str(exc)])
    frozen_keys={key(t) for t in frozen}
    coverage=coverage_summary(files[0],decisions,frozen_keys)
    if any(coverage[k] for k in ("duplicates","errors","missing","extra")):
        gaps.append(["independent coverage",coverage])
    formal=[]
    for item in issues:
        pairs=[p for p in item["keys"] if tuple(p) in frozen_keys]
        if pairs:
            formal.append(dict(ref=item["id"],state=item["status"],keys={tuple(p) for p in pairs}))
    final=[]
    tasks={}
    try:
        result["building"],tasks=building.audit(folder,scope,decisions,frozen)
        gaps.extend(result["building"]["gaps"])
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        gaps.append(["building register or network",str(exc)])
    try:
        result["obligations"]=obligation_check.audit(folder,scope,decisions,tasks,observations)
        gaps.extend(result["obligations"]["gaps"])
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        gaps.append(["obligation plans",str(exc)])
    for row in frozen:
        k=key(row)
        d=index.get(k)
        if not d:continue
        final.append(dict(id=k[0],check=k[1],state=d["state"],ref=d.get("ref"),
                          basis=d["evidence"],exclusion=d.get("exclusion"),value=d.get("value")))
        if k[1]=="出梯门序" and d["state"] not in ("X","U"):
            route=tasks.get(k)
            if not route:
                gaps.append([*k,"no registered network"])
            elif d["state"] in ("B","Y") and route["flags"]:
                if not d.get("searched") or not d.get("boundary_fact"):
                    gaps.append([*k,"unverified route boundary or no search"])
            elif d["state"]=="R" and any(z.startswith("reverse-") for z in row["flags"]):
                if d.get("reverse_door") not in route["analysis"]["reverse"]:
                    gaps.append([*k,"reverse door not proven mandatory"])
    gaps.extend(check(frozen,final,formal)["gaps"])
    return dict(result,ok=not gaps,coverage=coverage,scope=meta,unresolved_by_family=dict(Counter(
        r["family"] for r in scope if index.get(key(r),{}).get("state","U")=="U")))

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder",type=Path)
    ap.add_argument("inputs",type=Path)
    a=ap.parse_args()
    try:
        files=file_set(a.folder,a.inputs)
        report=validate(a.folder,files)
    except (OSError,ValueError,TypeError,IndexError,KeyError) as exc:
        sys.exit(f"invalid data: {exc}")
    print(json.dumps(report,ensure_ascii=False))
    sys.exit(0 if report["ok"] else 1)

