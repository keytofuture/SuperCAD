# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Reconcile pre-registered physical levels, dwellings and technical interfaces."""
from math import dist, isclose, isfinite
from knowledge_access import require, unique
from plan_checks import point
from registration import align, project
from review_basis import filled, key

DOMAINS = {"structure":"结构", "water":"给排水与消防水", "air":"暖通与防排烟",
           "power":"电气与供电", "control":"消防联动"}


def fit_pair(pair, a, b):
    left, right = pair["controls"]
    u, v = map(point, pair["holdout"])
    tol = pair["tolerance"]
    fit = align(left, right, tol)
    require(all(dist(p, point(q)) > tol for p, side in ((u,left),(v,right)) for q in side.values()),
            "holdout reuses controls")
    require(dist(project(fit,u),v) <= tol, "failed independent control")
    delta = dist(project(fit,a["xy"]), point(b["xy"]))
    require(isclose(pair["distance"],delta,rel_tol=0,abs_tol=tol), "wrong registered offset")
    return delta


def margin(heights):
    fields = ("floor","sill","opening","upper_slab","beam","offset","allowance","margin")
    require(filled(heights,"datum","proof") and all(type(heights[f]) in (int,float)
            and isfinite(heights[f]) for f in fields), "height evidence, datum or units")
    require(heights["opening"]>0 and heights["beam"]>0 and heights["allowance"]>=0, "invalid section")
    bottom = heights["upper_slab"] + heights["offset"] - heights["beam"]
    top = heights["floor"] + heights["sill"] + heights["opening"]
    net = bottom - top - heights["allowance"]
    require(isclose(net,heights["margin"],rel_tol=0,abs_tol=0.01), "wrong signed margin")
    return net


def audit(roster, scope, decisions):
    h = roster["housing"]
    expected = {key(s):s for s in scope if s["family"]=="interface"}
    if h["mode"]=="special" and not expected:
        return dict(levels=0, homes=0, rows=[])
    full = h["mode"]=="full"
    levels = unique(h["levels"],"id")
    objects = unique(roster["objects"],"id")
    frames = unique(roster["frames"],"id")
    zones = unique(h["zones"],"id")
    origins = {r["origin"] for r in roster["routes"]}
    owners, used, locations, rows, seen = set(), set(), set(), [], set()
    checks = {key(d):d for d in decisions}
    domains, frame_levels = {}, {f:set() for f in frames}
    for name, floor in levels.items():
        label = (floor["building"],floor.get("unit",""),floor["level"])
        require(filled(floor,"building","level","proof") and label not in locations,
                "duplicate or unproved physical level "+name)
        locations.add(label)
        sheets = set(floor["frames"])
        require(sheets and sheets<=frames.keys(), "unregistered floor frame "+name)
        used.update(sheets)
        for f in sheets:
            frame_levels[f].add(name)
        for ident in floor["homes"]:
            z = zones[ident]
            require(ident not in owners and z["role"]=="home" and
                    any(objects[o]["frame"] in sheets for o in z["objects"]), "home mapping "+ident)
            if full:
                require(origins.intersection(z["objects"]), "no dwelling route "+ident)
            owners.add(ident)
        excluded = floor.get("excluded",{})
        require(excluded.keys()<=DOMAINS.keys() and filled(excluded,*excluded), "missing exclusion proof "+name)
        domains[name] = set(excluded)
        if excluded:
            rows.append([" ".join(filter(None,label))+" · 排除",
                         "。".join(DOMAINS[k]+"　"+v for k,v in excluded.items()),
                         "X　有据排除"])
    for obj in objects.values():
        if obj["id"] in origins or obj["kind"] in ("landing","room","door","exit"):
            require(len(frame_levels[obj["frame"]])<=1, "expand floor instances "+obj["frame"])
    require(levels and (not full or used==frames.keys()), "unmapped frame or no levels")
    if full:
        require(owners=={z for z in zones if zones[z]["role"]=="home"}, "missing household")
    for pair in h["interfaces"]:
        k = key(pair)
        require(k in expected and k not in seen, "duplicate or unexpected interface "+str(k))
        seen.add(k)
        floor, domain = pair["level"], pair["domain"]
        level = levels[floor]
        require(domain in DOMAINS or (domain=="other" and filled(pair,"specialty")), "unknown trade")
        require(domain not in level.get("excluded",{}), "contradictory domain "+floor)
        if domain in DOMAINS:
            domains[floor].add(domain)
        a, d = objects[k[0]], checks[k]
        method = pair["method"]
        require(a["frame"] in level["frames"] and filled(pair,"proof","scenario","left","right")
                and pair["left"].strip()!=pair["right"].strip(), "unsupported interface "+str(k))
        sources = set(expected[k]["sources"])
        fa = frames[a["frame"]]
        require(fa["source"] in sources and a.get("discipline",fa.get("discipline"))==pair["left"],
                "missing primary drawing or wrong discipline")
        if method in ("missing","exclude"):
            require(not pair.get("peer") and "heights" not in pair, "unsupported counterpart")
            if method=="missing":
                require(d["state"] in ("B","Y") and filled(d,"searched","missing","next"),
                        "missing counterpart requires search and open decision")
            else:
                require(d["state"]=="X" and filled(d,"exclusion"), "interface exclusion")
            peer = "待补" if method=="missing" else "不适用"
        else:
            b = objects[pair["peer"]]
            fb = frames[b["frame"]]
            require(b!=a and fb["source"] in sources and filled(pair,"match")
                    and b.get("discipline",fb.get("discipline"))==pair["right"], "untraced peer")
            peer_level = pair.get("heights",{}).get("support",pair.get("peer_level",floor))
            require(peer_level in frame_levels[b["frame"]], "wrong peer level")
            if peer_level!=floor and "heights" not in pair:
                require(filled(pair,"relation"), "unproved cross-level trace")
            if d["state"]=="N":
                facts=d.get("conflict",[])
                require(len(facts)==2 and all(t.get("object")==o["id"] and t["source"]==f["source"]
                        for t,o,f in zip(facts,(a,b),(fa,fb))), "conflict not bound to paired objects")
            require(method in ("overlay","trace","section"), "unknown interface method")
            if method=="overlay":
                fit_pair(pair,a,b)
            if "heights" in pair:
                heights = pair["heights"]
                upper = levels[heights["support"]]
                require(filled(heights,"relation") and b["frame"] in upper["frames"],
                        "unverified supporting level")
                clearance = margin(heights)
                require(clearance>=0 or d["state"]!="P" or filled(d,"resolution"),
                        "negative margin passed without resolution")
            peer = b["frame"]+" / "+b["id"]
        label = " ".join(filter(None,(level["building"],level.get("unit"),level["level"])))
        rows.append([label+" · "+DOMAINS.get(domain,pair.get("specialty")),
                     f'{pair["left"]} {a["frame"]} / {a["id"]} ↔ {pair["right"]} {peer}。'
                     +pair["scenario"]+"。"+pair.get("match",pair["proof"]),
                     (d.get("ref") or {"P":"本项满足","X":"排除"}.get(d["state"],d["state"]))+"　"+d["evidence"]])
    require(seen==expected.keys(), "interface ledger mismatch "+str(sorted(expected.keys()-seen)))
    if full:
        for name, covered in domains.items():
            require(covered==DOMAINS.keys(), "unaccounted interfaces "+name+str(sorted(DOMAINS.keys()-covered)))
    return dict(levels=len(levels), homes=len(owners), interfaces=len(seen), rows=rows)
