# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Planar floor registration. No scaling, reflection or assumed floor offset."""
from collections import Counter
from itertools import combinations
import math
from plan_checks import point


def project(result, xy):
    x,y=point(xy)
    c,s=result['cs']
    dx,dy=result['offset']
    return (c*x-s*y+dx,s*x+c*y+dy)


def align(source,target,tolerance):
    """Rigid consensus on separately identified homologous anchors, never stair names."""
    if not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError("positive tolerance required")
    names=sorted(set(source)&set(target))
    if len(names)<3 or any(not isinstance(n,str) or not n.strip() for n in names):
        raise ValueError("three named common controls required")
    p=[complex(*point(source[n])) for n in names]
    q=[complex(*point(target[n])) for n in names]
    def support(rot,trans):
        return tuple(i for i,(a,b) in enumerate(zip(p,q)) if abs(a*rot+trans-b)<=tolerance)
    def distributed(idx,pts):
        a=pts[idx[0]]
        u=max((pts[i]-a for i in idx),key=abs)
        return abs(u)>tolerance and max(abs(((pts[i]-a)/u).imag)*abs(u) for i in idx)>tolerance
    def fit(idx):
        a=sum(p[i] for i in idx)/len(idx)
        b=sum(q[i] for i in idx)/len(idx)
        z=sum((p[i]-a).conjugate()*(q[i]-b) for i in idx)
        if not z:
            raise ValueError("degenerate fit")
        return z/abs(z),b-z/abs(z)*a
    candidates={}
    tested=set()
    for i,j in combinations(range(len(p)),2):
        a,b=p[j]-p[i],q[j]-q[i]
        if min(abs(a),abs(b))<=tolerance or abs(abs(a)-abs(b))>2*tolerance:
            continue
        rot=(b/a)/abs(b/a)
        idx=support(rot,(q[i]+q[j]-rot*(p[i]+p[j]))/2)
        if idx in tested or len(idx)<3 or 2*len(idx)<=len(names):
            continue
        tested.add(idx)
        rot,shift=fit(idx)
        idx=support(rot,shift)
        if len(idx)<3 or 2*len(idx)<=len(names) or not all(distributed(idx,pts) for pts in (p,q)):
            continue
        rot,shift=fit(idx)
        if support(rot,shift)!=idx:
            continue
        candidates[idx]=(rot,shift)
        if len(idx)==len(names):
            break
    if not candidates:
        raise ValueError("no non-collinear majority of control points")
    top=max(map(len,candidates))
    best=[k for k in candidates if len(k)==top]
    if len(best)>1:
        raise ValueError("ambiguous registration")
    idx=best[0]
    rot,shift=candidates[idx]
    residuals={n:abs(a*rot+shift-b) for n,a,b in zip(names,p,q)}
    return dict(cs=[rot.real,rot.imag],offset=[shift.real,shift.imag],
                inliers=[names[i] for i in idx],residuals=residuals,
                rms=math.sqrt(sum(residuals[names[i]]**2 for i in idx)/len(idx)))


def translation_controls(source,target,tolerance):
    """Unlabelled, same-axis point sets. Return a hypothesis for independent controls only."""
    from scipy.spatial import cKDTree
    if not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError("positive tolerance required")
    a=sorted({point(p) for p in source})
    b=sorted({point(p) for p in target})
    if min(len(a),len(b))<3:
        raise ValueError("insufficient landmarks")
    votes=Counter((round((u-x)/tolerance),round((v-y)/tolerance)) for x,y in a for u,v in b)
    tree=cKDTree(b)
    fits={}
    for (i,j),n in votes.most_common(24):
        if n<2:
            break
        matches=tree.query_ball_point([(x+i*tolerance,y+j*tolerance) for x,y in a],tolerance)
        unique=Counter(v[0] for v in matches if len(v)==1)
        pairs=[(k,v[0]) for k,v in enumerate(matches) if len(v)==1 and unique[v[0]]==1]
        if len(pairs)>=3:
            fits[tuple(pairs)]=len(pairs)
    if not fits or list(fits.values()).count(max(fits.values()))!=1:
        raise ValueError("missing or tied offset votes")
    pairs=max(fits,key=fits.get)
    return ({str(i):a[i] for i,j in pairs},{str(i):b[j] for i,j in pairs})


def pair_landings(transform, source, target, minimum_overlap):
    """Mutually unique landing footprints. Geometry is insufficient to approve flow."""
    from shapely.geometry import Polygon
    if not 0<minimum_overlap<=1:
        raise ValueError("invalid overlap fraction")
    def polygon(points):
        p=Polygon(points)
        if not p.is_valid or p.area<=0:
            raise ValueError("invalid footprint")
        return p
    lower={k:polygon(v) for k,v in target.items()}
    candidates={}
    for name,ring in source.items():
        p=polygon([project(transform,v) for v in ring])
        ratios={k:p.intersection(q).area/max(p.area,q.area) for k,q in lower.items()}
        candidates[name]={k:r for k,r in ratios.items() if r>=minimum_overlap}
    count=Counter(k for hits in candidates.values() for k in hits)
    return {s:dict(candidates=hits,match=next(iter(hits)) if len(hits)==1 and
                   count[next(iter(hits))]==1 else None) for s,hits in candidates.items()}
