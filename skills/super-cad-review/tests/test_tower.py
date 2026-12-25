# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Synthetic residential registers and proof navigation. No client files."""
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import tower_audit
from review_book import compose


def trial():
    h=dict(mode="full",zones=[dict(id="flat",role="home",objects=["room"])],
        levels=[dict(id="unit",building="house",level="floor",frames=["plan","services"],
                     homes=["flat"],proof="section",excluded={k:"checked" for k in tower_audit.DOMAINS if k!="water"})],
        interfaces=[dict(id="room",check="line",level="unit",domain="water",left="architecture",right="plumbing",
                         method="trace",peer="pipe",match="riser",proof="detail",scenario="gravity")])
    r=dict(housing=h,routes=[dict(origin="room")],frames=[dict(id=f,source="input.dwg",discipline="architecture" if f=="plan" else "plumbing") for f in ("plan","services")],
           objects=[dict(id="room",kind="room",frame="plan",xy=[1,1]),dict(id="pipe",kind="point",frame="services",xy=[4,5])])
    s=[dict(id="room",check="line",family="interface",sources=["input.dwg"])]
    d=[dict(id="room",check="line",state="P",evidence="compared")]
    return r,s,d


class Coordination(unittest.TestCase):
    def test_same_file_separate_frames(self):
        result=tower_audit.audit(*trial())
        self.assertEqual((1,1,2),(result["homes"],result["levels"],len(result["rows"])))

    def test_lost_mappings(self):
        for fault in ("domain","home","frame","route","extra","peer","missing","pair","source","role"):
            with self.subTest(fault=fault):
                r,s,d=trial()
                h=r["housing"]
                level=h["levels"][0]
                pair=h["interfaces"][0]
                if fault=="domain":level["excluded"].pop("control")
                if fault=="home":level["homes"]=[]
                if fault=="frame":level["frames"].pop()
                if fault=="route":r["routes"]=[]
                if fault=="extra":h["interfaces"].append(pair)
                if fault=="peer":pair["peer"]="room"
                if fault=="missing":pair["method"]="missing"
                if fault=="pair":h["interfaces"]=[]
                if fault=="source":r["frames"][1]["source"]="elsewhere.dwg"
                if fault=="role":pair["right"]=pair["left"]
                with self.assertRaises(ValueError):
                    tower_audit.audit(r,s,d)

    def test_open_pair(self):
        r,s,d=trial()
        pair=r["housing"]["interfaces"][0]
        pair.pop("peer")
        pair["method"]="missing"
        d[0].update(state="B",ref="B1",missing="section",next="measure")
        with self.assertRaises(ValueError):
            tower_audit.audit(r,s,d)
        d[0]["searched"]="plans and schedules"
        self.assertIn("待补",tower_audit.audit(r,s,d)["rows"][-1][1])

    def test_offset_and_section(self):
        r,s,d=trial()
        pair=r["housing"]["interfaces"][0]
        pts=dict(p=[0,0],q=[8,0],r=[8,7])
        pair.update(method="overlay",controls=[pts,pts],holdout=[[1,8],[1,8]],tolerance=.01,distance=5)
        pair["heights"]=dict(floor=0,sill=500,opening=1600,upper_slab=2700,beam=450,offset=-50,
            allowance=60,margin=40,datum="floor",proof="section",relation="beam above",support="unit")
        tower_audit.audit(r,s,d)
        for prop,bad in [("holdout",[[1,8],[2,8]]),("holdout",[[0,0],[0,0]]),("distance",6)]:
            original=pair[prop]
            pair[prop]=bad
            with self.assertRaises(ValueError):
                tower_audit.audit(r,s,d)
            pair[prop]=original
        pair["heights"]["beam"]=550
        with self.assertRaises(ValueError):
            tower_audit.audit(r,s,d)
        pair["heights"]["margin"]=-60
        with self.assertRaises(ValueError):
            tower_audit.audit(r,s,d)
        d[0].update(state="N",ref="Y1")
        with self.assertRaises(ValueError):
            tower_audit.audit(r,s,d)
        d[0]["conflict"]=[dict(object=i,source="input.dwg") for i in ("room","pipe")]
        tower_audit.audit(r,s,d)

    def test_excluded_floor_and_stacked_landings(self):
        r,s,d=trial()
        h=r["housing"]
        h["levels"].append(dict(id="roof",building="house",level="roof",frames=["services"],homes=[],
                                proof="title",excluded=dict.fromkeys(tower_audit.DOMAINS,"outside service")))
        self.assertTrue(any("roof" in x[0] for x in tower_audit.audit(r,s,d)["rows"]))
        h["levels"][1]["frames"].append("plan")
        with self.assertRaises(ValueError):
            tower_audit.audit(r,s,d)
        h["levels"].pop()
        h["interfaces"][0]["right"]="other"
        with self.assertRaises(ValueError):
            tower_audit.audit(r,s,d)

    def test_special_only(self):
        self.assertFalse(tower_audit.audit({"housing":{"mode":"special"}},[],[])["rows"])


class Nav(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids={}
        self.links=[]
        self.n=0

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if attrs.get("class")=="page":
            self.n+=1
        if "id" in attrs:
            self.ids[attrs["id"]]=self.n
        if tag=="a":
            self.links.append((self.n,attrs["href"][1:],int(attrs["data-page"]),attrs.get("class","")))


class Book(unittest.TestCase):
    def test_physical_numbers_and_continuations(self):
        p=dict.fromkeys("title discipline edition units priorities distribution scope actions".split(),"scope")
        for name in ("company","calculations","codes","coordination"):
            p[name]=[dict(heading=name,sub=name,rows=[["x","y","z"]])]
        p["supply"]=[dict(heading="list",sub="request",rows=[["B1","what","why"]])]
        svg='<svg fill="none"><path d="M0 0L2 3" stroke="black"/></svg>'
        a=dict.fromkeys("title floor location source legend coords calc evidence reason next accept rule handles".split(),"section")
        a.update(severity="B",discipline="建筑",figure_role="conflict",focus="洞口")
        items=[dict(a,id="Y"+str(n),status="N",view=svg,pin=svg) for n in range(1,32)]
        items.extend([dict(a,id="2",status="R",severity="A",view=svg,pin=svg,continuations=[dict(title="extra")]),
                      dict(a,id="B1",status="B",severity="C")])
        html=compose(p,items,[1])
        nav=Nav()
        nav.feed(html)
        dest=[n for page,ref,n,kind in nav.links if kind.startswith("tocline")]
        self.assertEqual(len(set(dest)),len(dest))
        self.assertLess(max(dest),nav.n)
        self.assertEqual(html.count('class="tocgrid"'),2)
        self.assertEqual(nav.ids["item-1"],min(dest))
        self.assertEqual(nav.ids["item-2"],min(dest)+2)
        self.assertIn("图面矛盾 31 项",html)
        self.assertIn("（续）",html)
        self.assertTrue(all(nav.ids[t]==n for _,t,n,_ in nav.links))
        self.assertTrue(all(any(i==page and to<min(dest) for i,_,to,_ in nav.links) for page in dest))
        p["supply"]=[]
        with self.assertRaises(ValueError):
            compose(p,items,[1])
