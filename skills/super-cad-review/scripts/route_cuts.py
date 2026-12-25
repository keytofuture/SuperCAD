# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Single-failure diagnosis on the whole actor-filtered network, not a code decision."""
from collections import defaultdict, deque
from knowledge_access import unique, require
from path_chain import checked


def analyse(start,edges,safe):
    require(isinstance(start,str) and start.strip() and start not in safe, "invalid origin")
    require(isinstance(safe,dict) and all(isinstance(k,str) and k.strip() and isinstance(v,str)
            and v.strip() for k,v in safe.items()), "invalid destination evidence")
    by=unique(edges,"id")
    outgoing=defaultdict(list)
    for edge in edges:
        a,b,mode=checked(edge)
        if mode=="door":
            require(edge.get("geometry"), "missing crossing")
        else:
            require("door" not in edge, "door label on non-door edge")
        if "share" in edge:
            require(isinstance(edge["share"],str) and edge["share"].strip(),"empty physical group")
        outgoing[a].append(edge)

    def search(skip):
        prev={start:None}
        queue=deque([start])
        while queue:
            u=queue.popleft()
            if u in safe:
                continue
            for e in outgoing[u]:
                v=e["dst"]
                if v not in prev and not skip(e):
                    prev[v]=e
                    queue.append(v)
        return prev

    def cut(skip):
        return not safe.keys() & search(skip).keys()

    result=dict(paths={},forward_paths={},nodes=[],groups=[],edges=[],doors=[],reverse=[],gap="",unreachable=[])
    parent=search(lambda e:False)
    forward=search(lambda e:e.get("direction")=="reverse")
    for dest in sorted(safe):
        if dest not in parent:
            result["unreachable"].append(dest)
            continue
        route=[]
        u=dest
        while u!=start:
            e=parent[u]
            route.append(e["id"])
            u=e["src"]
        path=list(reversed(route))
        door_ids=[by[v]["door"] for v in path if by[v]["mode"]=="door"]
        require(len(set(door_ids))==len(door_ids),"path recrosses physical door")
        result["paths"][dest]=path
        if dest in forward:
            ids=[]
            u=dest
            while u!=start:
                ids.append(forward[u]["id"])
                u=forward[u]["src"]
            result["forward_paths"][dest]=list(reversed(ids))
    if not result["paths"]:
        result["gap"]="no_terminal" if not safe else "no_edges" if not edges else "disconnected"
        return result
    # Anything common to every valid path is also on this one witness.
    witness=[by[v] for v in next(iter(result["paths"].values()))]
    for name,field in (("nodes","src"),("edges","id"),("groups","share"),("doors","door")):
        possible={e[field] for e in witness if field in e}
        for value in sorted(possible):
            if name=="nodes" and value==start:
                continue
            if cut(lambda e:e.get(field)==value):
                result[name].append(value)
    for door in result["doors"]:
        if cut(lambda e:e.get("door")==door and e["direction"]=="reverse"):
            result["reverse"].append(door)
    return result
