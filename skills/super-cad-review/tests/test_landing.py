# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import math,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from landing_scan import scan
from plan_symbols import extract


class TestLanding(unittest.TestCase):
    def test_finite(self):
        d={"a":dict(jambs=[[0,0],[10,0]],leaves=[[[1,0],[1,6]],[[9,0],[9,6]]])}
        a=scan(d,[("rear",(0,-4),(10,-4)),("front",(4,10),(7,10)),("wall",(9,1),(9,10))],15)
        hits=a["a"]["candidates"]
        self.assertEqual(len(hits),4)
        self.assertEqual(sorted(e["distance"] for e in hits if e["toward"]),[math.sqrt(20),5])
        self.assertTrue(scan(d,[],20)["a"]["needs_trace"])

    def test_rotation_and_mirror(self):
        def p(x,y):return [5-.8*x-.6*y,13-.6*x+.8*y]
        d={"b":dict(jambs=[p(0,0),p(8,0)],leaves=[[p(1,0),p(1,7)]])}
        r=scan(d,[("cross",p(0,5),p(8,5))],12)["b"]["candidates"][0]
        self.assertAlmostEqual(r["distance"],0)
        self.assertAlmostEqual(r["tip_clearance"],2)

    def test_visible_panel(self):
        def p(x,y):return dict(x=x,y=y)
        door=dict(name="Door",basePoint=p(0,0),entities=[
            dict(type="ARC",center=p(0,0),radius=7,startAngle=0,endAngle=1.55),
            dict(type="LINE",startPoint=p(-.2,0),endPoint=p(-.2,7)),
            dict(type="LINE",startPoint=p(.2,0),endPoint=p(.2,7))])
        ref=dict(name="Door",type="INSERT",layer="main",handle="K",insertionPoint=p(10,20),
                 rotation=0,xScale=-2,yScale=2)
        db=dict(entities=[ref,dict(ref,layer="审图",handle="J")],tables={
            "LAYER":{"entries":[]},"BLOCK_RECORD":{"entries":[door]}})
        data=extract(db)
        self.assertEqual(list(data["doors"]),["K"])
        self.assertAlmostEqual(math.dist(*data["doors"]["K"]["jambs"]),14.4)

