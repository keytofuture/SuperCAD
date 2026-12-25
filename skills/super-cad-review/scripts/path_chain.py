# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Join evidenced, directed floor segments. Never infer a safe endpoint or circulation."""
from collections import defaultdict, deque
from plan_checks import crossing


def label(row, key):
    v = row.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ValueError("missing " + key)
    return v.strip()


def checked(e):
    if not isinstance(e, dict):
        raise ValueError("invalid segment")
    a,b,mode = (label(e,k) for k in ("src","dst","mode"))
    label(e,"proof")
    if a == b or mode not in {"door","stair","walk"}:
        raise ValueError("invalid segment endpoints or mode")
    if mode == "stair":
        label(e,"registration")
    if mode == "door":
        label(e,"door")
        direction=label(e,"direction")
        if direction not in ("forward","reverse"):
            raise ValueError("verify crossing")
        if "geometry" in e:
            result = crossing(**e["geometry"])
            if set(result["swing"]) != {direction}:
                raise ValueError("door direction contradicts geometry")
    return a,b,mode


def verify(start, edges, safe):
    if not isinstance(start,str) or not start.strip() or not edges or not isinstance(safe,dict):
        raise ValueError("no source, path or safe destinations")
    node=start.strip()
    seen, doors, wrong = {node},set(),[]
    for e in edges:
        a,b,mode = checked(e)
        if a != node or b in seen:
            raise ValueError("discontinuity or cycle at " + node)
        if mode=="door":
            name=label(e,"door")
            if name in doors:
                raise ValueError("duplicate door " + name)
            doors.add(name)
            if label(e,"direction")=="reverse":
                wrong.append(name)
        node=b
        seen.add(node)
    if not isinstance(safe.get(node),str) or not safe[node].strip():
        raise ValueError("unverified terminal " + node)
    return wrong


def trace(starts, edges, safe):
    """Reverse search once per circulation scenario. Returns one path, not proof of uniqueness."""
    incoming=defaultdict(list)
    for e in edges:
        a,b,mode=checked(e)
        if mode=="door" and not e.get("geometry"):
            raise ValueError("trace needs measured door crossing")
        incoming[b].append((a,e))
    paths={k:[] for k,v in safe.items() if isinstance(v,str) and v.strip()}
    q=deque(paths)
    while q:
        node=q.popleft()
        for a,e in incoming[node]:
            if a not in paths:
                paths[a]=[e]+paths[node]
                q.append(a)
    result={}
    for s in starts:
        if s in result:
            raise ValueError("duplicate start " + s)
        if not paths.get(s):
            result[s]={"gap": "no verified path to a safe terminal"}
        else:
            result[s]={"segments":paths[s],"reverse":verify(s,paths[s],safe)}
    return result
