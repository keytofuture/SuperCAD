# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import unittest

from scripts.cad_live import fit_rect, frame_status, preview


class FrameStatusTests(unittest.TestCase):
    def setUp(self):
        self.bound = {
            "desktop": "WinSta0\\Default",
            "pid": 4321,
            "hwnd": 8765,
            "prompts": [],
        }
        self.current = {
            "desktop": "WinSta0\\Default",
            "pid": 4321,
            "hwnd": 8765,
            "prompts": [],
        }
        self.title = "Autodesk AutoCAD 2020 - [工作.dwg]"
        self.documents = ["工作.dwg", "复查.dwg"]

    def test_live_accepts_both_titles_and_ignores_case(self):
        cases = [
            ("Autodesk AutoCAD 2020 - [工作.dwg]", self.documents),
            ("T20天正建筑 - [工作.dwg*]", self.documents),
            ("Autodesk AutoCAD 2021 - [工作.dwg]", self.documents),
            ("Autodesk AutoCAD 2020 LT - [工作.dwg]*", self.documents),
            ("AUTODESK AUTOCAD 2020 - [WORK.DWG]", ["work.dwg"]),
            ("t20天正建筑 - [复查.DWG*]", ["复查.dwg"]),
        ]
        for title, documents in cases:
            with self.subTest(title=title, documents=documents):
                self.assertEqual(
                    frame_status(
                        self.bound, self.current, title, documents, True
                    ),
                    "live",
                )

    def test_identity_mismatch_stops(self):
        mismatches = [
            ("desktop", "WinSta0\\Other"),
            ("pid", 4322),
            ("hwnd", 8766),
        ]
        for key, value in mismatches:
            with self.subTest(key=key):
                current = dict(self.current)
                current[key] = value
                current["prompts"] = ["正在执行命令"]
                self.assertEqual(
                    frame_status(self.bound, current, "", [], False),
                    "stop",
                )

    def test_pause_on_pending_prompts_or_disabled(self):
        pending = dict(self.current, prompts=["指定第一个角点"])
        self.assertEqual(
            frame_status(
                self.bound, pending, self.title, self.documents, True
            ),
            "pause",
        )
        self.assertEqual(
            frame_status(
                self.bound, self.current, self.title, self.documents, False
            ),
            "pause",
        )

    def test_pause_on_invalid_titles(self):
        cases = [
            ("", self.documents),
            ("Autodesk AutoCAD 2020 - []", self.documents),
            ("Autodesk AutoCAD 2020 - [工作.dwg2]", self.documents),
            ("Autodesk AutoCAD 2020 - [工作.dwg] [范图.dwg]", self.documents),
            ("Autodesk AutoCAD 2020 - [工作.dwg.bak*]", self.documents),
            ("Autodesk AutoCAD 2020 - [工作.dwg] - 只读", self.documents),
            ("Autodesk AutoCAD 2020 - [工作.dwg.bak]", self.documents),
            ("Autodesk AutoCAD 2020 - [旧工作.dwg]", self.documents),
            ("Autodesk AutoCAD 2020 - [其他.dwg]", self.documents),
            ("Autodesk AutoCAD 2020 - [工作.dwg]", ["复查.dwg"]),
            ("Autodesk AutoCAD 2020 - [工作.dwg]", []),
        ]
        for title, documents in cases:
            with self.subTest(title=title, documents=documents):
                self.assertEqual(
                    frame_status(
                        self.bound, self.current, title, documents, True
                    ),
                    "pause",
                )

    def test_preview_requires_explicit_work_drawing_names_before_binding(self):
        for names in ([], ["*.dwg"], ["工作?.dwg"], ["../工作.dwg"], ["范图.dxf"], ["[工作].dwg"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                preview(None, names)


class FitRectTests(unittest.TestCase):
    def test_landscape_image_is_scaled_and_centered(self):
        rect = fit_rect(800, 600, 400, 400)
        self.assertEqual(rect, (0, 50, 400, 350))
        self.assertTrue(all(type(v) is int for v in rect))

    def test_portrait_image_is_scaled_and_centered(self):
        rect = fit_rect(600, 800, 400, 400)
        self.assertEqual(rect, (50, 0, 350, 400))
        self.assertTrue(all(type(v) is int for v in rect))


if __name__ == "__main__":
    unittest.main()
