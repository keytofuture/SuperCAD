# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_dispositions import audit

A = dict(id="alpha",check="depth",case="occupied",low=3,high=4,op=">=",limit=5)
R = dict(A,ref="entry-A",state="R",basis="approved geometry and applicable requirement")


class DispositionTest(unittest.TestCase):
    def test_omission(self):
        self.assertFalse(audit([A],[])["ok"])
        self.assertTrue(audit([A],[R])["ok"])
        self.assertFalse(audit([A],[dict(R,case="empty")])["ok"])
        self.assertFalse(audit([A],[dict(R,limit=7)])["ok"])

    def test_no_index_substitution(self):
        self.assertFalse(audit([A],[dict(R,state="P")])["ok"])
        self.assertFalse(audit([A],[dict(R,state="N")])["ok"])
        self.assertTrue(audit([A],[dict(R,state="N",basis="scope excludes this use",excluded=True)])["ok"])

    def test_bounds(self):
        v = dict(A,high=8)
        self.assertFalse(audit([v],[dict(R,high=8)])["ok"])
        y = dict(R,state="Y",high=8)
        self.assertFalse(audit([v],[y])["ok"])
        self.assertTrue(audit([v],[dict(y,missing="finish",next="compare section")])["ok"])

    def test_upper_limit_and_equality(self):
        self.assertTrue(audit([dict(A,op="<=",limit=4)],[])["ok"])
        self.assertFalse(audit([dict(A,op="<",limit=4)],[])["ok"])

    def test_duplicates_and_bad_input(self):
        for records in [[],[A,A],[dict(A,high=float("nan"))],[dict(A,low=9)]]:
            with self.assertRaises(ValueError):
                audit(records,[])
