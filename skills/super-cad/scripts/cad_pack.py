#!/usr/bin/env python3
# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Validate, extend and package the super-cad skill bundle."""
import argparse, json, os, re, sys, zipfile
from pathlib import Path

HUB = "super-cad"
LINK = "../super-cad/references/session.md"
PROMPT = "执行前读取并遵守[SuperCAD 共用规则](../super-cad/references/session.md)，实际调用 CAD 后按该规则留图。"
NAME_RE = re.compile(r"[a-z0-9-]+")
ALLOWED = ("agents", "references", "assets", "scripts", "tests")
ROOT_RELEASE_FILES = ("LICENSE", "NOTICE.md", "README.md", "PROVENANCE.json", "install.ps1")
DRAWINGS = (".dwg", ".dxf", ".dwf", ".dwl", ".dwl2", ".dgn", ".rvt", ".skp")

class PackError(Exception): pass
def _inside(path, base):
    resolved, base_res = path.resolve(strict=True), base.resolve(strict=True)
    if resolved != base_res and not resolved.is_relative_to(base_res): raise PackError(f"path escapes root: {path}")
    return resolved
def _safe_file(path, base):
    if not path.is_file(): raise PackError(f"missing file: {path}")
    _inside(path, base)
    return path
def _check_dir(path, base, name):
    if name not in {p.name for p in base.iterdir()} or path.is_symlink() or not path.is_dir(): raise PackError(f"missing or invalid module directory: {name}")
    _inside(path, base)
def _find_base(root):
    root = Path(root)
    for base in (root, root / "skills"):
        if (base / HUB).is_dir(): return base.resolve(strict=True)
    raise PackError(f"{HUB} not found under {root}")
def _load_modules(base):
    hub = base / HUB
    _check_dir(hub, base, HUB)
    data = json.loads(_safe_file(hub / "modules.json", hub).read_bytes().decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("modules"), list): raise PackError("modules.json must contain a modules list")
    seen = {HUB}
    for name in data["modules"]:
        if not isinstance(name, str) or not NAME_RE.fullmatch(name) or name in seen:
            raise PackError(f"invalid or duplicate module name: {name!r}")
        seen.add(name)
    return data, list(data["modules"])
def _parse_skill(path, base, expected):
    text = _safe_file(path, base).read_bytes().decode("utf-8")
    lines = text.splitlines(keepends=True)
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r\n") == "---"), None)
    if not lines or lines[0].rstrip("\r\n") != "---" or end is None:
        raise PackError(f"{path}: invalid YAML frontmatter")
    meta = {}
    for line in lines[1:end]:
        raw = line.rstrip("\r\n")
        if not raw.strip() or raw.lstrip().startswith("#"): continue
        match = re.match(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)\Z", raw)
        if not match: raise PackError(f"{path}: invalid frontmatter line")
        key, val = match.group(1), match.group(2).strip()
        if val[:1] in "\"'":
            if len(val) < 2 or val[-1] != val[0]: raise PackError(f"{path}: invalid frontmatter field {key}")
            val = val[1:-1].strip()
        if not val or val[0] in "|>" or key in meta: raise PackError(f"{path}: invalid frontmatter field {key}")
        meta[key] = val
    if "name" not in meta or "description" not in meta: raise PackError(f"{path}: missing name or description")
    if meta["name"] != expected or not NAME_RE.fullmatch(meta["name"]): raise PackError(f"{path}: name must match directory {expected}")
    body_start = sum(len(line) for line in lines[:end + 1])
    return {"text": text, "body": text[body_start:], "body_start": body_start, "description": meta["description"]}
def _validate_member(base, name):
    member = base / name
    _check_dir(member, base, name)
    info = _parse_skill(member / "SKILL.md", member, name)
    if name == HUB: _safe_file(member / "references" / "session.md", member)
    elif LINK not in info["body"]: raise PackError(f"{name}: SKILL.md body must reference {LINK}")
    return info
def _validate_all(base, names):
    return {name: _validate_member(base, name) for name in [HUB] + names}
def _inject(path, info):
    text, body = info["text"], info["body"]
    nl = "\r\n" if "\r\n" in text else "\n"
    prefix = text[:info["body_start"]]
    if not prefix.endswith(("\n", "\r")): prefix += nl
    sep = nl if body[:1] in ("\n", "\r") else nl + nl
    path.write_bytes((prefix + PROMPT + sep + body).encode("utf-8"))
