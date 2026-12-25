# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Millimetre checks for reopened plan geometry. Requires Shapely."""
from math import atan2, cos, dist, isfinite, pi, sin

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union


def arc_sector(hinge, start, end, turn):
    """Sweep in world coordinates, using the signed angle from a real door arc."""
    x, y = hinge
    radius = dist(hinge, start)
    if not (isfinite(radius) and radius > 0 and 0 < abs(turn) <= pi):
        raise ValueError("门弧半径或转角无效")
    a = atan2(start[1] - y, start[0] - x)
    points = [(x + radius * cos(a + turn * i / 180),
               y + radius * sin(a + turn * i / 180)) for i in range(181)]
    if not dist(points[-1], end) <= 0.01:
        raise ValueError("门弧终点与半径、转角不符")
    return Polygon([hinge, *points])


def sweep(hinge, closed_tip, open_tip):
    """For exact quarter turns only. Use arc_sector for measured CAD arcs."""
    x, y = hinge
    dx, dy = closed_tip[0] - x, closed_tip[1] - y
    turn = pi / 2 if dx * (open_tip[1] - y) > dy * (open_tip[0] - x) else -pi / 2
    return arc_sector(hinge, closed_tip, open_tip, turn)


def passage(floor, obstacles, start, end, width):
    """Can a disc travel between these two centres in the same free region?"""
    if not isfinite(width) or width <= 0 or floor.is_empty or not floor.is_valid:
        raise ValueError("通行直径或可用地面无效")
    solids = list(obstacles)
    if any(x.is_empty or not x.is_valid for x in solids):
        raise ValueError("障碍物轮廓无效")
    free = floor.difference(unary_union(solids)).buffer(-width / 2, 32)
    a, b = Point(start), Point(end)
    parts = getattr(free, "geoms", [free])
    return any(part.covers(a) and part.covers(b) for part in parts)
