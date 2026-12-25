# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Cross-sections through a verified straight circulation segment, in plan units."""
import math
from plan_checks import point, unit, dot, sub


def transverse(start, end, travel, leaves, tolerance):
    """Return clear intervals on a transverse cut. Leaves are verified base-tip segments."""
    start,end=point(start),point(end)
    normal=unit(sub(end,start))
    length=math.dist(start,end)
    if not math.isfinite(tolerance) or not 0<=tolerance<length:
        raise ValueError("invalid tolerance")
    if abs(dot(sub(end,start),unit(travel)))>tolerance:
        raise ValueError("longitudinal or oblique cut; use travel normal")
    low,high=0.,length
    for side,base,tip in leaves:
        if side not in ("start","end"):
            raise ValueError("unverified leaf side")
        # Intersect at this exact station. For a leaf parallel to the cut use its full span.
        t=unit(travel)
        a,b=dot(sub(base,start),t),dot(sub(tip,start),t)
        if min(a,b)>tolerance or max(a,b)<-tolerance:
            continue
        x,y=dot(sub(base,start),normal),dot(sub(tip,start),normal)
        if max(abs(a),abs(b))>tolerance:
            q=max(0,min(1,a/(a-b)))
            x=y=x+(y-x)*q
        if side=="start":
            low=max(low,x,y)
        else:
            high=min(high,x,y)
    return max(0.,high-low)


def classify(sides,service):
    """Physical form only. Each side is (type, boundary evidence), not a room-name guess."""
    if len(sides)!=2 or not isinstance(service,str) or not service.strip():
        return "unknown"
    tags=[]
    for tag,proof in sides:
        if not isinstance(proof,str) or not proof.strip():
            return "unknown"
        tags.append(tag)
    if tags==["room","room"]:
        return "double_loaded"
    if set(tags)=={"room","open"}:
        return "open_side"
    if set(tags)=={"room","facade"}:
        return "single_loaded"
    return "unknown"
