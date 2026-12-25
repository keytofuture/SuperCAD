# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Render vetted comparison plates locally. No CAD, model or network calls."""
import argparse
import base64
from collections import Counter
import html
import json
from pathlib import Path
import sys

from check_coverage import check

GROUPS = ("图文不符", "疑似漏画", "用途冲突", "图元重叠", "待核实", "方案变化", "表达差异")
ASSET = Path(__file__).resolve().parents[1] / "assets" / "viewer.html"


def require(test, message):
    if not test:
        raise ValueError(message)


def strings(row, *keys):
    require(isinstance(row, dict), "记录须为对象")
    for key in keys:
        require(isinstance(row.get(key), str) and row[key].strip(), f"{row.get('id', '记录')} 缺少 {key}")


def read_json(path):
    return path.read_text(encoding="utf-8-sig")


def photo(root, name):
    from PIL import Image
    path = (root / name).resolve(strict=True)
    require(path.is_relative_to(root), "图证必须在报告底稿目录中")
    raw = path.read_bytes()
    with Image.open(path) as im:
        kind = im.format
        require(kind in ("PNG", "JPEG", "WEBP") and not getattr(im, 'is_animated', False), f"图证格式无效 {name}")
        im.load()
        require(im.convert("L").getextrema()[0] != im.convert("L").getextrema()[1], f"图证为纯色 {name}")
    return "data:image/" + kind.lower() + ";base64," + base64.b64encode(raw).decode("ascii")


def prepare(scan, report, root):
    problems = check(scan, report)
    require(not problems, "\n".join(problems))
    strings(report, "title", "old", "new", "basis", "summary")
    require(report["old"] != report["new"], "区分两版来源")
    area_of = {c["id"]: c["area"] for c in scan["candidates"]}
    output = {k: report[k] for k in ("title", "old", "new", "basis", "summary")}
    output["areas"] = [{k: a[k] for k in ("area", "status", "note")} for a in report["areas"]]
    counts, items, handoff = Counter(), [], []
    for item in report["items"]:
        strings(item, "id", "title", "category", "close")
        rid, cat = item["id"], item["category"]
        require(cat in GROUPS, f"{rid} 未定义分类 {cat}")
        require(isinstance(item.get("units"), list) and item["units"], f"{rid} 缺图证")
        obj = {k: item[k] for k in ("id", "title", "category", "close")}
        obj["units"] = []
        areas = set()
        for u in item["units"]:
            keys = ("area", "place", "locator", "old", "new", "prof", "action")
            strings(u, *keys, "image")
            require(u["area"] in scan["areas"], f"{rid} 图证范围未知")
            areas.add(u["area"])
            obj["units"].append({**{k: u[k] for k in keys}, "image": photo(root, u["image"])})
        require(all(area_of[ref] in areas for ref in item["refs"]), f"{rid} 引用范围缺少图证")
        items.append(obj)
        counts[cat] += 1
        if "question" in item:
            strings(item, "question")
            handoff.append({"compare_id":rid, "question":item["question"],
                            "observations":[{k:u[k] for k in ("area","place","locator","old","new","image")}
                                            for u in item["units"]]})
    output["items"] = items
    output["counts"] = {key: counts[key] for key in GROUPS if counts[key]}
    output["plates"] = sum(len(r["units"]) for r in items)
    output["examples"] = []
    if not items:
        samples = report.get("examples")
        require(isinstance(samples, list) and samples, "无事项时须提供对齐样图或受限说明图")
        for e in samples:
            strings(e, "caption", "image")
            output["examples"].append(dict(caption=e["caption"], image=photo(root,e["image"])))
    return output, handoff


def save_new(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("scan", "report", "html"):
        p.add_argument(key, type=Path)
    p.add_argument("--handoff", type=Path)
    args = p.parse_args()
    if args.handoff:
        require(args.handoff.resolve().parent == args.report.resolve().parent, "交接文件放在底稿同目录，以便解析图证")
        require(not args.handoff.exists() and args.handoff.resolve()!=args.html.resolve(), "交接文件已存在或与报告同名")
    scan = json.loads(read_json(args.scan))
    report = json.loads(read_json(args.report))
    data, selected = prepare(scan, report, args.report.resolve().parent)
    if args.handoff:
        require(selected, "没有填写 question 的交接事项")
        strings(report, "old_hash", "new_hash")
        pack = {k:report[k] for k in ("old","new","old_hash","new_hash","basis","areas")}
        pack["to_review"] = selected
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    page = ASSET.read_text(encoding="utf-8").replace("@@TITLE@@",html.escape(data["title"])).replace("@@JSON@@", raw)
    save_new(args.html, page)
    if args.handoff:
        save_new(args.handoff,json.dumps(pack,ensure_ascii=False,indent=2))
    print(len(data["areas"]), "个范围", len(data["items"]), "项", data["plates"], "组图证", data["counts"])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, ImportError) as exc:
        sys.exit(str(exc))
