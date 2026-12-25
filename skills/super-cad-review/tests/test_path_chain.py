# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from path_chain import verify


def _base_edge(src, dst, mode="walk"):
    return {
        "src": src,
        "dst": dst,
        "proof": "measured:%s->%s" % (src, dst),
        "mode": mode,
    }


def _walk(src, dst):
    return _base_edge(src, dst, "walk")


def _door(src, dst, name, direction="forward"):
    row = _base_edge(src, dst, "door")
    row["door"] = name
    row["direction"] = direction
    return row


def _stair(src, dst, registration):
    row = _base_edge(src, dst, "stair")
    row["registration"] = registration
    return row


class VerifyPathChainTests(unittest.TestCase):
    def test_two_reverse_doors_in_travel_order(self):
        edges = [
            _walk("A", "B"),
            _door("B", "C", "P", "reverse"),
            _stair("C", "D", "floor-registration:C->D"),
            _door("D", "E", "Q", "reverse"),
        ]

        result = verify("A", edges, {"E": "external-safety:E"})

        self.assertEqual(result, ["P", "Q"])

    def test_reverse_direction_door_is_accepted(self):
        edges = [
            _walk("A", "B"),
            _door("B", "C", "R", "reverse"),
            _walk("C", "D"),
        ]

        result = verify("A", edges, {"D": "external-safety:D"})

        self.assertEqual(result, ["R"])

    def test_path_without_doors_returns_empty_list(self):
        edges = [
            _walk("A", "B"),
            _stair("B", "C", "floor-registration:B->C"),
            _walk("C", "D"),
        ]

        result = verify("A", edges, {"D": "external-safety:D"})

        self.assertEqual(result, [])

    def test_missing_proof_raises_value_error(self):
        missing_proof = _walk("A", "B")
        del missing_proof["proof"]
        empty_proof = _walk("A", "B")
        empty_proof["proof"] = ""

        for label, row in (("missing", missing_proof), ("empty", empty_proof)):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    verify("A", [row], {"B": "external-safety:B"})

    def test_missing_stair_registration_raises_value_error(self):
        missing_registration = _stair("B", "C", "placeholder")
        del missing_registration["registration"]
        empty_registration = _stair("B", "C", "")

        for label, stair in (
            ("missing", missing_registration),
            ("empty", empty_registration),
        ):
            with self.subTest(label=label):
                edges = [_walk("A", "B"), stair]
                with self.assertRaises(ValueError):
                    verify("A", edges, {"C": "external-safety:C"})

    def test_missing_or_invalid_door_evidence_raises_value_error(self):
        missing_door = _door("A", "B", "P")
        del missing_door["door"]
        empty_door = _door("A", "B", "")
        missing_direction = _door("A", "B", "P")
        del missing_direction["direction"]
        empty_direction = _door("A", "B", "P", "")
        invalid_direction = _door("A", "B", "P", "sideways")

        cases = (
            ("missing door", missing_door),
            ("empty door", empty_door),
            ("missing direction", missing_direction),
            ("empty direction", empty_direction),
            ("invalid direction", invalid_direction),
        )
        for label, row in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    verify("A", [row], {"B": "external-safety:B"})

    def test_missing_or_invalid_mode_raises_value_error(self):
        unknown_mode = _walk("A", "B")
        unknown_mode["mode"] = "lift"
        missing_mode = _walk("A", "B")
        del missing_mode["mode"]
        empty_mode = _walk("A", "B")
        empty_mode["mode"] = ""

        for label, row in (
            ("unknown", unknown_mode),
            ("missing", missing_mode),
            ("empty", empty_mode),
        ):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    verify("A", [row], {"B": "external-safety:B"})

    def test_duplicate_door_raises_value_error(self):
        edges = [
            _door("A", "B", "S", "forward"),
            _walk("B", "C"),
            _door("C", "D", "S", "forward"),
        ]

        with self.assertRaises(ValueError):
            verify("A", edges, {"D": "external-safety:D"})

    def test_skipped_segment_raises_value_error(self):
        edges = [
            _walk("A", "B"),
            _walk("C", "D"),
        ]

        with self.assertRaises(ValueError):
            verify("A", edges, {"D": "external-safety:D"})

    def test_disconnected_start_raises_value_error(self):
        with self.assertRaises(ValueError):
            verify("A", [_walk("B", "C")], {"C": "external-safety:C"})

    def test_empty_edges_raises_value_error(self):
        with self.assertRaises(ValueError):
            verify("A", [], {"A": "external-safety:A"})

    def test_unsafe_endpoint_raises_value_error(self):
        edges = [_walk("A", "B"), _walk("B", "C")]

        for label, safe in (
            ("endpoint absent", {"B": "external-safety:B"}),
            ("safe map empty", {}),
        ):
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    verify("A", edges, safe)

    def test_fake_endpoint_with_empty_evidence_raises_value_error(self):
        edges = [_walk("A", "B"), _walk("B", "C")]

        with self.assertRaises(ValueError):
            verify("A", edges, {"C": ""})

    def test_cycle_raises_value_error(self):
        edges = [
            _walk("A", "B"),
            _walk("B", "C"),
            _walk("C", "B"),
            _walk("B", "D"),
        ]

        with self.assertRaises(ValueError):
            verify("A", edges, {"D": "external-safety:D"})


if __name__ == "__main__":
    unittest.main()
