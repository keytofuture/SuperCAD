# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Check paired native CAD screenshots and optionally publish a standalone offline viewer."""
import argparse
import base64
import csv
import json
import math
import sys
from pathlib import Path

from PIL import Image

REQUIRED = ("id", "stage", "cx", "cy", "width", "height", "png")
FIELDS = ("zone", "text", "risk", "large", "note")
DISPLAY_MODES = ("pair", "single", "hold")


def _reject_constant(text):
    raise ValueError("不支持的数值 " + text)


def parse_boxes(raw, size):
    try:
        data = json.loads(raw, parse_constant=_reject_constant)
    except ValueError as err:
        raise ValueError(f"boxes 不是有效 JSON：{err}") from err
    if not isinstance(data, list) or not data:
        raise ValueError("boxes 需要非空 JSON 数组")
    width, height = size
    boxes = []
    for item in data:
        if not isinstance(item, list) or len(item) != 4:
            raise ValueError("boxes 每项必须是 [x,y,w,h]")
        for val in item:
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError("boxes 坐标必须为数值")
            if isinstance(val, float) and not math.isfinite(val):
                raise ValueError("boxes 坐标必须为有限数值")
        x, y, w, h = item
        if x < 0 or y < 0 or w <= 0 or h <= 0:
            raise ValueError("boxes 起点不能为负且宽高必须为正")
        if x + w > width or y + h > height:
            raise ValueError("boxes 超出 PNG 边界")
        boxes.append(item)
    return boxes


def check_png(path):
    with Image.open(path) as im:
        if im.format != "PNG" or getattr(im, "is_animated", False):
            raise ValueError("需要静态 PNG")
        im.verify()
    with Image.open(path) as im:
        im.load()
        rgba = im.convert("RGBA")
        ext = rgba.getextrema()
        if ext[3][1] == 0 or all(lo == hi for lo, hi in ext[:3]):
            raise ValueError("截图全透明或为单色")
        return im.size


def read_views(manifest):
    groups, used = {}, set()
    with manifest.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f, strict=True)
        headers = rows.fieldnames or []
        if len(set(headers)) != len(headers) or not set(REQUIRED).issubset(headers):
            raise ValueError("表头重复或缺列，需要 " + ",".join(REQUIRED))
        for row in rows:
            key = (row.get("id") or "").strip()
            stage = (row.get("stage") or "").strip()
            try:
                if None in row or any(not (row[k] or "").strip() for k in REQUIRED):
                    raise ValueError("多余列或必需字段为空")
                if stage not in ("A", "B", "C"):
                    raise ValueError("stage 仅允许 A/B/C")
                coords = [float(row[k]) for k in REQUIRED[2:6]]
                if not all(map(math.isfinite, coords)) or min(coords[2:]) <= 0:
                    raise ValueError("视口值无效")
                raw = Path(row["png"].strip())
                if raw.drive or raw.root:
                    raise ValueError("png 需要相对路径")
                path = (manifest.parent / raw).resolve(strict=True)
                if not path.is_relative_to(manifest.parent) or not path.is_file():
                    raise ValueError("图片应位于清单目录或其子目录")
                stat = path.stat()
                identity = (stat.st_dev, stat.st_ino) if stat.st_ino else path
                if identity in used:
                    raise ValueError("复用了同一截图文件")
                used.add(identity)
                size = check_png(path)
                group = groups.setdefault(key, dict(id=key, view=coords, size=size, files={}))
                if stage in group["files"]:
                    raise ValueError("同编号阶段重复")
                if size != group["size"]:
                    raise ValueError("像素尺寸不匹配")
                if any(abs(a - b) > 1e-5 for a, b in zip(coords, group["view"])):
                    raise ValueError("视口中心或宽高不匹配")
                for name in FIELDS:
                    val = (row.get(name) or "").strip()
                    if val:
                        if name in ("risk", "large") and val not in ("0", "1"):
                            raise ValueError(name + " 应填 0 或 1")
                        if val != group.setdefault(name, val):
                            raise ValueError("同位置元数据不一致 " + name)
                display = (row.get("display") or "").strip()
                if display:
                    if display not in DISPLAY_MODES:
                        raise ValueError("display 仅允许 pair/single/hold")
                    if display != group.setdefault("display", display):
                        raise ValueError("同编号 display 不一致")
                raw_boxes = (row.get("boxes") or "").strip()
                if raw_boxes:
                    group.setdefault("boxes", {})[stage] = parse_boxes(raw_boxes, size)
                group["files"][stage] = path
            except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as err:
                raise ValueError(f"第 {rows.line_num} 行 {key}/{stage}：{err}") from err
    if not groups:
        raise ValueError("没有截图记录")
    stages = "ABC" if any("B" in g["files"] for g in groups.values()) else "AC"
    for g in groups.values():
        missing = set(stages) - set(g["files"])
        if missing:
            raise ValueError(f"{g['id']} 缺少阶段 " + ",".join(sorted(missing)))
        if "display" in g or "boxes" in g:
            missing_boxes = set(stages) - set(g.get("boxes", {}))
            if missing_boxes:
                raise ValueError(f"{g['id']} 缺少阶段 boxes " + ",".join(sorted(missing_boxes)))
            g.setdefault("display", "pair")
    return list(groups.values()), stages


def publish(groups, output):
    if output.suffix.lower() != ".html":
        raise ValueError("输出文件应为新的 .html 文件")
    template = (Path(__file__).resolve().parents[1] / "assets" / "compare.html").read_text(encoding="utf-8")
    before, after = template.split("@@VIEWS@@")
    # Exclusive creation protects earlier reports and CAD evidence.
    with output.open("x", encoding="utf-8") as f:
        try:
            f.write(before + "[")
            for i, group in enumerate(groups):
                files = {k: "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
                         for k, p in group["files"].items()}
                data = json.dumps(dict(group, files=files), ensure_ascii=False).replace("<", "\\u003c")
                f.write(("," if i else "") + data)
            f.write("]" + after)
        except Exception:
            f.close()
            output.unlink(missing_ok=True)
            raise


def main():
    parser = argparse.ArgumentParser(description="核对 CAD 实机截图与视口，可选生成离线 HTML")
    parser.add_argument("csv", type=Path, help="每个位置每个阶段一行的 UTF-8 CSV")
    parser.add_argument("--html", type=Path, help="生成新的独立 HTML，拒绝覆盖已有文件")
    args = parser.parse_args()
    try:
        groups, stages = read_views(args.csv.resolve(strict=True))
        if args.html:
            publish(groups, args.html)
        print(f"{len(groups)} 个位置，{len(groups)*len(stages)} 张 PNG，阶段 {stages}。请人工核对文字显影、归属及截图来源。")
        return 0
    except (ValueError, OSError, csv.Error) as err:
        print(f"未通过：{err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
