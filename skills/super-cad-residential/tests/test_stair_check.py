# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import mock_open, patch

from scripts.stair_check import audit_stair, main


def valid_data():
    return {
        "runs": [
            {
                "id": "a",
                "n": 3,
                "r": 160,
                "tread": 270,
                "length": 540,
                "lo": 0,
                "hi": 480,
                "min_clear": 2200,
                "checks": [[0, 2230], [160, 2500]],
            },
            {
                "id": "c",
                "n": 2,
                "r": 150,
                "tread": 300,
                "length": 300,
                "lo": 480,
                "hi": 780,
                "min_clear": 2200,
                "checks": [[480, 2700]],
            },
        ],
        "landings": [
            {
                "id": "b",
                "span": 1260,
                "left": 10,
                "right": 15,
                "clear_min": 1200,
            }
        ],
    }


class StairCheckTests(unittest.TestCase):
    def assert_has_issue(self, data, *parts):
        issues = audit_stair(data)
        self.assertIsInstance(issues, list)
        self.assertTrue(all(isinstance(x, str) and x for x in issues))
        self.assertTrue(
            any(all(part in issue for part in parts) for issue in issues),
            msg=f"未找到同时包含 {parts!r} 的错误，实际为：{issues!r}",
        )
        return issues

    def test_valid_data(self):
        self.assertEqual(audit_stair(valid_data()), [])

    def test_task_example_is_valid(self):
        data = {
            "runs": [
                {
                    "id": "a",
                    "n": 3,
                    "r": 160,
                    "tread": 270,
                    "length": 540,
                    "lo": 0,
                    "hi": 480,
                    "min_clear": 2200,
                    "checks": [[0, 2230], [160, 2500]],
                }
            ],
            "landings": [
                {
                    "id": "b",
                    "span": 1260,
                    "left": 10,
                    "right": 15,
                    "clear_min": 1200,
                }
            ],
        }
        self.assertEqual(audit_stair(data), [])

    def test_negative_elevations_and_zero_deductions_are_allowed(self):
        data = valid_data()
        first, second = data["runs"]
        first.update({"lo": -480, "hi": 0, "checks": [[-480, 1800]]})
        second.update({"lo": 0, "hi": 300, "checks": [[0, 2300]]})
        data["landings"][0].update(
            {"span": 1200, "left": 0, "right": 0, "clear_min": 1200}
        )
        self.assertEqual(audit_stair(data), [])

    def test_root_and_required_lists(self):
        self.assert_has_issue([], "根对象")
        self.assert_has_issue(None, "根对象")

        data = {"runs": [], "landings": valid_data()["landings"]}
        self.assert_has_issue(data, "runs", "非空列表")

        data = {"runs": "bad", "landings": valid_data()["landings"]}
        self.assert_has_issue(data, "runs", "非空列表")

        data = {"runs": valid_data()["runs"]}
        self.assert_has_issue(data, "landings", "缺少字段")

        data = {"runs": valid_data()["runs"], "landings": []}
        self.assert_has_issue(data, "landings", "非空列表")

    def test_missing_fields_and_non_object_items(self):
        data = valid_data()
        del data["runs"][0]["length"]
        del data["landings"][0]["clear_min"]
        self.assert_has_issue(data, "runs[0]", "缺少字段 length")
        self.assert_has_issue(data, "landings[0]", "缺少字段 clear_min")

        data = valid_data()
        data["runs"].append("bad")
        data["landings"].append(None)
        self.assert_has_issue(data, "runs[2]", "必须为对象")
        self.assert_has_issue(data, "landings[1]", "必须为对象")

    def test_non_finite_and_non_numeric_values(self):
        data = valid_data()
        data["runs"][0]["r"] = float("nan")
        self.assert_has_issue(data, "runs[0].r", "有限实数")

        data = valid_data()
        data["runs"][0]["tread"] = float("inf")
        self.assert_has_issue(data, "runs[0].tread", "有限实数")

        data = valid_data()
        data["runs"][0]["lo"] = float("-inf")
        self.assert_has_issue(data, "runs[0].lo", "有限实数")

        data = valid_data()
        data["landings"][0]["span"] = "1260"
        self.assert_has_issue(data, "landings[0].span", "有限实数")

    def test_n_must_be_integer_at_least_two(self):
        for bad in (1, 0, -2, 2.5, 3.0, True, "3"):
            with self.subTest(n=bad):
                data = valid_data()
                data["runs"][0]["n"] = bad
                self.assert_has_issue(data, "runs[0].n", ">=2 的整数")

    def test_ids_must_be_nonempty_strings_and_unique(self):
        data = valid_data()
        data["runs"][0]["id"] = ""
        self.assert_has_issue(data, "runs[0].id", "非空")

        data = valid_data()
        data["runs"][0]["id"] = "   "
        self.assert_has_issue(data, "runs[0].id", "非空")

        data = valid_data()
        data["landings"][0]["id"] = 7
        self.assert_has_issue(data, "landings[0].id", "非空字符串")

        data = valid_data()
        data["runs"][1]["id"] = "a"
        self.assert_has_issue(data, "runs[1].id", "重复")

        data = valid_data()
        data["landings"][0]["id"] = "a"
        self.assert_has_issue(data, "landings[0].id", "重复")

        data = valid_data()
        del data["runs"][0]["id"]
        self.assert_has_issue(data, "runs[0]", "缺少字段 id")

    def test_non_positive_run_values(self):
        for field in ("r", "tread", "length", "min_clear"):
            for bad in (0, -1):
                with self.subTest(field=field, value=bad):
                    data = valid_data()
                    data["runs"][0][field] = bad
                    self.assert_has_issue(data, f"runs[0].{field}", "正数")

    def test_non_positive_landing_values(self):
        for field in ("span", "clear_min"):
            for bad in (0, -0.5):
                with self.subTest(field=field, value=bad):
                    data = valid_data()
                    data["landings"][0][field] = bad
                    self.assert_has_issue(data, f"landings[0].{field}", "正数")

        for field in ("left", "right"):
            with self.subTest(field=field, value=-0.01):
                data = valid_data()
                data["landings"][0][field] = -0.01
                self.assert_has_issue(data, f"landings[0].{field}", "非负数")

    def test_step_geometry_and_tolerance(self):
        data = valid_data()
        data["runs"][0]["length"] = 541
        self.assert_has_issue(
            data, "runs[0]", "(n-1)*tread=length"
        )

        data = valid_data()
        data["runs"][0]["length"] = 540.01
        self.assertEqual(audit_stair(data), [])

        data = valid_data()
        data["runs"][0]["length"] = 540.02
        self.assert_has_issue(
            data, "runs[0]", "(n-1)*tread=length"
        )

    def test_rise_geometry_and_tolerance(self):
        data = valid_data()
        data["runs"][0]["hi"] = 480.02
        data["runs"][1]["lo"] = 480.02
        data["runs"][1]["hi"] = 780.02
        self.assert_has_issue(data, "runs[0]", "n*r=hi-lo")

        data = valid_data()
        data["runs"][0]["hi"] = 480.01
        data["runs"][1]["lo"] = 480.01
        data["runs"][1]["hi"] = 780.01
        self.assertEqual(audit_stair(data), [])

    def test_adjacent_run_continuity_and_tolerance(self):
        data = valid_data()
        data["runs"][1]["lo"] = 480.02
        data["runs"][1]["hi"] = 780.02
        self.assert_has_issue(
            data, "runs[1].lo", "前跑", "runs[0].hi"
        )

        data = valid_data()
        data["runs"][1]["lo"] = 480.01
        data["runs"][1]["hi"] = 780.01
        self.assertEqual(audit_stair(data), [])

    def test_checks_structure_and_clearance(self):
        data = valid_data()
        data["runs"][0]["checks"] = []
        self.assert_has_issue(data, "runs[0].checks", "非空列表")

        data = valid_data()
        data["runs"][0]["checks"] = None
        self.assert_has_issue(data, "runs[0].checks", "非空列表")

        for bad_pair in ([0], [0, 2230, 1], "0,2230"):
            with self.subTest(pair=bad_pair):
                data = valid_data()
                data["runs"][0]["checks"] = [bad_pair]
                self.assert_has_issue(data, "runs[0].checks[0]", "两个标高")

        data = valid_data()
        data["runs"][0]["checks"] = [["0", 2230]]
        self.assert_has_issue(data, "runs[0].checks[0]", "有限实数")

        data = valid_data()
        data["runs"][0]["checks"] = [[0, float("inf")]]
        self.assert_has_issue(data, "runs[0].checks[0]", "有限实数")

        data = valid_data()
        data["runs"][0]["min_clear"] = 2231
        self.assert_has_issue(data, "runs[0].checks[0]", "净空不足")

        data = valid_data()
        data["runs"][1]["checks"] = [[480, 2680]]
        self.assertEqual(audit_stair(data), [])

        data = valid_data()
        data["runs"][1]["checks"] = [[480, 2679.99]]
        self.assert_has_issue(data, "runs[1].checks[0]", "净空不足")

    def test_landing_platform_clearance(self):
        data = valid_data()
        data["landings"][0]["clear_min"] = 1235.01
        self.assert_has_issue(data, "landings[0]", "平台净宽不足")

        data = valid_data()
        data["landings"][0]["clear_min"] = 1235
        self.assertEqual(audit_stair(data), [])

    def test_malformed_data_fails_without_exception(self):
        data = {
            "runs": [
                None,
                {
                    "n": "3",
                    "r": float("nan"),
                    "tread": 0,
                    "length": -1,
                    "lo": None,
                    "hi": float("inf"),
                    "min_clear": -5,
                    "checks": [[0], "x", [0, float("nan")]],
                },
            ],
            "landings": [
                42,
                {
                    "id": "",
                    "span": -1,
                    "left": -1,
                    "right": "x",
                    "clear_min": 0,
                },
            ],
        }
        issues = audit_stair(data)
        self.assertTrue(issues)
        for issue in issues:
            self.assertIsInstance(issue, str)
            self.assertTrue(issue)
        self.assert_has_issue(data, "runs[0]", "必须为对象")
        self.assert_has_issue(data, "runs[1]", "缺少字段 id")
        self.assert_has_issue(data, "runs[1].n", ">=2 的整数")
        self.assert_has_issue(data, "runs[1].checks[0]", "两个标高")
        self.assert_has_issue(data, "runs[1].checks[2]", "有限实数")
        self.assert_has_issue(data, "landings[0]", "必须为对象")
        self.assert_has_issue(data, "landings[1].right", "有限实数")


