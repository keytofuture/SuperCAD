# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Replay frozen premises per obligation. A text citation alone never settles a decision."""
from collections import Counter
from knowledge_access import require, unique
from plan_checks import point
from review_basis import read, key, filled, candidates, compare, width_needed

def evidence(row,subject,sources):
    require(row["subject"]==subject and row["source"] in sources and filled(row,"proof","locator"),
            "wrong subject, source, or missing evidence")
    point(row["xy"])


def applicable(p,subject,sources):
    require(p["when"] and isinstance(p["unless"],list) and filled(p,"exception_review"),
            "applicability and exceptions not reviewed")
    unresolved=False
    excluded=False
    for conditions,positive in ((p["when"],True),(p["unless"],False)):
        for condition in conditions:
            evidence(condition,subject,sources)
            actual=condition["actual"]
            expected=condition["expected"]
            require(type(expected) in (str,bool,int) and str(expected).strip(),"invalid expected condition")
            if actual is None:
                unresolved=True
            else:
                require(type(actual)==type(expected) and str(actual).strip(),"invalid actual condition")
                if (actual==expected)!=positive:
                    excluded=True
    return "excluded" if excluded else "unknown" if unresolved else "active"


def assessment(p,ref,d,route,bank,sources):
    subject=d["id"]
    rid=ref["id"]
    evidence(p,subject,sources)
    branch=applicable(p,subject,sources)
    mode=p["method"]
    require(mode in ("value","relation","professional","context","route","capacity"),"unknown method")
    if ref.get("template"):
        require(mode=="value","template not replayed")
    if branch=="excluded":
        return branch
    if mode=="context":
        require(ref["force"] not in ("mandatory","requirement"),"obligation cannot be context only")
        require(filled(p,"effect"),"reference has no stated effect")
        return "context" if branch=="active" else "unknown"
    if mode in ("value","capacity"):
        reading=p["reading"]
        require(d["readings"][rid]==reading,"changed reading")
        if mode=="capacity":
            require(filled(p,"allocation","flow","coefficient_source"),"missing flow basis")
            limit=float(width_needed(p["people"],p["metres_per_hundred"]))
            rule=dict(id="capacity",limit=limit,unit="mm",op=">=")
        elif ref.get("template"):
            rule=bank[ref["template"]]
        else:
            require(filled(p,"limit_source"),"unmapped numerical criterion")
            rule=dict(id="custom",op=p["op"],limit=p["limit"],unit=p["unit"])
        outcome=compare(rule,reading)
    elif mode=="relation":
        require(filled(p,"relation") and type(p["expected"]) is bool,"relation not specified")
        observed=p["observed"]
        require(observed is None or type(observed) is bool,"relation not boolean")
        outcome="U" if observed is None else "P" if observed==p["expected"] else "R"
    elif mode=="route":
        require(route and not route["flags"],"unverified route")
        a=route["analysis"]
        if p["test"]=="reachable":
            require(p["target"] in route["safe"],"unserved destination")
            outcome="P" if p["target"] in a["forward_paths"] else "U"
        elif p["test"]=="reverse":
            require(p["door"] in a["doors"],"door not mandatory")
            outcome="R" if p["door"] in a["reverse"] else "U"
        else:
            raise ValueError("cuts alone cannot prove a violation")
    else:
        require(filled(p,"reviewer","interpretation","counterexample","resolution")
                and p["decision"] in ("P","R","U"),"missing professional disposition")
        outcome=p["decision"]
    return "unknown" if branch=="unknown" else outcome


def reconcile_measurements(details,d,scope,obligation):
    """An adverse observation cannot disappear behind a changed number or a generic note."""
    from plan_checks import compare as screen
    fixes=obligation.get("rechecks",[])
    for i,raw in enumerate(details.get("comparisons",[])):
        name=raw.get("ref",raw["case"])
        plan=obligation.get("plans",{}).get(name,{})
        original={q:raw[q] for q in ("low","high","unit") if q in raw}
        final=d.get("readings",{}).get(name,plan.get("reading"))
        if final is None and len(d.get("readings",{}))==1:
            final=next(iter(d["readings"].values()))
        if "subject" in raw:
            require(raw["subject"]==d["id"],"comparison belongs to another subject")
        if "source" in raw:
            require(raw["source"] in scope,"comparison belongs to another source")
        changed=final is not None and any(final.get(k)!=v for k,v in original.items())
        adverse=screen(raw["low"],raw["high"],raw["op"],raw["limit"])!="meets"
        if not changed and not (adverse and d["state"] in ("P","X","N","B")):
            continue
        matched=[x for x in fixes if x.get("index")==i and x.get("case")==raw["case"]]
        require(len(matched)==1,"unreconciled original reading "+raw["case"])
        fix=matched[0]
        evidence(fix,d["id"],scope)
        require(fix["original"]==original and filled(fix,"reason","reviewer"),"unverified change of reading")
        if changed:
            require(fix["replacement"]==final and filled(fix,"method"),"different remeasurement")
            # Require explicit measurement witnesses, with no coincident endpoints.
            require(len({point(v) for v in fix["points"]})>=2,"no independent remeasurement points")
        else:
            require(filled(fix,"inapplicable","alternative"),"explain why screened criterion does not apply")


