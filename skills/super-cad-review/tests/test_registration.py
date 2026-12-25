# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from registration import align, project


class RegistrationTests(unittest.TestCase):
    def test_90_degree_rotation_and_projection(self):
        source = {"a": (0.0, 0.0), "b": (2.0, 0.0), "c": (0.0, 1.0)}
        target = {"a": (5.0, -1.0), "b": (5.0, 1.0), "c": (4.0, -1.0)}
        result = align(source, target, 1e-6)
        self.assertIsInstance(result["inliers"], list)
        self.assertCountEqual(result["inliers"], ["a", "b", "c"])
        self.assertLessEqual(result["rms"], 1e-6)
        x, y = project(result, (1.0, 3.0))
        self.assertAlmostEqual(x, 2.0, places=6)
        self.assertAlmostEqual(y, 0.0, places=6)

    def test_ignores_one_far_outlier(self):
        source = {
            "a": (0.0, 0.0),
            "b": (1.0, 0.0),
            "c": (0.0, 1.0),
            "d": (2.0, 2.0),
        }
        target = {
            "a": (3.0, 4.0),
            "b": (4.0, 4.0),
            "c": (3.0, 5.0),
            "d": (100.0, -50.0),
        }
        result = align(source, target, 1e-6)
        self.assertCountEqual(result["inliers"], ["a", "b", "c"])
        self.assertLessEqual(result["rms"], 1e-6)

    def test_ignores_unshared_labels(self):
        source = {
            "a": (0.0, 0.0),
            "b": (1.0, 0.0),
            "c": (0.0, 1.0),
            "x": (9.0, 9.0),
        }
        target = {
            "a": (2.0, 3.0),
            "b": (3.0, 3.0),
            "c": (2.0, 4.0),
            "y": (50.0, 50.0),
        }
        result = align(source, target, 1e-6)
        self.assertCountEqual(result["inliers"], ["a", "b", "c"])
        self.assertLessEqual(result["rms"], 1e-6)
        x, y = project(result, (4.0, 5.0))
        self.assertAlmostEqual(x, 6.0, places=6)
        self.assertAlmostEqual(y, 8.0, places=6)

    def test_wrong_layer_has_no_solution(self):
        source = {
            "a": (0.0, 0.0),
            "b": (2.0, 0.0),
            "c": (2.0, 2.0),
            "d": (0.0, 2.0),
        }
        target = {
            "a": (0.0, 0.0),
            "b": (4.0, 0.0),
            "c": (4.0, 4.0),
            "d": (0.0, 4.0),
        }
        with self.assertRaises(ValueError):
            align(source, target, 1e-3)

    def test_rejects_missing_collinear_and_invalid_inputs(self):
        source = {"a": (0.0, 0.0), "b": (1.0, 0.0), "c": (0.0, 1.0)}
        target = {"a": (2.0, 3.0), "b": (3.0, 3.0), "c": (2.0, 4.0)}
        cases = [
            (
                "no shared labels",
                source,
                {"x": (0.0, 0.0), "y": (1.0, 0.0), "z": (0.0, 1.0)},
                1e-6,
            ),
            (
                "too few shared labels",
                source,
                {"a": (2.0, 3.0), "b": (3.0, 3.0), "z": (2.0, 4.0)},
                1e-6,
            ),
            (
                "collinear anchors",
                {"a": (0.0, 0.0), "b": (1.0, 0.0), "c": (2.0, 0.0)},
                {"a": (2.0, 3.0), "b": (3.0, 3.0), "c": (4.0, 3.0)},
                1e-6,
            ),
            ("negative tolerance", source, target, -1e-6),
            ("non-finite tolerance", source, target, float("nan")),
            (
                "non-finite coordinate",
                {"a": (0.0, 0.0), "b": (1.0, 0.0), "c": (float("inf"), 1.0)},
                target,
                1e-6,
            ),
        ]
        for name, src, dst, tolerance in cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError):
                    align(src, dst, tolerance)

    def test_rejects_mirrored_four_points(self):
        source = {
            "a": (0.0, 0.0),
            "b": (2.0, 0.0),
            "c": (0.0, 1.0),
            "d": (1.0, 3.0),
        }
        target = {
            "a": (0.0, 0.0),
            "b": (2.0, 0.0),
            "c": (0.0, -1.0),
            "d": (1.0, -3.0),
        }
        with self.assertRaises(ValueError):
            align(source, target, 1e-6)


if __name__ == "__main__":
    unittest.main()