def _ignored(name):
    low = name.lower()
    if name.startswith((".", "~$")) or name in ("__pycache__", "logs", "log", "Thumbs.db", "desktop.ini") or low in ("id_rsa", "id_ed25519", "credentials.json", "secrets.json"): return True
    if low.endswith((".pyc", ".pyo", ".log", ".tmp", ".bak", ".swp", ".env", ".key", ".pem", ".p12", ".pfx", ".kdbx") + DRAWINGS): return True
    if re.search(r"\.log(?:\.\d+)?$", low) or ".log." in low or ".local." in low or low.endswith(".local"): return True
    return bool(re.search(r"(^|[._-])(secret|secrets|credential|credentials|passwd|password|private|local|token|apikey|api[_-]?key|access[_-]?key)([._-]|$)", low))
def _collect(base, names, repo_root=None):
    entries = []
    include_repo_root = (
        repo_root is not None
        and repo_root.resolve(strict=True) != base.resolve(strict=True)
        and (repo_root / "LICENSE").is_file()
    )
    prefix = "skills/" if include_repo_root else ""
    if include_repo_root:
        for rel_name in ROOT_RELEASE_FILES:
            rf = repo_root / rel_name
            if rf.is_file() and not rf.is_symlink():
                _inside(rf, repo_root)
                entries.append((rf, rel_name))
    for name in [HUB] + names:
        member = base / name
        entries.append((_safe_file(member / "SKILL.md", member), f"{prefix}{name}/SKILL.md"))
        if name == HUB: entries.append((_safe_file(member / "modules.json", member), f"{prefix}{name}/modules.json"))
        for folder in ALLOWED:
            start = member / folder
            if not start.exists() and not start.is_symlink(): continue
            _inside(start, member)
            if not start.is_dir(): continue
            for dirpath, dirnames, filenames in os.walk(start, followlinks=False):
                dirnames[:] = [dn for dn in sorted(dirnames) if not _ignored(dn) and not ((Path(dirpath) / dn).is_symlink() and _inside(Path(dirpath) / dn, member))]
                for fn in sorted(filenames):
                    if _ignored(fn): continue
                    p = Path(dirpath) / fn
                    _inside(p, member)
                    if p.is_file(): entries.append((p, f"{prefix}{name}/{p.relative_to(member).as_posix()}"))
    return entries
def _make_zip(base, names, target, repo_root=None):
    target = Path(target)
    resolved = target.resolve(strict=False)
    if target.exists() or target.is_symlink(): raise PackError(f"refusing to overwrite existing zip: {target}")
    for name in [HUB] + names:
        member = (base / name).resolve(strict=True)
        if resolved == member or resolved.is_relative_to(member): raise PackError(f"refusing to write zip inside member: {name}")
    entries = _collect(base, names, repo_root=repo_root)
    target.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as zf:
            created = True
            for path, arcname in entries: zf.write(path, arcname)
    except (OSError, zipfile.BadZipFile) as exc:
        if created:
            try: target.unlink()
            except OSError: pass
        raise PackError(f"cannot write zip {target}: {exc}") from exc

def run(args):
    root = args.root if args.root is not None else Path(__file__).resolve().parents[2]
    base = _find_base(root)
    data, names = _load_modules(base)
    if args.add is not None:
        add = args.add
        if not NAME_RE.fullmatch(add): raise PackError(f"invalid skill name: {add!r}")
        _validate_all(base, names)
        if add != HUB and add not in names:
            member = base / add
            _check_dir(member, base, add)
            info = _parse_skill(member / "SKILL.md", member, add)
            if LINK not in info["body"]: _inject(member / "SKILL.md", info)
            data["modules"].append(add)
            names = data["modules"]
            (base / HUB / "modules.json").write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    infos = _validate_all(base, names)
    if args.zip is not None: _make_zip(base, names, args.zip, repo_root=Path(root))
    for name in [HUB] + names: print(f"{name}: {infos[name]['description']}")
    return 0

def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate and package super-cad skills.")
    parser.add_argument("--root", type=Path, default=None, help="project or skills root")
    parser.add_argument("--add", metavar="NAME", help="add an existing sibling skill")
    parser.add_argument("--zip", metavar="PATH", type=Path, help="write a zip bundle")
    args = parser.parse_args(argv)
    try: return run(args)
    except (PackError, OSError, UnicodeError, json.JSONDecodeError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
if __name__ == "__main__":
    raise SystemExit(main())
