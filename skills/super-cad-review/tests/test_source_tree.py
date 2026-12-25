# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import joint_audit
import joint_scope

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "joint_scope.py"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def fake_company_rows(filename):
    filename = Path(filename)
    yield dict(id="company/1/1", check="原行及子项适用性", family="company",
               sources=[filename.name], sheet="Sheet1", physical=1,
               cells={"1": filename.read_bytes().decode("utf8")})


class SourceTreeTest(unittest.TestCase):
    def freeze_cli(self, work, *args):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPT), str(work), *map(str, args)],
            capture_output=True, text=True, encoding="utf8")

    def test_tree_cli_recursive_keys_and_filters(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            expected = {
                "A/Plan.DWG": b"a-plan",
                "A/company.XLSX": b"xlsx-a",
                "B/plan.dwg": b"b-plan",
                "B/detail.Dxf": b"b-dxf",
                "notes/spec.PDF": b"pdf",
            }
            for name, data in expected.items():
                write(tree / name, data)
            write(tree / "A" / "~$Plan.xlsx", b"lock")
            write(tree / "B" / "~$company.xls", b"lock")
            write(tree / "ignore.txt", b"unsupported")
            result = self.freeze_cli(work, "--tree", tree)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {"files": 5, "physical_rows": 0})
            sources = read_json(work / "sources.json")
            self.assertEqual(list(sources), sorted(expected))
            self.assertEqual(read_json(work / "company.json"), [])
            text = (work / "sources.json").read_text(encoding="utf8")
            self.assertNotIn(str(base), text)
            self.assertNotIn("\\\\", text)
            for name, data in expected.items():
                self.assertEqual(sources[name], hashlib.sha256(data).hexdigest())
            files = list(joint_audit.file_set(work, tree))
            self.assertTrue(all(isinstance(p, Path) for p in files))
            self.assertEqual([p.relative_to(tree).as_posix() for p in files], sorted(expected))
            scope = [dict(id=name, check="frame", family="frame", sources=[name])
                     for name in sources]
            frozen = [dict(id=row["id"], check=row["check"]) for row in scope]
            meta = joint_scope.reconcile_inputs(work, iter(files), scope, frozen)
            self.assertEqual((meta["keys"], meta["observations"]), (5, 5))

    def test_cli_and_api_freeze_agree_including_legacy_flat(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tree = base / "inputs"
            a = write(tree / "a.dwg", b"a")
            b = write(tree / "B.PDF", b"b")
            work_cli_files = base / "cli-files"
            work_cli_tree = base / "cli-tree"
            work_api_files = base / "api-files"
            work_api_root = base / "api-root"
            work_api_tree = base / "api-tree"
            self.assertEqual(self.freeze_cli(work_cli_files, a, b).returncode, 0)
            self.assertEqual(self.freeze_cli(work_cli_tree, "--tree", tree).returncode, 0)
            joint_scope.freeze([a, b], work_api_files)
            joint_scope.freeze([a, b], work_api_root, root=tree)
            joint_scope.freeze_tree(tree, work_api_tree)
            manifests = [read_json(w / "sources.json") for w in
                         (work_cli_files, work_cli_tree, work_api_files, work_api_root, work_api_tree)]
            for manifest in manifests:
                self.assertEqual(manifest, manifests[0])
                self.assertEqual(set(manifest), {"a.dwg", "B.PDF"})
            legacy = read_json(work_cli_files / "sources.json")
            self.assertEqual(list(legacy), ["a.dwg", "B.PDF"])
            for work in (work_cli_files, work_api_tree):
                files = joint_audit.file_set(work, tree)
                self.assertEqual([p.name for p in files], ["B.PDF", "a.dwg"])

    def test_file_set_rejects_extra_missing_and_empty_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            write(tree / "A" / "plan.dwg", b"a")
            write(tree / "B" / "plan.dwg", b"b")
            joint_scope.freeze_tree(tree, work)
            write(tree / "A" / "extra.DWG", b"extra")
            with self.assertRaises(ValueError):
                joint_audit.file_set(work, tree)
            (tree / "A" / "extra.DWG").unlink()
            (tree / "B" / "plan.dwg").unlink()
            with self.assertRaises(ValueError):
                joint_audit.file_set(work, tree)
            write(tree / "B" / "plan.dwg", b"b")
            write(tree / "A" / "~$lock.xlsx", b"lock")
            write(tree / "A" / "notes.txt", b"ignored")
            files = joint_audit.file_set(work, tree)
            self.assertEqual(len(files), 2)
            empty_tree = base / "empty"
            empty_tree.mkdir()
            with self.assertRaises(ValueError):
                joint_scope.freeze_tree(empty_tree, base / "empty-work")
            with self.assertRaises(ValueError):
                joint_scope.freeze([], base / "empty-flat")
            self.assertNotEqual(self.freeze_cli(base / "empty-cli", "--tree", empty_tree).returncode, 0)
            empty_work = base / "empty-manifest"
            empty_work.mkdir()
            (empty_work / "sources.json").write_text("{}", encoding="utf8")
            with self.assertRaises(ValueError):
                joint_audit.file_set(empty_work, empty_tree)

    def test_file_set_rejects_invalid_relative_paths(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            write(tree / "A" / "plan.dwg", b"plan")
            joint_scope.freeze_tree(tree, work)
            manifest = read_json(work / "sources.json")
            digest = next(iter(manifest.values()))
            bad_names = ["../escape.dwg", "/abs.dwg", "A/../plan.dwg", "A\\plan.dwg",
                         "C:/plan.dwg", "./plan.dwg", "A//plan.dwg", "", "A/plan.dwg/"]
            for name in bad_names:
                with self.subTest(name=name):
                    (work / "sources.json").write_text(
                        json.dumps({name: digest}, ensure_ascii=False), encoding="utf8")
                    with self.assertRaises(ValueError):
                        joint_audit.file_set(work, tree)
                    with self.assertRaises(ValueError):
                        joint_scope.reconcile_inputs(work, [tree / "A" / "plan.dwg"], [], [])
            (work / "sources.json").write_text(json.dumps(manifest), encoding="utf8")
            self.assertEqual(len(joint_audit.file_set(work, tree)), 1)

    def test_rejects_escaping_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            write(tree / "A" / "plan.dwg", b"plan")
            outside = write(base / "outside.dwg", b"secret")
            link = tree / "A" / "link.dwg"
            try:
                os.symlink(outside, link)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable on this host")
            try:
                with self.assertRaises(ValueError):
                    joint_scope.freeze_tree(tree, work)
                link.unlink()
                joint_scope.freeze_tree(tree, work)
                os.symlink(outside, link)
                with self.assertRaises(ValueError):
                    joint_audit.file_set(work, tree)
            finally:
                if link.is_symlink():
                    link.unlink()

    def test_duplicate_basenames_use_relative_keys(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            write(tree / "A" / "plan.dwg", b"one")
            write(tree / "B" / "plan.dwg", b"two")
            result = self.freeze_cli(work, "--tree", tree)
            self.assertEqual(result.returncode, 0, result.stderr)
            sources = read_json(work / "sources.json")
            self.assertEqual(list(sources), ["A/plan.dwg", "B/plan.dwg"])
            self.assertNotEqual(sources["A/plan.dwg"], sources["B/plan.dwg"])
            api_work = base / "api-work"
            joint_scope.freeze([tree / "B" / "plan.dwg", tree / "A" / "plan.dwg"], api_work)
            self.assertEqual(set(read_json(api_work / "sources.json")), set(sources))
            legacy_work = base / "legacy-work"
            result = self.freeze_cli(legacy_work, tree / "A" / "plan.dwg", tree / "B" / "plan.dwg")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(read_json(legacy_work / "sources.json"), sources)
            files = joint_audit.file_set(work, tree)
            self.assertEqual([p.read_bytes() for p in files], [b"one", b"two"])
            scope = [dict(id=name, check="frame", family="frame", sources=[name])
                     for name in sources]
            frozen = [dict(id=row["id"], check=row["check"]) for row in scope]
            self.assertEqual(joint_scope.reconcile_inputs(work, files, scope, frozen)["keys"], 2)
            missing = [row for row in scope if row["sources"] != ["B/plan.dwg"]]
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, missing, frozen)
            wrong = [dict(row) for row in scope]
            wrong[0]["sources"] = [str(tree / "A" / "plan.dwg")]
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, wrong, frozen)
            extra = [dict(row) for row in scope]
            extra[0]["sources"] = extra[0]["sources"] + ["ghost.dwg"]
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, extra, frozen)

    def test_company_rows_duplicate_xls_sources_and_parent_keys(self):
        with tempfile.TemporaryDirectory() as td, patch.object(joint_scope, "company_rows", fake_company_rows):
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            write(tree / "A" / "company.xls", b"A")
            write(tree / "B" / "company.xls", b"B")
            write(tree / "sub" / "plan.dwg", b"plan")
            self.assertEqual(joint_scope.freeze_tree(tree, work),
                             {"files": 3, "physical_rows": 2})
            sources = read_json(work / "sources.json")
            self.assertEqual(list(sources), ["A/company.xls", "B/company.xls", "sub/plan.dwg"])
            company = read_json(work / "company.json")
            self.assertEqual([r["id"] for r in company],
                             ["A/company.xls/company/1/1", "B/company.xls/company/1/1"])
            self.assertEqual([r["sources"] for r in company],
                             [["A/company.xls"], ["B/company.xls"]])
            self.assertEqual([r["cells"]["1"] for r in company], ["A", "B"])
            files = joint_audit.file_set(work, tree)
            scope = [dict(id=r["id"], check=r["check"], family="company", sources=list(r["sources"]))
                     for r in company]
            scope.append(dict(id="f1", check="frame", family="frame", sources=["sub/plan.dwg"]))
            frozen = [dict(id=r["id"], check=r["check"]) for r in scope]
            meta = joint_scope.reconcile_inputs(work, files, scope, frozen)
            self.assertEqual((meta["keys"], meta["company"], meta["observations"]), (3, 2, 3))
            self.assertEqual(meta["families"], {"company": 2, "frame": 1})
            wrong_source = [dict(r) for r in scope]
            wrong_source[1]["sources"] = ["A/company.xls"]
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, wrong_source, frozen)
            wrong_parent = [dict(r) for r in scope]
            wrong_parent[1]["id"] = "company/1/1"
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, wrong_parent, frozen)
            write(tree / "A" / "company.xls", b"changed")
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, scope, frozen)

    def test_legacy_single_xls_keeps_unprefixed_row_key(self):
        with tempfile.TemporaryDirectory() as td, patch.object(joint_scope, "company_rows", fake_company_rows):
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            only = write(tree / "only.xls", b"only")
            self.assertEqual(joint_scope.freeze([only], work),
                             {"files": 1, "physical_rows": 1})
            sources = read_json(work / "sources.json")
            self.assertEqual(list(sources), ["only.xls"])
            company = read_json(work / "company.json")
            self.assertEqual(company[0]["id"], "company/1/1")
            self.assertEqual(company[0]["sources"], ["only.xls"])
            files = joint_audit.file_set(work, tree)
            scope = [dict(id=r["id"], check=r["check"], family="company", sources=list(r["sources"]))
                     for r in company]
            frozen = [dict(id=r["id"], check=r["check"]) for r in company]
            self.assertEqual(joint_scope.reconcile_inputs(work, files, scope, frozen)["company"], 1)

    def test_reconcile_checks_hashes_and_changed_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tree, work = base / "inputs", base / "work"
            plan = write(tree / "A" / "plan.dwg", b"plan")
            joint_scope.freeze_tree(tree, work)
            files = joint_audit.file_set(work, tree)
            scope = [dict(id="f1", check="frame", family="frame", sources=["A/plan.dwg"])]
            frozen = [dict(id="f1", check="frame")]
            self.assertEqual(joint_scope.reconcile_inputs(work, files, scope, frozen)["keys"], 1)
            plan.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, scope, frozen)
            plan.write_bytes(b"plan")
            manifest = read_json(work / "sources.json")
            manifest["A/plan.dwg"] = "0" * 64
            (work / "sources.json").write_text(json.dumps(manifest), encoding="utf8")
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, files, scope, frozen)
            (work / "sources.json").write_text(json.dumps({"A/plan.dwg": hashlib.sha256(b"plan").hexdigest()}),
                                               encoding="utf8")
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, [], scope, frozen)
            extra = write(tree / "A" / "extra.dwg", b"extra")
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, [files[0], extra], scope, frozen)
            missing_file = base / "elsewhere" / "plan.dwg"
            with self.assertRaises(ValueError):
                joint_scope.reconcile_inputs(work, [missing_file], scope, frozen)


if __name__ == "__main__":
    unittest.main()
