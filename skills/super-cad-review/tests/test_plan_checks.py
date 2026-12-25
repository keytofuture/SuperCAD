# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from plan_checks import crossing, section, transform, compare, enclosure, clip_room


class GeometryTest(unittest.TestCase):
    def test_path_reverses_but_symbol_does_not(self):
        ab = [(0,0), (6,0)]
        before, after = (3,-2), (3,2)
        tip = transform((1,2), (0,0), (0,0), (-1,-1), 180)
        self.assertEqual(crossing(ab, before, after, [tip], .01)["swing"], ["forward"])
        self.assertEqual(crossing(ab[::-1], after, before, [tip], .01)["swing"], ["reverse"])
        self.assertEqual(crossing(ab, before, after, [(1,0)], .01)["swing"], ["uncertain"])
        with self.assertRaises(ValueError):
            crossing(ab,(8,-1),(8,1),[tip],0)

    def test_mirror_and_rotation(self):
        q = transform((5,2), (3,1), (12,6), (-2,3), 90)
        self.assertAlmostEqual(q[0],9)
        self.assertAlmostEqual(q[1],2)

    def test_obstruction_union(self):
        r = section((0,0),(10,0),[((-1,0),(3,0)),((1,0),(5,0)),((8,0),(9,0))],0)
        self.assertEqual(r["intervals"], [(5,8),(9,10)])
        self.assertEqual(r["largest"],3)
        with self.assertRaises(ValueError):
            section((0,0),(10,0),[((1,1),(2,1))],.01)

    def test_bounds(self):
        self.assertEqual(compare(6,7,">=",6),"meets")
        self.assertEqual(compare(6,7,">",6),"undecided")
        self.assertEqual(compare(6,7,"<",6),"fails")

    def test_rotated_room_with_portal(self):
        p=[transform(x,(0,0),(100,50),(1,1),31) for x in [(0,0),(8,0),(8,3),(0,3),(0,2),(0,1),(0,0)]]
        seed=transform((4,1),(0,0),(100,50),(1,1),31)
        portal=(p[4],p[5])
        lines=[(a,b) for a,b in zip(p,p[1:]) if (a,b)!=portal]
        with self.assertRaises(ValueError):
            clip_room(lines,seed)
        measure=clip_room(lines,seed,[portal])
        self.assertTrue(measure["rectangular"])
        self.assertAlmostEqual(measure["area"],24)
        self.assertAlmostEqual(measure["envelope"][0],3)

    def test_hole_and_concavity(self):
        void=[(1,1),(2,1),(2,2),(1,2),(1,1)]
        room=[(0,0),(6,0),(6,3),(4,3),(4,5),(0,5),(0,0)]
        result=enclosure(room,[void])
        self.assertFalse(result["rectangular"])
        self.assertEqual(result["area"],25)
        with self.assertRaises(ValueError):
            enclosure(room[:-1])
        with self.assertRaises(ValueError):
            enclosure(room,[void,void])
