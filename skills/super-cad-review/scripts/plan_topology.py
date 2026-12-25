# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Candidate space graph, station cuts and walk witnesses from one visible plan.
Requires Shapely 2.1. All coordinates must be registered in a common frame.
"""
import math
from collections import defaultdict, deque

import shapely as sh
from shapely.geometry import Point, LineString, Polygon, box
from plan_checks import point, unit, sub, dot
from section_survey import Survey, offset, left


def pieces(g):
    if g.is_empty:
        return
    if g.geom_type=="Polygon":
        yield g
    elif hasattr(g,'geoms'):
        for v in g.geoms:
            yield from pieces(v)


def walk(face, start, end, radius):
    """Polyline witness in a polygon eroded by radius. Does not certify an entire route."""
    if not math.isfinite(radius) or radius<0:
        raise ValueError('invalid clearance')
    a,b=Point(point(start)),Point(point(end))
    free=face.buffer(-radius,quad_segs=12) if radius else face
    poly=next((p for p in pieces(free) if p.covers(a) and p.covers(b)),None)
    if poly is None:
        return []
    if poly.covers(LineString([start,end])):
        return [start,end]
    tris=list(pieces(sh.constrained_delaunay_triangles(poly)))
    adj=defaultdict(list)
    common={}
    start_i=end_i=None
    for i,t in enumerate(tris):
        if t.covers(a):
            start_i=i
        if t.covers(b):
            end_i=i
        pts=list(t.exterior.coords)
        for u,v in zip(pts,pts[1:]):
            key=tuple(sorted((u,v)))
            if key in common:
                j=common[key]
                mid=((u[0]+v[0])/2,(u[1]+v[1])/2)
                adj[i].append((j,mid))
                adj[j].append((i,mid))
            else:
                common[key]=i
    if start_i is None or end_i is None:
        return []
    q=deque([start_i])
    prev={start_i:None}
    while q:
        i=q.popleft()
        if i==end_i:
            line=[end]
            while prev[i] is not None:
                i,mid=prev[i]
                line.append(mid)
            line.append(start)
            return line[::-1] if poly.covers(LineString(line)) else []
        for j,mid in adj[i]:
            if j not in prev:
                prev[j]=(i,mid)
                q.append(j)
    return []


class FloorGraph:
    """Finite cells for walking only, separately indexed actual control segments for widths."""
    def __init__(self,bounds,segments,openings,eps,voids=()):
        self.frame=box(*bounds)
        self.eps=eps
        if not self.frame.is_valid or not math.isfinite(eps) or eps<=0:
            raise ValueError('invalid bounds or tolerance')
        self.reach=math.dist(bounds[:2],bounds[2:])+eps
        self.openings=openings
        self.hard=list(segments)
        gates=[]
        leaves=[]
        for tag,d in openings.items():
            a,b=map(point,d['jambs'])
            if math.dist(a,b)<=2*eps:
                raise ValueError('invalid portal '+tag)
            gates.append(('portal:'+tag,a,b))
            for hinge,tip in d.get('leaves',[]):
                leaves.append(('leaf:'+tag,point(hinge),point(tip)))
        masks=[]
        for ring in voids:
            p=Polygon(ring)
            if not p.is_valid or not p.area:
                raise ValueError('invalid void')
            masks.append(p)
            pts=list(p.exterior.coords)
            self.hard.extend(('void',a,b) for a,b in zip(pts,pts[1:]))
        self.controls=Survey(self.hard+gates+leaves,eps)
        lines=[LineString([point(a),point(b)]) for _,a,b in self.hard+gates if math.dist(a,b)>eps]
        # A tiny buffer seals drafting cracks and preserves dangles. Never measure its edge.
        barriers=sh.union_all(sh.buffer(lines,eps,cap_style='square',join_style='mitre'))
        self.free=self.frame.difference(sh.union_all([barriers,*masks]))
        self.faces=list(pieces(self.free))
        self.index=sh.STRtree(self.faces)
        self.leaks={i for i,p in enumerate(self.faces) if p.intersects(self.frame.boundary)}

    def locate(self,xy):
        result=self.index.query(Point(point(xy)),predicate='within')
        return int(result[0]) if len(result)==1 else None

    def portals(self,depth):
        """Station beyond reveals. Reject crossed obstacles and ambiguous side assignments."""
        if not math.isfinite(depth) or depth<=self.eps:
            raise ValueError('invalid side depth')
        result={}
        for tag,d in self.openings.items():
            a,b=d['jambs']
            tangent=unit(sub(b,a))
            n=left(tangent)
            pairs=[]
            probes=[]
            for f in (.3,.5,.7):
                root=offset(a,sub(b,a),f)
                pair=[]
                for side in (-1,1):
                    v=(side*n[0],side*n[1])
                    hits=self.controls.cast(root,v,depth)
                    blocked=any(s>self.eps and not h.startswith('leaf:') for s,h,_,_ in hits)
                    xy=offset(root,v,depth)
                    pair.append(None if blocked else self.locate(xy))
                pairs.append(tuple(pair))
                probes.append([offset(root,n,-depth),offset(root,n,depth)])
            u,v=pairs[1]
            if len(set(pairs))>1 or None in (u,v) or u==v:
                status='ambiguous'
            elif u in self.leaks or v in self.leaks:
                status='unbounded'
            else:
                status='paired'
            result[tag]=dict(status=status,faces=[u,v],samples=pairs,points=probes[1])
        return result

    def connect(self,depth,passable):
        """Build adjacency only through reviewed passable openings with two stable faces."""
        ports=self.portals(depth)
        graph=defaultdict(list)
        for tag in passable:
            p=ports[tag]
            if p['status']=='paired':
                u,v=p['faces']
                graph[u].append((tag,v))
                graph[v].append((tag,u))
        return dict(graph)

    def route(self,graph,source,targets):
        """Candidate ordered portal list to each reachable destination, not a safety finding."""
        root=self.locate(source)
        if root is None or root in self.leaks:
            return {}
        paths={root:[]}
        queue=deque([root])
        while queue:
            u=queue.popleft()
            for tag,v in graph.get(u,[]):
                if v not in paths and v not in self.leaks:
                    paths[v]=paths[u]+[tag]
                    queue.append(v)
        return {key:paths[self.locate(p)] for key,p in targets.items() if self.locate(p) in paths}

    def band(self,tag,leaf,travel,inward,run,width):
        """One-sided lower bound from the tip along a verified travel normal.
        run=(backward,forward). Ignore only the incident leaf at the exact boundary.
        """
        axis=unit(travel)
        n=unit(inward)
        lo,hi=run
        if not all(math.isfinite(x) and x>2*self.eps for x in (lo,hi,width)):
            raise ValueError("invalid band extent")
        if abs(dot(axis,n))>1e-7:
            raise ValueError("need a transverse normal")
        tip=self.openings[tag]['tips'][leaf]
        a=offset(tip,axis,-lo)
        b=offset(tip,axis,hi)
        ring=[a,b,offset(b,n,width),offset(a,n,width)]
        band=Polygon(ring)
        inside=band.buffer(-self.eps)
        hits=[]
        for i in self.controls.tree.query(inside,predicate='intersects'):
            hits.append(self.controls.tags[i])
        centre=offset(tip,n,width/2)
        face=self.locate(centre)
        on_plan=self.frame.contains(band)
        if face is None or not on_plan or face in self.leaks:
            status='unverified-face'
        elif hits or not self.faces[face].covers(band.buffer(-2*self.eps)):
            status='obstructed'
        else:
            status='clear-candidate'
        return dict(status=status,ring=ring,controls=sorted(set(hits)),face=face,
                    checked_inner_width=width-4*self.eps)

    def recover(self,tag,step,travel=None):
        """Probe actual tip, both neighbouring stations and optional transverse directions.
        Do not use travel-normal candidates as a width without verifying both sides.
        """
        if step<=self.eps or not math.isfinite(step):
            raise ValueError('invalid spacing')
        door=self.openings[tag]
        a,b=door['jambs']
        axis=unit(sub(b,a))
        n=left(axis)
        rows=[]
        for leaf,tip in enumerate(door.get('tips',[])):
            sign=dot(sub(tip,a),n)
            if abs(sign)<=self.eps:
                rows.append(dict(leaf=leaf,manual='unclear leaf side'))
                continue
            forward=n if sign>0 else (-n[0],-n[1])
            rays=[('projection',forward)]
            if travel is not None:
                t=left(unit(travel))
                rays.extend([('left',t),('right',(-t[0],-t[1]))])
            for mode,direction in rays:
                for delta in (0,-step,step):
                    p=offset(tip,left(direction),delta)
                    if not self.frame.contains(Point(p)):
                        rows.append(dict(leaf=leaf,manual='outside frame'))
                        continue
                    hits=self.controls.cast(p,direction,self.reach)
                    hits=[(dist,h,q,kind) for dist,h,q,kind in hits
                          if h!='leaf:'+tag and (q is None or self.frame.covers(Point(q)))]
                    # Stop at a facing portal, but retain the simultaneous open leaf as its own case.
                    hits.sort(key=lambda r:(round(r[0],7),not r[1].startswith('portal:')))
                    solid=next((r for r in hits if not r[1].startswith('leaf:')),None)
                    hit=hits[0] if hits else None
                    cell=self.locate(offset(p,direction,self.eps*2))
                    if cell is None:
                        status='on-boundary'
                    elif hit is None:
                        status='no-hit'
                    elif hit[3]=='overlap' or hit[0]<=self.eps:
                        status='contact'
                    elif cell in self.leaks:
                        status='unbounded'
                    elif hit[1].startswith('portal:'):
                        status='opposite-opening'
                    elif hit[1].startswith('leaf:'):
                        status='simultaneous'
                    else:
                        status='candidate'
                    rows.append(dict(leaf=leaf,tip=tip,origin=p,mode=mode,delta=delta,
                                     face=cell,status=status,first=hit,fixed_or_opening=solid))
        return rows

def reconstruct(bounds,segments,openings,eps,depth,step,voids=(),seeds=None):
    """Two tolerance trials, with stable side labels from visible point seeds."""
    snapshots=[]
    for tol in (eps,eps/2):
        model=FloorGraph(bounds,segments,openings,tol,voids)
        labels=defaultdict(list)
        for code,p in (seeds or {}).items():
            i=model.locate(p)
            if i is not None:
                labels[i].append(code)
        sides=model.portals(depth)
        for tag,row in sides.items():
            row["labels"]=[sorted(labels.get(i,[])) for i in row["faces"]]
            row["areas"]=[None if i is None or i in model.leaks else model.faces[i].area
                          for i in row["faces"]]
            if tol==eps:
                row["recovery"]=model.recover(tag,step,openings[tag].get("travel"))
        snapshots.append(sides)
    for tag,record in snapshots[0].items():
        other=snapshots[1][tag]
        record["repeat"]=other
        record["stable_labels"]=(record["status"]==other["status"]=="paired"
                                 and all(record["labels"]) and record["labels"]==other["labels"])
    return snapshots[0]
