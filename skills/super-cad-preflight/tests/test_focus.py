# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Focused tests for optional display/boxes columns in verify_views.read_views."""
import base64
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import verify_views

BASE_HEADERS = list(verify_views.REQUIRED) + list(verify_views.FIELDS)
NEW_HEADERS = BASE_HEADERS + ["display", "boxes"]


class FocusViewsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def png(self, name, size=(8, 6)):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with Image.new("RGBA", size, (255, 255, 255, 255)) as im:
            im.putpixel((0, 0), (255, 0, 0, 255))
            if size[0] > 1:
                im.putpixel((size[0] - 1, size[1] - 1), (0, 0, 255, 255))
            im.save(path, format="PNG")
        return path

    def manifest(self, headers, rows, name="views.csv"):
        path = (self.root / name).resolve()
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for row in rows:
                writer.writerow([row.get(h, "") for h in headers])
        return path

    def row(self, id_, stage, png, **extra):
        data = dict(id=id_, stage=stage, cx="10", cy="10",
                    width="20", height="20", png=png)
        data.update(extra)
        return data

    def read(self, headers, rows, name="views.csv"):
        return verify_views.read_views(self.manifest(headers, rows, name))

    # Backward compatibility -------------------------------------------------
    def test_legacy_ac_manifest_keeps_structure(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", zone="客厅", text="文字A",
                     risk="0", large="1", note="备注"),
            self.row("P001", "C", "c.png"),
        ]
        groups, stages = self.read(BASE_HEADERS, rows)
        self.assertEqual(stages, "AC")
        self.assertEqual(len(groups), 1)
        g = groups[0]
        self.assertEqual(set(g), {"id", "view", "size", "files",
                                  "zone", "text", "risk", "large", "note"})
        self.assertNotIn("display", g)
        self.assertNotIn("boxes", g)
        self.assertEqual(g["view"], [10.0, 10.0, 20.0, 20.0])
        self.assertEqual(g["size"], (8, 6))
        self.assertEqual(g["files"], {"A": (self.root / "a.png").resolve(),
                                      "C": (self.root / "c.png").resolve()})

    def test_legacy_abc_manifest_keeps_structure(self):
        for stage in "abc":
            self.png(stage + ".png")
        rows = [self.row("Q001", "A", "a.png"),
                self.row("Q001", "B", "b.png"),
                self.row("Q001", "C", "c.png")]
        groups, stages = self.read(BASE_HEADERS, rows)
        self.assertEqual(stages, "ABC")
        self.assertEqual(set(groups[0]), {"id", "view", "size", "files"})
        self.assertEqual(set(groups[0]["files"]), {"A", "B", "C"})

    def test_empty_optional_columns_keep_legacy_structure(self):
        self.png("a.png")
        self.png("c.png")
        rows = [self.row("P001", "A", "a.png", display="", boxes=""),
                self.row("P001", "C", "c.png", display="", boxes="")]
        groups, stages = self.read(NEW_HEADERS, rows)
        self.assertEqual(stages, "AC")
        self.assertEqual(set(groups[0]), {"id", "view", "size", "files"})
        self.assertNotIn("display", groups[0])
        self.assertNotIn("boxes", groups[0])

    # Positive cases ---------------------------------------------------------
    def test_display_modes_and_boxes_by_stage(self):
        self.png("a.png")
        self.png("c.png")
        for mode in ("pair", "single", "hold"):
            with self.subTest(mode=mode):
                rows = [
                    self.row("P001", "A", "a.png", display=mode,
                             boxes=json.dumps([[0, 0, 8, 6]])),
                    self.row("P001", "C", "c.png",
                             boxes=json.dumps([[1, 2, 3, 4], [0, 0, 1, 1]])),
                ]
                groups, stages = self.read(NEW_HEADERS, rows, name=mode + ".csv")
                self.assertEqual(stages, "AC")
                g = groups[0]
                self.assertEqual(g["display"], mode)
                self.assertEqual(g["boxes"], {"A": [[0, 0, 8, 6]],
                                              "C": [[1, 2, 3, 4], [0, 0, 1, 1]]})

    def test_display_on_single_row_and_boxes_default_pair(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", boxes=json.dumps([[0, 0, 8, 6]])),
            self.row("P001", "C", "c.png", display="single",
                     boxes=json.dumps([[1, 1, 2, 2]])),
        ]
        groups, _ = self.read(NEW_HEADERS, rows)
        g = groups[0]
        self.assertEqual(g["display"], "single")
        self.assertEqual(g["boxes"], {"A": [[0, 0, 8, 6]], "C": [[1, 1, 2, 2]]})

    def test_boxes_without_display_default_to_pair(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", boxes="[[0,0,1,1]]"),
            self.row("P001", "C", "c.png", boxes="[[1,1,2,2]]"),
        ]
        groups, _ = self.read(NEW_HEADERS, rows)
        self.assertEqual(groups[0]["display"], "pair")
        self.assertEqual(groups[0]["boxes"], {"A": [[0, 0, 1, 1]],
                                              "C": [[1, 1, 2, 2]]})

    def test_boxes_accept_boundary_fractional_and_multiple(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", display="pair",
                     boxes=json.dumps([[0, 0, 8, 6]])),
            self.row("P001", "C", "c.png",
                     boxes=json.dumps([[7.5, 5.5, 0.5, 0.5], [0.0, 0.0, 8.0, 6.0]])),
        ]
        groups, _ = self.read(NEW_HEADERS, rows)
        self.assertEqual(groups[0]["boxes"]["C"],
                         [[7.5, 5.5, 0.5, 0.5], [0.0, 0.0, 8.0, 6.0]])

    def test_abc_with_display_and_all_stage_boxes(self):
        for stage in "abc":
            self.png(stage + ".png")
        rows = [
            self.row("Q001", "A", "a.png", display="hold",
                     boxes=json.dumps([[0, 0, 8, 6]])),
            self.row("Q001", "B", "b.png", boxes=json.dumps([[1, 1, 2, 2]])),
            self.row("Q001", "C", "c.png", boxes=json.dumps([[2, 2, 3, 3]])),
        ]
        groups, stages = self.read(NEW_HEADERS, rows)
        self.assertEqual(stages, "ABC")
        g = groups[0]
        self.assertEqual(g["display"], "hold")
        self.assertEqual(g["boxes"], {"A": [[0, 0, 8, 6]],
                                      "B": [[1, 1, 2, 2]],
                                      "C": [[2, 2, 3, 3]]})

    def test_groups_with_and_without_new_columns_coexist(self):
        for name in ("p1a.png", "p1c.png", "p2a.png", "p2c.png"):
            self.png(name)
        rows = [
            self.row("P001", "A", "p1a.png", display="single",
                     boxes="[[0,0,1,1]]"),
            self.row("P001", "C", "p1c.png", boxes="[[0,0,2,2]]"),
            self.row("P002", "A", "p2a.png"),
            self.row("P002", "C", "p2c.png"),
        ]
        groups, _ = self.read(NEW_HEADERS, rows)
        by_id = {g["id"]: g for g in groups}
        self.assertEqual(by_id["P001"]["display"], "single")
        self.assertEqual(by_id["P001"]["boxes"], {"A": [[0, 0, 1, 1]],
                                                  "C": [[0, 0, 2, 2]]})
        self.assertNotIn("display", by_id["P002"])
        self.assertNotIn("boxes", by_id["P002"])

    def test_optional_columns_present_individually(self):
        self.png("a.png")
        self.png("c.png")
        display_only = BASE_HEADERS + ["display"]
        rows = [self.row("P001", "A", "a.png", display=""),
                self.row("P001", "C", "c.png", display="")]
        groups, _ = self.read(display_only, rows, name="display_empty.csv")
        self.assertEqual(set(groups[0]), {"id", "view", "size", "files"})

        boxes_only = BASE_HEADERS + ["boxes"]
        rows = [self.row("P001", "A", "a.png", boxes="[[0,0,1,1]]"),
                self.row("P001", "C", "c.png", boxes="[[0,0,2,2]]")]
        groups, _ = self.read(boxes_only, rows, name="boxes_only.csv")
        self.assertEqual(groups[0]["display"], "pair")
        self.assertEqual(groups[0]["boxes"], {"A": [[0, 0, 1, 1]],
                                              "C": [[0, 0, 2, 2]]})

    # Negative cases: boxes --------------------------------------------------
    def test_bad_boxes_rejected(self):
        self.png("a.png")
        self.png("c.png")
        bad = [
            ("bool-x", "[[true,0,1,1]]"),
            ("bool-y", "[[0,false,1,1]]"),
            ("bool-w", "[[0,0,true,1]]"),
            ("string-number", '[["0",0,1,1]]'),
            ("string-width", '[[0,0,"1",1]]'),
            ("nan", "[[NaN,0,1,1]]"),
            ("infinity", "[[Infinity,0,1,1]]"),
            ("negative-infinity", "[[0,-Infinity,1,1]]"),
            ("overflow-float", "[[1e999,0,1,1]]"),
            ("empty-array", "[]"),
            ("empty-second-box", "[[0,0,1,1], []]"),
            ("non-number", '[["x",0,1,1]]'),
            ("null-coordinate", "[[null,0,1,1]]"),
            ("negative-x", "[[-1,0,1,1]]"),
            ("negative-y", "[[0,-1,1,1]]"),
            ("negative-fraction", "[[-0.1,0,1,1]]"),
            ("zero-width", "[[0,0,0,1]]"),
            ("zero-height", "[[0,0,1,0]]"),
            ("zero-float-width", "[[0,0,0.0,1]]"),
            ("negative-width", "[[0,0,-1,1]]"),
            ("negative-height", "[[0,0,1,-1]]"),
            ("out-right", "[[7,0,2,1]]"),
            ("out-bottom", "[[0,5,1,2]]"),
            ("at-right-edge", "[[8,0,1,1]]"),
            ("at-bottom-edge", "[[0,6,1,1]]"),
            ("short-box", "[[0,0,1]]"),
            ("long-box", "[[0,0,1,1,1]]"),
            ("non-array-item", "[[0,0,1,1], 5]"),
            ("object-item", '[[0,0,1,1], {"x":0}]'),
            ("top-object", '{"x":0,"y":0,"w":1,"h":1}'),
            ("top-number", "1"),
            ("top-string", '"[[0,0,1,1]]"'),
            ("top-null", "null"),
            ("bad-json", "[[0,0,1,1]"),
        ]
        for i, (label, value) in enumerate(bad):
            with self.subTest(label=label):
                rows = [
                    self.row("P001", "A", "a.png", display="pair", boxes=value),
                    self.row("P001", "C", "c.png", boxes="[[0,0,1,1]]"),
                ]
                with self.assertRaises(ValueError) as cm:
                    self.read(NEW_HEADERS, rows, name=f"bad_{i}.csv")
                self.assertIn("boxes", str(cm.exception))

    def test_bad_boxes_on_later_stage_rejected(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", boxes="[[0,0,1,1]]"),
            self.row("P001", "C", "c.png", boxes="[[0,0,9,1]]"),
        ]
        with self.assertRaises(ValueError) as cm:
            self.read(NEW_HEADERS, rows)
        self.assertIn("boxes", str(cm.exception))

    # Negative cases: display and group rules --------------------------------
    def test_invalid_display_rejected(self):
        self.png("a.png")
        self.png("c.png")
        for value in ("both", "PAIR", "single,hold", "待核"):
            with self.subTest(value=value):
                rows = [
                    self.row("P001", "A", "a.png", display=value,
                             boxes="[[0,0,1,1]]"),
                    self.row("P001", "C", "c.png", boxes="[[0,0,1,1]]"),
                ]
                with self.assertRaises(ValueError) as cm:
                    self.read(NEW_HEADERS, rows)
                self.assertIn("display", str(cm.exception))

    def test_display_mismatch_rejected(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", display="pair",
                     boxes="[[0,0,1,1]]"),
            self.row("P001", "C", "c.png", display="hold",
                     boxes="[[0,0,1,1]]"),
        ]
        with self.assertRaises(ValueError) as cm:
            self.read(NEW_HEADERS, rows)
        self.assertIn("display", str(cm.exception))

    def test_display_requires_boxes_for_every_stage(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", display="hold"),
            self.row("P001", "C", "c.png"),
        ]
        with self.assertRaises(ValueError) as cm:
            self.read(NEW_HEADERS, rows)
        self.assertIn("boxes", str(cm.exception))

    def test_display_column_without_boxes_column_rejected(self):
        self.png("a.png")
        self.png("c.png")
        headers = BASE_HEADERS + ["display"]
        rows = [
            self.row("P001", "A", "a.png", display="pair"),
            self.row("P001", "C", "c.png"),
        ]
        with self.assertRaises(ValueError) as cm:
            self.read(headers, rows)
        self.assertIn("boxes", str(cm.exception))

    def test_partial_boxes_rejected_ac_and_abc(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", boxes="[[0,0,1,1]]"),
            self.row("P001", "C", "c.png"),
        ]
        with self.assertRaises(ValueError) as cm:
            self.read(NEW_HEADERS, rows)
        self.assertIn("boxes", str(cm.exception))

        for stage in "abc":
            self.png(stage + "_abc.png")
        rows = [
            self.row("Q001", "A", "a_abc.png", boxes="[[0,0,1,1]]"),
            self.row("Q001", "B", "b_abc.png", boxes="[[0,0,1,1]]"),
            self.row("Q001", "C", "c_abc.png"),
        ]
        with self.assertRaises(ValueError) as cm:
            self.read(NEW_HEADERS, rows, name="abc_missing.csv")
        self.assertIn("boxes", str(cm.exception))

    def test_boxes_on_one_stage_without_display_rejected(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", boxes="[[0,0,1,1]]"),
            self.row("P001", "C", "c.png"),
        ]
        with self.assertRaises(ValueError) as cm:
            self.read(NEW_HEADERS, rows)
        self.assertIn("boxes", str(cm.exception))

    # Existing evidence checks remain active ---------------------------------
    def test_existing_checks_still_reject_bad_manifests(self):
        self.png("a.png")
        self.png("c.png")
        self.png("c2.png")

        with self.subTest("missing stage"):
            rows = [self.row("P001", "A", "a.png")]
            with self.assertRaises(ValueError) as cm:
                self.read(NEW_HEADERS, rows)
            self.assertIn("缺少阶段", str(cm.exception))

        with self.subTest("duplicate stage"):
            rows = [self.row("P001", "A", "a.png"),
                    self.row("P001", "A", "c.png")]
            with self.assertRaises(ValueError) as cm:
                self.read(NEW_HEADERS, rows)
            self.assertIn("重复", str(cm.exception))

        with self.subTest("view mismatch"):
            rows = [self.row("P001", "A", "a.png"),
                    self.row("P001", "C", "c.png", cx="11")]
            with self.assertRaises(ValueError) as cm:
                self.read(NEW_HEADERS, rows)
            self.assertIn("视口", str(cm.exception))

        with self.subTest("reused screenshot"):
            rows = [self.row("P001", "A", "a.png"),
                    self.row("P001", "C", "a.png")]
            with self.assertRaises(ValueError) as cm:
                self.read(NEW_HEADERS, rows)
            self.assertIn("复用", str(cm.exception))

        with self.subTest("bad risk"):
            rows = [self.row("P001", "A", "a.png", risk="2"),
                    self.row("P001", "C", "c.png")]
            with self.assertRaises(ValueError) as cm:
                self.read(NEW_HEADERS, rows)
            self.assertIn("risk", str(cm.exception))

    # Publish receives validated group data ----------------------------------
    def test_publish_serializes_display_and_boxes_and_legacy_groups(self):
        self.png("a.png")
        self.png("c.png")
        rows = [
            self.row("P001", "A", "a.png", display="single", zone="zone1",
                     boxes=json.dumps([[0, 0, 8, 6]])),
            self.row("P001", "C", "c.png", boxes=json.dumps([[1, 1, 2, 2]])),
        ]
        groups, _ = self.read(NEW_HEADERS, rows)

        skill = self.root / "skill"
        skill.mkdir()
        assets = self.root / "assets"
        assets.mkdir()
        (assets / "compare.html").write_text(
            "<html><body>@@VIEWS@@</body></html>", encoding="utf-8")

        out = self.root / "report.html"
        with mock.patch.object(verify_views, "__file__",
                               str(skill / "verify_views.py")):
            verify_views.publish(groups, out)
        html = out.read_text(encoding="utf-8")
        payload = html.split("<body>", 1)[1].split("</body>", 1)[0]
        data = json.loads(payload)
        self.assertEqual(len(data), 1)
        item = data[0]
        self.assertEqual(item["display"], "single")
        self.assertEqual(item["boxes"], {"A": [[0, 0, 8, 6]],
                                         "C": [[1, 1, 2, 2]]})
        self.assertEqual(item["zone"], "zone1")
        raw = base64.b64decode(item["files"]["A"].split(",", 1)[1])
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))

        legacy_rows = [self.row("P002", "A", "a.png"),
                       self.row("P002", "C", "c.png")]
        legacy_groups, _ = self.read(BASE_HEADERS, legacy_rows,
                                     name="legacy.csv")
        out2 = self.root / "legacy.html"
        with mock.patch.object(verify_views, "__file__",
                               str(skill / "verify_views.py")):
            verify_views.publish(legacy_groups, out2)
        html2 = out2.read_text(encoding="utf-8")
        payload2 = html2.split("<body>", 1)[1].split("</body>", 1)[0]
        item2 = json.loads(payload2)[0]
        self.assertNotIn("display", item2)
        self.assertNotIn("boxes", item2)


if __name__ == "__main__":
    unittest.main()

