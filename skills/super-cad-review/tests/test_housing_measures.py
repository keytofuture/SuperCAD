# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import housing_scope
from housing_measures import bathroom_overlay, stair_branches
from test_housing_scope import fixture
from clause_index import index
from review_basis import candidates, compare


def room(name, floor, home, use, x, y):
    return dict(id=name, frame=floor, home=home, use=use,
                loop=[[x,y],[x+2000,y],[x+2000,y+2000],[x,y+2000],[x,y]])


class DwellingChecks(unittest.TestCase):
    def test_adjacent_storeys(self):
        controls = dict(a=[0,0], b=[8000,0], c=[0,8000])
        other = {k:[x+10000,y] for k,(x,y) in controls.items()}
        reg = dict(frames=["above","below"], controls=[controls,other],
                   holdout=[[4000,4000],[14000,4000]], tolerance=2,
                   adjacent=True, proof="floor plan and section")
        upper = room("bath","above","H","bathroom",0,0)
        lower = [room("main","below","L","bedroom",11000,0),
                 room("side","below","L","kitchen",12000,0),
                 room("inner","below","H","living",9000,0),
                 room("unknown","below",None,"dining",10500,500),
                 room("far","below","L","dining",14000,0)]
        result = bathroom_overlay(upper,lower,reg)
        self.assertEqual([t["status"] for t in result["rows"]],
            ["other_household_overlap","verify_edge","same_household","verify_use_or_household","separate"])
        self.assertAlmostEqual(result["rows"][0]["area_mm2"],2000000)
        upper["holes"]=[[[1200,400],[1800,400],[1800,1200],[1200,1200],[1200,400]]]
        self.assertAlmostEqual(bathroom_overlay(upper,lower,reg)["rows"][0]["area_mm2"],1520000)
        for change in (dict(adjacent=False),dict(holdout=[[0,0],[10000,0]]),
                       dict(holdout=[[4000,4000],[15000,4000]])):
            with self.assertRaises(ValueError):
                bathroom_overlay(upper,lower,dict(reg,**change))

    def test_floors_and_heights_are_not_interchangeable(self):
        self.assertEqual(stair_branches(15000,18000,"one_rail"),
                         dict(housing="home_stair_low",fire="home_escape_low"))
        self.assertEqual(stair_branches(15001,18000,"one_rail"),
                         dict(housing="home_stair_standard",fire="home_escape_low"))
        self.assertEqual(stair_branches(None,18001,"one_rail"),
                         dict(housing=None,fire="home_escape_standard"))
        self.assertEqual(stair_branches(None,None,"unknown"),dict(housing=None,fire=None))
        self.assertEqual(stair_branches(None,None,"two_walls"),
                         dict(housing="home_stair_standard",fire="home_escape_standard"))

    def test_purpose_and_works(self):
        r,s,d=fixture()
        d[0]["refs"]=["width"]
        def validate(name):
            return housing_scope.audit(r,s,d,basis={"refs":[dict(id="width",template=name)]})["gaps"]
        self.assertTrue(validate("home_retrofit"))
        self.assertFalse(validate("home_new"))
        self.assertTrue(validate("home_stair_low"))
        s[0]["stair"]=dict(entry_rise_mm=16000, fire_height_mm=17000, sides="one_rail",
                           proof="backed by a dimensioned section",locator="cut line")
        self.assertTrue(validate("home_stair_low"))
        self.assertTrue(validate("home_stair_standard"))
        self.assertTrue(validate("home_escape_low"))
        s[0]["stair"].update(duty="housing")
        self.assertTrue(validate("home_stair_standard"))
        s[0]["stair"].update(reason="documented non-egress stair")
        self.assertFalse(validate("home_stair_standard"))
        self.assertTrue(validate("home_escape_low"))
        r["housing"]["works"]="combined"
        self.assertTrue(validate("home_new"))
        for z in r["housing"]["zones"]:
            z.update(works="retrofit")
        self.assertFalse(validate("home_retrofit"))

    def test_stair_duties_across_checks(self):
        r,s,d=fixture()
        basis={"refs":[dict(id="a",template="home_stair_standard"),
                       dict(id="b",template="home_escape_low")]}
        facts=dict(entry_rise_mm=15100,fire_height_mm=17500,sides="one_rail",
                   proof="visible heights and sides",locator="section")
        for i,rid in [(0,"a"),(2,"b")]:
            d[i]["refs"]=[rid]
            s[i]["stair"]=facts.copy()
        def gaps():
            return housing_scope.audit(r,s,d,basis=basis)["gaps"]
        self.assertFalse(gaps())
        s[2]["stair"].update(entry_rise_mm=16000)
        self.assertTrue(gaps())
        s[2]["stair"]=facts.copy()
        d[2]["refs"]=[]
        self.assertTrue(gaps())
        d[0]["refs"]=["a","b"]
        self.assertFalse(gaps())

    def test_local_bathroom_review_needs_no_egress_invention(self):
        import building
        r,s,d=fixture()
        r["housing"].update(mode="special",topics=["wet"],request="only bathroom stack")
        r["frames"][0].update(level="first",proof="title",xy=[0,0])
        r.update(routes=[],adjacent=[])
        for item in r["objects"]:
            item.update(kind="room",xy=[3,4],proof="label")
        empty=dict(links=[],terminals=[],registrations=[])
        net=building.evaluate(r,empty,{"plan.dwg":"hash"})
        self.assertFalse(net["faults"])
        for topic in ["access","escape"]:
            r["housing"]["topics"]=[topic]
            with self.assertRaises(ValueError):
                building.evaluate(r,empty,{"plan.dwg":"hash"})
        r["housing"]["mode"]="full"
        with self.assertRaises(ValueError):
            building.evaluate(r,empty,{"plan.dwg":"hash"})

    def test_exclusion_and_unconfirmed_use(self):
        r,s,d=fixture(True)
        r["objects"].append(dict(id="shop",kind="zone",frame="f",checks=["use"]))
        z=dict(id="retail",role="outside",objects=["shop"],proof="separate occupancy")
        r["housing"]["zones"].append(z)
        s.append(dict(id="shop",check="use",sources=["plan.dwg"],family="specialty"))
        d.append(dict(id="shop",check="use",state="P",evidence="separate entrance"))
        def gaps(net=None):
            return housing_scope.audit(r,s,d,net)["gaps"]
        self.assertTrue(gaps())
        d[-1].update(state="X",exclusion="unrelated")
        self.assertFalse(gaps())
        self.assertTrue(gaps(dict(terminals={"shop":{}},routes=[],edges=[])))
        z.update(role="pending")
        self.assertTrue(gaps())
        d[-1].update(state="U")
        self.assertFalse(gaps())
        d[-1].update(state="R")
        self.assertTrue(gaps())

    def test_targeted_is_explicit(self):
        r,s,d=fixture()
        h=r["housing"]
        h.update(mode="special",topics=["core"])
        self.assertTrue(housing_scope.audit(r,s,d)["gaps"])
        h.update(request="only core")
        self.assertTrue(housing_scope.audit(r,s,d)["gaps"])
        for row in s:
            if row.get("housing_topic")!="core": row.pop("housing_topic",None)
        self.assertFalse(housing_scope.audit(r,s,d)["gaps"])
        h.update(mode="full")
        self.assertTrue(housing_scope.audit(r,s,d)["gaps"])

    def test_residential_rule_selection(self):
        records=index()
        self.assertEqual(set(records[("GB55037","2022","7.1.8")]["templates"]),
                         {"lobby_home","lobby_home_joint"})
        self.assertTrue(("GB55037","2022","7.3.1") in records)
        self.assertTrue(("GB55038","2025","4.1.7") in records)
        bank=candidates()
        for name,limit in (("home_new",900),("home_retrofit",800),("home_corridor",1200),
                           ("hall_entrance",1100),("hall_living",1000),("hall_service",900)):
            self.assertEqual(compare(bank[name],dict(low=limit,high=limit,unit="mm")),"P")
            self.assertEqual(compare(bank[name],dict(low=limit-1,high=limit-1,unit="mm")),"R")
            self.assertEqual(compare(bank[name],dict(low=limit-1,high=limit,unit="mm")),"U")
