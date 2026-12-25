# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Screen opening leaves against finite transverse edges. No regulatory defaults."""
from math import dist, isfinite, radians, sin
from plan_checks import point, unit, sub, dot
from shapely import LineString, STRtree, Point
from shapely.ops import nearest_points


def scan(doors, edges, reach, angle=8):
    """doors[key]={jambs:[p,q], leaves:[[hinge,tip],...]}; edges=[(key,p,q),...].
    Coordinates must be in the same registered plan and units. Returns candidates only.
    """
    if not isfinite(reach) or reach<=0 or not 0<=angle<45:
        raise ValueError("invalid search distance or parallelism")
    edges=list(edges)
    lines=[LineString([point(a),point(b)]) for _,a,b in edges]
    if any(not l.length for l in lines):
        raise ValueError("zero edge")
    tree=STRtree(lines)
    result={}
    for key,door in doors.items():
        a,b=map(point,door["jambs"])
        axis=unit(sub(b,a))
        width=dist(a,b)
        normal=(-axis[1],axis[0])
        anchor=[(x+y)/2 for x,y in zip(a,b)]
        spans=[]
        for i in tree.query(LineString([a,b]).buffer(reach)):
            name,p,q=edges[i]
            if abs(dot(unit(sub(q,p)),normal))>sin(radians(angle)):
                continue
            lo,hi=sorted(dot(sub(x,a),axis) for x in [p,q])
            overlap=min(hi,width)-max(lo,0)
            if overlap<=0:
                continue
            offset=sum(dot(sub(x,a),normal) for x in [p,q])/2
            if abs(offset)>reach:
                continue
            for j,(h,t) in enumerate(door["leaves"]):
                leaf=LineString([point(h),point(t)])
                if not leaf.length:
                    raise ValueError("zero leaf")
                u,v=nearest_points(leaf,lines[i])
                projection=dot(sub(t,h),normal)
                spans.append(dict(edge=name,leaf=j,endpoints=[p,q],hinge=h,tip=t,
                        depth=abs(offset),projection=abs(projection),overlap=overlap,
                        toward=projection*offset>0,edge_length=lines[i].length,
                        distance=u.distance(v),tip_clearance=Point(t).distance(lines[i]),
                        measure=[list(u.coords[0]),list(v.coords[0])]))
        spans.sort(key=lambda s:(s["distance"],s["depth"],s["leaf"],str(s["edge"])))
        result[key]=dict(anchor=anchor,width=width,leaves=len(door["leaves"]),
                         candidates=spans,needs_trace=not bool(spans))
    return result

