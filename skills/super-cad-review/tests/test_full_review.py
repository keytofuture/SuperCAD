# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import json, os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import full_review as fr
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "full_review.py")
def d(st, **kw):
    x = {"id": "p", "check": "c", "state": st, "evidence": "concrete evidence"}; x.update(kw); return x
def s(*ids): return [{"id": i, "check": "c", "family": "arch", "sources": ["img"]} for i in ids]
def issue(i, st, *ids): return {"id": i, "status": st, "keys": [[x, "c"] for x in ids]}
class FullReviewTest(unittest.TestCase):
    def test_clean_and_counts(self):
        scope = s("r", "y", "b", "n", "p", "x")
        dec = [d("R", id="r", rule="r", ref="ir"), d("Y", id="y", rule="r", signal="s", missing="m", next="n", ref="iy"),
               d("B", id="b", missing="m", next="n", ref="ib"), d("N", id="n", ref="in"),
               d("P", id="p", rule="r"), d("X", id="x", exclusion="e")]
        iss = [issue("ir", "R", "r"), issue("iy", "Y", "y"), issue("ib", "B", "b"), issue("in", "N", "n")]
        out = fr.audit(scope, dec, iss)
        self.assertTrue(out["ok"], out["gaps"]); self.assertEqual(out["counts"], dict({k: 1 for k in "RYBNPX"}, U=0))
    def test_gaps_bidirectional_and_rules(self):
        good = issue("i", "R", "p")
        cases = [
            ([], [], []), (s("p"), [d("U")], []), (s("p"), [d("R", ref="i")], [good]),
            (s("p"), [d("Y", rule="r", missing="m", next="n", ref="i")], [issue("i", "Y", "p")]),
            (s("p"), [d("B", ref="i")], [issue("i", "B", "p")]), (s("p"), [d("X", exclusion="e", ref="i")], [good]),
            (s("p"), [d("P", rule="r", ref="i")], [good]),
            (s("p"), [d("P")], []), (s("p"), [d("X")], []),
            (s("p"), [d("P", rule="r"), d("P", rule="r")], []),
            (s("p"), [d("P", rule="r"), d("P", id="q", rule="r")], []),
            (s("p", "q"), [d("P", rule="r")], []),
            (s("p"), [d("R", rule="r", ref="i")], [issue("i", "Y", "p")]),
            (s("p"), [d("R", rule="r", ref="i")], [issue("i", "R", "p"), issue("i", "R", "p")]),
            (s("p"), [d("P", rule="r")], [issue("i", "R", "p")]),
            (s("p"), [d("P", rule="r")], [issue("i", "R", "q")]),
            (s("p"), [d("R", rule="r", ref="i")], [issue("i", "R", "p", "p")]),
            (s("p"), [d("R", rule="r", ref="missing")], [good]),
            (s("p"), [d("R", rule="r", ref="i"), d("P", id="extra", rule="r")], [good]),
            ([{"id": "p", "check": "c", "family": "f", "sources": ["x"]}, {"id": "p", "check": "c", "family": "f", "sources": ["x"]}],
             [d("P", rule="r")], []),
            (s("p", "p"), [d("P", rule="r"), d("P", rule="r")], []),
        ]
        for n, args in enumerate(cases):
            with self.subTest(n=n):
                out = fr.audit(*args)
                self.assertFalse(out["ok"], n); self.assertTrue(out["gaps"], n)
    def test_format_errors(self):
        for args in [("bad", [], []), (s("p"), [d("Z")], []),
                     ([{"id": "p", "check": "c", "family": "f", "sources": []}], [], [])]:
            with self.assertRaises(ValueError): fr.audit(*args)
    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            ps = [os.path.join(td, n) for n in ("s.json", "d.json", "i.json")]
            for p, obj in zip(ps, (s("p"), [d("P", rule="r")], [])):
                with open(p, "w", encoding="utf-8") as f: json.dump(obj, f)
            run = lambda: subprocess.run([sys.executable, "-B", SCRIPT] + ps, capture_output=True)
            self.assertEqual(run().returncode, 0)
            with open(ps[1], "w", encoding="utf-8") as f: json.dump([d("U")], f)
            self.assertNotEqual(run().returncode, 0)
