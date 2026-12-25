# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Sample verified plan segments in local coordinates. Geometry candidates only.

Use consistent drawing units per frame. A gap, a long ray or a search miss never
proves a usable width. Do not infer travel direction from an open door.
"""
import json
import math
import sys
from pathlib import Path

from shapely import STRtree
from shapely.geometry import LineString
from plan_checks import point, sub, dot, unit


def offset(p, vector, value):
    return p[0]+vector[0]*value, p[1]+vector[1]*value


def left(v):
    return -v[1], v[0]


class Survey:
    """One registered plan frame, or non-overlapping frames with isolated extents."""
    def __init__(self, segments, eps):
        if not math.isfinite(eps) or eps <= 0:
            raise ValueError("positive coordinate tolerance required")
        self.eps = eps
        self.tags, edges = [], []
        for tag, a, b in segments:
            if not isinstance(tag, str) or not tag.strip():
                raise ValueError("use source and instance identifiers")
            if math.dist(point(a), point(b)) <= eps:
                continue
            edges.append(LineString([a, b]))
            self.tags.append(tag)
        if not edges:
            raise ValueError("no usable segments")
        self.tree = STRtree(edges)

    def cast(self, start, direction, reach):
        start = point(start)
        u = unit(direction)
        if not math.isfinite(reach) or reach <= self.eps:
            raise ValueError("invalid search extent")
        ray = LineString([start, offset(start,u,reach)])
        hits = []
        for i in self.tree.query(ray):
            edge = self.tree.geometries[i]
            cut = ray.intersection(edge)
            if cut.is_empty:
                continue
            if cut.geom_type != "Point":
                hits.append((min(math.dist(p,start) for p in cut.coords),self.tags[i],None,"overlap"))
                continue
            p = (cut.x, cut.y)
            d = math.dist(p,start)
            angle = abs(dot(u,unit(sub(*edge.coords))))
            at_end = min(math.dist(p,q) for q in edge.coords) <= self.eps
            kind = "end" if at_end else "oblique" if angle > 1e-5 else "normal"
            hits.append((d,self.tags[i],p,kind))
        return sorted(hits, key=lambda v:(v[0],v[1]))

    def door(self, jambs, tips, reach, step):
        """Probe each actual leaf end and both adjacent stations; return every hit."""
        a,b = jambs
        tangent = unit(sub(b,a))
        n = left(tangent)
        if step <= self.eps or not math.isfinite(step) or not tips:
            raise ValueError("require open tips and a lateral step greater than tolerance")
        rows = []
        for idx, tip in enumerate(tips):
            proj = dot(sub(tip,a),n)
            if abs(proj) <= self.eps:
                rows.append(dict(leaf=idx,tip=tip,manual="tip on door line"))
                continue
            if reach <= abs(proj):
                raise ValueError("reach must extend beyond all tips")
            side = n if proj > 0 else (-n[0],-n[1])
            for shift in (0,-step,step):
                origin = offset(offset(tip,n,-proj),tangent,shift)
                hits = self.cast(origin,side,reach)
                rows.append(dict(leaf=idx,tip=tip,shift=shift,base=origin,depth=abs(proj),
                                 hits=[(dist-abs(proj),tag,xy,kind) for dist,tag,xy,kind in hits]))
        return rows

    def flight(self, first, last, margin, stations=(.1,.5,.9)):
        """First tread endpoints plus downstream reference, not a wall-centre width."""
        a,b = first
        axis = unit(sub(b,a))
        w = math.dist(a,b)
        along = left(axis)
        length = dot(sub(last,a),along)
        if (abs(length) <= self.eps or not math.isfinite(margin) or margin < 0
                or len(set(stations)) < 3 or not all(0 < f < 1 for f in stations)):
            raise ValueError("need three distinct interior cuts and nonzero run")
        middle = offset(a,axis,w/2)
        rows = []
        for f in sorted(stations):
            centre = offset(middle,along,length*f)
            cuts=[]
            for sign in (-1,1):
                ray = (axis[0]*sign,axis[1]*sign)
                cuts.append(self.cast(centre,ray,w/2+margin))
            rows.append(dict(station=f,centre=centre,sides=cuts))
        return rows


def main():
    if len(sys.argv)!=2:
        sys.exit("usage: python section_survey.py batch.json")
    batch = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    survey = Survey(batch["segments"],batch["eps"])
    ids=set()
    if not batch["items"]:
        raise ValueError("empty batch")
    for item in batch["items"]:
        ident = item["id"]
        if not ident or ident in ids:
            raise ValueError("missing or duplicate item")
        ids.add(ident)
        method = {"door":survey.door,"flight":survey.flight}[item["type"]]
        try:
            result={"cuts":method(**item["args"])}
        except ValueError as exc:
            result={"manual":str(exc)}
        print(json.dumps(dict(id=ident, **result), allow_nan=False))


if __name__ == "__main__":
    main()
