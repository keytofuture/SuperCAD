# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Synthetic unit tests for plan_objects.inspect_plan."""

import unittest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from plan_objects import inspect_plan, inspect_core


def make_row(obj_id, cls, props=None, proxy=False):
    return {
        "id": obj_id,
        "class": cls,
        "props": {} if props is None else props,
        "proxy": proxy,
    }


def wall(obj_id, left, right, proxy=False):
    return make_row(
        obj_id,
        "TDbWall",
        {"LeftWidth": left, "RightWidth": right},
        proxy,
    )


def component(obj_id, cls, proxy=False):
    return make_row(obj_id, cls, proxy=proxy)


class InspectPlanTests(unittest.TestCase):
    def test_valid_plan_accepts_eccentric_standard_walls_and_multiple_targets(self):
        rows = [
            wall("w1", 40, 60),
            wall("w2", 70, 130),
            component("p1", "TDbDemoStair"),
            component("p2", "TDbDemoStair"),
            component("p3", "TDbDemoLift"),
        ]
        expected = {
            "p1": ["TDbDemoStair"],
            "p2": ["TDbDemoStair"],
            "p3": ["TDbDemoLift"],
        }

        self.assertEqual([], inspect_plan(rows, expected, {}))

    def test_missing_component_is_reported(self):
        rows = [
            wall("w1", 50, 50),
            component("p1", "TDbDemoStair"),
        ]
        expected = {
            "p1": ["TDbDemoStair"],
            "p2": ["TDbDemoLift"],
        }

        self.assertTrue(inspect_plan(rows, expected, {}))

    def test_door_opening_or_plain_block_is_rejected(self):
        expected = {"p1": ["TDbDemoStair"]}

        for cls in ("TDbDoorOpening", "TDbBlock"):
            with self.subTest(cls=cls):
                rows = [wall("w1", 50, 50), component("p1", cls)]
                self.assertTrue(inspect_plan(rows, expected, {}))

    def test_proxy_object_is_rejected(self):
        expected = {"p1": ["TDbDemoStair"]}
        cases = {
            "component": [
                wall("w1", 50, 50),
                component("p1", "TDbDemoStair", proxy=True),
            ],
            "wall": [
                wall("w1", 50, 50, proxy=True),
                component("p1", "TDbDemoStair"),
            ],
        }

        for label, rows in cases.items():
            with self.subTest(label=label):
                self.assertTrue(inspect_plan(rows, expected, {}))

    def test_duplicate_id_is_reported(self):
        rows = [
            wall("w1", 50, 50),
            wall("w1", 80, 120),
            component("p1", "TDbDemoStair"),
        ]
        expected = {"p1": ["TDbDemoStair"]}

        self.assertTrue(inspect_plan(rows, expected, {}))

    def test_nonstandard_wall_thickness_without_exception_is_reported(self):
        rows = [
            wall("w1", 60, 90),
            component("p1", "TDbDemoStair"),
        ]
        expected = {"p1": ["TDbDemoStair"]}

        self.assertTrue(inspect_plan(rows, expected, {}))

    def test_nonstandard_wall_with_valid_exception_is_allowed(self):
        rows = [
            wall("w1", 60, 90),
            component("p1", "TDbDemoStair"),
        ]
        expected = {"p1": ["TDbDemoStair"]}

        for basis in ("图示", "结构", "委托"):
            with self.subTest(basis=basis):
                exceptions = {
                    "w1": {
                        "width": 150,
                        "basis": basis,
                        "evidence": "设计变更单S-01",
                    }
                }
                self.assertEqual([], inspect_plan(rows, expected, exceptions))

    def test_invalid_wall_exception_is_rejected(self):
        rows = [
            wall("w1", 60, 90),
            component("p1", "TDbDemoStair"),
        ]
        expected = {"p1": ["TDbDemoStair"]}
        cases = {
            "missing width": {"basis": "结构", "evidence": "设计变更单S-01"},
            "empty evidence": {"width": 150, "basis": "结构", "evidence": ""},
            "width mismatch": {
                "width": 160,
                "basis": "结构",
                "evidence": "设计变更单S-01",
            },
        }

        for label, entry in cases.items():
            with self.subTest(label=label):
                self.assertTrue(inspect_plan(rows, expected, {"w1": entry}))


class CoreTests(unittest.TestCase):
    def test_bare_door_and_graphics_are_insufficient(self):
        rows = [component('S', 'AcDbPolyline'), component('D', 'TDbOpening')]
        coverage = {'楼梯': ['S'], '电梯': ['D']}
        self.assertEqual(2, len(inspect_core(rows, coverage, {})))

    def test_generated_lift_requires_parts_and_provenance(self):
        rows = [component('S', 'TDbRectStair'), component('D', 'TDbOpening'), wall('W',100,100)]
        for name in ('cab', 'wt'):
            rows.append(dict(component(name, 'AcDbLine'), layer='A-楼梯'))
        coverage = {'楼梯': ['S'], '电梯': ['D']}
        record = dict(command='TElevator', trace='lift.log', door3d='$TCHSYS$LDOOR3D',
                      host='W', cab=['cab'], weight=['wt'])
        self.assertFalse(inspect_core(rows, coverage, {'D':record}))
        for update in (dict(weight=['cab']), dict(trace=''), dict(door3d='$TCHSYS$DOOR3D')):
            self.assertTrue(inspect_core(rows, coverage, {'D':dict(record, **update)}))


if __name__ == "__main__":
    unittest.main()

