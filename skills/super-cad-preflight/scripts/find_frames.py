# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""离线盘点图框候选。所有候选均须结合图签和图纸目录判读。"""
import argparse
import hashlib
import json
from pathlib import Path
import re


def rectangle(vertices):
    pts = [(round(x, 4), round(y, 4)) for x, y, *_ in vertices]
    if len(pts) == 5 and pts[-1] == pts[0]:
        pts.pop()
    if len(pts) != 4 or len(set(pts)) != 4:
        return None
    x, y = zip(*pts)
    if len(set(x)) == len(set(y)) == 2 and all(
            a[0] == b[0] or a[1] == b[1] for a, b in zip(pts, pts[1:] + pts[:1])):
        return [min(x), min(y), max(x), max(y)]


def pdf_frames(src, fraction):
    import pymupdf as pdf
    with pdf.open(src) as doc:
        if doc.needs_pass:
            raise ValueError("PDF 加密，无法读取")
        for i, page in enumerate(doc, 1):
            if page.rotation:
                page.remove_rotation()
            whole = page.rect
            seen = set()
            for path in page.get_drawings():
                items = path["items"]
                boxes = [list(e[1]) for e in items if e[0] == "re"]
                if len(items) in (3, 4) and all(e[0] == "l" for e in items):
                    if all(a[2] == b[1] for a, b in zip(items, items[1:])) and (
                            path.get("closePath") or items[-1][2] == items[0][1]):
                        boxes.append(rectangle([e[1] for e in items] + [items[-1][2]]))
                for box in boxes:
                    if not box or not whole.contains(pdf.Rect(box)):
                        continue
                    key = tuple(round(n, 2) for n in box)
                    if key in seen or pdf.Rect(box).get_area() < whole.get_area() * fraction:
                        continue
                    seen.add(key)
                    yield dict(page=i, frame=box, kind="矩形候选", page_rect=list(whole))
            yield dict(page=i, frame=list(whole), kind="原页范围，可能含多框", page_rect=list(whole))


def dxf_frames(src, pattern):
    import ezdxf
    from ezdxf import bbox
    doc = ezdxf.readfile(src)
    for layout in doc.layouts:
        for obj in layout.query("INSERT LWPOLYLINE"):
            d = obj.dxf
            block = d.get("name", "") if obj.dxftype() == "INSERT" else ""
            if not pattern.search(d.layer + " " + block):
                continue
            item = dict(layout=layout.name, handle=d.handle, layer=d.layer,
                        kind=obj.dxftype(), block=block)
            if block:
                item["attrs"] = [[a.dxf.tag, a.dxf.text] for a in obj.attribs]
                item["rotation"] = d.rotation
                item["scale"] = [d.xscale, d.yscale]
                ext = bbox.extents([obj])
                if ext.has_data:
                    item["frame"] = [ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y]
                item["note"] = "块包围框可能含属性、外伸标记，须复测纸张外框"
            elif obj.closed and not obj.has_arc:
                item["frame"] = rectangle(list(obj.vertices_in_wcs()))
                if not item["frame"]:
                    item["note"] = "非轴对齐矩形，需核对旋转或拼线"
            else:
                continue
            yield item


def inventory(src, fraction, names):
    suffix = src.suffix.lower()
    if suffix == ".pdf":
        rows = list(pdf_frames(src, fraction))
    elif suffix == ".dxf":
        rows = list(dxf_frames(src, re.compile(names, re.I)))
    else:
        raise ValueError("仅支持 PDF 或 DXF。DWG 在经核实的天正会话中取框。")
    for n, row in enumerate(rows, 1):
        row["id"] = f"F{n:04d}"
    return dict(source=src.name, source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                units="pt 左上原点，按可见方向" if suffix == ".pdf" else "所在空间原单位",
                candidates=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--names", default=r"图框|图签|图纸边框|title|frame|border|tukuang|(^|[-_ ])tk($|[-_ ])")
    cli.add_argument("--fraction", type=float, default=.015, help="PDF 矩形占整版面积的下限")
    args = cli.parse_args()
    if not 0 <= args.fraction <= 1:
        cli.error("面积比例应在 0 到 1 之间")
    result = inventory(args.source, args.fraction, args.names)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(len(result["candidates"]), "个候选，须核实外框、图签、相邻框和遗漏")

