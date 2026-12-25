# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Offline regression cases. No CAD connection."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_review import verify

R = dict(drawing="one", id="01", xy=[4, 8], status="R", color=1)
Y = dict(drawing="one",signal="narrow projection",id="02", xy=[6, 9], status="Y", color=2, missing="door stop")
P = dict(id="03", xy=[6, 9], status="P", color=0)
A = dict(drawing="one",off=False,ring="a",id="01", xy=[4, 8], aci=[1, 1, 1], width=[10, 5], bold=True,
         ref="25", block="QA", layer="QA-ONLY", plot=False)
B = dict(A, ring="b",id="02", xy=[6, 9], aci=[2, 2, 2])


class ReviewTest(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(verify([R, Y, P], [B, A], 0)["markers"], 2)
        self.assertEqual(verify([P], [], 0)["markers"], 0)
        self.assertEqual(verify([dict(Y, xy=None, reason="site wide")], [], 0)["markers"], 0)

    def test_schedule(self):
        for row in [dict(R, color=2), dict(Y, missing=" "), dict(Y, xy=None),
                    dict(Y, status="unknown"), dict(Y, xy=[2, float("nan")])]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                verify([row], [A if row["id"] == "01" else B], 0)

    def test_marker(self):
        for diff in [dict(aci=[2, 1, 2]), dict(xy=[6, 10]), dict(plot=True),
                     dict(bold=False), dict(ref="26"), dict(layer="Other"),
                     dict(width=[10, 0]), dict(block="extra")]:
            with self.subTest(change=diff), self.assertRaises(ValueError):
                verify([R, Y], [A, dict(B, **diff)], 0.5)

    def test_multiple_drawings(self):
        blue=dict(Y,status="B",color=150,drawing="two")
        mark=dict(B,off=True,drawing="two",block="QA2",ref="30",layer="Hidden",aci=[150]*3)
        note=dict(R,status="N",color=2,id="note",drawing="two")
        conflict=dict(A,id="note",drawing="two",block="QA2",ref="30",aci=[2]*3)
        rows=[R,blue,dict(blue,id="sub"),note]
        marks=[A,mark,dict(mark,id="sub"),conflict]
        self.assertEqual(verify(rows,marks,0)["rings"],3)
        with self.assertRaises(ValueError):
            verify(rows,marks[:-1]+[dict(conflict,aci=[8]*3)],0)
        for patch in [dict(off=False),dict(ring="c"),dict(drawing="one"),dict(layer="QA-ONLY")]:
            with self.assertRaises(ValueError):
                verify(rows,[A,mark,dict(marks[2],**patch),conflict],0)
        with self.assertRaises(ValueError):
            verify([dict(Y,signal="")],[B],0)
        with self.assertRaises(ValueError):
            verify([R,Y],[A,dict(B,ring="a")],0)

    def test_inventory(self):
        for rows, marks in [([P], [dict(A, id="03")]), ([R], []), ([R, R], [A]),
                            ([R], [A, A]), ([], [])]:
            with self.assertRaises(ValueError):
                verify(rows, marks, 0)


if __name__ == "__main__":
    unittest.main()
