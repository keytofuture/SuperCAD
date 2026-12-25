# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("cad_pack.py")
HUB = "super-cad"
LINK = "../super-cad/references/session.md"
PROMPT = "执行前读取并遵守[SuperCAD 共用规则](../super-cad/references/session.md)，实际调用 CAD 后按该规则留图。"
MODULES = ["super-cad-preflight", "super-cad-residential", "super-cad-review"]
RESOURCES = [
    ("agents", "agent.md"),
    ("references", "guide.md"),
    ("assets", "asset.txt"),
    ("scripts", "helper.py"),
    ("tests", "test_sample.py"),
]


def run_cli(root, *args, script=SCRIPT, cwd=None):
    cmd = [sys.executable, "-B", str(script)]
    if root is not None:
        cmd += ["--root", str(root)]
    cmd += [str(arg) for arg in args]
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=env)


def write_skill(base, name, description=None, body=None, frontmatter=None, newline="\n"):
    folder = base / name
    folder.mkdir(parents=True, exist_ok=True)
    description = description or f"{name} brief"
    if frontmatter is None:
        frontmatter = f"---{newline}name: {name}{newline}description: {description}{newline}---{newline}"
    if body is None:
        if name == HUB:
            body = f"# {name}{newline}{newline}Hub rules.{newline}"
        else:
            body = f"# {name}{newline}{newline}Use [shared]({LINK}).{newline}"
    (folder / "SKILL.md").write_bytes((frontmatter + body).encode("utf-8"))


def split_skill(text):
    lines = text.splitlines(keepends=True)
    end = next(i for i in range(1, len(lines)) if lines[i].rstrip("\r\n") == "---")
    return "".join(lines[:end + 1]), "".join(lines[end + 1:])


def read_modules(base):
    return json.loads((base / HUB / "modules.json").read_text(encoding="utf-8"))["modules"]


def set_modules(base, modules):
    (base / HUB / "modules.json").write_text(json.dumps({"modules": modules}) + "\n", encoding="utf-8")


def make_fixture(tmp, layout="skills"):
    base = tmp / "skills" if layout == "skills" else tmp
    write_skill(base, HUB, "Hub rules for super-cad")
    (base / HUB / "references").mkdir(parents=True, exist_ok=True)
    (base / HUB / "references" / "session.md").write_text("# Shared rules\n", encoding="utf-8")
    set_modules(base, list(MODULES))
    for name in MODULES:
        write_skill(base, name, f"{name} brief")
    return base, (tmp if layout == "skills" else base)


