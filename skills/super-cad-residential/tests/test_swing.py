# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Synthetic tests for swing_check.sweep and swing_check.passage."""

import math
import sys
import unittest
from pathlib import Path

from shapely.geometry import LineString, box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from swing_check import arc_sector, passage, sweep


class TestSweep(unittest.TestCase):
    def test_measured_shaft_leaf_with_mirrored_turn(self):
        start = (0, -600)
        end = (300 * math.sqrt(3), -300)
        sector = arc_sector((0, 0), start, end, math.pi / 3)
        self.assertTrue(sector.covers(box(50, -450, 100, -350)))
        self.assertFalse(sector.intersects(box(500, -140, 550, -100)))
        with self.assertRaises(ValueError):
            arc_sector((0, 0), start, end, -math.pi / 3)
        reverse = arc_sector((0, 0), end, start, -math.pi / 3)
        self.assertAlmostEqual(sector.symmetric_difference(reverse).area, 0, places=5)

    def assertQuarterSector(self, geom, radius):
        self.assertTrue(geom.is_valid)
        self.assertFalse(geom.is_empty)
        quarter = math.pi * radius * radius / 4.0
        self.assertAlmostEqual(geom.area, quarter, delta=0.05 * quarter)

    def test_positive_negative_and_mirror(self):
        hx, hy, r = 300.0, 400.0, 1000.0
        hinge = (hx, hy)
        east = (hx + r, hy)
        north = (hx, hy + r)
        south = (hx, hy - r)

        ccw = sweep(hinge, east, north)
        cw = sweep(hinge, east, south)  # mirror image across y = hy
        self.assertQuarterSector(ccw, r)
        self.assertQuarterSector(cw, r)

        cases = (
            (
                ccw,
                north,
                box(850, 950, 950, 1050),
                box(1100, 1200, 1200, 1300),
                box(hx, hy, hx + r, hy + r),
            ),
            (
                cw,
                south,
                box(850, -250, 950, -150),
                box(1100, -500, 1200, -400),
                box(hx, hy - r, hx + r, hy),
            ),
        )
        for geom, open_tip, furniture, outside, bbox in cases:
            with self.subTest(open_tip=open_tip):
                # Furniture is well inside the sector but touches neither end line.
                self.assertTrue(geom.covers(furniture))
                self.assertFalse(LineString([hinge, east]).intersects(furniture))
                self.assertFalse(
                    LineString([hinge, open_tip]).intersects(furniture)
                )
                # Outside the arc, yet still strictly inside the bounding box.
                self.assertTrue(bbox.contains(outside))
                self.assertFalse(geom.intersects(outside))

    def test_invalid_inputs_raise_value_error(self):
        bad_cases = (
            ("zero radius at closed tip", (0, 0), (0, 0), (0, 1000)),
            ("zero radius at open tip", (0, 0), (1000, 0), (0, 0)),
            ("coincident tips", (0, 0), (1000, 0), (1000, 0)),
            ("collinear rays", (0, 0), (1000, 0), (-1000, 0)),
            ("not 90 degrees", (0, 0), (1000, 0), (500, 500 * math.sqrt(3))),
            ("unequal radii", (0, 0), (1000, 0), (0, 1200)),
        )
        for label, hinge, closed_tip, open_tip in bad_cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    sweep(hinge, closed_tip, open_tip)


class TestPassage(unittest.TestCase):
    def setUp(self):
        self.floor = box(0, 0, 1200, 600)
        self.start = (200, 300)
        self.end = (1000, 300)

    def test_clear_floor_and_outside_points(self):
        self.assertTrue(
            passage(self.floor, [], self.start, self.end, 200)
        )
        self.assertFalse(
            passage(self.floor, [], (-100, 300), self.end, 100)
        )
        self.assertFalse(
            passage(self.floor, [], self.start, (1300, 300), 100)
        )
        # The center is inside, but the moving circle spills past the wall.
        self.assertFalse(
            passage(self.floor, [], (40, 300), self.end, 200)
        )

    def test_narrow_gap_is_blocked_only_when_too_wide(self):
        walls = [box(500, 0, 700, 240), box(500, 360, 700, 600)]
        # The wall gap is 120 mm wide.
        self.assertFalse(
            passage(self.floor, walls, self.start, self.end, 200)
        )
        self.assertTrue(
            passage(self.floor, walls, self.start, self.end, 60)
        )

    def test_detour_around_obstacle_with_enough_width(self):
        island = [box(500, 200, 700, 400)]
        self.assertTrue(
            passage(self.floor, island, self.start, self.end, 100)
        )

    def test_disconnected_space_cannot_pass(self):
        divider = [box(580, 0, 620, 600)]
        self.assertFalse(
            passage(self.floor, divider, self.start, self.end, 100)
        )


if __name__ == "__main__":
    unittest.main()

