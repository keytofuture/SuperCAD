# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""在临时目录做离线回归，不连接 CAD。"""
from copy import deepcopy
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from find_frames import inventory
from prepress import TOPICS, MM, check, digest, run
from plot_frames import guard, validate_job
from assemble_set import AssembleError, _run as merge


class TestSet(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / "排版.pdf"
        self.path = self.root / "计划.json"
        self.rows = []
        self.plan = {"catalog":[], "sheets":self.rows}
        with pdf.open() as d:
            p = d.new_page(width=1600, height=990)
            for n, box in enumerate(([10,30,852,625],[955,25,1550,867]), 1):
                p.draw_rect(box)
                p.insert_text((box[0]+25,box[1]+62),f"PLAN {n}")
                r = dict(order=n, number=f"A-{n:02}", title=f"第{n}层平面")
                self.plan["catalog"].append(r.copy())
                r.update(source=self.src.name, page=1, frame=box, verified_frame=True,
                         width_mm=(box[2]-box[0])*MM, height_mm=(box[3]-box[1])*MM,
                         checks={t:"测试夹具" for t in TOPICS})
                self.rows.insert(0,r)
            d.save(self.src)
        for r in self.rows:
            r["source_sha256"]=digest(self.src)

    def execute(self, mode):
        self.path.write_text(json.dumps(self.plan),encoding="utf-8")
        return run(self.path, self.root/mode, mode)

    def test_full_set(self):
        frames=inventory(self.src,.01,"")
        self.assertEqual(len([r for r in frames["candidates"] if r["kind"]=="矩形候选"]),2)
        self.assertEqual(self.execute("publish"),0)
        with pdf.open(self.root/"publish/成套图纸.pdf") as d:
            self.assertEqual(len(d),2)
            self.assertEqual(d.get_toc()[0][1],"A-01 第1层平面")
            for i,p in enumerate(d,1):
                self.assertEqual(p.get_text().strip(),f"PLAN {i}")
                self.assertTrue(p.get_drawings())
                self.assertEqual(p.rect.width>p.rect.height,i==1)

    def test_dxf(self):
        import ezdxf
        doc=ezdxf.new()
        doc.modelspace().add_lwpolyline([(0,0),(420,0),(420,297),(0,297)],close=True,
            dxfattribs={"layer":"图框"})
        doc.blocks.new("FRAME").add_line((0,0),(2,3))
        doc.layouts.get("Layout1").add_blockref("FRAME",(10,10))
        src=self.root/"图框.dxf"
        doc.saveas(src)
        result=inventory(src,.02,"图框|frame")
        self.assertEqual({x["layout"] for x in result["candidates"]},{"Model","Layout1"})

    def test_check(self):
        self.plan["terms"]={"PLAN":"PLANS"}
        self.rows[0].update(title="错图名",references=["B-11"],missing=["门无编号"],checks={})
        issues,_=check(self.plan,self.root)
        self.assertTrue({"目录冲突","索引","漏标候选","用词","覆盖"} <= {r[2] for r in issues})
        with self.assertRaises(ValueError):
            self.execute("publish")
        self.assertFalse((self.root/"publish/成套图纸.pdf").exists())
        self.assertEqual(self.execute("proof"),0)

    def test_reject(self):
        for field,bad in [("frame",[1,2,3,4]),("source_sha256","stale"),("page",3),
                          ("number","A-01"),("order",1),("width_mm",1),("verified_frame",False)]:
            plan=deepcopy(self.plan)
            plan["sheets"][0][field]=bad
            self.assertIn("阻断",[r[0] for r in check(plan,self.root)[0]])
        self.rows[0].update({k:self.rows[1][k] for k in ("frame","width_mm","height_mm")})
        self.assertIn("叠框",[r[2] for r in check(self.plan,self.root)[0]])
        self.rows.pop()
        self.assertIn("漏图",[r[2] for r in check(self.plan,self.root)[0]])

    def test_blank(self):
        with pdf.open() as d:
            d.new_page(width=1600,height=990)
            d.save(self.root/"blank.pdf")
        for row in self.rows:
            row.update(source="blank.pdf",source_sha256=digest(self.root/"blank.pdf"))
        with self.assertRaises(ValueError):
            self.execute("proof")
        self.assertTrue((self.root/"proof/未成套.txt").exists())
        self.assertFalse((self.root/"proof/校样_待复核.pdf").exists())

    def test_obligation(self):
        self.rows[0].update(objects=[dict(kind="门",id="B-15",position="2轴交B轴",
            required=["编号","定位"],unique=["编号"],labels={"编号":["M1","M2"]})],
            chains=[dict(id="北侧",parts=[300,600],total=905,tolerance=1)])
        issues,_=check(self.plan,self.root)
        self.assertEqual({r[2] for r in issues},{"归属冲突","漏标候选","尺寸链"})
        self.assertEqual(self.execute("audit"),0)
        with (self.root/"audit/问题清单.csv").open(encoding="utf-8-sig") as f:
            self.plan["decisions"]={r["编号"]:"测试夹具已复核" for r in csv.DictReader(f)}
        self.rows[0]["frame"][1]+=1
        self.rows[0]["height_mm"]-=MM
        with self.assertRaises(ValueError):
            self.execute("publish")

    def test_preserve_existing(self):
        self.execute("proof")
        out=self.root/"proof"
        index=out/"出图索引.json"
        reserved=out/"以前出图.pdf"
        reserved.write_bytes(b"do not overwrite")
        with self.assertRaises(AssembleError):
            merge(str(index),str(reserved))
        self.assertEqual(reserved.read_bytes(),b"do not overwrite")
        next((out/"分张").glob("*.pdf")).write_bytes(b"replaced")
        with self.assertRaises(AssembleError):
            merge(str(index),str(out/"new.pdf"))
        self.assertFalse((out/"new.pdf").exists())

    def test_scope(self):
        self.rows[0]["checks"].pop("跨图")
        self.assertIn("待查",[r[0] for r in check(self.plan,self.root)[0]])
        self.plan["scope"]="export"
        self.assertFalse(check(self.plan,self.root)[0])
        self.rows[0]["checks"].pop("打印回读")
        self.assertIn("待查",[r[0] for r in check(self.plan,self.root)[0]])

    def test_unresolved(self):
        self.rows[0]["checks"]["文字"]="待查，缺字体"
        self.rows[1]["checks"]["跨图"]="通过"
        self.rows[1]["blockers"]=["图签缺失，无法确认版次"]
        issues,_=check(self.plan,self.root)
        self.assertEqual(sum(i[0]=="待查" for i in issues),2)
        self.assertIn("出图风险",[r[2] for r in issues if r[0]=="阻断"])
        with self.assertRaises(ValueError):
            self.execute("proof")

    def test_rotated(self):
        with pdf.open() as doc:
            page=doc.new_page(width=400,height=200)
            page.insert_text((40,80),"ROTATE")
            page.set_rotation(90)
            original=page.get_pixmap().samples
            doc.save(self.root/"r.pdf")
        self.rows[0].update(source="r.pdf",source_sha256=digest(self.root/"r.pdf"),
                            frame=[0,0,200,400],width_mm=200*MM,height_mm=400*MM)
        self.execute("publish")
        with pdf.open(self.root/"publish/成套图纸.pdf") as doc:
            self.assertEqual(doc[1].get_pixmap().samples,original)

    def test_same_page_twice(self):
        twin=self.root/"twin.pdf"
        twin.write_bytes(self.src.read_bytes())
        self.rows[0].update(source=twin.name,**{k:self.rows[1][k] for k in ("frame","width_mm","height_mm")})
        with self.assertRaisesRegex(ValueError,"出图失败"):
            self.execute("proof")
        self.assertIn("相同",(self.root/"proof/未成套.txt").read_text(encoding="utf-8"))

    def test_native_reject(self):
        from types import SimpleNamespace as NS
        app=NS(HWND=1)
        with self.assertRaises(ValueError):
            guard(app,None,None,2)
        doc=NS(FullName=str(self.src),GetVariable=lambda k:k=="REFEDITNAME")
        app.ActiveDocument=doc
        app.GetAcadState=lambda:NS(IsQuiescent=True)
        with self.assertRaises(ValueError):
            guard(app,doc,self.src,1)
        snap=self.root/"copy.dwg"
        snap.write_bytes(b"validation fixture only")
        setup=dict(silent_verified=False,no_auto_open=True,evidence="fixture",layout="Model",
                   device="test PDF.pc3",media="A3",mode="window",axes_checked=True,
                   pdf_to_file=True,print_layers_checked=True,lineweights=True,
                   units_per_mm=100,width_mm=420,height_mm=297)
        row=dict(order=1,title="样张",number="A1",verified_frame=True,width_mm=420,height_mm=297,
                 setup="a",window=[0,0,42000,29700])
        job=dict(host=dict(profile="T",progid="X"),snapshot=snap.name,original=str(self.src),
                 snapshot_sha256=digest(snap),sheets=[row],setups={"a":setup})
        with self.assertRaises(ValueError):
            validate_job(job,self.root)
        setup["silent_verified"]=True
        self.assertEqual(validate_job(job,self.root),snap)
        setup["device"]="office printer.pc3"
        with self.assertRaises(ValueError):
            validate_job(job,self.root)
        setup["device"]="test PDF.pc3"
        job["original"]=str(snap)
        with self.assertRaises(ValueError):
            validate_job(job,self.root)


if __name__ == "__main__":
    unittest.main()