def audit(folder,scope,decisions,tasks,observations=()):
    measured={key(v):v["details"] for v in observations}
    basis=read(folder/"basis.json")
    refs=unique(basis["refs"],"id")
    rules={key(t):t for t in basis["obligations"]}
    bank=candidates()
    by_scope={key(t):t for t in scope}
    scopes={key(t):set(t["sources"]) for t in scope}
    families={key(t):t["family"] for t in scope}
    drawings={x for x in (read(folder/"sources.json") if (folder/"sources.json").is_file() else {})
              if x.lower().endswith(".dwg")}
    gaps=[]
    stats=Counter()
    for d in decisions:
        k=key(d)
        state=d["state"]
        sources=scopes.get(k,set())
        counts=Counter()
        try:
            item=rules.get(k)
            if state=="U":
                stats["unfinished"]+=1
                continue
            reconcile_measurements(measured.get(k,{}),d,sources,item or by_scope.get(k,{}))
            if state=="B":
                require("search" in d,"missing drawing search")
                search=unique(d["search"],"source")
                require(sources and (sources | drawings)<=search.keys() and all(filled(x,"extent","result")
                        and x["result"]=="absent" for x in search.values())
                        and filled(d,"missing","impact","next"),"missing drawing search or impact")
            if state=="N":
                require("conflict" in d,"no paired conflict evidence")
                a,b=d["conflict"]
                for t in (a,b):
                    evidence(t,k[0],sources)
                require((a["source"],a["locator"],a["xy"])!=(b["source"],b["locator"],b["xy"])
                        and filled(a,"field") and a["field"]==b["field"]
                        and all(v.get("value") is not None and str(v["value"]).strip() for v in (a,b))
                        and a["value"]!=b["value"],"no comparable discrepancy")
            if state=="X":
                require("exclusion_fact" in d,"no visible exclusion evidence")
                evidence(d["exclusion_fact"],k[0],sources)
            if not item:
                require(state not in ("R","Y") and not d.get("refs") and families[k]!="code",
                        "no predeclared obligation")
                continue
            require("plans" in item,"missing frozen verification plans")
            plans=item["plans"]
            require(set(plans)==set(item["refs"]) and plans,"missing per-reference verification")
            if state in ("B","N","X"):
                unresolved=False
                for rid,p in plans.items():
                    status=applicable(p,k[0],sources)
                    require(filled(p,"method"),"no verification method")
                    if state=="X":
                        require(status=="excluded","exclusion contradicted or unproven")
                    if state=="B" and status!="excluded":
                        if status=="unknown":
                            unresolved=True
                            continue
                        if filled(p,"missing_input") and not any(
                            field in p for field in ("reading","observed","decision")):
                            require(rid not in d.get("readings",{}),"reading already available")
                            unresolved=True
                            continue
                        value=assessment(p,refs[rid],d,tasks.get(k),bank,sources)
                        require(value!="R","cannot hide a confirmed adverse result")
                        unresolved |= value in ("unknown","U")
                if state=="B":
                    require(unresolved,"resolved or excluded condition is not missing material")
                continue
            for rid,p in plans.items():
                ref=refs[rid]
                result=assessment(p,ref,d,tasks.get(k),bank,sources)
                require(result!="excluded","wrong applicability branch")
                if ref["force"] in ("mandatory","requirement"):
                    counts[result]+=1
                elif result not in ("P","context"):
                    require(state!="P","unresolved guidance")
                stats[p["method"]]+=1
            if state=="P":
                require(counts["P"] and not (counts["unknown"]+counts["U"]+counts["R"]),
                        "pass without proven conditions")
            elif state=="R":
                require(counts["R"] and not counts["unknown"], "unproven adverse branch")
            elif state=="Y":
                require(not counts["R"] and counts["unknown"]+counts["U"],
                        "suspicion without a specific open condition")
                evidence(d["signal_fact"],k[0],sources)
                require(filled(d["signal_fact"],"adverse"),"no visible adverse signal")
            stats["verified"]+=1
        except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
            gaps.append([*k,str(exc)])
    return dict(gaps=gaps,stats=dict(stats))
