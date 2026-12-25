# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys, json, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import building
import obligation_check
import joint_audit
import joint_scope
import review_basis
import independent_scan
import housing_scope


def fixture():
    frames=[dict(id=f,level=f,source=f+".dwg",proof="title",xy=[0,0]) for f in ["upper","lower"]]
    def obj(k,f,kind,x,y,**extra):
        return dict(id=k,frame=f,kind=kind,xy=[x,y],proof="plan mark "+k,checks=["reach"],**extra)
    ring=[[-1,-1],[1,-1],[1,1],[-1,1]]
    objects=[obj("start","upper","room",-4,0),obj("left","upper","point",-3,0),
             obj("gate","upper","door",-2,0,tips=[[-1,1]],jambs=[[-2,-1],[-2,1]],tolerance=.01),
             obj("right","upper","point",-1,0),obj("a","upper","landing",0,0,ring=ring),
             obj("b","lower","landing",0,0,ring=ring),obj("yard","lower","exit",2,0)]
    route=dict(id="start",origin="start",check="reach",actor="public",proof="use",vertical=True)
    roster=dict(frames=frames,objects=objects,adjacent=[["upper","lower"]],routes=[route],tests=[
        dict(origin="start",target="yard",actor="public",expected=True,proof="independent witness")])
    roster["housing"]=dict(use="residential",works="new",source="upper.dwg",locator="plan",
        proof="residential unit",mode="full",zones=[
            dict(id="unit",role="home",proof="private rooms",objects=["start"]),
            dict(id="shared",role="common",proof="shared core",objects=[o["id"] for o in objects[1:]])])
    pts=dict(m=[-8,1],n=[4,-5],s=[7,8])
    reg=dict(id="fit",frames=["upper","lower"],controls=[pts,pts],holdout=[[6,6],[6,6]],
             tolerance=.01,overlap=.9,proof="axes")
    common=dict(service="shared purpose",actors=["public"],proof="observed")
    def surface(tag,f,u,v,x,y):
        return dict(common,id=tag,share=tag,frame=f,boundary="walls",radius=.05,
                    points=[u,v],ring=[[x,-2],[y,-2],[y,2],[x,2]])
    graph=dict(registrations=[reg],terminals=[dict(common,id="yard",role="safe",outside="open space",
               discharge="ground")],links=[dict(common,id="s",mode="stair",src="a",dst="b",
               registration="fit",flow="down",landing="floor",continuity="visible run",share="well")],
               portals=[dict(common,id="gate",points=["left","right"],bidirectional=True)],
               surfaces=[surface("s1","upper","start","left",-6,-2),
                         surface("s2","upper","right","a",-2,1),surface("s3","lower","b","yard",-1,4)])
    return roster,graph,{f["source"]:"hash" for f in frames}


