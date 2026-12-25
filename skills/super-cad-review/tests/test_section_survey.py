# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from section_survey import Survey


class Sampling(unittest.TestCase):
    def test_angle_and_offset(self):
        scene=Survey([("far",(-1,5),(5,5)),("oblique",(0,2),(4,4))],.001)
        rays=scene.door([(0,0),(4,0)],[(2,1)],8,.1)
        self.assertEqual(rays[0]["hits"][0],(2,"oblique",(2,3),"oblique"))
        self.assertEqual(len(rays),3)
        self.assertNotEqual(rays[1]["hits"][0][0],rays[2]["hits"][0][0])

    def test_nonhit_and_grazing(self):
        scene=Survey([("side",(0,2),(3,2))],.001)
        rays=scene.door([(0,0),(4,0)],[(3,1)],8,.2)
        self.assertEqual(rays[0]["hits"][0][-1],"end")
        self.assertFalse(rays[2]["hits"])
        self.assertIn("manual",scene.door([(0,0),(4,0)],[(3,0)],8,.2)[0])

    def test_two_sides(self):
        scene=Survey([("a",(0,0),(0,6)),("b",(4,0),(4,4))],.001)
        cuts=scene.flight([(0,0),(4,0)],(0,6),1)
        self.assertEqual([s[0][1] for s in cuts[0]["sides"]],["a","b"])
        self.assertFalse(cuts[-1]["sides"][1])
        with self.assertRaises(ValueError):
            scene.flight([(0,0),(4,0)],(0,6),1,[.5,.5,.5])

    def test_do_not_drop_obstruction(self):
        scene=Survey([("obstruction",(-1,.5),(5,.5)),("wall",(-1,6),(5,6))],.001)
        rays=scene.door([(0,0),(4,0)],[(1,1)],10,.2)
        self.assertEqual([hit[0] for hit in rays[0]["hits"]],[-.5,5])
