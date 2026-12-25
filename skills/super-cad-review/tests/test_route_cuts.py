# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from route_cuts import analyse

def edge(a,b,group=None):
    e=dict(id=a+b,src=a,dst=b,mode="walk",proof="plan")
    if group:e["share"]=group
    return e

def door(a,b,invert):
    g=dict(jambs=[[0,0],[2,0]],before=[1,-1],after=[1,1],tips=[[0,-1 if invert else 1]],tolerance=.01)
    return dict(edge(a,b),door="d",mode="door",geometry=g,direction="reverse" if invert else "forward")


class CutTests(unittest.TestCase):
    def test_parallel(self):
        safe={"e":"open","f":"open"}
        two=[edge("r","a"),edge("r","b"),edge("a","e"),edge("b","f")]
        self.assertFalse(analyse("r",two,safe)["nodes"])
        shared=two[:2]+[edge("a","g"),edge("b","g"),edge("g","h","hall"),edge("h","e"),edge("h","f")]
        x=analyse("r",shared,safe)
        self.assertEqual(x["groups"],["hall"])
        self.assertEqual(x["nodes"],["g","h"])
        self.assertEqual(x["edges"],["gh"])
        self.assertEqual(len(x["paths"]),2)
        stairs=[dict(x,mode="stair",share="one",registration="axes") for x in two[2:]]
        self.assertEqual(analyse("r",two[:2]+stairs,safe)["groups"],["one"])

    def test_reverse_and_cycle(self):
        es=[door("r","x",True),edge("x","e"),edge("x","r")]
        self.assertEqual(analyse("r",es,{"e":"safe"})["reverse"],["d"])
        es+=[door("r","y",False),edge("y","e")]
        x=analyse("r",es,{"e":"safe"})
        self.assertFalse(x["reverse"])
        self.assertEqual(x["doors"],["d"])

    def test_gaps_and_rejection(self):
        self.assertEqual(analyse("r",[],{})["gap"],"no_terminal")
        self.assertEqual(analyse("r",[],{"s":"proof"})["gap"],"no_edges")
        self.assertEqual(analyse("r",[edge("r","u")],{"s":"proof"})["gap"],"disconnected")
        for bad in ([edge("a","b")]*2,[dict(door("r","e",True),geometry=None)]):
            with self.assertRaises((ValueError,TypeError)):
                analyse("r",bad,{"s":"proof"})
        with self.assertRaises(ValueError):analyse("r",[],{"r":"safe"})

    def test_two_parallel_reverse_doors(self):
        es=[door("r","x",True),dict(door("r","y",True),door="other"),edge("x","e"),edge("y","e")]
        a=analyse("r",es,{"e":"yard"})
        self.assertEqual(a["doors"],[])
        self.assertTrue(a["paths"])
        self.assertFalse(a["forward_paths"])
        es[1]=dict(door("r","y",False),door="other")
        self.assertTrue(analyse("r",es,{"e":"yard"})["forward_paths"])
