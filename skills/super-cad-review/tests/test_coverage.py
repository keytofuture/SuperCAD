# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import json
import os
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_coverage as cc

SCRIPT = os.path.abspath(cc.__file__)


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.inv_path = os.path.join(self.tmp.name, "inventory.json")
        self.fin_path = os.path.join(self.tmp.name, "findings.json")

    def write(self, path, payload, bom=False, raw=None):
        if raw is None:
            raw = json.dumps(payload)
        data = raw.encode("utf-8") if isinstance(raw, str) else raw
        if bom:
            data = b"\xef\xbb\xbf" + data
        with open(path, "wb") as handle:
            handle.write(data)

    def write_pair(self, inventory, findings, bom=False):
        self.write(self.inv_path, inventory, bom=bom)
        self.write(self.fin_path, findings, bom=bom)

    def run_check(self, inventory, findings, bom=False):
        self.write_pair(inventory, findings, bom=bom)
        return cc.check_coverage(self.inv_path, self.fin_path)

    def base(self):
        inventory = [
            {"id": "A1", "checks": ["C1", "C2"]},
            {"id": "B2", "checks": ["C3"]},
        ]
        findings = [
            {"id": "A1", "check": "C1", "state": "R", "evidence": "E1", "rule": "R1"},
            {"id": "A1", "check": "C2", "state": "Y", "evidence": "E2",
             "missing": "M1", "next": "N1"},
            {"id": "B2", "check": "C3", "state": "P", "evidence": "E3", "rule": "R2"},
        ]
        return inventory, findings

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", SCRIPT, *args],
            capture_output=True, text=True, encoding="utf-8",
        )

    def assert_ok(self, result):
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["errors"], [])

    def assert_error(self, result, location, fragment=None):
        matches = [e for e in result["errors"] if e["location"] == location]
        self.assertTrue(matches, "no error at %r in %r" % (location, result["errors"]))
        if fragment is not None:
            self.assertTrue(any(fragment in e["message"] for e in matches), matches)

    def test_complete_inventory_passes(self):
        result = self.run_check(*self.base())
        self.assert_ok(result)
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["extra"], [])
        self.assertEqual(result["duplicates"], [])
        self.assertEqual(result["unreviewed"], [])
        stats = result["stats"]
        self.assertEqual(stats["inventory_rows"], 2)
        self.assertEqual(stats["inventory_pairs"], 3)
        self.assertEqual(stats["finding_rows"], 3)
        self.assertEqual(stats["finding_pairs"], 3)
        self.assertEqual(stats["covered"], 3)
        for key in ("missing", "extra", "duplicates", "unreviewed", "errors"):
            self.assertEqual(stats[key], 0)

    def test_all_reviewed_states_pass(self):
        inventory = [{"id": "A1", "checks": ["C1", "C2", "C3", "C4"]}]
        findings = [
            {"id": "A1", "check": "C1", "state": "R", "evidence": "E1", "rule": "R1"},
            {"id": "A1", "check": "C2", "state": "Y", "evidence": "E2",
             "missing": "M1", "next": "N1"},
            {"id": "A1", "check": "C3", "state": "P", "evidence": "E3", "rule": "R2"},
            {"id": "A1", "check": "C4", "state": "N", "evidence": "E4"},
        ]
        result = self.run_check(inventory, findings)
        self.assert_ok(result)
        self.assertEqual(result["stats"]["covered"], 4)

    def test_u_state_is_unreviewed_gap(self):
        inventory, findings = self.base()
        findings[1] = {"id": "A1", "check": "C2", "state": "U", "evidence": "E2"}
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assertEqual(result["unreviewed"], [{"id": "A1", "check": "C2"}])
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["covered"], 2)
        self.assertEqual(result["stats"]["unreviewed"], 1)

    def test_missing_finding_reported(self):
        inventory, findings = self.base()
        findings.pop(2)
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assertEqual(result["missing"], [{"id": "B2", "check": "C3"}])
        self.assertEqual(result["extra"], [])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["missing"], 1)
        self.assertEqual(result["stats"]["covered"], 2)

    def test_extra_finding_reported(self):
        inventory, findings = self.base()
        findings.append({"id": "B2", "check": "C9", "state": "N", "evidence": "E9"})
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assertEqual(result["extra"], [{"id": "B2", "check": "C9"}])
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["stats"]["covered"], 3)
        self.assertEqual(result["stats"]["extra"], 1)

    def test_duplicate_finding_reported(self):
        inventory, findings = self.base()
        findings.append(dict(findings[0]))
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assertEqual(result["duplicates"], [{
            "id": "A1", "check": "C1",
            "locations": [self.fin_path + "[0]", self.fin_path + "[3]"],
        }])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["duplicates"], 1)
        self.assertEqual(result["stats"]["finding_pairs"], 3)
        self.assertEqual(result["stats"]["covered"], 3)

    def test_duplicate_finding_group_lists_all_locations(self):
        inventory, findings = self.base()
        findings.extend([dict(findings[0]), dict(findings[0])])
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["duplicates"]), 1)
        self.assertEqual(result["duplicates"][0]["locations"], [
            self.fin_path + "[0]", self.fin_path + "[3]", self.fin_path + "[4]",
        ])

    def test_inventory_duplicate_id_reported(self):
        inventory = [{"id": "A1", "checks": ["C1"]}, {"id": "A1", "checks": ["C2"]}]
        findings = [
            {"id": "A1", "check": "C1", "state": "N", "evidence": "E1"},
            {"id": "A1", "check": "C2", "state": "N", "evidence": "E2"},
        ]
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path + "[1].id", "duplicate id")
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["extra"], [])
        self.assertEqual(result["stats"]["inventory_pairs"], 2)
        self.assertEqual(result["stats"]["covered"], 2)

    def test_inventory_duplicate_check_reported(self):
        inventory = [{"id": "A1", "checks": ["C1", "C1"]}]
        findings = [{"id": "A1", "check": "C1", "state": "N", "evidence": "E1"}]
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path + "[0].checks[1]", "duplicate check")
        self.assertEqual(result["stats"]["inventory_pairs"], 1)
        self.assertEqual(result["stats"]["covered"], 1)

    def test_empty_arrays_invalid(self):
        result = self.run_check([], [])
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path, "must not be empty")
        self.assert_error(result, self.fin_path, "must not be empty")
        self.assertEqual(result["stats"]["errors"], 2)

        result = self.run_check(*self.base())
        self.assert_ok(result)

    def test_top_level_must_be_array(self):
        result = self.run_check({"id": "A1"}, {})
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path, "top-level value must be an array")
        self.assert_error(result, self.fin_path, "top-level value must be an array")
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["extra"], [])

    def test_non_object_rows_rejected(self):
        inventory = [{"id": "A1", "checks": ["C1"]}, "bad"]
        findings = [{"id": "A1", "check": "C1", "state": "N", "evidence": "E1"}]
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path + "[1]", "row must be an object")
        self.assertEqual(result["stats"]["covered"], 1)

        inventory = [{"id": "A1", "checks": ["C1"]}]
        findings = [{"id": "A1", "check": "C1", "state": "N", "evidence": "E1"}, ["x"]]
        result = self.run_check(inventory, findings)
        self.assertFalse(result["ok"])
        self.assert_error(result, self.fin_path + "[1]", "row must be an object")
        self.assertEqual(result["stats"]["covered"], 1)

    def test_inventory_field_validation(self):
        cases = [
            ({"checks": ["C1"]}, ".id", "missing required key"),
            ({"id": "", "checks": ["C1"]}, ".id", "non-empty string"),
            ({"id": "   ", "checks": ["C1"]}, ".id", "non-empty string"),
            ({"id": 5, "checks": ["C1"]}, ".id", "non-empty string"),
            ({"id": "A1"}, ".checks", "missing required key"),
            ({"id": "A1", "checks": []}, ".checks", "must not be empty"),
            ({"id": "A1", "checks": "C1"}, ".checks", "must be an array"),
            ({"id": "A1", "checks": ["C1", ""]}, ".checks[1]", "non-empty string"),
            ({"id": "A1", "checks": ["C1", 7]}, ".checks[1]", "non-empty string"),
            ({"id": "A1", "checks": ["C1"], "note": "X"}, ".note", "unexpected key"),
        ]
        findings = [{"id": "A1", "check": "C1", "state": "N", "evidence": "E1"}]
        for row, suffix, fragment in cases:
            with self.subTest(row=row):
                result = self.run_check([row], findings)
                self.assertFalse(result["ok"])
                self.assert_error(result, self.inv_path + "[0]" + suffix, fragment)

    def test_findings_field_validation(self):
        inventory = [{"id": "A1", "checks": ["C1"]}]
        valid = {"id": "A1", "check": "C1", "state": "N", "evidence": "E1"}
        cases = [
            ({k: v for k, v in valid.items() if k != "id"}, ".id", "missing required key"),
            (dict(valid, id=""), ".id", "non-empty string"),
            ({k: v for k, v in valid.items() if k != "check"}, ".check", "missing required key"),
            (dict(valid, check=7), ".check", "non-empty string"),
            ({k: v for k, v in valid.items() if k != "state"}, ".state", "missing required key"),
            (dict(valid, state="INVALID"), ".state", "must be one of"),
            (dict(valid, state="r"), ".state", "must be one of"),
            (dict(valid, state=None), ".state", "must be one of"),
            ({k: v for k, v in valid.items() if k != "evidence"}, ".evidence",
             "missing required key"),
            (dict(valid, evidence=""), ".evidence", "non-empty string"),
            (dict(valid, evidence="  "), ".evidence", "non-empty string"),
            (dict(valid, evidence=5), ".evidence", "non-empty string"),
            (dict(valid, foo="X"), ".foo", "unexpected key"),
            ({"id": "A1", "check": "C1", "state": "R", "evidence": "E1"},
             ".rule", "missing required key for state R"),
            ({"id": "A1", "check": "C1", "state": "R", "evidence": "E1", "rule": ""},
             ".rule", "non-empty string"),
            ({"id": "A1", "check": "C1", "state": "P", "evidence": "E1", "rule": 5},
             ".rule", "non-empty string"),
            ({"id": "A1", "check": "C1", "state": "Y", "evidence": "E1", "next": "N1"},
             ".missing", "missing required key for state Y"),
            ({"id": "A1", "check": "C1", "state": "Y", "evidence": "E1", "missing": "M1"},
             ".next", "missing required key for state Y"),
            ({"id": "A1", "check": "C1", "state": "Y", "evidence": "E1",
              "missing": "M1", "next": ""}, ".next", "non-empty string"),
            (dict(valid, rule="R1"), ".rule", "not allowed for state N"),
            ({"id": "A1", "check": "C1", "state": "U", "evidence": "E1", "rule": "R1"},
             ".rule", "not allowed for state U"),
            ({"id": "A1", "check": "C1", "state": "U", "evidence": "E1", "missing": "M1"},
             ".missing", "not allowed for state U"),
            ({"id": "A1", "check": "C1", "state": "R", "evidence": "E1",
              "rule": "R1", "missing": "M1"}, ".missing", "not allowed for state R"),
            ({"id": "A1", "check": "C1", "state": "Y", "evidence": "E1",
              "missing": "M1", "next": "N1", "rule": "R1"}, ".rule",
             "not allowed for state Y"),
        ]
        for row, suffix, fragment in cases:
            with self.subTest(row=row):
                result = self.run_check(inventory, [row])
                self.assertFalse(result["ok"])
                self.assert_error(result, self.fin_path + "[0]" + suffix, fragment)
                self.assertEqual(result["missing"], [{"id": "A1", "check": "C1"}])
                self.assertEqual(result["unreviewed"], [])

    def test_bom_accepted(self):
        result = self.run_check(*self.base(), bom=True)
        self.assert_ok(result)

    def test_invalid_json_reported(self):
        inventory, findings = self.base()
        for broken in (self.inv_path, self.fin_path):
            with self.subTest(path=broken):
                self.write(self.inv_path, inventory)
                self.write(self.fin_path, findings)
                self.write(broken, None, raw="{")
                result = cc.check_coverage(self.inv_path, self.fin_path)
                self.assertFalse(result["ok"])
                self.assert_error(result, broken, "invalid JSON at line")
                self.assertEqual(result["missing"], [])
                self.assertEqual(result["extra"], [])

    def test_duplicate_json_keys_rejected(self):
        self.write(self.inv_path, None, raw='[{"id":"A1","id":"A2","checks":["C1"]}]')
        self.write(self.fin_path, self.base()[1])
        result = cc.check_coverage(self.inv_path, self.fin_path)
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path, "duplicate object key")

    def test_non_finite_json_rejected(self):
        self.write(self.inv_path, None, raw='[{"id":"A1","checks":[NaN]}]')
        self.write(self.fin_path, self.base()[1])
        result = cc.check_coverage(self.inv_path, self.fin_path)
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path, "invalid JSON constant NaN")

    def test_invalid_utf8_rejected(self):
        self.write(self.inv_path, None, raw=b"\xff\xfe\x00")
        self.write(self.fin_path, self.base()[1])
        result = cc.check_coverage(self.inv_path, self.fin_path)
        self.assertFalse(result["ok"])
        self.assert_error(result, self.inv_path, "invalid UTF-8")

    def test_missing_file_reported(self):
        missing = os.path.join(self.tmp.name, "absent.json")
        self.write(self.fin_path, self.base()[1])
        result = cc.check_coverage(missing, self.fin_path)
        self.assertFalse(result["ok"])
        self.assert_error(result, missing, "cannot read file")
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["extra"], [])

    def test_cli_success(self):
        self.write_pair(*self.base())
        proc = self.cli(self.inv_path, self.fin_path)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["stats"]["covered"], 3)
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["unreviewed"], [])

    def test_cli_bom_success(self):
        self.write_pair(*self.base(), bom=True)
        proc = self.cli(self.inv_path, self.fin_path)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["ok"])

    def test_cli_failures_are_nonzero(self):
        inventory, findings = self.base()
        cases = []
        missing = [dict(f) for f in findings[:-1]]
        cases.append(("missing", missing, "missing"))
        unreviewed = [dict(f) for f in findings]
        unreviewed[0] = {"id": "A1", "check": "C1", "state": "U", "evidence": "E1"}
        cases.append(("unreviewed", unreviewed, "unreviewed"))
        extra = [dict(f) for f in findings]
        extra.append({"id": "B2", "check": "C9", "state": "N", "evidence": "E9"})
        cases.append(("extra", extra, "extra"))
        duplicate = [dict(f) for f in findings]
        duplicate.append(dict(findings[0]))
        cases.append(("duplicates", duplicate, "duplicates"))
        invalid = [dict(f) for f in findings]
        invalid[0] = {"id": "A1", "check": "C1", "state": "Z", "evidence": "E1"}
        cases.append(("errors", invalid, "errors"))
        for key, broken, expected_key in cases:
            with self.subTest(case=key):
                self.write_pair(inventory, broken)
                proc = self.cli(self.inv_path, self.fin_path)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertFalse(report["ok"])
                self.assertGreater(report["stats"][expected_key], 0)
                self.assertGreaterEqual(report["stats"]["errors"] + report["stats"][expected_key], 1)

    def test_cli_usage_error(self):
        proc = self.cli(self.inv_path)
        self.assertEqual(proc.returncode, 2)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertEqual(report["errors"][0]["location"], "cli")
        self.assertIn("usage", report["errors"][0]["message"])

    def test_cli_missing_files(self):
        absent_a = os.path.join(self.tmp.name, "absent_a.json")
        absent_b = os.path.join(self.tmp.name, "absent_b.json")
        proc = self.cli(absent_a, absent_b)
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        locations = [e["location"] for e in report["errors"]]
        self.assertEqual(locations, [absent_a, absent_b])


if __name__ == "__main__":
    unittest.main()
