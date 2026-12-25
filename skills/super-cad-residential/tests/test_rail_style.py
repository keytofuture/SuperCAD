# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import unittest

from scripts.rail_style import audit_rail_style


def make_side(edges, span=(0, 400), shot="shot.png"):
    return {"span": list(span), "edges": edges, "shot": shot}


def make_item(sample=None, actual=None, rid="R1"):
    if sample is None:
        sample = make_side([[0, 0, 400, 200]], shot="s.png")
    if actual is None:
        actual = make_side(
            [[1000, 0, 1400, 200]], span=(1000, 1400), shot="a.png"
        )
    return {"id": rid, "sample": sample, "actual": actual}


class RailStyleTests(unittest.TestCase):
    def test_example_record_passes(self):
        record = {
            "id": "R1",
            "sample": {
                "span": [100, 500],
                "edges": [[0, 900, 600, 1300]],
                "shot": "s.png",
            },
            "actual": {
                "span": [-400, -100],
                "edges": [[0, 20, -500, 620]],
                "shot": "a.png",
            },
        }
        self.assertEqual(audit_rail_style([record]), [])

    def test_mirrored_and_scaled_profile_passes(self):
        sample = make_side(
            [
                [100, 0, 700, 300],
                [100, 20, 700, 320],
                [250, 500, 550, 500],
                [350, 600, 350, 800],
            ],
            span=(200, 600),
            shot="s.png",
        )
        actual = make_side(
            [
                [800, 10, -400, 460],
                [800, 40, -400, 490],
                [500, 760, -100, 760],
                [300, 910, 300, 1210],
            ],
            span=(-200, 600),
            shot="a.png",
        )
        self.assertEqual(
            audit_rail_style([make_item(sample, actual)]), []
        )

    def test_broken_segments_continue_at_their_endpoints(self):
        sample = make_side(
            [
                [0, 0, 100, 50],
                [100, 50, 200, 100],
                [400, 200, 200, 100],
            ],
            shot="s.png",
        )
        actual = make_side([[0, 0, 400, 200]], shot="a.png")
        self.assertEqual(
            audit_rail_style([make_item(sample, actual)]), []
        )

    def test_broken_horizontal_segments_join_for_span_check(self):
        sample = make_side(
            [
                [0, 0, 400, 200],
                [0, 300, 0.004, 300],
                [0.004, 300, 0.008, 300],
                [0.008, 300, 0.012, 300],
            ],
            shot="s.png",
        )
        actual = make_side(
            [[0, 0, 400, 200], [0, 300, 0.012, 300]], shot="a.png"
        )
        self.assertEqual(
            audit_rail_style([make_item(sample, actual)]), []
        )

    def test_near_double_sloped_lines_merge(self):
        sample = make_side(
            [[0, 0, 400, 200], [0, 0.006, 400, 200.006]],
            shot="s.png",
        )
        actual = make_side([[0, 0, 400, 200]], shot="a.png")
        self.assertEqual(
            audit_rail_style([make_item(sample, actual)]), []
        )

    def test_far_double_sloped_lines_count_as_two(self):
        sample = make_side(
            [[0, 0, 400, 200], [0, 0.02, 400, 200.02]],
            shot="s.png",
        )
        actual = make_side([[0, 0, 400, 200]], shot="a.png")
        errors = audit_rail_style([make_item(sample, actual)])
        self.assertEqual(len(errors), 3)
        self.assertTrue(any("25%" in e and "数量" in e for e in errors))
        self.assertTrue(all("R1" in e for e in errors))

    def test_dense_rods_do_not_change_cut_counts_and_are_compared(self):
        sample = make_side([[0, 0, 400, 200]], shot="s.png")
        rods = [[x, 0, x, 120] for x in range(50, 401, 50)]
        actual = make_side(
            [[0, 0, 400, 200]] + rods, shot="a.png"
        )
        errors = audit_rail_style([make_item(sample, actual)])
        self.assertEqual(len(errors), 1)
        self.assertIn("R1", errors[0])
        self.assertIn("sample", errors[0])
        self.assertIn("actual", errors[0])
        self.assertIn("竖直", errors[0])

    def test_dense_rods_compare_only_presence_not_number(self):
        sample = make_side(
            [[0, 0, 400, 200], [200, 0, 200, 120]],
            shot="s.png",
        )
        rods = [[x, 0, x, 120] for x in range(50, 401, 50)]
        actual = make_side(
            [[0, 0, 400, 200]] + rods, shot="a.png"
        )
        self.assertEqual(
            audit_rail_style([make_item(sample, actual)]), []
        )

    def test_horizontal_rail_and_strict_interior_boundaries(self):
        valid = make_side(
            [
                [0, 0, 400, 200],
                [100, 300, 300, 300],
                [0, 0, 0, 100],
            ],
            shot="s.png",
        )
        no_horizontal = make_side(
            [[0, 0, 400, 200], [400, 0, 400, 100]], shot="a.png"
        )
        errors = audit_rail_style(
            [make_item(valid, no_horizontal)]
        )
        self.assertEqual(len(errors), 1)
        self.assertIn("水平", errors[0])

        too_short = make_side(
            [
                [0, 0, 400, 200],
                [-0.004, 300, 0.006, 300],
                [150, 320, 150.006, 320],
            ],
            shot="s.png",
        )
        self.assertEqual(
            audit_rail_style([make_item(too_short, no_horizontal)]), []
        )

    def test_missing_empty_and_duplicate_shot_names(self):
        missing = make_item()
        del missing["actual"]["shot"]
        errors = audit_rail_style([missing])
        self.assertEqual(len(errors), 1)
        self.assertIn("R1", errors[0])
        self.assertIn("actual.shot", errors[0])

        empty = make_item()
        empty["sample"]["shot"] = ""
        errors = audit_rail_style([empty])
        self.assertEqual(len(errors), 1)
        self.assertIn("sample.shot", errors[0])

        same = make_item()
        same["actual"]["shot"] = same["sample"]["shot"]
        errors = audit_rail_style([same])
        self.assertEqual(len(errors), 1)
        self.assertIn("shot", errors[0])
        self.assertIn("同名", errors[0])

    def test_empty_or_non_list_data_is_reported(self):
        for bad in ([], None, {}, ()):
            with self.subTest(data=bad):
                errors = audit_rail_style(bad)
                self.assertEqual(len(errors), 1)
                self.assertIn("非空列表", errors[0])

    def test_invalid_fields_are_reported_without_exceptions(self):
        cases = []
        span_order = make_item()
        span_order["sample"]["span"] = [400, 0]
        cases.append((span_order, "升序"))

        empty_edges = make_item()
        empty_edges["actual"]["edges"] = []
        cases.append((empty_edges, "空"))

        bad_edge = make_item()
        bad_edge["sample"]["edges"] = [[0, 0, 400]]
        cases.append((bad_edge, "edges[0]"))

        bad_bool = make_item()
        bad_bool["sample"]["edges"] = [[0, True, 400, 200]]
        cases.append((bad_bool, "布尔"))

        bad_nan = make_item()
        bad_nan["actual"]["span"] = [1000, float("nan")]
        cases.append((bad_nan, "有限"))

        bad_inf = make_item()
        bad_inf["sample"]["edges"] = [[0, 0, float("inf"), 200]]
        cases.append((bad_inf, "有限"))

        bad_id = make_item(rid="  ")
        cases.append((bad_id, "id"))

        missing_part = make_item()
        del missing_part["actual"]
        cases.append((missing_part, "actual"))

        for record, keyword in cases:
            with self.subTest(keyword=keyword):
                errors = audit_rail_style([record])
                self.assertTrue(errors)
                self.assertIn(keyword, " ".join(errors))

        duplicate = [make_item(), make_item()]
        errors = audit_rail_style(duplicate)
        self.assertEqual(len(errors), 1)
        self.assertIn("重复", errors[0])
        self.assertIn("第2项", errors[0])

        not_object = audit_rail_style([None])
        self.assertTrue(not_object)
        self.assertIn("第1项", not_object[0])


if __name__ == "__main__":
    unittest.main()
