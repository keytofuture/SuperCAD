# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from path_chain import trace


class TraceTest(unittest.TestCase):
    def test_shared_path(self):
        down=dict(src="B",dst="A",mode="stair",registration="overlap + level",proof="plan")
        door=dict(src="A",dst="C",mode="door",proof="cut",door="D",direction="reverse",
                  geometry=dict(jambs=[[0,0],[4,0]],before=[2,-1],after=[2,1],tips=[[1,-2]],tolerance=.1))
        paths=trace(["B","A","X"],[down,door],{"C":"discharge proof"})
        self.assertEqual(paths["B"]["reverse"],["D"])
        self.assertEqual(len(paths["A"]["segments"]),1)
        self.assertIn("gap",paths["X"])
        with self.assertRaises(ValueError):
            trace(["A"],[dict(door,direction="forward")],{"C":"outside"})
        self.assertIn("gap",trace(["B"],[down],{"A":" "})["B"])
