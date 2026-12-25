# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import math
import unittest

from scripts.component_style import audit_components


def obj(h, type_="LINE", layer="STAIR", **attrs):
    return {"h": h, "type": type_, "layer": layer, "attrs": attrs}


def group(gid, sample, actual):
    return {"id": gid, "sample": sample, "actual": actual}


class AuditComponentsTest(unittest.TestCase):
    def assert_has(self, result, *parts):
        self.assertTrue(any(all(p in msg for p in parts) for msg in result),
                        f"未定位到 {parts}: {result}")

    def test_ok_templates_subset_tolerance_shared_samples(self):
        sample = [obj("s1", n=10, ratio=2.5, tag="A", flag=True),
                  obj("s1b", n=10.0, ratio=2.5000004, tag="A", flag=True)]
        g1 = group("G1", sample, [obj("a1", n=10, ratio=2.5, tag="A", flag=True, extra="ok"),
                                  obj("a2", n=10.0, ratio=2.5000009, tag="A", flag=True)])
        g2 = group("G2", sample, [obj("a3", n=10, ratio=2.5000004, tag="A", flag=True)])
        data = {"scope": ["a1", "a2", "a3"], "groups": [g1, g2]}
        self.assertEqual(audit_components(data), [])

    def test_ok_distinct_styles_in_one_group(self):
        sample = [obj("s1", kind="A", flag=True), obj("s2", kind="B", flag=False)]
        actual = [obj("a1", kind="A", flag=True, extra=88), obj("a2", kind="B", flag=False)]
        data = {"scope": ["a1", "a2"], "groups": [group("G1", sample, actual)]}
        self.assertEqual(audit_components(data), [])

    def test_missing_style_hit_locates_group_and_sample(self):
        sample = [obj("s1", kind="A"), obj("s2", kind="B")]
        res = audit_components({"scope": ["a1"], "groups": [group("G1", sample, [obj("a1", kind="A")])]})
        self.assert_has(res, "G1", "s2")

    def test_unmatched_actual_and_missing_attr(self):
        sample = [obj("s1", kind="A", need="yes")]
        actual = [obj("a1", kind="A", need="yes"), obj("a2", kind="B", need="yes"),
                  obj("a3", kind="A")]
        data = {"scope": ["a1", "a2", "a3"], "groups": [group("G1", sample, actual)]}
        res = audit_components(data)
        self.assert_has(res, "G1", "a2")
        self.assert_has(res, "G1", "a3")

    def test_type_and_layer_are_strict(self):
        sample = [obj("s1")]
        for a in (obj("a1", type_="ARC"), obj("a2", layer="OTHER")):
            with self.subTest(handle=a["h"]):
                data = {"scope": [a["h"]], "groups": [group("G1", sample, [a])]}
                self.assert_has(audit_components(data), "G1", a["h"])

    def test_bool_is_not_equivalent_to_int(self):
        for sv, av in ((True, 1), (False, 0), (1, True), (0, False)):
            with self.subTest(sample=sv, actual=av):
                data = {"scope": ["a1"], "groups": [group("G1", [obj("s1", flag=sv)],
                                                           [obj("a1", flag=av)])]}
                self.assert_has(audit_components(data), "G1", "a1")

    def test_numeric_tolerance_boundary_and_int_float_equal(self):
        ok = {"scope": ["a1"], "groups": [group("G1", [obj("s1", x=1.0, i=1)],
                                                 [obj("a1", x=1.0000009, i=1.0)])]}
        self.assertEqual(audit_components(ok), [])
        bad = {"scope": ["a1"], "groups": [group("G1", [obj("s1", x=1.0)],
                                                  [obj("a1", x=1.000002)])]}
        self.assert_has(audit_components(bad), "G1", "a1")

    def test_large_integers_do_not_overflow(self):
        big = 10 ** 400
        ok = {"scope": ["a1"], "groups": [group("G1", [obj("s1", n=big)], [obj("a1", n=big)])]}
        self.assertEqual(audit_components(ok), [])
        bad = {"scope": ["a1"], "groups": [group("G1", [obj("s1", n=big)],
                                                  [obj("a1", n=big + 1)])]}
        self.assert_has(audit_components(bad), "G1", "a1")

    def test_coverage_missing_handle(self):
        data = {"scope": ["a1", "a2"], "groups": [group("G1", [obj("s1")], [obj("a1")])]}
        self.assert_has(audit_components(data), "G1", "a2")

    def test_coverage_duplicate_and_out_of_scope(self):
        g1 = group("G1", [obj("s1")], [obj("a1")])
        g2 = group("G2", [obj("s1")], [obj("a1"), obj("a2"), obj("z9")])
        res = audit_components({"scope": ["a1", "a2"], "groups": [g1, g2]})
        self.assert_has(res, "G2", "a1")
        self.assertTrue(any("重复" in m and "a1" in m for m in res))
        self.assert_has(res, "G2", "z9")
        self.assertTrue(any("越界" in m and "z9" in m for m in res))

    def test_bad_input_returns_messages_without_crashing(self):
        s, a = [obj("s1")], [obj("a1")]
        bad_attrs = lambda v: [{"h": "s1", "type": "T", "layer": "L", "attrs": v}]
        cases = [
            None, [], {"scope": "a1", "groups": [group("G1", s, a)]},
            {"scope": ["a1", "a1"], "groups": [group("G1", s, a)]},
            {"scope": ["a1"], "groups": []},
            {"scope": ["a1"], "groups": [group("G1", s, a), group("G1", s, a)]},
            {"scope": ["a1"], "groups": [group("", s, a)]},
            {"scope": ["a1"], "groups": [group("G1", [], a)]},
            {"scope": ["a1"], "groups": [group("G1", s, [])]},
            {"scope": ["a1"], "groups": [group("G1", [obj("")], a)]},
            {"scope": ["a1"], "groups": [group("G1", bad_attrs({"x": math.nan}), a)]},
            {"scope": ["a1"], "groups": [group("G1", bad_attrs({"x": math.inf}), a)]},
            {"scope": ["a1"], "groups": [group("G1", bad_attrs({"x": [1]}), a)]},
            {"scope": ["a1"], "groups": [group("G1", bad_attrs("bad"), a)]},
        ]
        for i, data in enumerate(cases):
            with self.subTest(case=i):
                res = audit_components(data)
                self.assertIsInstance(res, list)
                self.assertTrue(res)
                self.assertTrue(all(isinstance(m, str) and m for m in res))


if __name__ == "__main__":
    unittest.main()
