# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from corridor_check import transverse,classify


class Corridor(unittest.TestCase):
    def test_station(self):
        across=lambda leaves:transverse([0,0],[10,0],[0,1],leaves,.01)
        self.assertEqual(across([("start",[-1,0],[3,0]),("end",[11,0],[9,0])]),6)
        self.assertEqual(across([("start",[-1,-2],[5,2])]),8)
        self.assertEqual(across([("start",[0,2],[7,2])]),10)
        with self.assertRaises(ValueError):
            transverse([0,0],[10,0],[1,0],[],.01)

    def test_sides(self):
        self.assertEqual(classify([("room","a"),("room","b")],"link"),"double_loaded")
        self.assertEqual(classify([("open",""),("room","b")],"link"),"unknown")
        self.assertEqual(classify([("open","a"),("room","b")],""),"unknown")
        self.assertEqual(classify([("room","a"),("facade","b")],"link"),"single_loaded")