class Network(unittest.TestCase):
    def test_from_room_to_ground(self):
        r,g,s=fixture()
        x=building.evaluate(r,g,s)
        self.assertFalse(x["faults"])
        self.assertEqual(x["summary"],{"connected":1})
        self.assertTrue(x["controls"][0]["match"])
        route=x["routes"][0]["analysis"]
        self.assertEqual(route["doors"],["gate"])
        self.assertIn("well",route["groups"])
        self.assertEqual(len(route["paths"]["yard"]),5)
        g["terminals"][0]["actors"]=["staff"]
        x=building.evaluate(r,g,s)
        self.assertIn("no_serving_terminal",x["routes"][0]["flags"])
        self.assertFalse(x["controls"][0]["match"])

    def test_gap_categories(self):
        r,g,s=fixture()
        g["terminals"]=[]
        g["links"]=[]
        g["surfaces"]=g["surfaces"][1:]
        g["portals"]=[]
        flags=building.evaluate(r,g,s)["routes"][0]["flags"]
        self.assertEqual(set(flags),{"no_outgoing","no_vertical_link","terminal_role_unknown"})

    def test_blind_start_and_void(self):
        r,g,s=fixture()
        r["routes"]=[]
        with self.assertRaises(ValueError):building.evaluate(r,g,s)
        r,g,s=fixture()
        g["surfaces"][2]["holes"]=[[[.1,-1.99],[1.9,-1.99],[1.9,1.99],[.1,1.99]]]
        x=building.evaluate(r,g,s)
        self.assertIn("not_connected",x["routes"][0]["flags"])
        self.assertIn("b",x["routes"][0]["dead_ends"])
        self.assertFalse(x["controls"][0]["match"])

    def test_cells(self):
        from plan_topology import FloorGraph
        from route_surfaces import assign_cells
        shell=[[0,0],[20,0],[20,10],[0,10],[0,0]]
        lines=[(str(i),x,y) for i,(x,y) in enumerate(zip(shell,shell[1:]))]
        lines.extend([("a",[10,0],[10,3]),("b",[10,7],[10,10])])
        def floor(tol):
            return FloorGraph([-2,-2,22,12],lines,{"gate":{"jambs":[[10,3],[10,7]]}},tol)
        z=assign_cells(floor(.01),floor(.005),1,{"inside":[2,5],"outside":[-1,1]})
        self.assertEqual(len(z["cells"]),2)
        self.assertIn("outside",z["omitted"])
        self.assertIn("probe/gate/1",z["locations"])

    def test_holdout_and_duplicate_landing(self):
        for scenario in ("reused","residual","ambiguous","continuity"):
            r,g,s=fixture()
            if scenario=="ambiguous":
                r["objects"].append(dict(r["objects"][-2],id="twice"))
            if scenario=="reused":
                g["registrations"][0]["holdout"]=[[7,8],[7,8]]
            if scenario=="residual":
                g["registrations"][0]["holdout"][1]=[7,6]
            if scenario=="continuity":
                del g["links"][0]["continuity"]
            x=building.evaluate(r,g,s)
            self.assertTrue(x["faults"])
            self.assertIn("no_vertical_link",x["routes"][0]["flags"])

    def test_table_change_and_inventory(self):
        r,g,s=fixture()
        r["objects"][2]["attributes"]={"code":"Q"}
        r["objects"].append(dict(r["objects"][2],id="record",kind="table"))
        r["pairs"]=[dict(id="gate",check="reach",a="gate",b="record",field="code",match="key")]
        self.assertEqual(building.evaluate(r,g,s)["tables"][0]["state"],"P")
        r["objects"][-1]["attributes"]={"code":"W"}
        self.assertEqual(building.evaluate(r,g,s)["tables"][0]["state"],"N")
        with self.assertRaises(ValueError):
            building.check_roster(r,dict(s,**{"lost.dwg":"hash"}))

    def test_replay(self):
        r,g,s=fixture()
        with TemporaryDirectory() as td:
            p=Path(td)
            for name,v in (("roster",r),("building",g),("sources",s)):
                building.save(p/(name+".json"),v)
            building.index(p)
            building.bind(p)
            scope=[dict(id=q["id"],check="reach",sources=list(s)) for q in r["objects"]]
            ds=[dict(q,state="P") for q in scope]
            self.assertFalse(building.audit(p,scope,ds,[])[0]["gaps"])
            self.assertTrue(building.audit(p,scope[1:],ds[1:],[])[0]["gaps"])
            ds[0]["network"]={}
            self.assertTrue(building.audit(p,scope,ds,[])[0]["gaps"])
            g["links"]=[]
            (p/"building.json").write_text(json.dumps(g))
            with self.assertRaises(ValueError):
                building.audit(p,scope,ds,[])

def obligation():
    pt=dict(subject="subject",source="upper.dwg",xy=[3,4],locator="grid",proof="visible")
    bank=review_basis.candidates()
    ref=dict(bank["exit_door"],id="opening",template="exit_door",locator="article",
        status="verified",checked="2025-05-01",role="body",origin="public",force="mandatory",
        complete=True,region="CN",review="reviewed",exceptions="tested")
    reading=dict(unit=ref["unit"],low=ref["limit"],high=ref["limit"])
    p=dict(pt,when=[dict(pt,actual="role",expected="role")],unless=[],exception_review="none",
           method="value",reading=reading)
    k=dict(id="subject",check="width")
    d=dict(k,state="P",evidence="measured",rule=ref["edition"],refs=["opening"],applies="role",
           readings={"opening":reading})
    b=dict(context=dict(region="X",as_of="2024-06-01",date_basis="fixture",checked_by="test"),
           refs=[ref],obligations=[dict(k,refs=["opening"],plans={"opening":p})])
    return b,d,dict(k,sources=["upper.dwg"],family="code"),pt


