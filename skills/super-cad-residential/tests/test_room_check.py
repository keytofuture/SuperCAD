# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import copy
import unittest

from room_check import audit_rooms
from native_audit import audit_sheet, template


def make_case():
    plan = {
        "R1": {"doors": ["D1", "D2"], "windows": ["W1"], "fixtures": ["F1", "F2"]},
        "R2": {"doors": ["D2", "D3"], "windows": ["W2"], "fixtures": ["F3"]},
    }
    observed = {
        "R2": {"doors": ["D3", "D2"], "windows": ["W2"], "fixtures": ["F3"], "shot": "05-b.png", "sample": "S2.png"},
        "R1": {"doors": ["D2", "D1"], "windows": ["W1"], "fixtures": ["F2", "F1"], "shot": "05-a.png", "sample": "S1.png"},
    }
    return plan, observed


class AuditRoomsTests(unittest.TestCase):
    def test_sheet_checks_room_scope(self):
        model = template('平面')
        self.assertIn('逐间清单缺少设计依据或重开记录', audit_sheet(model))
        plan, observed = make_case()
        model['rooms'].update(plan=plan, observed=observed)
        self.assertFalse(any('逐间' in s or 'R1 ' in s for s in audit_sheet(model)))
        observed['R1']['windows'].clear()
        self.assertIn('R1 windows 遗漏 W1', audit_sheet(model))

    def assertRejected(self, plan, observed):
        errors = audit_rooms(plan, observed)
        self.assertIsInstance(errors, list)
        self.assertTrue(errors)
        self.assertTrue(all(isinstance(item, str) for item in errors))

    def test_legal_unordered_shared_door_passes(self):
        plan, observed = make_case()
        self.assertEqual(audit_rooms(plan, observed), [])

    def test_duplicate_in_same_group_rejected(self):
        plan, observed = make_case()
        observed["R1"]["doors"].append("D1")
        self.assertRejected(plan, observed)

    def test_missing_or_extra_room_rejected(self):
        plan, observed = make_case()
        missing = copy.deepcopy(observed)
        del missing["R2"]
        self.assertRejected(plan, missing)
        extra = copy.deepcopy(observed)
        extra["R3"] = {"doors": [], "windows": [], "fixtures": [], "shot": "05-c.png", "sample": "S3.png"}
        self.assertRejected(plan, extra)

    def test_door_as_window_rejected(self):
        plan, observed = make_case()
        observed["R1"]["doors"].remove("D1")
        observed["R1"]["windows"].append("D1")
        self.assertRejected(plan, observed)

    def test_fixture_moved_to_another_room_rejected(self):
        plan, observed = make_case()
        observed["R1"]["fixtures"].remove("F1")
        observed["R2"]["fixtures"].append("F1")
        self.assertRejected(plan, observed)

    def test_missing_or_blank_markers_rejected(self):
        plan, observed = make_case()
        for key in ("shot", "sample"):
            missing = copy.deepcopy(observed)
            del missing["R1"][key]
            self.assertRejected(plan, missing)
            blank = copy.deepcopy(observed)
            blank["R2"][key] = ""
            self.assertRejected(plan, blank)


    def test_incomplete_scope_or_malformed_entries_rejected(self):
        self.assertRejected({}, {})
        for key, bad in [('doors', 'D1'), ('doors', ['D1', '  ']), ('windows', [[]])]:
            plan, observed = make_case()
            observed['R1'][key] = bad
            self.assertRejected(plan, observed)


if __name__ == "__main__":
    unittest.main()
