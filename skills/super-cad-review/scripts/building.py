# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Rebuild an actor-specific building network from an independent visible-figure register.
No drawing names, project defaults, hidden data, or implicit safe destinations.
"""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from knowledge_access import require, unique
from plan_checks import crossing, point
from registration import align, project, pair_landings
from review_basis import read, digest, filled, key
from route_cuts import analyse
import housing_scope


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False)


def fingerprint(folder, names):
    return {name:digest(folder/name) for name in names}


def check_roster(roster, sources):
    frames = unique(roster["frames"], "id")
    items = unique(roster["objects"], "id")
    require(frames and items, "empty visible-object register")
    for frame in frames.values():
        require(filled(frame, "level", "proof", "source") and frame["source"] in sources,
                "frame source / level / proof")
        point(frame["xy"])
    dwgs = {name for name in sources if name.lower().endswith(".dwg")}
    require(dwgs <= {f["source"] for f in frames.values()}, "missing DWG in roster")
    for name,obj in items.items():
        require(obj["frame"] in frames and filled(obj,"kind","proof"), "unlocated "+name)
        point(obj["xy"])
        require(obj["checks"] and len(set(obj["checks"])) == len(obj["checks"])
                and all(isinstance(x,str) and x.strip() for x in obj["checks"]), "checks "+name)
    for a,b in roster["adjacent"]:
        require(a in frames and b in frames and a!=b and frames[a]["level"]!=frames[b]["level"],
                "invalid floor pair")
    tasks = set()
    for task in roster["routes"]:
        k = key(task)
        require(k not in tasks and task["id"] in items and task["check"] in items[k[0]]["checks"]
                and task["origin"] in items and filled(task,"actor","proof"), "bad start "+str(k))
        require(type(task["vertical"]) is bool, "declare vertical route")
        tasks.add(k)
    require(set(frames)=={x["frame"] for x in items.values()},"unexamined drawing frame")
    origins={t["origin"] for t in roster["routes"]}
    trace_required=housing_scope.requires_routes(roster)
    for name,obj in items.items():
        if obj["kind"]=="room" and trace_required:
            require(name in origins or filled(obj,"no_route"),"unexamined room "+name)
    if any(x["vertical"] for x in roster["routes"]):
        require(roster["adjacent"],"no floor relationship inventory")
    for name,obj in items.items():
        if "出梯门序" in obj["checks"]:
            require((name,"出梯门序") in tasks,"unregistered route "+name)
    return frames,items


def index(folder):
    roster = read(folder/"roster.json")
    check_roster(roster,read(folder/"sources.json"))
    housing_scope.profile(roster)
    save(folder/"roster.lock.json",fingerprint(folder,("sources.json","roster.json")))


def registration(pair, items, adjacent):
    a,b = pair["frames"]
    require([a,b] in adjacent or [b,a] in adjacent,"unregistered floor transition")
    p,q = pair["controls"]
    u,v = pair["holdout"]
    tol = pair["tolerance"]
    require(all(math.dist(u,x)>tol for x in p.values()) and all(math.dist(v,x)>tol for x in q.values()),
            "holdout reused")
    fit = align(p,q,tol)
    drift = math.dist(project(fit,u),point(v))
    require(drift<=tol and filled(pair,"proof"), "holdout residual / control evidence")
    def footprints(f):
        from shapely.geometry import Polygon, Point
        out={}
        for k,o in items.items():
            if o["frame"]==f and o["kind"]=="landing" and o.get("ring"):
                require(Polygon(o["ring"]).covers(Point(o["xy"])), "landing anchor off footprint")
                out[k] = o["ring"]
        return out
    match = pair_landings(fit,footprints(a),footprints(b),pair["overlap"])
    return dict(transform=fit,holdout=drift,match=match)


def permissions(row):
    actors=row["actors"]
    require(isinstance(actors,list) and actors and all(isinstance(s,str) and s.strip() for s in actors)
            and filled(row,"service","proof"), "no service proof or actor")
    return actors


def assemble(roster, graph, sources):
    frames,items = check_roster(roster,sources)
    registered, faults, edges, safe = {}, [], [], {}
    regs = unique(graph["registrations"],"id")
    for name,pair in regs.items():
        try:
            registered[name] = registration(pair,items,roster["adjacent"])
        except (KeyError,ValueError,TypeError,IndexError) as e:
            faults.append([name,"registration",str(e)])
    from route_surfaces import expand
    links = unique(graph["links"]+expand(roster,graph),"id")
    ends = unique(graph["terminals"],"id")
    for k,t in ends.items():
        try:
            require(items[k]["kind"]=="exit" and t["role"]=="safe" and filled(t,"outside","discharge"),
                    "terminal role is not verified")
            permissions(t)
            safe[k]=t
        except (KeyError,ValueError,TypeError) as e:
            faults.append([k,"terminal",str(e)])
    for tag,l in links.items():
        try:
            a,b=l["src"],l["dst"]
            start,end=items[a],items[b]
            x,y=start["xy"],end["xy"]
            mode=l["mode"]
            require(a!=b and filled(l,"share"),"loop or missing physical identity")
            edge=dict(id=tag,src=a,dst=b,mode=mode,proof=l["proof"],share=l["share"],actors=permissions(l))
            if mode=="stair":
                rid=l["registration"]
                match=registered[rid]["match"]
                if start["frame"]==regs[rid]["frames"][1]:
                    a,b=b,a
                require(match[a]["match"]==b and filled(l,"flow","landing","continuity"),
                        "no unique footprint or direction proof")
                edge["registration"]=rid
            else:
                require(start["frame"]==end["frame"] and math.dist(x,y)>0,"wrong plan or zero length")
                if mode=="door":
                    d=items[l["door"]]
                    require(d["kind"]=="door" and d["frame"]==start["frame"],"wrong door")
                    g=dict(jambs=d["jambs"],tips=d["tips"],tolerance=d["tolerance"],before=x,after=y)
                    signals=set(crossing(**g)["swing"])
                    require(len(signals)==1 and "uncertain" not in signals,"ambiguous swing")
                    edge.update(door=l["door"],geometry=g,direction=next(iter(signals)))
                elif mode=="walk":
                    from shapely.geometry import Polygon
                    from plan_topology import walk
                    poly=Polygon(l["ring"],l.get("holes",[]))
                    require(poly.is_valid and poly.area and filled(l,"boundary"),"unverified walking surface")
                    edge["line"]=walk(poly,x,y,l["radius"])
                    require(edge["line"],"disconnected walking surface")
                else:
                    raise ValueError("unrecognized link")
            edges.append(edge)
        except (KeyError,ValueError,TypeError,IndexError) as error:
            faults.append([tag,l.get("mode"),str(error)])
    return registered,edges,safe,faults

def evaluate(roster, graph, sources):
    regs, edges, safe, faults = assemble(roster,graph,sources)
    runs=[]
    counts=Counter()
    evidence=defaultdict(set)
    for e in edges:
        evidence[e["src"]].add(e["id"])
        evidence[e["dst"]].add(e["id"])
        if "door" in e:
            evidence[e["door"]].add(e["id"])
    trace_required=housing_scope.requires_routes(roster)
    for obj in roster["objects"]:
        if not trace_required:
            continue
        if obj["kind"]=="exit" and obj["id"] not in safe:
            faults.append([obj["id"],"exit","unassigned terminal candidate"])
        if obj["kind"] in ("landing","door","room","exit","passage") and not evidence[obj["id"]]:
            faults.append([obj["id"],"unconnected","no tested link"])
    for task in roster["routes"]:
        actor=task["actor"]
        start=task["origin"]
        ends={k:v["proof"] for k,v in safe.items() if actor in v["actors"]}
        allowed=[e for e in edges if actor in e["actors"]]
        idx={e["id"]:e for e in allowed}
        flags=[]
        if not any(e["src"]==start for e in allowed):
            flags.append("no_outgoing")
        if not ends:
            flags.append("terminal_role_unknown" if not safe else "no_serving_terminal")
        scan=analyse(start,allowed,ends)
        signals=[]
        if scan["paths"] and not scan["forward_paths"]:
            signals.append("no_forward_route")
        if task["vertical"]:
            if not any(e["mode"]=="stair" for e in allowed):
                flags.append("no_vertical_link")
            if any(not any(idx[i]["mode"]=="stair" for i in path) for path in scan["paths"].values()):
                flags.append("unverified_floor_change")
        if scan["gap"] and not flags:
            flags.append("not_connected")
        frontier={start}
        follow=defaultdict(list)
        for e in allowed:
            follow[e["src"]].append(e)
        queue=[start]
        for node in queue:
            for e in follow[node]:
                if e["dst"] not in frontier:
                    frontier.add(e["dst"])
                    queue.append(e["dst"])
        reached=[e for e in allowed if e["src"] in frontier]
        if task["vertical"] and not any(e["mode"]=="stair" for e in reached) and "no_vertical_link" not in flags:
            flags.append("vertical_unreachable")
        if not flags:
            counts["connected"]+=1
        counts.update(flags)
        runs.append(dict(id=task["id"],check=task["check"],origin=start,actor=actor,
                         safe=ends,flags=flags,signals=signals,analysis=scan,links=[e["id"] for e in reached],
                         frontier=sorted(frontier),dead_ends=sorted(n for n in frontier if not follow[n] and n not in ends)))
    tests=[]
    available={e["id"]:e for e in edges}
    for probe in roster.get("tests",[]):
        actor=probe["actor"]
        require(filled(probe,"proof") and type(probe["expected"]) is bool, "invalid reference probe")
        allowed=[e for e in available.values() if actor in e["actors"]]
        target=probe["target"]
        testable=target in safe and actor in safe[target]["actors"] and any(
            e["src"]==probe["origin"] for e in allowed)
        found=bool(analyse(probe["origin"],allowed,{target:"control"})["paths"]) if testable else None
        tests.append(dict(probe,actual=found,match=found==probe["expected"]))
    tables=[]
    objs=unique(roster["objects"],"id")
    for row in roster.get("pairs",[]):
        a,b=objs[row["a"]],objs[row["b"]]
        require(a["id"]!=b["id"] and filled(row,"match"),"table correspondence not verified")
        field=row["field"]
        values=[q.get("attributes",{}).get(field) for q in (a,b)]
        status="U" if any(x is None or not str(x).strip() for x in values) else "P" if values[0]==values[1] else "N"
        tables.append(dict(row,values=values,state=status))
    return dict(fits=regs,edges=edges,terminals=safe,faults=faults,routes=runs,summary=dict(counts),
                controls=tests,tables=tables)


def rerun(folder):
    if read(folder/"roster.lock.json")!=fingerprint(folder,("sources.json","roster.json")):
        raise ValueError("changed visible register or drawings")
    return evaluate(read(folder/"roster.json"),read(folder/"building.json"),read(folder/"sources.json"))


def bind(folder):
    result=rerun(folder)
    save(folder/"network.json",result)
    print(json.dumps(dict(starts=len(result["routes"]),summary=result["summary"],
                          faults=len(result["faults"]),links=len(result["edges"]),
                          terminals=len(result["terminals"])),ensure_ascii=False))


def audit(folder,scope,decisions,frozen):
    data=rerun(folder)
    require(read(folder/"network.json")==json.loads(json.dumps(data)), "stored network differs from replay")
    roster=read(folder/"roster.json")
    frames=unique(roster["frames"],"id")
    by={key(d):d for d in scope}
    done={key(d):d for d in decisions}
    tasks={key(t):t for t in data["routes"]}
    gaps=[]
    expected=set()
    for obj in roster["objects"]:
        for check in obj["checks"]:
            k=obj["id"],check
            expected.add(k)
            if k not in by or frames[obj["frame"]]["source"] not in by[k]["sources"]:
                gaps.append([*k,"expected visible object missing or wrong drawing"])
    for row in frozen:
        k=key(row)
        if k[0].split("/")[0] in {"door","flight","route"} and k not in expected:
            gaps.append([*k,"absent from independent object inventory"])
    for item in roster["objects"]:
        if item.get("no_route") and not any(done.get((item["id"],c),{}).get("state")=="X"
                                            for c in item["checks"]):
            gaps.append([item["id"],"origin exclusion not corroborated"])
    for k,row in by.items():
        if k[1]=="出梯门序" and k not in tasks:
            gaps.append([*k,"missing full-building task"])
    for t in data["controls"]:
        if not t["match"]:
            gaps.append([t["origin"],t["target"],"failed independent probe"])
    for t in data["tables"]:
        if t["state"]=="U" or done.get(key(t),{}).get("state")!=t["state"]:
            gaps.append([*key(t),"unresolved or changed table comparison"])
    for k,t in tasks.items():
        d=done.get(k,{})
        if "network" in d:
            gaps.append([*k,"local network cannot replace the whole graph"])
        if d.get("state") in ("P","R") and t["flags"]:
            gaps.append([*k,"unresolved route",t["flags"]])
        if d.get("state")=="P" and t["signals"]:
            gaps.append([*k,"no verified forward route, check directional requirements separately"])
        if d.get("reverse_door") and d["reverse_door"] not in t["analysis"]["reverse"]:
            gaps.append([*k,"alternative route or reverse not demonstrated"])
    waived=unique(read(folder/"building.json").get("dispositions",[]),"id")
    for who,what,why in data["faults"]:
        # Failed input validation cannot be waved through by a text explanation.
        v=waived.get(who,{})
        d=done.get((who,v.get("check")),{})
        if what not in ("exit","unconnected") or not filled(v,"proof","check") or d.get("state") not in ("X","B"):
            gaps.append([who,what,why])
    return dict(summary=data["summary"],gaps=gaps,starts=len(tasks),controls=len(data["controls"]),
                links=len(data["edges"]),terminals=len(data["terminals"])),tasks


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("index","run"))
    ap.add_argument("folder",type=Path)
    args=ap.parse_args()
    (index if args.action=="index" else bind)(args.folder)