class StairCliTests(unittest.TestCase):
    def test_main_success_reads_utf8_sig_and_returns_zero(self):
        payload = json.dumps(valid_data(), ensure_ascii=False)
        out = io.StringIO()
        with patch("builtins.open", mock_open(read_data=payload)) as opened:
            with redirect_stdout(out):
                code = main(["input.json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue()), {"issues": []})
        opened.assert_called_once_with("input.json", "r", encoding="utf-8-sig")

    def test_main_invalid_data_returns_one(self):
        data = valid_data()
        data["runs"][0]["min_clear"] = 9999
        out = io.StringIO()
        with patch(
            "builtins.open",
            mock_open(read_data=json.dumps(data, ensure_ascii=False)),
        ):
            with redirect_stdout(out):
                code = main(["input.json"])
        self.assertEqual(code, 1)
        result = json.loads(out.getvalue())
        self.assertTrue(
            any("runs[0].checks[0]" in issue for issue in result["issues"])
        )

    def test_main_bad_json_returns_one_without_exception(self):
        out = io.StringIO()
        with patch("builtins.open", mock_open(read_data="{")):
            with redirect_stdout(out):
                code = main(["bad.json"])
        self.assertEqual(code, 1)
        result = json.loads(out.getvalue())
        self.assertEqual(list(result), ["issues"])
        self.assertTrue(result["issues"])
        self.assertIn("bad.json", result["issues"][0])

    def test_main_wrong_arguments_returns_one(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main([])
        self.assertEqual(code, 1)
        self.assertTrue(json.loads(out.getvalue())["issues"])


class Integration(unittest.TestCase):
    def test_guard_height_and_feet(self):
        data = valid_data()
        guard = dict(id="g", heights=[900, 950, 950], feet=[[270, 410]])
        data["protection"] = [guard]
        errors = audit_stair(data)
        self.assertTrue(any("扶手高度不一致" in e for e in errors))
        self.assertTrue(any("杆脚" in e for e in errors))
        guard.update(heights=[900, 900, 900], feet=[[270, 270]])
        self.assertEqual(audit_stair(data), [])
        guard.update(heights=[900, True], feet=[])
        self.assertEqual(len(audit_stair(data)), 2)

    def test_stair_scope(self):
        from scripts.native_audit import audit_sheet
        doc = {"sheet":"大样", "actual":[{"class":"TDbRectStair"}, {"class":"TDbSymbSection"}]}
        self.assertTrue(any("逐跑复核" in e for e in audit_sheet(doc)))
        self.assertFalse(any("逐跑复核" in e for e in audit_sheet(dict(doc, sheet="平面"))))
        doc["stair"] = valid_data()
        doc["stair"]["landings"][0].update(span=1350, left=165, right=0)
        self.assertTrue(any("平台净宽不足" in e for e in audit_sheet(doc)))
        doc["stair"]["landings"][0].update(left=125)
        self.assertFalse(any("平台净宽不足" in e for e in audit_sheet(doc)))


if __name__ == "__main__":
    unittest.main()
