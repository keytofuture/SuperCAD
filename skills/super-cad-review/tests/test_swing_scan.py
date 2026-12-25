# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys,unittest,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ezdxf
from swing_scan import scan


class DoorScan(unittest.TestCase):
    def test_two_outlines(self):
        doc=ezdxf.new()
        space=doc.modelspace()
        d=doc.blocks.new("swing")
        d.add_line((0,0),(0,2))
        d.add_arc((0,0),2,0,90)
        space.add_blockref("swing",(5,2),dxfattribs={"rotation":90,"yscale":-1})
        space.add_blockref("swing",(4,1),dxfattribs={"layer":"QA-REVIEW"})
        space.add_line((8,0),(8,5),dxfattribs={"layer":"partition"})
        space.add_line((9,0),(9,5),dxfattribs={"layer":"partition"})
        space.add_line((7.2,0),(7.2,5),dxfattribs={"layer":"partition-批注"})
        results=list(scan(doc,doc,re.compile("swing"),re.compile("partition"),8,.0001))
        self.assertEqual(len(results),1)
        self.assertEqual(len(results[0]["arc_ends"]),1)
        self.assertEqual([round(hit[0],3) for hit in results[0]["rays"][0]["hits"]],[1,2])

    def test_manual(self):
        doc=ezdxf.new()
        doc.blocks.new("angled").add_line((0,0),(2,3))
        doc.modelspace().add_blockref("angled",(4,1))
        doc.modelspace().add_line((8,0),(8,5))
        res=list(scan(doc,doc,re.compile("angled"),re.compile("0"),9,.001))
        self.assertIn("manual",res[0])
