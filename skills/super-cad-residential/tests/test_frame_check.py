# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Unit tests for frame_check and user-provided titleblock registration."""

import json
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from frame_check import audit_frame, choose_frame, catalogue, load_frame_config, verify_sheet
from setup_titleblock import register_titleblock


A4 = {"name": "A4", "paper": [297, 210], "usable": [10, 10, 240, 200]}
A3 = {"name": "A3", "paper": [420, 297], "usable": [20, 10, 350, 287]}
A2 = {"name": "A2", "paper": [594, 420], "usable": [25, 10, 519, 410]}


class FrameCheckTests(unittest.TestCase):
    def test_choose_frame_returns_smallest_paper_area(self):
        options = [A2, A3, A4]
        self.assertEqual(choose_frame(options, 22000, 18000, 100), "A4")
        self.assertEqual(choose_frame([A4, A2, A3], 40000, 30000, 100), "A2")

    def test_choose_frame_uses_usable_rectangle_not_outer_paper(self):
        self.assertEqual(choose_frame([A4, A3], 25000, 10000, 100), "A3")

    def test_choose_frame_does_not_rotate(self):
        self.assertEqual(choose_frame([A4, A3], 18000, 21000, 100), "A3")
        with self.assertRaises(ValueError):
            choose_frame([A4], 18000, 21000, 100)

    def test_choose_frame_dimension_boundaries(self):
        options = [A4, A3]
        self.assertEqual(choose_frame(options, 23000, 19000, 100), "A4")
        self.assertEqual(choose_frame(options, 23100, 19000, 100), "A3")
        self.assertEqual(choose_frame(options, 23000, 19100, 100), "A3")
        with self.assertRaises(ValueError):
            choose_frame(options, 33100, 27800, 100)

    def test_choose_frame_treats_scale_as_denominator_without_adjusting_it(self):
        with self.assertRaises(ValueError):
            choose_frame([A4], 23100, 19000, 100)
        self.assertEqual(choose_frame([A4], 23100, 19000, 101), "A4")

    def test_audit_frame_negative_origin_translates_into_usable_area(self):
        origin = [-5000, -2000]
        boxes = {"平面": [-3000, -1000, 30000, 26700]}
        self.assertEqual(audit_frame(A3, 100, origin, boxes), [])

    def test_audit_frame_detects_title_block_crossing(self):
        self.assertEqual(audit_frame(A3, 100, [0, 0], {"平面": [2000, 1000, 35000, 28700]}), [])
        errors = audit_frame(A3, 100, [0, 0], {"平面": [2000, 1000, 36000, 28000]})
        self.assertTrue(errors)

    def test_audit_frame_detects_overlap_between_independent_regions(self):
        plane = [2000, 1000, 10000, 10000]
        elevation = [5000, 5000, 15000, 15000]
        self.assertEqual(audit_frame(A3, 100, [0, 0], {"平面": plane}), [])
        errors = audit_frame(A3, 100, [0, 0], {"平面": plane, "立面": elevation})
        self.assertTrue(errors)

    def test_audit_frame_empty_boxes(self):
        errors = audit_frame(A3, 100, [0, 0], {})
        self.assertTrue(errors)

    def test_iso_generic_fallback_works_without_company_dwg(self):
        cfg = load_frame_config()
        self.assertEqual(cfg["_mode"], "iso_generic")
        options = catalogue()
        self.assertEqual(len(options), 12)
        self.assertEqual(choose_frame(options, 48400, 29400, 100), "A2+0.25")
        valid_iso_sheet = {
            "name": "A1",
            "scale": 100,
            "outer": [0, 0, 84100, 59400],
            "frame_layer": "A-图框",
            "title": "标准层平面图",
            "boxes": {
                "主图": [5000, 8000, 48000, 48000],
                "图名": [50000, 8000, 68000, 14000],
            },
        }
        self.assertEqual(verify_sheet(valid_iso_sheet), [])
        self.assertTrue(verify_sheet({}))

    def test_user_custom_titleblock_registration_and_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            fake_dwg = tdir / "studio-a1.dwg"
            fake_dwg.write_bytes(b"AC1027_SYNTHETIC_TITLEBLOCK_TEST")
            user_out = tdir / "user"
            reg = register_titleblock(
                dwg_source=fake_dwg,
                name="工作室A1",
                paper=[841, 594],
                usable=[25, 10, 751, 584],
                frame_layer="A-图框",
                stamp_name="自定义图签",
                stamp_layer="A-图框文字",
                title_attr="图名",
                discipline_attr="专业",
                target_dir=user_out,
            )
            cfg_path = Path(reg["config"])
            self.assertEqual(len(catalogue(cfg_path)), 1)

            good_sheet = {
                "name": "工作室A1",
                "scale": 100,
                "outer": [0, 0, 84100, 59400],
                "frame_layer": "A-图框",
                "title": "三层平面图",
                "boxes": {
                    "主图": [4000, 6000, 52000, 50000],
                    "说明": [54000, 6000, 72000, 42000],
                },
                "stamp": {
                    "name": "自定义图签",
                    "layer": "A-图框文字",
                    "point": [84100, 0],
                    "attrs": {"图名": "三层平面图", "专业": "建筑"},
                },
            }
            self.assertEqual(verify_sheet(good_sheet, config_path=cfg_path), [])

            # Tampering with registered DWG must fail hash verification
            (user_out / "studio-a1.dwg").write_bytes(b"TAMPERED")
            with self.assertRaises(ValueError):
                catalogue(cfg_path)

    def test_custom_config_rejects_path_traversal_and_invalid_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            outside_dwg = tdir / "outside.dwg"
            outside_dwg.write_bytes(b"OUTSIDE_DWG")
            user_dir = tdir / "user"
            user_dir.mkdir()
            bad_cfg = user_dir / "user_frames.json"
            bad_cfg.write_text(
                json.dumps({
                    "mode": "custom",
                    "dwg": "../outside.dwg",
                    "frame_layer": "A-图框",
                    "stamp_layer": "A-图框文字",
                    "stamp_name": "图签",
                    "options": [{"name": "A1", "paper": [841, 594], "usable": [25, 10, 751, 584], "reserved": []}],
                }),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_frame_config(bad_cfg)

            # Empty options in --spec must fail
            empty_spec = tdir / "empty_spec.json"
            empty_spec.write_text(
                json.dumps({"frame_layer": "A-图框", "stamp_layer": "A-图框文字", "stamp_name": "图签", "options": []}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                register_titleblock(dwg_source=outside_dwg, spec_path=empty_spec, target_dir=user_dir)

            # Usable box outside paper must fail
            oob_spec = tdir / "oob_spec.json"
            oob_spec.write_text(
                json.dumps({
                    "frame_layer": "A-图框",
                    "stamp_layer": "A-图框文字",
                    "stamp_name": "图签",
                    "options": [{"name": "A1", "paper": [841, 594], "usable": [25, 10, 900, 584], "reserved": []}],
                }),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                register_titleblock(dwg_source=outside_dwg, spec_path=oob_spec, target_dir=user_dir)

    def test_choose_frame_rejects_invalid_dimensions_and_scale(self):
        options = [A4, A3]
        for width, height, scale in [(-1000, 10000, 100), (10000, -1000, 100), (10000, 10000, 0), (10000, 10000, -100)]:
            with self.subTest(width=width, height=height, scale=scale), self.assertRaises(ValueError):
                choose_frame(options, width, height, scale)


if __name__ == "__main__":
    unittest.main()
