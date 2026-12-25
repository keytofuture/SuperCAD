# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import hashlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from closeup_check import audit_closeups
from native_audit import audit_sheet, template


class CloseupAuditTests(unittest.TestCase):
    @staticmethod
    def _sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for name, color in (("卧室", "white"), ("楼梯", "red")):
            Image.new("RGB", (8, 8), color).save(self.base / f"{name}.png")
        (self.base / "成图.dwg").write_bytes(b"dwg-v1")
        self.sha = {p.name: self._sha(p) for p in self.base.iterdir()}

    def _manifest(self):
        return {
            "rooms": {"plan": {"卧室": {}}},
            "closeups": {
                "files": {"成图.dwg": self.sha["成图.dwg"]},
                "plan": ["楼梯"],
                "observed": {
                    n: {"shot": f"{n}.png", "sha256": self.sha[f"{n}.png"],
                        "finding": "门扇避开衣柜" if n == "卧室" else "步数与标注一致", "ok": True}
                    for n in ("卧室", "楼梯")
                },
            },
        }

    def assertRejected(self, manifest):
        errors = audit_closeups(manifest, self.base)
        self.assertIsInstance(errors, list)
        self.assertTrue(errors)
        self.assertTrue(all(isinstance(e, str) for e in errors))

    def test_valid(self):
        self.assertEqual(audit_closeups(self._manifest(), self.base), [])

    def test_no_rooms_plan_only(self):
        m = self._manifest()
        m.pop("rooms")
        m["closeups"]["observed"].pop("卧室")
        self.assertEqual(audit_closeups(m, self.base), [])

    def test_default_sheet_requires_review_for_delivery(self):
        sheet = template("大样")
        obj = {"id": "A", "layer": "L", "class": "AcDbLine"}
        sheet.update(delivery="局改", expected=[dict(obj, sample="S")],
                     actual=[dict(obj, handle="10", proxy=False)])
        sheet["coverage"] = {k: {"exclude": "试件仅检查收口"} for k in sheet["coverage"]}
        sheet["coverage"]["连接收口"] = ["A"]
        self.assertTrue(audit_sheet(sheet))
        sheet["closeups"] = self._manifest()["closeups"]
        self.assertEqual(audit_sheet(sheet, base_dir=self.base), [])
        sheet["closeups"]["files"] = {}
        self.assertTrue(audit_sheet(sheet, base_dir=self.base))

    def test_missing_closeups_or_no_scope(self):
        m = self._manifest()
        m.pop("closeups")
        self.assertRejected(m)
        m = self._manifest()
        m["rooms"]["plan"].clear()
        m["closeups"]["plan"].clear()
        m["closeups"]["observed"].clear()
        self.assertRejected(m)

    def test_missing_room_or_plan_item(self):
        for name in ("卧室", "楼梯"):
            with self.subTest(name=name):
                m = self._manifest()
                del m["closeups"]["observed"][name]
                self.assertRejected(m)

    def test_blank_finding_or_not_true(self):
        for key, value in (("finding", ""), ("finding", "   "),
                           ("ok", False), ("ok", 1)):
            with self.subTest(key=key, value=value):
                m = self._manifest()
                m["closeups"]["observed"]["卧室"][key] = value
                self.assertRejected(m)

    def test_missing_or_corrupt_shot_even_with_new_digest(self):
        m = self._manifest()
        m["closeups"]["observed"]["卧室"].update(shot="不存在.png", sha256="0" * 64)
        self.assertRejected(m)
        (self.base / "卧室.png").write_bytes(b"not a png")
        m = self._manifest()
        m["closeups"]["observed"]["卧室"]["sha256"] = self._sha(self.base / "卧室.png")
        self.assertRejected(m)

    def test_changed_image_without_digest_update(self):
        Image.new("RGB", (8, 8), "blue").save(self.base / "卧室.png")
        self.assertRejected(self._manifest())

    def test_changed_dwg_invalidates(self):
        (self.base / "成图.dwg").write_bytes(b"dwg-v2")
        self.assertRejected(self._manifest())


if __name__ == "__main__":
    unittest.main()
