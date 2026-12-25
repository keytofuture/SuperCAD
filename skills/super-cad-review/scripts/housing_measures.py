# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Residential geometry and conditional screens. Results never assign a report colour."""
import json
import math
import sys
from pathlib import Path
from plan_checks import enclosure, point
from registration import align, project
from knowledge_access import require, unique


def bathroom_overlay(upper, lower, registration):
    """Map an upper bathroom to *all* inventoried rooms on the next lower floor in mm."""
    from shapely.geometry import Polygon
    frames = registration["frames"]
    require(len(frames) == 2 and frames[0] != frames[1] and upper["frame"] == frames[0]
            and upper["use"] == "bathroom" and lower, "identify upper bathroom and lower rooms")
    require(str(registration.get("proof", "")).strip() and registration.get("adjacent") is True,
            "visible evidence of adjacent occupied floors required")
    tol = registration["tolerance"]
    source, target = registration["controls"]
    u, v = registration["holdout"]
    require(all(math.dist(point(u), point(x)) > tol for x in source.values()) and
            all(math.dist(point(v), point(x)) > tol for x in target.values()), "holdout reused")
    transform = align(source, target, tol)
    drift = math.dist(project(transform, u), point(v))
    require(drift <= tol, "floor registration out of tolerance")

    def polygon(row, move=False):
        loop, holes = row["loop"], row.get("holes", [])
        enclosure(loop, holes)
        if move:
            def convert(ring):
                return [project(transform, p) for p in ring]
            return Polygon(convert(loop), [convert(h) for h in holes])
        return Polygon(loop, holes)

    bath = polygon(upper, True)
    rows = []
    for ident, room in unique(lower, "id").items():
        require(room["frame"] == frames[1] and ident != upper["id"], "wrong floor or room instance")
        shape = polygon(room)
        overlap = bath.intersection(shape)
        households = upper.get("home"), room.get("home")
        known = all(isinstance(k, str) and k.strip() for k in households)
        if bath.distance(shape) > tol:
            status = "separate"
        elif not known or room.get("use") not in ("bedroom", "living", "kitchen", "dining", "other"):
            status = "verify_use_or_household"
        elif households[0] == households[1]:
            status = "same_household"
        elif room["use"] == "other":
            status = "other_room"
        elif bath.buffer(-tol).intersection(shape.buffer(-tol)).area > 0:
            status = "other_household_overlap"
        else:
            status = "verify_edge"
        rows.append(dict(lower=ident, status=status, area_mm2=overlap.area,
                         witness=list(overlap.representative_point().coords[0]) if overlap.area else None))
    return dict(upper=upper["id"], transform=transform, holdout=drift, rows=rows)


def stair_branches(entry_rise_mm, fire_height_mm, sides):
    """Select independent width templates only for a shared residential indoor escape stair."""
    require(sides in ("one_rail", "two_walls", "unknown"), "check the finished sides")
    def branch(value, threshold, prefix):
        if value is not None:
            require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
                    "use nonnegative heights in mm")
        if sides == "two_walls" or (value is not None and value > threshold):
            return prefix + "standard"
        if sides == "one_rail" and value is not None:
            return prefix + "low"
        return None
    return dict(housing=branch(entry_rise_mm, 15000, "home_stair_"),
                fire=branch(fire_height_mm, 18000, "home_escape_"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python housing_measures.py cases.json")
    methods = {"bathroom_overlay": bathroom_overlay, "stair_branches": stair_branches}
    queries = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    require(isinstance(queries, list) and queries, "expected a non-empty list of cases")
    for i, q in enumerate(queries):
        print(json.dumps(dict(index=i, result=methods[q["op"]](**q["args"])), ensure_ascii=False, allow_nan=False))
