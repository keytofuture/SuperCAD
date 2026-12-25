# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Create a single ledger before classification. Scope is append-only across revisions."""
import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from registration import align, translation_controls
from path_chain import trace

SUPPORTED_SUFFIXES=(".dwg",".dxf",".pdf",".xls",".xlsx")

def validate_source_key(name):
    """Accept only plain relative POSIX paths, never absolute or parent paths."""
    if not isinstance(name,str) or not name or "\x00" in name:
        raise ValueError("invalid relative source path")
    if "\\" in name or name.startswith("/") or name.endswith("/"):
        raise ValueError("invalid relative source path: "+repr(name))
    if any(part in ("",".","..") or ":" in part for part in name.split("/")):
        raise ValueError("invalid relative source path: "+repr(name))
    return name

def within_root(path,root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False

def discover_tree(source):
    """Recursively list supported inputs as (relative POSIX key, Path), sorted."""
    root=Path(source)
    if not root.is_dir():
        raise ValueError("missing input directory: "+str(source))
    root_real=root.resolve()
    seen,found=set(),[]
    def visit(directory):
        real=directory.resolve()
        if not within_root(real,root_real):
            raise ValueError("input directory escapes tree")
        if real in seen:
            return
        seen.add(real)
        try:
            entries=sorted(directory.iterdir(),key=lambda p:p.name)
        except OSError as exc:
            raise ValueError("unreadable input directory: "+str(exc))
        for entry in entries:
            if entry.is_symlink():
                try:
                    target=entry.resolve(strict=False)
                except OSError as exc:
                    raise ValueError("unreadable symlink: "+entry.name)
                if not within_root(target,root_real):
                    raise ValueError("symlink escapes input tree: "+entry.relative_to(root).as_posix())
            if entry.is_dir():
                visit(entry)
            elif entry.is_file() and not entry.name.startswith("~$") and entry.suffix.lower() in SUPPORTED_SUFFIXES:
                found.append((validate_source_key(entry.relative_to(root).as_posix()),entry))
    visit(root)
    return sorted(found,key=lambda item:item[0])

def company_rows(filename):
    import xlrd
    book = xlrd.open_workbook(str(filename), formatting_info=True)
    for index, sheet in enumerate(book.sheets(), 1):
        for i in range(sheet.nrows):
            cells = {str(j+1):str(cell.value).strip() for j,cell in enumerate(sheet.row(i))
                     if str(cell.value).strip()}
            if cells:
                yield dict(id=f"company/{index}/{i+1}", check="原行及子项适用性",
                           family="company", sources=[filename.name], sheet=sheet.name,
                           physical=i+1, cells=cells)

def _freeze_entries(entries, directory):
    hashes={}
    for key,f in entries:
        validate_source_key(key)
        if key in hashes or not f.is_file():
            raise ValueError("missing file or duplicate source key")
        hashes[key]=hashlib.sha256(f.read_bytes()).hexdigest()
    xls=[(key,f) for key,f in entries if Path(key).suffix.lower()==".xls"]
    multiple=len(xls)>1
    rows=[]
    for key,f in xls:
        group=[]
        for row in company_rows(f):
            row=dict(row)
            row["sources"]=[key]
            if multiple:
                row["id"]=key+"/"+row["id"]
            group.append(row)
        rows.extend(group)
    directory.mkdir(parents=True,exist_ok=True)
    for name,obj in (("sources",hashes),("company",rows)):
        with (directory/(name+".json")).open("x",encoding="utf8") as fh:
            json.dump(obj,fh,ensure_ascii=False,indent=1)
    return dict(files=len(hashes),physical_rows=len(rows))

def freeze(files, directory, root=None):
    files=[Path(f) for f in files]
    if not files:
        raise ValueError("no input files")
    if root is None:
        parents=[Path(os.path.abspath(f)).parent for f in files]
        entries=None
        if len(set(parents))>1:
            try:
                common=Path(os.path.commonpath([str(p) for p in parents]))
            except ValueError:
                common=None
            if common is not None and common!=common.parent:
                entries=[(validate_source_key(Path(os.path.abspath(f)).relative_to(common).as_posix()),f)
                         for f in files]
        if entries is None:
            entries=[(f.name,f) for f in files]
    else:
        root_path=Path(root)
        if not root_path.is_dir():
            raise ValueError("missing input directory: "+str(root))
        root_abs=Path(os.path.abspath(root_path))
        root_real=root_path.resolve()
        entries=[]
        for original in files:
            f=original
            if not f.is_absolute():
                cwd_candidate=Path(os.path.abspath(f))
                if not within_root(cwd_candidate.resolve(),root_real) and (root_abs/f).exists():
                    f=root_abs/f
            abs_f=Path(os.path.abspath(f))
            real_f=f.resolve()
            if not within_root(real_f,root_real):
                raise ValueError("input path escapes tree: "+f.name)
            try:
                key=abs_f.relative_to(root_abs).as_posix()
            except ValueError:
                key=real_f.relative_to(root_real).as_posix()
            entries.append((validate_source_key(key),f))
    return _freeze_entries(entries,Path(directory))

def freeze_tree(tree, directory):
    entries=discover_tree(tree)
    if not entries:
        raise ValueError("empty input tree")
    return _freeze_entries(entries,Path(directory))

def local_matches(local, peers, tolerance):
    """Test every nearby detail independently. Evidence is not a forced match."""
    results=[]
    for key, points in peers.items():
        try:
            left,right=translation_controls(local,points,tolerance)
            fit=align(left,right,tolerance)
            results.append(dict(key=key,controls=[(left[k],right[k])for k in fit["inliers"]],**fit))
        except ValueError as error:
            results.append(dict(key=key,gap=str(error)))
    return sorted(results,key=lambda row:(-len(row.get("controls",[])),row.get("rms",float("inf"))))

def branches(starts, edges, safe):
    """Test each terminal and avoid each door in turn. No inferred reversal from a single path."""
    starts=list(starts)
    destinations={k:v for k,v in safe.items() if isinstance(v,str) and v.strip()}
    result={s:dict(paths={},unreached=[],mandatory=[],reverse=[],gap="")for s in starts}
    for end,proof in destinations.items():
        for start,path in trace(starts,edges,{end:proof}).items():
            if "gap" in path:
                result[start]["unreached"].append(end)
            else:
                result[start]["paths"][end]=path
    pending={}
    for start,row in result.items():
        if not row["paths"]:
            row["gap"]="no path to a supported destination"
            continue
        first=next(iter(row["paths"].values()))
        for edge in first["segments"]:
            if edge["mode"]=="door":
                pending.setdefault(edge["door"],set()).add(start)
    for door,source in pending.items():
        without=[e for e in edges if e.get("door")!=door]
        for start,path in trace(source,without,destinations).items():
            if "gap" in path and start not in destinations:
                row=result[start]
                row["mandatory"].append(door)
                if all(door in p["reverse"] for p in row["paths"].values()):
                    row["reverse"].append(door)
    return result

def _file_map(files, expected):
    keys=list(expected)
    mapped={}
    if any('/' in k for k in keys):
        paths=[Path(os.path.abspath(f)) for f in files]
        common=Path(os.path.commonpath([p.parent for p in paths]))
        for root in (common,*common.parents):
            relative={p.relative_to(root).as_posix():p for p in paths}
            if len(relative)==len(paths) and relative.keys()==expected.keys():return relative
        raise ValueError('directory input set does not match manifest')
    for item in files:
        p=Path(item)
        if not p.is_file():
            raise ValueError("missing input file: "+str(p))
        if p.name not in expected or p.name in mapped:
            raise ValueError("unknown or duplicate input file: "+p.name)
        mapped[p.name]=p
    return mapped

def reconcile_inputs(directory, files, scope, frozen):
    expected=json.loads((directory/"sources.json").read_text(encoding="utf8"))
    if not isinstance(expected,dict) or not expected:
        raise ValueError("empty or invalid source manifest")
    for name in expected:
        validate_source_key(name)
    files=list(files)
    if not files:
        raise ValueError("no input files")
    mapped=_file_map(files,expected)
    current={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in mapped.items()}
    if expected!=current:
        raise ValueError("input set or checksum changed")
    def key(row):return row["id"],row["check"]
    required={key(r) for r in frozen}
    sheets=[(k,mapped[k]) for k in sorted(mapped) if Path(k).suffix.lower()==".xls"]
    multiple=len(sheets)>1
    companies={}
    for source_key,path in sheets:
        for row in company_rows(path):
            row=dict(row)
            row["sources"]=[source_key]
            if multiple:
                row["id"]=source_key+"/"+row["id"]
            companies[(row["id"],row["check"])]=row
    actual={key(x):x for x in scope if x["family"]=="company"}
    if not all(k in actual and r["sources"][0] in (actual[k].get("sources") or [])
               for k,r in companies.items()):
        raise ValueError("wrong company row or source")
    missing=(required|companies.keys())-{key(x) for x in scope}
    sources={n for r in scope for n in r["sources"]}
    unknown=sources-expected.keys()
    omitted=expected.keys()-sources
    if missing or unknown or omitted:
        raise ValueError(f"missing={len(missing)}, unknown sources={unknown}, omitted={omitted}")
    families=Counter(r["family"]for r in scope)
    return dict(keys=len(scope),observations=len(required),company=len(companies),families=dict(families))

if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory",type=Path)
    args.add_argument("files",nargs="*",type=Path)
    args.add_argument("--tree",type=Path,metavar="INPUT")
    a=args.parse_args()
    if a.tree is not None:
        if a.files:args.error("use either files or --tree")
        result=freeze_tree(a.tree,a.directory)
    else:
        if not a.files:args.error("files or --tree required")
        result=freeze(a.files,a.directory)
    print(json.dumps(result))

