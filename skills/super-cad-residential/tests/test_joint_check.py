# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""独立运行 python -B -X utf8 -m unittest discover -s tests。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from native_audit import template, audit, audit_sheet
from joint_check import check, audit_joints


def sheet():
    model = template('平面')
    model.pop('rooms')  # 本组仅测独立柱墙节点，不包含户型。
    model['coverage'] = {k: {'exclude': '本试件限一段短墙及两端结构'}
                         for k in model['coverage']}
    for key, role, box in [('C', '柱', [-400, 0, 0, 500]),
                           ('B', '普通墙', [0, 0, 1600, 200]),
                           ('S', '剪力墙', [1600, 0, 1800, 1000])]:
        model['coverage'][role] = [key]
        obj = dict(id=key, layer='A-墙体' if role == '普通墙' else 'A-柱子、梁板边线',
                   props={'Style': '砖' if role == '普通墙' else '钢筋砼'})
        obj['class'] = 'TDbColumn' if role == '柱' else 'TDbWall'
        model['expected'].append(dict(deepcopy(obj), sample='sample/'+key))
        obj['props'].update(dict(Width=400, Deep=500) if role == '柱' else
                            dict(IsArc='直墙', LeftWidth=100, RightWidth=100))
        model['actual'].append(dict(obj, handle='A1/'+key, proxy=False,
                                   section='rect', bounds=[box[:2], box[2:]]))
    model['joints']['rules'] = [['C', 'B', 'x', 'min'], ['B', 'S', 'x', 'min']]
    return model


