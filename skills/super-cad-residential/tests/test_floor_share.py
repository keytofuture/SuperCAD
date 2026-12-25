# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import unittest

from scripts.area_check import audit_area, calculate_floor


class TestCalculateFloor(unittest.TestCase):
    def test_basic_allocation(self):
        result = calculate_floor(
            [
                {"name": "A", "count": 1, "indoor": 98.01, "balcony": 14.77},
                {"name": "B", "count": 1, "indoor": 97.84, "balcony": 14.94},
            ],
            41.63,
        )
        rows = result["rows"]
        total = result["total"]
        self.assertEqual(len(rows), 2)

        expected = [
            (105.395, 41.63 * 105.395 / 210.705),
            (105.31, 41.63 * 105.31 / 210.705),
        ]
        for row, (suite, share) in zip(rows, expected):
            self.assertAlmostEqual(row["suite"], suite)
            self.assertAlmostEqual(row["share"], share)
            self.assertAlmostEqual(row["gross"], suite + share)
            self.assertAlmostEqual(row["efficiency"], suite / (suite + share) * 100)

        self.assertAlmostEqual(total["suite"], 210.705)
        self.assertAlmostEqual(total["share"], 41.63)
        self.assertAlmostEqual(total["gross"], 252.335)
        self.assertAlmostEqual(total["efficiency"], 210.705 / 252.335 * 100)
        self.assertAlmostEqual(total["efficiency"], 83.50209047)

    def test_household_counts_use_suite_ratio(self):
        result = calculate_floor(
            [
                {"name": "A", "count": 2, "indoor": 80, "balcony": 20},
                {"name": "B", "count": 1, "indoor": 60, "balcony": 0},
            ],
            24,
        )
        a, b = result["rows"]
        self.assertAlmostEqual(a["suite"], 90.0)
        self.assertAlmostEqual(b["suite"], 60.0)
        self.assertAlmostEqual(a["share"], 9.0)
        self.assertAlmostEqual(b["share"], 6.0)
        self.assertAlmostEqual(a["gross"], 99.0)
        self.assertAlmostEqual(b["gross"], 66.0)
        total = result["total"]
        self.assertAlmostEqual(total["suite"], 240.0)
        self.assertAlmostEqual(total["share"], 24.0)
        self.assertAlmostEqual(total["gross"], 264.0)
        self.assertAlmostEqual(total["efficiency"], 240.0 / 264.0 * 100)

    def test_no_balcony(self):
        result = calculate_floor(
            [{"name": "A", "count": 1, "indoor": 80, "balcony": 0}],
            20,
        )
        row = result["rows"][0]
        self.assertAlmostEqual(row["suite"], 80.0)
        self.assertAlmostEqual(row["share"], 20.0)
        self.assertAlmostEqual(row["gross"], 100.0)
        self.assertAlmostEqual(row["efficiency"], 80.0)
        total = result["total"]
        self.assertAlmostEqual(total["suite"], 80.0)
        self.assertAlmostEqual(total["share"], 20.0)
        self.assertAlmostEqual(total["gross"], 100.0)
        self.assertAlmostEqual(total["efficiency"], 80.0)

    def test_negative_core_area_raises(self):
        with self.assertRaises(ValueError):
            calculate_floor(
                [{"name": "A", "count": 1, "indoor": 80, "balcony": 0}],
                -1,
            )

    def test_zero_households_raises(self):
        with self.assertRaises(ValueError):
            calculate_floor(
                [{"name": "A", "count": 0, "indoor": 80, "balcony": 0}],
                20,
            )


class TestSchedule(unittest.TestCase):
    def setUp(self):
        self.sheet = dict(core=24, rows=[], printed=[])
        for name, n, x, y, suite, gross, share, ratio in [
            ('A', 2, 80, 20, 90, 99, 9, 25),
            ('B', 1, 60, 0, 60, 66, 6, 0),
            ('合计', 3, 220, 40, 240, 264, 24, 18.18)
        ]:
            values = dict(indoor=x, balcony=y, suite=suite, gross=gross, share=share,
                          balcony_ratio=ratio, efficiency=90.91)
            r = dict(name=name, count=n, values=values, pending={})
            self.sheet['printed'].append([name, x, y, suite, gross, share, 90.91, n, ratio])
            if name == '合计':
                self.sheet['total'] = r
            else:
                r['measured'] = dict(indoor=x, balcony=y)
                self.sheet['rows'].append(r)

    def test_recompute_from_measurements(self):
        self.assertEqual(audit_area(self.sheet), [])
        for row, cells in zip(self.sheet['rows'], self.sheet['printed']):
            row['values']['share'] = cells[5] = 8
        self.assertTrue(audit_area(self.sheet))

    def test_missing_core_keeps_suite(self):
        self.sheet['core'] = None
        for row, cells in zip(self.sheet['rows'] + [self.sheet['total']], self.sheet['printed']):
            for j, key in enumerate(('gross', 'share', 'efficiency'), 4):
                row['pending'][key] = '前室服务范围不明'
                row['values'][key] = cells[j] = '待核'
        self.assertEqual(audit_area(self.sheet), [])
        self.sheet['rows'][0]['values']['suite'] = '待核'
        self.assertTrue(audit_area(self.sheet))

    def test_missing_basis_and_wrong_efficiency(self):
        self.sheet['total']['values']['efficiency'] = self.sheet['printed'][2][6] = 83.33
        self.assertTrue(audit_area(self.sheet))
        del self.sheet['core']
        self.assertTrue(any('核心筒' in s for s in audit_area(self.sheet)))

    def test_fractional_values_and_override(self):
        units = [dict(name='A', count=2, indoor=80, balcony=10.01)]
        self.assertEqual(calculate_floor(units, 10)['total']['gross'], 180.01)
        self.assertEqual(calculate_floor(units, 10, factor=1)['total']['gross'], 190.02)


if __name__ == "__main__":
    unittest.main()
