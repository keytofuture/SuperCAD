# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Regression checks for the book, separate from CAD decision and evidence gates."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from report_text import check_body
from review_book import compose


def demo():
    p=dict(title="住宅施工图校审",discipline="建筑",edition="复核版",units="mm",priorities="先核楼梯",distribution="首层",scope="住宅塔楼",actions="建筑统一洞边")
    for key in ("calculations","company","codes","coordination"):
        p[key]=[dict(heading=key,sub="核对",rows=[["Y21","门洞","查看平面"]])]
    view='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 90" fill="none"><path d="M10 30 L50 30 L50 50 L10 50 M120 30 L145 30 L145 50 L120 50 M50 30 L50 80" stroke="#264261"/><path d="M50 80 L90 65 L117 30" stroke="#b43322"/></svg>'
    a=dict(status="N",title="楼梯方向不一致",source="图 4、图 1",floor="一单元 30 层",location="楼梯南端",discipline="建筑、结构",figure_role="conflict",focus="同一梯段两图对位",legend="左平面右详图",calc="两侧对照",evidence="同端标示相反。",reason="接续楼层不明确。",next="建筑核对楼梯剖面。",rule="图面一致性",accept="统一两图箭头",coords="WCS X 2509961138.8",handles="D6BA/162D7",view=view,pin=view)
    return p,[dict(a,id="Y02",severity="C"),dict(a,id="Y21",severity="A"),dict(a,id="Y10",severity="B")]


class BookTest(unittest.TestCase):
    def test_technical(self):
        for word in ("D6BA/162D7","19AEE","*A961","20/35A70","1/6E2F","4FF/5C8","154899","2468237","2,509,961,138.8","ＷＣＳ","句柄","ObjectId","世界坐标","X=12345","Y 33456","19aee"):
            with self.subTest(word=word),self.assertRaises(ValueError):
                check_body("详见"+word+"。")
        check_body("A01 B02 C01 Y21 Y19-01 Y06a 图 91 45F FM乙10a22 LC1516a AW-03-0216 1-1 3层 2026-12-24 132.200 mm 19,867 GB 55037-2022 5.5.28 600×1400 1,050mm DN100 LM0822 3,810.2mm")

    def test_grade_mapping(self):
        p,items=demo()
        html=compose(p,items,[1])
        body,appendix=html.split('data-kind="appendix"',1)
        self.assertLess(body.index("重大问题速览表"),body.index('data-kind="contents"'))
        self.assertEqual(body.count("附录：CAD 圈注坐标索引"),1)
        self.assertLess(body.index("A01　楼梯"),body.index("B01　楼梯"))
        self.assertLess(body.index("B01　楼梯"),body.index("C01　楼梯"))
        for key in ("WCS","D6BA/162D7"):
            self.assertNotIn(key,body)
            self.assertIn(key,appendix)
        self.assertIn("原圈号 Y21",body)
        self.assertEqual(body.count("<h4>修改建议</h4>"),3)
        self.assertEqual(body.count('class="quick"'),1)

    def test_failed_inputs(self):
        for key,value in (("severity",""),("figure_role","index"),("reason","见19AEE"),("focus",""),("title","冲突 *A961"),("coords","")):
            p,items=demo()
            items[0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                compose(p,items,[1])
        p,items=demo()
        items[1]["view"]=items[1]["view"].replace("</svg>","<text>D6BA/162D7</text></svg>")
        with self.assertRaises(ValueError):
            compose(p,items,[1])

    def test_zero_and_long(self):
        p,items=demo()
        self.assertIn("本轮无 A 级",compose(p,[],[1]))
        h=compose(p,[dict(items[1],id=f"Y{i}",severity="A" if i<17 else "B")for i in range(62)],[1])
        self.assertLessEqual(h.count('class="tocgrid"'),2)
        self.assertEqual(h.count('data-kind="priority"'),2)
        self.assertEqual(h.count('class="quick"'),17)
        self.assertEqual(h.count('data-kind="issue" data-code='),62)

