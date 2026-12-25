# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import unittest, tempfile, sys, math, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from joint_scope import branches, freeze, reconcile_inputs
from joint_audit import file_set
from clear_view import visible_strokes, validate_svg, line_view
from plan_symbols import symbol

class Joint(unittest.TestCase):
    def test_missing_drawing(self):
        with tempfile.TemporaryDirectory() as name:
            d=Path(name)
            a=d/'a.dwg';a.write_bytes(b'a')
            b=d/'b.dwg';b.write_bytes(b'b')
            freeze([a],d)
            with self.assertRaises(ValueError):file_set(d,d)
            with self.assertRaises(ValueError):reconcile_inputs(d,[a,b],[],[])
    def test_routing(self):
        edges=[dict(mode='door',src='a',dst='b',door='q',direction='reverse',proof='swing',
                    geometry=dict(jambs=[(0,0),(6,0)],before=(3,-4),after=(3,4),tips=[(2,-2)],tolerance=.001))]
        safe={'b':'yard','c':'ramp'}
        self.assertTrue(branches(['a'],[],safe)['a']['gap'])
        self.assertEqual(branches(['a'],edges,safe)['a']['reverse'],['q'])
        edges.append(dict(mode='walk',src='a',dst='c',proof='corridor'))
        self.assertFalse(branches(['a'],edges,safe)['a']['reverse'])
    def test_unfilled(self):
        ring=[(0,0),(5,5),(0,5)]
        rows=list(visible_strokes([dict(type='HATCH',layer='wall',source='w',verified_boundaries=[ring]),dict(type='HATCH',layer='wall'),dict(type='LINE',layer='wall')]))
        self.assertEqual([r['type'] for r in rows],['POLYLINE','LINE'])
        self.assertEqual(rows[0]['points'],ring)
        for tag in ['<path fill="black"/>','<image/>','<pattern/>','<circle style="fill:red"/>','<line data-layer="hatch"/>']:
            with self.assertRaises(ValueError):validate_svg('<svg>'+tag+'</svg>')
        with self.assertRaises(ValueError):line_view([('a','填充',(1,2),(2,3))],[],(0,0),20,20,1)
        self.assertTrue(validate_svg(line_view([('a','wall',(1,2),(2,3))],[],(0,0),20,20,1)))
    def test_slanted(self):
        arc=dict(type='ARC',center=dict(x=0,y=0),radius=5,startAngle=0,endAngle=math.atan2(4,3))
        leaf=dict(type='LINE',startPoint=dict(x=0,y=0),endPoint=dict(x=3,y=4))
        self.assertEqual(symbol([arc,leaf],lambda p:(-p[0],p[1]))[0][1],(-3,4))
        self.assertFalse(symbol([arc],lambda p:p))


    def test_mixed(self):
        records=[dict(type=t,layer='hatch',source='m',verified_outline=True) for t in ['HATCH','LINE']]
        strokes=list(visible_strokes(records))
        self.assertEqual([r['type'] for r in strokes],['LINE'])
        self.assertEqual(strokes[0]['original_layer'],'hatch')

    def test_index(self):
        from review_book import compose
        from html.parser import HTMLParser
        class Anchors(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids=[]
                self.targets=[]
            def handle_starttag(self,tag,attrs):
                for k,v in attrs:
                    if k=='id':self.ids.append(v)
                    if k=='href':self.targets.append(v[1:])
        p=dict.fromkeys('title discipline edition units priorities distribution scope actions'.split(),'test')
        p.update(supply=[])
        for k in ('calculations','company','codes'):
            p[k]=[dict(heading=k,sub=k,rows=[['a','b','c']])]
        svg='<svg fill="none"><path d="M0 0L2 3" stroke="black"/></svg>'
        item=dict.fromkeys('location source legend coords title calc evidence reason next accept rule handles floor'.split(),'test')
        issues=[dict(item,id='Y'+str(i),status='Y',severity='B',discipline='建筑',figure_role='conflict',focus='洞口',view=svg,pin=svg) for i in range(23)]
        reader=Anchors()
        reader.feed(compose(p,issues,[1]))
        self.assertEqual(len(reader.ids),len(set(reader.ids)))
        self.assertGreater(len(reader.targets),len(issues))
        self.assertEqual(sum(t.startswith("item-") for t in reader.targets),len(issues))
        self.assertFalse(set(reader.targets)-set(reader.ids))

    def test_literal_pair_key(self):
        from independent_scan import check
        rows=[dict(id="left|right",check="width",flags=[],value=None)]
        decision=[dict(id="left|right",check="width",basis="test",state="Y",ref="yellow")]
        issue=dict(ref="yellow",state="Y",keys={("left|right","width")})
        self.assertTrue(check(rows,decision,[issue])["ok"])
        issue["keys"]={("left|right","other"),("right","width")}
        self.assertFalse(check(rows,decision,[issue])["ok"])

    def test_legacy_projection(self):
        from joint_audit import coverage_summary
        with tempfile.TemporaryDirectory() as root:
            inv=Path(root)/"inventory.json"
            inv.write_text(json.dumps([dict(id="x",checks=["q"])]),encoding="utf8")
            rows=[dict(id="x",check="q",state="U",evidence="open",geometry=[1],value=None)]
            result=coverage_summary(inv,rows,{("x","q")})
            self.assertEqual((result["unreviewed"],result["errors"],result["missing"]),(1,0,0))
            self.assertIn("geometry",rows[0])