class JointTests(unittest.TestCase):
    def test_gap_step_and_corner(self):
        for x, y, expected in [(0,0,True), (.005,0,True), (.1,0,False), (-140,0,False),
                               (0,75,False), (0,200,False), (0,300,False)]:
            with self.subTest(x=x, y=y):
                test, = check({'a':[-500,0,0,200], 'b':[x,y,800,y+200]},
                              [['a','b','x','both']])
                self.assertEqual(test['ok'], expected)
                self.assertEqual((test['gap'],test['low'],test['high']), (x,-y,-y))

    def test_control_face_and_intentional_offset(self):
        boxes = {'a':[100,-500,300,0], 'b':[0,0,300,1500]}
        rules = [['a','b','y',k] for k in ('min','max','both','cover')]
        rules += [['a','b','y','cover',100], ['a','b','y','cover',90]]
        self.assertEqual([r['ok'] for r in check(boxes,rules)], [False,True,False,True,True,False])
        boxes['a'] = [150,-500,350,0]
        self.assertFalse(any(r['ok'] for r in check(boxes,rules)))

    def test_bidirectional_scan_and_missing_design(self):
        self.assertFalse(audit_sheet(sheet()))
        for change in (lambda m: m.pop('joints'),
                       lambda m: m['joints'].update(space='block'),
                       lambda m: m['joints']['rules'].append(['B','C','x','min']),
                       lambda m: m['joints']['rules'].append(['B','B','x','max']),
                       lambda m: m['joints']['rules'][0].append(9),
                       lambda m: m['joints']['rules'][0].__setitem__(3,'any'),
                       lambda m: m['actual'][1].pop('bounds'),
                       lambda m: m['actual'][1]['bounds'][1].__setitem__(0, float('nan')),
                       lambda m: m['actual'][1].pop('section'),
                       lambda m: m['actual'][1]['props'].update(IsArc='弧墙'),
                       lambda m: m['actual'][2]['props'].update(LeftWidth=70)):
            m = sheet()
            change(m)
            self.assertTrue(audit_sheet(m))
        m = sheet()
        m['joints']['rules'].pop()
        m['joints']['isolated']['S'] = '不能用例外掩盖实际相接'
        self.assertTrue(audit_sheet(m))
        m['actual'][1]['bounds'][1][0] = 1650
        self.assertTrue(audit_sheet(m))
        m['actual'][1]['bounds'][1][0] = 600
        self.assertFalse(audit_sheet(m))
        m['joints'] = sheet()['joints']
        self.assertTrue(audit_sheet(m))  # 远离搜索范围的断口仍应发现

    def test_repair_plan_and_independent_readback(self):
        m = sheet()
        m['actual'][1]['bounds'] = [[75, 25], [1740, 225]]
        before = deepcopy(m)
        self.assertFalse(audit(m))  # 原生类和属性相同仍可能错位
        report = {}
        self.assertTrue(audit_sheet(m, report))
        self.assertEqual(m, before)
        self.assertEqual(set(report['refit']), {'B'})
        self.assertEqual(report['refit']['B']['target'], [0,0,1600,200])
        self.assertEqual([t['gap'] for t in report['checks']], [75,-140])
        self.assertEqual(audit_joints(sheet())['passed'], 2)
        m['actual'][2]['bounds'] = [[1600,30],[1800,1030]]
        self.assertFalse(audit_joints(m)['refit'])  # 一端的解不能破坏另一端
        m = sheet()
        m['actual'][2]['bounds'] = [[1600,30],[1800,1030]]
        self.assertFalse(audit_joints(m)['refit'])

    def test_extra_structure_contact(self):
        m = sheet()
        m['actual'][2]['bounds'] = [[-200,0],[0,1000]]
        self.assertGreater(len(audit_joints(m)['issues']), 1)

    def test_native_identity_and_short_support(self):
        m = sheet()
        m['actual'][1].update({'class': 'TDbColumn', 'props': {'Width':1600, 'Deep':200}})
        self.assertTrue(audit_sheet(m))
        m = sheet()
        m['actual'][1]['proxy'] = True
        self.assertTrue(audit_joints(m)['issues'])
        m = sheet()
        m['actual'][0]['props']['Deep'] = 180
        m['actual'][0]['bounds'][1][1] = 180
        self.assertTrue(audit_sheet(m))
        self.assertFalse(audit_joints(m)['refit'])

    def test_refit_cannot_create_new_collision(self):
        m = sheet()
        m['actual'][1]['bounds'][0][0] = 300
        self.assertIn('B', audit_joints(m)['refit'])
        extra = deepcopy(m['actual'][0])
        extra.update(id='C2', handle='A1/C2', bounds=[[50,0],[250,400]])
        extra['props']['Deep'] = 200
        m['actual'].append(extra)
        m['coverage']['柱'].append('C2')
        m['joints']['isolated']['C2'] = '独立柱'
        self.assertFalse(audit_joints(m)['refit'])

    def test_omitted_joint_on_connected_column(self):
        m = sheet()
        extra = deepcopy(m['actual'][1])
        extra.update(id='B2', handle='A1/B2', bounds=[[-1200,0],[-400,200]])
        m['actual'].append(extra)
        m['coverage']['普通墙'].append('B2')
        self.assertEqual(len(audit_joints(m)['issues']), 1)
        m['joints']['rules'].append(['B2','C','x','min'])
        self.assertFalse(audit_joints(m)['issues'])

    def test_outline_requires_local_measurements(self):
        m = sheet()
        m['actual'][0]['section'] = 'outline'
        self.assertTrue(audit_sheet(m))
        m['joints']['local'] = [dict(a='C', b='B', source='A1/C 实测接面',
                                      boxes=[[-200,0,0,300],[0,0,1600,200]], intersection_mm2=0)]
        self.assertFalse(audit_sheet(m))
        m['joints']['local'][0]['intersection_mm2'] = 500
        self.assertTrue(audit_sheet(m))
        self.assertEqual(audit_joints(m)['passed'], 1)
        m['joints']['local'][0]['intersection_mm2'] = 0
        m['actual'][0]['bounds'] = [[-600,0],[-200,500]]
        self.assertTrue(audit_sheet(m))

    def test_nonplan_unchanged(self):
        m = sheet()
        m['sheet'] = '大样'
        m.pop('joints')
        for key in template('大样')['coverage']:
            m['coverage'].setdefault(key, ['C'])
        self.assertFalse(audit_sheet(m))

    def test_room_level_needs_a_number(self):
        m = sheet()
        level = {'id':'L', 'class':'TDbSymbElevation', 'layer':'A-标高标注'}
        m['expected'].append(dict(level, sample='8158D'))
        m['coverage']['标高'] = ['L']
        record = dict(level, handle='A2', proxy=False, props={'Text':'H'})
        m['actual'].append(record)
        self.assertTrue(audit_sheet(m))
        record['props']['Text'] = 'H+0.000'
        self.assertFalse(audit_sheet(m))


if __name__ == '__main__':
    unittest.main()