class CadPackTests(unittest.TestCase):
    def tempdir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def fixture(self, layout="skills"):
        tmp = self.tempdir()
        base, root = make_fixture(tmp, layout)
        return tmp, base, root

    def test_default_validation_and_output(self):
        tmp, base, root = self.fixture()
        result = run_cli(root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        for name in [HUB] + MODULES:
            self.assertIn(name, result.stdout)
        self.assertIn("Hub rules for super-cad", result.stdout)
        self.assertIn("super-cad-preflight brief", result.stdout)
        # Both project root and skills root work with --root.
        flat_tmp, flat_base, flat_root = self.fixture(layout="flat")
        self.assertEqual(flat_base, flat_root)
        self.assertEqual(run_cli(flat_root).returncode, 0)
        self.assertEqual(run_cli(base).returncode, 0)
        # Default root is Path(__file__).resolve().parents[2].
        script = base / HUB / "scripts" / "cad_pack.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SCRIPT, script)
        result = run_cli(None, script=script, cwd=tmp)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("super-cad-review", result.stdout)

    def test_add_extension_and_idempotency(self):
        tmp, base, root = self.fixture()
        new = base / "future-skill"
        new.mkdir()
        original_body = "# Future Skill\n\nKeep this line.\n"
        write_skill(base, "future-skill", "Future skill brief", body=original_body)
        result = run_cli(root, "--add", "future-skill")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read_modules(base), MODULES + ["future-skill"])
        text = (new / "SKILL.md").read_text(encoding="utf-8")
        _, body = split_skill(text)
        self.assertTrue(body.startswith(PROMPT), repr(body))
        self.assertEqual(body.count(PROMPT), 1)
        self.assertIn(original_body, body)
        first_text = text
        first_json = (base / HUB / "modules.json").read_bytes()
        result = run_cli(root, "--add", "future-skill")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((new / "SKILL.md").read_text(encoding="utf-8"), first_text)
        self.assertEqual((base / HUB / "modules.json").read_bytes(), first_json)
        self.assertEqual(read_modules(base).count("future-skill"), 1)
        # A skill that already has the required link is not given a duplicate prompt.
        second = base / "second-skill"
        second_body = f"# Second\n\nSee {LINK}.\n"
        write_skill(base, "second-skill", "Second brief", body=second_body)
        result = run_cli(root, "--add", "second-skill")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read_modules(base), MODULES + ["future-skill", "second-skill"])
        self.assertEqual(split_skill((second / "SKILL.md").read_text(encoding="utf-8"))[1], second_body)
        # Minimal and CRLF skill files keep their frontmatter/line endings.
        tmp2, base2, root2 = self.fixture()
        minimal = base2 / "minimal-skill"
        minimal.mkdir()
        (minimal / "SKILL.md").write_text("---\nname: minimal-skill\ndescription: Minimal\n---", encoding="utf-8")
        result = run_cli(root2, "--add", "minimal-skill")
        self.assertEqual(result.returncode, 0, result.stderr)
        minimal_text = (minimal / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("description: Minimal\n---\n", minimal_text)
        self.assertTrue(split_skill(minimal_text)[1].startswith(PROMPT))
        crlf = base2 / "crlf-skill"
        crlf.mkdir()
        (crlf / "SKILL.md").write_bytes(b"---\r\nname: crlf-skill\r\ndescription: CRLF\r\n---\r\n\r\n# CRLF\r\n")
        result = run_cli(root2, "--add", "crlf-skill")
        self.assertEqual(result.returncode, 0, result.stderr)
        crlf_data = (crlf / "SKILL.md").read_bytes()
        self.assertIn(PROMPT.encode("utf-8"), crlf_data)
        self.assertIn(b"# CRLF\r\n", crlf_data)
        self.assertNotIn(b"\n", crlf_data.replace(b"\r\n", b""))

    def test_reject_path_traversal_and_bad_names(self):
        tmp, base, root = self.fixture()
        outside = tmp / "outside"
        write_skill(tmp, "outside", "Outside")
        before = (base / HUB / "modules.json").read_bytes()
        for bad in ["../outside", "bad/name", "bad\\name", "Upper", "bad_name", "bad.name", "..", "."]:
            with self.subTest(bad=bad):
                result = run_cli(root, "--add", bad)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual((base / HUB / "modules.json").read_bytes(), before)
                self.assertNotIn(PROMPT, (outside / "SKILL.md").read_text(encoding="utf-8"))
        good = (base / HUB / "modules.json").read_bytes()
        for modules in [["../outside"], ["Upper"], ["dup", "dup"], [HUB], "not-a-list"]:
            with self.subTest(modules=modules):
                (base / HUB / "modules.json").write_text(json.dumps({"modules": modules}), encoding="utf-8")
                result = run_cli(root)
                self.assertNotEqual(result.returncode, 0)
        (base / HUB / "modules.json").write_bytes(good)

    def test_reject_symlink_escape(self):
        tmp, base, root = self.fixture()
        outside = tmp / "outside-skill"
        write_skill(tmp, "outside-skill", "Outside")
        link = base / "link-skill"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt":
                self.skipTest("symlink creation not available")
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True)
            if not link.exists():
                self.skipTest("symlink/junction creation not available")
        set_modules(base, MODULES + ["link-skill"])
        self.assertNotEqual(run_cli(root).returncode, 0)
        set_modules(base, MODULES)
        self.assertNotEqual(run_cli(root, "--add", "link-skill").returncode, 0)

    def test_missing_dependency_and_bad_frontmatter(self):
        tmp, base, root = self.fixture()
        hub = base / HUB
        session = hub / "references" / "session.md"
        saved_session = session.read_bytes()
        session.unlink()
        self.assertNotEqual(run_cli(root).returncode, 0)
        session.write_bytes(saved_session)
        mod = base / MODULES[0] / "SKILL.md"
        saved_mod = mod.read_bytes()
        mod.write_text("---\nname: super-cad-preflight\ndescription: x\n---\n# no link\n", encoding="utf-8")
        self.assertNotEqual(run_cli(root).returncode, 0)
        mod.write_bytes(saved_mod)
        self.assertEqual(run_cli(root).returncode, 0)
        cases = [
            ("---\ndescription: x\n---\n# body\n", "missing name"),
            ("---\nname: super-cad-preflight\n---\n# body\n", "missing description"),
            ("---\nname: other-name\ndescription: x\n---\n# body\n", "name mismatch"),
            ("---\nname: super-cad-preflight\ndescription: |\n  x\n---\n# body\n", "multiline"),
            ("no frontmatter\n", "no frontmatter"),
        ]
        for content, label in cases:
            with self.subTest(label=label):
                mod.write_text(content, encoding="utf-8")
                self.assertNotEqual(run_cli(root).returncode, 0)
        mod.write_bytes(saved_mod)
        bad = base / "bad-frontmatter"
        bad.mkdir()
        (bad / "SKILL.md").write_text("---\nname: wrong\ndescription: x\n---\n# body\n", encoding="utf-8")
        before = (hub / "modules.json").read_bytes()
        self.assertNotEqual(run_cli(root, "--add", "bad-frontmatter").returncode, 0)
        self.assertEqual((hub / "modules.json").read_bytes(), before)
        self.assertNotIn(PROMPT, (bad / "SKILL.md").read_text(encoding="utf-8"))

    def test_zip_packaging_and_filtering(self):
        tmp, base, root = self.fixture()
        hub = base / HUB
        for folder, rel in RESOURCES:
            for member in (hub, base / MODULES[0]):
                path = member / folder / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("allowed resource\n", encoding="utf-8")
        deep = base / MODULES[1] / "assets" / "nested" / "deep.txt"
        deep.parent.mkdir(parents=True, exist_ok=True)
        deep.write_text("deep resource\n", encoding="utf-8")
        ignored = [
            hub / "README.md",
            hub / "references" / "debug.log",
            hub / "references" / "private.json",
            hub / "references" / ".hidden",
            hub / "references" / "__pycache__" / "x.pyc",
            hub / "scripts" / "tool.pyc",
            hub / "assets" / "floorplan.dwg",
            hub / "assets" / "floorplan.dxf",
            hub / "scripts" / "credentials.json",
            hub / "scripts" / ".env",
            hub / "tests" / "secret_test.py",
            base / MODULES[0] / "modules.json",
            base / MODULES[0] / "README.md",
            base / MODULES[0] / "assets" / "plan.dwg",
            base / MODULES[0] / "references" / "notes.log",
        ]
        for path in ignored:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("ignored\n", encoding="utf-8")
        out = tmp / "dist" / "bundle.zip"
        result = run_cli(root, "--zip", out)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(out.is_file())
        with zipfile.ZipFile(out) as archive:
            names = archive.namelist()
        expected = [
            f"{HUB}/SKILL.md", f"{HUB}/modules.json", f"{HUB}/references/session.md",
            f"{MODULES[0]}/SKILL.md", f"{MODULES[1]}/SKILL.md", f"{MODULES[2]}/SKILL.md",
            f"{MODULES[1]}/assets/nested/deep.txt",
        ]
        for folder, rel in RESOURCES:
            expected += [f"{HUB}/{folder}/{rel}", f"{MODULES[0]}/{folder}/{rel}"]
        for name in expected:
            self.assertIn(name, names)
        self.assertEqual({name.split("/", 1)[0] for name in names}, {HUB, *MODULES})
        for path in ignored:
            arcname = f"{path.relative_to(base).as_posix()}"
            self.assertNotIn(arcname, names)
        for name in names:
            parts = name.split("/")
            self.assertFalse(any(part.startswith(".") for part in parts), name)
            self.assertNotIn("__pycache__", parts, name)
            self.assertFalse(name.lower().endswith((".pyc", ".pyo", ".log", ".dwg", ".dxf")), name)
            self.assertNotIn("secret", name.lower(), name)
            self.assertNotIn("credential", name.lower(), name)
            self.assertNotIn("private", name.lower(), name)

    def test_zip_rejects_overwrite_and_member_paths(self):
        tmp, base, root = self.fixture()
        existing = tmp / "existing.zip"
        existing.write_bytes(b"original")
        result = run_cli(root, "--zip", existing)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(existing.read_bytes(), b"original")
        for target in [base / HUB / "out.zip", base / MODULES[0] / "out.zip"]:
            with self.subTest(target=target):
                result = run_cli(root, "--zip", target)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(target.exists())
        out = base / "bundle.zip"
        result = run_cli(root, "--zip", out)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(out.is_file())

    def test_release_zip_includes_root_license_and_provenance(self):
        tmp, base, root = self.fixture()
        for rel in ("LICENSE", "NOTICE.md", "README.md", "PROVENANCE.json", "install.ps1"):
            (root / rel).write_text(f"sample {rel}\n", encoding="utf-8")
        out = tmp / "release.zip"
        result = run_cli(root, "--zip", out)
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(out) as archive:
            names = set(archive.namelist())
        for rel in ("LICENSE", "NOTICE.md", "README.md", "PROVENANCE.json", "install.ps1"):
            self.assertIn(rel, names)
        self.assertIn(f"skills/{HUB}/SKILL.md", names)
        self.assertIn(f"skills/{MODULES[0]}/SKILL.md", names)


if __name__ == "__main__":
    unittest.main()
