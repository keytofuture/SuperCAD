# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Compare normalized, independently reread schedule and CAD point records."""
import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

COLORS = {"R": 1, "Y": 2, "B": 150, "N": 2, "P": 0, "X": 0, "U": 0}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def present(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def pair(value):
    return isinstance(value, list) and len(value) == 2 and all(map(number, value))


def index(rows, source):
    require(isinstance(rows, list), f"{source}: expected an array")
    result = {}
    for i, row in enumerate(rows, start=1):
        require(isinstance(row, dict) and present(row.get("id")), f"{source}: invalid ID at {i}")
        key = row["id"].strip()
        require(key not in result, f"{source}: duplicate {key}")
        result[key] = row
    return result


def verify(schedule, markers, tolerance):
    require(number(tolerance) and tolerance >= 0, "invalid tolerance")
    rows = index(schedule, "report")
    require(rows, "empty schedule")
    points = index(markers, "CAD")
    expected = {}
    for key, row in rows.items():
        status = row.get("status")
        require(isinstance(status, str) and status in COLORS, f"{key}: invalid status")
        require(type(row.get("color")) is int and row["color"] == COLORS[status], f"{key}: report color")
        if status == "Y":
            require(present(row.get("signal")),f"{key}: no adverse evidence")
        if status in ("B","Y"):
            require(present(row.get("missing")), f"{key}: missing evidence not specified")
        require("xy" in row, f"{key}: missing xy field")
        if row["xy"] is None:
            require(present(row.get("reason")), f"{key}: unlocated without reason")
        else:
            require(pair(row["xy"]), f"{key}: invalid coordinates")
            if status in ("R", "Y","B","N"):
                require(present(row.get("drawing")),f"{key}: drawing")
                expected[key] = row
    require(points.keys() == expected.keys(),
            f"missing {sorted(expected.keys()-points.keys())}, extra {sorted(points.keys()-expected.keys())}")
    groups, layers, rings, blue = {}, {}, {}, {}
    for key, point in points.items():
        row = expected[key]
        require(pair(point.get("xy")) and math.dist(point["xy"], row["xy"]) <= tolerance, f"{key}: anchor")
        require(point.get("aci") == [row["color"]] * 3 and all(type(n) is int for n in point["aci"]),
                f"{key}: CAD colors")
        require(pair(point.get("width")) and min(point["width"]) > 0 and point.get("bold") is True,
                f"{key}: stroke or label")
        group = tuple(point.get(k) for k in ("block", "ref", "layer"))
        require(all(map(present, group)) and point.get("plot") is False, f"{key}: block or layer")
        dwg=row["drawing"]
        require(point.get("drawing")==dwg,f"{key}: wrong drawing")
        hidden=row["status"]=="B"
        require(point.get("off") is hidden, f"{key}: layer visibility")
        require(groups.setdefault(dwg,group[:2])==group[:2],f"{key}: multiple blocks or references")
        layer=group[2].casefold()
        require(layers.setdefault((dwg,hidden),layer)==layer and layers.get((dwg,not hidden))!=layer,
                f"{key}: layers not separated")
        rid=point.get("ring")
        require(present(rid), f"{key}: ring handle")
        coord=(dwg,*row["xy"])
        if hidden:
            require(blue.setdefault(coord,rid)==rid,f"{key}: duplicate blue ring")
        owner=coord if hidden else key
        require(rings.setdefault((dwg,rid),owner)==owner, f"{key}: ring reused")
    return {"records": len(rows), "status": dict(Counter(r["status"] for r in rows.values())),
            "markers": len(points), "groups": len(groups), "rings": len(rings)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("schedule", type=Path)
    parser.add_argument("markers", type=Path)
    parser.add_argument("--tolerance", type=float, required=True)
    args = parser.parse_args()
    try:
        result = verify(json.loads(args.schedule.read_text(encoding="utf-8-sig")),
                        json.loads(args.markers.read_text(encoding="utf-8-sig")), args.tolerance)
    except (OSError, ValueError, OverflowError) as exc:
        sys.exit(f"FAIL: {exc}")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