class Obligations(unittest.TestCase):
    def test_premises(self):
        b,d,k,pt=obligation()
        with TemporaryDirectory() as td:
            p=Path(td)
            def gaps():
                (p/"basis.json").write_text(json.dumps(b))
                return obligation_check.audit(p,[k],[d],{})["gaps"]
            self.assertFalse(gaps())
            d["state"]="R"
            self.assertTrue(gaps())
            d["state"]="P"
            plan=b["obligations"][0]["plans"]["opening"]
            plan["unless"]=[dict(pt,expected=True,actual=None)]
            self.assertTrue(gaps())
            plan["unless"]=[]
            for bad in (dict(subject="elsewhere"),dict(actual=None),dict(actual="other"),dict(source="lower.dwg")):
                plan["when"]=[dict(dict(pt,expected="role",actual="role"),**bad)]
                self.assertTrue(gaps())
            plan["when"]=[dict(pt,expected="role",actual=None)]
            d["state"]="Y"
            self.assertTrue(gaps())
            d["signal_fact"]=dict(pt,adverse="obstruction")
            self.assertFalse(gaps())
            d["state"]="B"
            self.assertTrue(gaps())
            d.update(missing="section",impact="headroom",next="request",
                     search=[dict(source="upper.dwg",extent="all",result="absent")])
            self.assertFalse(gaps())
            d["search"][0]["result"]="unreadable"
            self.assertTrue(gaps())
            d["state"]="P"
            del b["obligations"][0]["plans"]
            self.assertTrue(gaps())

    def test_capacity(self):
        b,d,k,pt=obligation()
        p=b["obligations"][0]["plans"]["opening"]
        del b["refs"][0]["template"]
        p.update(method="capacity",allocation="assigned",flow="direction",coefficient_source="row",
                 people=100,metres_per_hundred=1.2)
        p["reading"].update(low=1100,high=1100)
        self.assertEqual(obligation_check.assessment(p,b["refs"][0],d,None,{},k["sources"]),"R")
        p["people"]=50
        self.assertEqual(obligation_check.assessment(p,b["refs"][0],d,None,{},k["sources"]),"P")

    def test_full_release_and_removal(self):
        r,g,_=fixture()
        b,d,k,pt=obligation()
        for ident,check in [("subject","width"),("obj7","reach"),("obj8","reach"),("obj9","reach")]:
            r["objects"].append(dict(id=ident,kind="zone",frame="upper",proof="plan",
                                     xy=[0,0],checks=[check]))
            r["housing"]["zones"][1]["objects"].append(ident)
        from tower_audit import DOMAINS
        r["frames"][0]["discipline"]="structure"
        r["frames"][1]["discipline"]="site"
        r["housing"]["levels"]=[
            dict(id=f,building="block",level=f,frames=[f],proof="title",homes=["unit"] if f=="upper" else [],
                 excluded={d:"documented boundary" for d in DOMAINS if f=="upper" or d!="structure"})
            for f in ("upper","lower")]
        r["housing"]["interfaces"]=[dict(id="yard",check="reach",left="site",right="structure",
            peer="a",level="lower",peer_level="upper",relation="over site",domain="structure",method="section",scenario="datum",
            proof="detail",match="common axes")]
        with TemporaryDirectory() as td:
            p=Path(td)
            files=[]
            for name in ("upper.dwg","lower.dwg"):
                files.append(p/name)
                files[-1].write_bytes(name.encode())
            joint_scope.freeze(files,p)
            building.save(p/"roster.json",r)
            building.index(p)
            building.save(p/"building.json",g)
            building.bind(p)
            families="frame space opening partition circulation vertical interface specialty accessibility detail".split()
            scope=[k]
            ds=[d]
            for i,f in enumerate(families):
                q=[o["id"] for o in r["objects"] if o["id"]!="subject"][i]
                scope.append(dict(id=q,check="reach",sources=["upper.dwg","lower.dwg"],family=f))
                ds.append(dict(id=q,check="reach",state="P",basis_kind="drawing",rule="drawing comparison",evidence="proof"))
            for row,topic in zip(scope,housing_scope.TOPICS,strict=True):
                row["housing_topic"]=topic
            inv=[dict(id=t["id"],checks=[t["check"]]) for t in scope]
            raw=[dict(id=t["id"],check=t["check"],details={}) for t in scope]
            for name,obj in (("scope",scope),("decisions",ds),("basis",b),("issues",[]),("inventory",inv),("limits",{})):
                building.save(p/(name+".json"),obj)
            (p/"raw.jsonl").write_text("".join(json.dumps(t)+"\n" for t in raw),encoding="utf8")
            f=[p/n for n in ("inventory.json","raw.jsonl","limits.json")]
            building.save(p/"frozen.json",dict(inputs=independent_scan.digest(f),rows=independent_scan.freeze(inv,raw,{})))
            review_basis.seal(p)
            report=joint_audit.validate(p,files)
            self.assertTrue(report["ok"],report["gaps"])
            g["surfaces"].pop()
            (p/"building.json").write_text(json.dumps(g))
            bad=joint_audit.validate(p,files)
            self.assertFalse(bad["ok"])
            self.assertFalse(bad["basis"]["ok"])
            (p/"roster.json").unlink()
            self.assertFalse(joint_audit.validate(p,files)["ok"])

    def test_blue_and_background(self):
        b,d,k,pt=obligation()
        with TemporaryDirectory() as td:
            p=Path(td)
            def gaps():
                (p/"basis.json").write_text(json.dumps(b))
                return obligation_check.audit(p,[k],[d],{})["gaps"]
            plan=b["obligations"][0]["plans"]["opening"]
            b["refs"].append(dict(id="limit",force="requirement"))
            b["obligations"][0]["refs"].append("limit")
            b["obligations"][0]["plans"]["limit"]=dict(plan,method="context",effect="label")
            self.assertTrue(gaps())
            b["obligations"][0]["refs"].pop()
            del b["obligations"][0]["plans"]["limit"]
            d.update(state="B",missing="criterion",impact="wrong result",next="search",
                     search=[dict(source="upper.dwg",extent="all",result="absent")])
            self.assertTrue(gaps())
            plan["reading"].update(low=1,high=1)
            self.assertTrue(gaps())
            plan["when"][0]["actual"]="not applicable"
            self.assertTrue(gaps())

    def test_reverse_only_does_not_clear_route(self):
        r,g,s=fixture()
        r["objects"][2]["tips"]=[[-3,1]]
        t=building.evaluate(r,g,s)["routes"][0]
        self.assertTrue(t["analysis"]["paths"])
        self.assertIn("no_forward_route",t["signals"])

    def test_adverse_reading_cannot_be_rewritten(self):
        b,d,k,pt=obligation()
        m=d["readings"]["opening"]
        n=m["low"]
        before=dict(low=n-20,high=n-20,unit="mm")
        raw=dict(comparisons=[dict(before,case="opening",op=">=",limit=n)])
        d["exclusion"]="checked"
        def verify(fixes):
            obligation_check.reconcile_measurements(raw,d,k["sources"],dict(rechecks=fixes))
        with self.assertRaises(ValueError): verify([])
        fix=dict(pt,index=0,case="opening",original=before,reason="wrong face",reviewer="test",
                 replacement=m,method="orthogonal",points=[[0,0],[n,0]])
        verify([fix])
        for change in (dict(original=m),dict(replacement=before),dict(points=[[0,1],[0,1]]),
                       dict(subject="other"),dict(case="other")):
            with self.assertRaises(ValueError):verify([dict(fix,**change)])
