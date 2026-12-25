#!/usr/bin/env python3
# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Register a user-provided titleblock DWG locally into super-cad-residential."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import frame_check

USER_DIR = SCRIPT_DIR.parent / "assets" / "templates" / "user"


def register_titleblock(
    dwg_source: Path,
    spec_path: Path = None,
    name: str = "A1图框",
    paper=None,
    usable=None,
    reserved=None,
    frame_layer: str = "A-图框",
    stamp_name: str = "图签",
    stamp_layer: str = "A-图框文字",
    title_attr: str = "图纸名称",
    discipline_attr: str = "专业",
    target_dir: Path = None,
):
    src = Path(dwg_source)
    if not src.is_file():
        raise FileNotFoundError(f"图框文件不存在：{src}")
    if src.suffix.lower() not in (".dwg", ".dxf"):
        raise ValueError("仅支持 .dwg 或 .dxf 图框文件")

    dest_dir = Path(target_dir) if target_dir else USER_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_dwg = dest_dir / src.name
    if src.resolve() != dest_dwg.resolve():
        shutil.copy2(src, dest_dwg)

    sha256 = hashlib.sha256(dest_dwg.read_bytes()).hexdigest()

    if spec_path is not None:
        config = json.loads(Path(spec_path).read_text(encoding="utf-8-sig"))
        config["mode"] = "custom"
        config["dwg"] = dest_dwg.name
        config["sha256"] = sha256
    else:
        paper_vals = [float(v) for v in (paper or [841.0, 594.0])]
        usable_vals = [float(v) for v in (usable or [25.0, 10.0, paper_vals[0] - 90.0, paper_vals[1] - 10.0])]
        frame_check.coords(paper_vals, 2)
        frame_check.coords(usable_vals, 4)
        opt = {
            "name": name,
            "paper": paper_vals,
            "usable": usable_vals,
            "reserved": [[float(x) for x in r] for r in (reserved or [])],
            "offset": [0.0, 0.0],
        }
        config = {
            "schema_version": 1,
            "mode": "custom",
            "dwg": dest_dwg.name,
            "sha256": sha256,
            "frame_layer": frame_layer,
            "stamp_layer": stamp_layer,
            "stamp_name": stamp_name,
            "title_attr": title_attr,
            "discipline_attr": discipline_attr,
            "placeholder_values": ["必填", "非必填", "选填", "TBD", "待填"],
            "options": [opt],
        }

    # Validate full schema & geometry before writing
    for key in ("frame_layer", "stamp_layer", "stamp_name"):
        val = config.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"图框配置缺少有效非空字段：{key}")
    options = config.get("options")
    if not isinstance(options, list) or not options:
        raise ValueError("图框配置 options 必须为非空数组")
    seen_names = set()
    for opt in options:
        if not isinstance(opt, dict):
            raise ValueError("图框 options 条目必须为对象")
        opt_name = opt.get("name")
        if not isinstance(opt_name, str) or not opt_name.strip():
            raise ValueError("图框幅面缺少有效 name")
        if opt_name in seen_names:
            raise ValueError(f"图框幅面名称重复：{opt_name}")
        seen_names.add(opt_name)
        pw, ph = frame_check.coords(opt["paper"], 2)
        ux1, uy1, ux2, uy2 = frame_check.coords(opt["usable"], 4)
        if ux1 < 0 or uy1 < 0 or ux2 > pw or uy2 > ph:
            raise ValueError(f"图框 {opt_name} 的 usable 超出 paper 纸面边界")
        for r in opt.get("reserved", []):
            rx1, ry1, rx2, ry2 = frame_check.coords(r, 4)
            if rx1 < 0 or ry1 < 0 or rx2 > pw or ry2 > ph:
                raise ValueError(f"图框 {opt_name} 的 reserved 保留区超出 paper 纸面边界")

    out_json = dest_dir / "user_frames.json"
    out_json.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Round-trip verify via frame_check
    loaded = frame_check.catalogue(config_path=out_json)
    return {"config": str(out_json), "dwg": str(dest_dwg), "sha256": sha256, "options": len(loaded)}


def main():
    parser = argparse.ArgumentParser(description="为 SuperCAD 注册本地自定义图框 DWG（仅保存在本地 user/ 目录，不上云）")
    parser.add_argument("--dwg", required=True, help="你的自定义图框 DWG/DXF 文件路径")
    parser.add_argument("--spec", help="可选：多幅面 JSON 配置文件路径（参考 frames.example.json）")
    parser.add_argument("--name", default="A1图框", help="单幅面登记时的图框名称（默认 A1图框）")
    parser.add_argument("--paper", nargs=2, type=float, metavar=("W", "H"), help="纸面宽、高（毫米），如 841 594")
    parser.add_argument("--usable", nargs=4, type=float, metavar=("X1", "Y1", "X2", "Y2"), help="净排版区（毫米）")
    parser.add_argument("--frame-layer", default="A-图框", help="图框所在图层名")
    parser.add_argument("--stamp-name", default="图签", help="图签块名称")
    parser.add_argument("--stamp-layer", default="A-图框文字", help="图签所在图层名")
    parser.add_argument("--title-attr", default="图纸名称", help="图签中的图名属性键")
    parser.add_argument("--discipline-attr", default="专业", help="图签中的专业属性键")
    args = parser.parse_args()

    result = register_titleblock(
        dwg_source=Path(args.dwg),
        spec_path=Path(args.spec) if args.spec else None,
        name=args.name,
        paper=args.paper,
        usable=args.usable,
        frame_layer=args.frame_layer,
        stamp_name=args.stamp_name,
        stamp_layer=args.stamp_layer,
        title_attr=args.title_attr,
        discipline_attr=args.discipline_attr,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
