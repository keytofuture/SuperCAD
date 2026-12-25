# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from shapely.geometry import Polygon,LineString
from registration import align,translation_controls,pair_landings
from plan_topology import FloorGraph,walk,reconstruct


def scene():
    outer=[(0,0),(12,0),(12,8),(0,8),(0,0)]
    edges=[('wall',p,q) for p,q in zip(outer,outer[1:])]
    edges.extend([('base',(6,0),(6,3)),('head',(6,5),(6,8))])
    doors={'a':{'jambs':[(6,3),(6,5)],'tips':[(8,3.2)]}}
    return (-1,-1,13,9),edges,doors


class TestTopology(unittest.TestCase):
    def test_paths(self):
        data=scene()
        model=FloorGraph(*data,.001)
        targets={'b':(9,4),'c':(1,4),'x':(-.1,1)}
        self.assertEqual(model.route(model.connect(.25,['a']),(3,4),targets),{'b':['a'],'c':[]})
        self.assertNotIn('b',model.route(model.connect(.25,[]),(3,4),targets))
        self.assertTrue(reconstruct(*data,.001,.25,.1,seeds=targets)['a']['stable_labels'])
        self.assertAlmostEqual(model.recover('a',.1)[0]['first'][0],4)

    def test_leak_not_exit(self):
        bounds,edges,doors=scene()
        model=FloorGraph(bounds,edges[1:],doors,.001)
        self.assertNotEqual(model.portals(.2)['a']['status'],'paired')
        self.assertFalse(model.connect(.2,['a']))

    def test_walk_around_void(self):
        p=Polygon([(0,0),(9,0),(9,9),(0,9)],holes=[[(4,2),(5,2),(5,7),(4,7)]])
        path=walk(p,(1,4),(8,4),.2)
        self.assertGreater(len(path),2)
        self.assertTrue(p.covers(LineString(path)))
        self.assertEqual(walk(p,(2,4),(7,4),1.2),[])

    def test_opposing_leaf(self):
        bounds,edges,doors=scene()
        edges.extend([('op',(11,0),(11,3)),('op',(11,5),(11,8)),('axis',(11,3),(11,5))])
        doors['b']=dict(jambs=[(11,3),(11,5)],leaves=[((11,3),(9,3.2))])
        m=FloorGraph(bounds,edges,doors,.001)
        r=m.recover('a',.1)[0]
        self.assertEqual(r['status'],'simultaneous')
        self.assertEqual(r['fixed_or_opening'][1],'portal:b')
        self.assertAlmostEqual(r['first'][0],1)

    def test_local_bound(self):
        m=FloorGraph(*scene(),.001)
        self.assertEqual(m.band('a',0,(0,1),(1,0),(1,2),3)['status'],'clear-candidate')
        bad=m.band('a',0,(0,1),(1,0),(1,2),4.5)
        self.assertIn('wall',bad['controls'])
        self.assertNotEqual(bad['status'],'clear-candidate')
        with self.assertRaises(ValueError):
            m.band('a',0,(1,1),(1,0),(1,2),3)

    def test_matching(self):
        a=[(1,1),(1,5),(7,9),(6,7)]
        b=[(3,2),(3,6),(9,10),(8,8)]
        t=align(*translation_controls(a,b,.01),.01)
        out=pair_landings(t,{'a':a},{'b':b},.9)
        self.assertEqual(out['a']['match'],'b')
        out=pair_landings(t,{'a':a},{'b':b,'c':b},.9)
        self.assertIsNone(out['a']['match'])
