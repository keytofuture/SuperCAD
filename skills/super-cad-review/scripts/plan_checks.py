# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Plan geometry on verified, same-unit XY inputs. No project limits or CAD connections."""
import json
import math
import sys
from pathlib import Path


def point(p):
    x, y = p
    if not all(type(n) in (int, float) and math.isfinite(n) for n in (x, y)):
        raise ValueError("finite XY required")
    return x, y


def sub(p, q):
    x, y = point(p)
    a, b = point(q)
    return x - a, y - b


def dot(u, v):
    return u[0] * v[0] + u[1] * v[1]


def unit(u):
    length = math.hypot(*point(u))
    if not length:
        raise ValueError("zero-length direction")
    return u[0] / length, u[1] / length


def transform(p, base, insert, scale, degrees):
    """One planar INSERT in +Z WCS, including negative scales. Apply inner first."""
    dx, dy = sub(p, base)
    sx, sy = point(scale)
    if not sx or not sy or not math.isfinite(degrees):
        raise ValueError("invalid transform")
    x, y = point(insert)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return x + c * dx * sx - s * dy * sy, y + s * dx * sx + c * dy * sy


def crossing(jambs, before, after, tips, tolerance):
    """Door line separates spaces. Tips must be verified ends in the open position."""
    a, b = jambs
    u = unit(sub(b, a))
    n = -u[1], u[0]
    if not tips or tolerance < 0 or not math.isfinite(tolerance):
        raise ValueError("supply open tips and tolerance")
    def side(p):
        return dot(sub(p, a), n)
    entry, exit_side = side(before), side(after)
    if min(abs(entry), abs(exit_side)) <= tolerance or entry * exit_side >= 0:
        raise ValueError("path points must straddle the door line")
    t = entry / (entry - exit_side)
    direction = sub(after, before)
    hit = [before[k] + t * direction[k] for k in (0, 1)]
    along = dot(sub(hit, a), u)
    if not tolerance < along < math.dist(a, b) - tolerance:
        raise ValueError("path misses the clear opening; use local approach points")
    projections = [side(p) * (1 if exit_side > 0 else -1) for p in tips]
    return {"crossing": hit, "signed_projection": projections,
            "swing": ["forward" if p > tolerance else "reverse" if p < -tolerance
                      else "uncertain" for p in projections]}


def section(start, end, occupied, tolerance):
    """Contiguous openings after union of projected intervals at ONE station."""
    width = math.dist(point(start), point(end))
    axis = unit(sub(end, start))
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("invalid station tolerance")
    spans = []
    for p, q in occupied:
        for v in (sub(p, start), sub(q, start)):
            if abs(dot(v, (-axis[1], axis[0]))) > tolerance:
                raise ValueError("obstacle outside section; intersect at this station first")
        a, b = sorted(dot(sub(x, start), axis) for x in (p, q))
        if max(0, a) < min(b, width):
            spans.append((max(0, a), min(b, width)))
    position, free = 0.0, []
    for a, b in sorted(spans):
        if a > position:
            free.append((position, a))
        position = max(position, b)
    if position < width:
        free.append((position, width))
    return {"width": width, "intervals": free,
            "largest": max((b - a for a, b in free), default=0)}


def enclosure(loop, holes=()):
    """Closed straight-sided inner perimeter. Envelope dimensions only for rectangles."""
    from shapely.geometry import Polygon
    if any(point(ring[0]) != point(ring[-1]) for ring in [loop, *holes]):
        raise ValueError("explicitly close measured boundaries first")
    poly = Polygon([point(p) for p in loop], [[point(p) for p in h] for h in holes])
    if not poly.is_valid or poly.is_empty or poly.area <= 0:
        raise ValueError("invalid perimeter or void")
    outline = poly.minimum_rotated_rectangle
    coords = list(outline.exterior.coords)
    spans = sorted(math.dist(coords[k], coords[k+1]) for k in (0, 1))
    return {"area": poly.area, "envelope": spans,
            "rectangular": not holes and math.isclose(poly.area, outline.area, rel_tol=1e-9)}


def clip_room(lines, seed, closures=()):
    """Polygonize selected finished-face segments and reviewed virtual portal closures."""
    from shapely.geometry import Point, LineString
    from shapely.ops import polygonize, unary_union
    segments = [LineString([point(p), point(q)]) for p, q in [*lines, *closures]]
    cells = [c for c in polygonize(unary_union(segments)) if c.contains(Point(point(seed)))]
    if len(cells) != 1:
        raise ValueError("seed not inside one cell; inspect leaks, junctions and seed")
    cell = cells[0]
    loop = list(cell.exterior.coords)
    holes = [list(h.coords) for h in cell.interiors]
    return dict(enclosure(loop, holes), loop=loop, holes=holes)


def compare(low, high, op, limit):
    point((low, high))
    if low > high or op not in (">=", ">", "<=", "<") or not math.isfinite(limit):
        raise ValueError("invalid bounded comparison")
    import operator
    test = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}[op]
    results = test(low, limit), test(high, limit)
    return "meets" if all(results) else "fails" if not any(results) else "undecided"


if __name__ == "__main__":
    funcs = {fn.__name__: fn for fn in (transform, crossing, section, enclosure, clip_room, compare)}
    if len(sys.argv) != 2:
        sys.exit("usage: python plan_checks.py cases.json")
    cases = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    if not isinstance(cases, list) or not cases:
        sys.exit("expected nonempty list")
    for i, case in enumerate(cases):
        if case.get("op") not in funcs:
            sys.exit(f"unknown operation at {i}")
        try:
            result = funcs[case["op"]](**case["args"])
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            sys.exit(f"invalid case {i}: {exc}")
        print(json.dumps({"index": i, "result": result}, allow_nan=False))
