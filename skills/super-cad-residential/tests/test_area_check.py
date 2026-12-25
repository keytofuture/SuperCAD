# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import unittest
from scripts.area_check import audit_area
from scripts.native_audit import audit_sheet


def example():
    data = {'rows': [], 'printed': [], 'project_basis': '项目专项计量，分摊范围由测绘表确定'}
    for name, count, indoor, balcony, ratio in [
            ('A', 2, 80, 8, 10), ('B', 1, 140, 28, 20), ('合计', 3, 300, 44, 14.67)]:
        pending = dict(suite='阳台折算未定', gross='分摊未定', share='缺分摊依据', efficiency='口径未定')
        values = dict.fromkeys(pending, '待核')
        values.update(indoor=indoor, balcony=balcony, balcony_ratio=ratio)
        row = dict(name=name, count=count, pending=pending, values=values)
        data['printed'].append([name, indoor, balcony, '待核', '待核', '待核', '待核', count, ratio])
        if name == '合计':
            data['total'] = row
        else:
            row['measured'] = dict(indoor=indoor, balcony=balcony)
            data['rows'].append(row)
    return data


class AreaTest(unittest.TestCase):
    def test_draft(self):
        self.assertEqual([], audit_area(example()))

    def test_confirmed_areas(self):
        d = example()
        for i, (suite, gross, share, rate) in enumerate([
                (84, 100, 16, 84), (154, 200, 46, 77), (322, 400, 78, 80.5)]):
            r = (d['rows'] + [d['total']])[i]
            r['pending'] = {}
            r['values'].update(suite=suite, gross=gross, share=share, efficiency=rate)
            r.setdefault('measured', {})['efficiency'] = rate
            if i < 2:
                r['measured'].update(suite=suite, gross=gross, share=share)
            d['printed'][i][3:7] = [suite, gross, share, rate]
        self.assertEqual([], audit_area(d))
        d['rows'][0]['measured']['share'] = 19
        self.assertTrue(audit_area(d))

    def test_unsupported_zero_blank_and_missing(self):
        for key, val in [('suite', 0), ('share', ''), ('indoor', '待核'), ('gross', 129), ('balcony', None)]:
            d = example()
            d['rows'][0]['values'][key] = val
            with self.subTest(key=key):
                self.assertTrue(audit_area(d))

    def test_unsupported_needs_reason(self):
        d = example()
        del d['rows'][0]['pending']['suite']
        self.assertTrue(audit_area(d))

    def test_no_average_or_single_unit_sum(self):
        for key, val, col in [('indoor', 220, 1), ('balcony_ratio', 15, 8)]:
            d = example()
            d['total']['values'][key] = d['printed'][2][col] = val
            self.assertTrue(audit_area(d))

    def test_real_zero_balcony(self):
        d = example()
        r = d['rows'][0]
        r['measured']['balcony'] = r['values']['balcony'] = r['values']['balcony_ratio'] = 0
        d['printed'][0][2] = d['printed'][0][8] = 0
        d['total']['values'].update(balcony=28, balcony_ratio=9.33)
        d['printed'][2][2], d['printed'][2][8] = 28, 9.33
        self.assertEqual([], audit_area(d))

    def test_print(self):
        d = example()
        d['printed'][0][3] = ''
        self.assertTrue(audit_area(d))
        self.assertTrue(audit_area(dict(example(), printed=[])))

    def test_unrounded_totals(self):
        d = example()
        d['rows'][0]['measured']['indoor'] = 80.004
        self.assertTrue(audit_area(d))
        d['total']['values']['indoor'] = d['printed'][2][1] = 300.01
        self.assertEqual([], audit_area(d))

    def test_manifest(self):
        d = {'frame': {'boxes': {'面积表': [0, 0, 1, 1]}}}
        self.assertTrue(any('面积表缺' in s for s in audit_sheet(d)))
        d.update(area_table=example(), pending=[])
        self.assertTrue(any('面积待核项' in s for s in audit_sheet(d)))
