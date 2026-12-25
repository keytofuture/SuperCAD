# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Make actual directed walking and door links from verified free-space cells."""
from itertools import combinations
from shapely.geometry import Polygon, Point
from knowledge_access import require, unique
from plan_checks import point
from plan_topology import walk


def expand(roster,graph):
    """Only the confirmed sides of portals are used. Never close a gap across a drawing boundary."""
    objects=unique(roster["objects"],"id")
    regions=unique(graph.get("surfaces",[]),"id")
    passages=unique(graph.get("portals",[]),"id")
    generated=[]
    members={}
    for tag,region in regions.items():
        poly=Polygon(region["ring"],region.get("holes",[]))
        require(poly.is_valid and poly.area and region["radius"]>=0,"bad surface "+tag)
        ids=region["points"]
        require(len(set(ids))==len(ids) and ids,"duplicate or empty surface anchors")
        for name in ids:
            a=objects[name]
            require(a["frame"]==region["frame"] and poly.covers(Point(point(a["xy"]))),
                    "point not on its verified surface "+name)
            members.setdefault(name,set()).add(tag)
        for i,(a,b) in enumerate(combinations(ids,2)):
            if not walk(poly,objects[a]["xy"],objects[b]["xy"],region["radius"]):
                continue
            for j,(u,v) in enumerate(((a,b),(b,a))):
                generated.append(dict(region,id=f"walk/{tag}/{i}/{j}",mode="walk",src=u,dst=v))
    for tag,p in passages.items():
        a,b=p["points"]
        require(a!=b and members.get(a) and members.get(b) and members[a].isdisjoint(members[b]),
                "portal must join separate known sides")
        for j,(u,v) in enumerate(((a,b),(b,a))):
            if j==1 and not p["bidirectional"]:
                continue
            generated.append(dict(p,id=f"cross/{tag}/{j}",mode="door",src=u,dst=v,door=tag,share=tag))
    return generated


def assign_cells(model,repeat,depth,anchors):
    """Candidate grouping only. Require identical co-membership at both tolerances."""
    ports=[m.portals(depth) for m in (model,repeat)]
    points=dict(anchors)
    omitted={}
    for name,p in ports[0].items():
        if p["status"]!="paired" or ports[1][name]["status"]!="paired":
            omitted[name]="unbounded or ambiguous sides"
            continue
        for i,xy in enumerate(p["points"]):
            k=f"probe/{name}/{i}"
            require(k not in points,"duplicate probe")
            points[k]=xy
    groups=[]
    for m in (model,repeat):
        cells={}
        for k,xy in points.items():
            idx=m.locate(xy)
            if idx is not None and idx not in m.leaks:
                cells.setdefault(idx,[]).append(k)
        groups.append({name:(i,sorted(names)) for i,names in cells.items() for name in names})
    stable={}
    for name,xy in points.items():
        first,second=(g.get(name) for g in groups)
        if not first or not second or first[1]!=second[1]:
            omitted[name]="unstable or open cell"
            continue
        i,names=first
        if i not in stable:
            face=model.faces[i]
            stable[i]=dict(points=names,ring=list(face.exterior.coords),
                           holes=[list(x.coords) for x in face.interiors])
    return dict(cells=list(stable.values()),locations=points,omitted=omitted)
