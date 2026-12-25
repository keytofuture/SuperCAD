# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""通用横幅选型、用户自配图框回读与占位检查。纸面和模型空间均用毫米。"""
from itertools import combinations
import hashlib
import json
from math import isfinite
from pathlib import Path
import sys

TEMPLATES_ROOT = Path(__file__).resolve().parents[1] / "assets" / "templates"
USER_CONFIG = TEMPLATES_ROOT / "user" / "user_frames.json"
ISO_CONFIG = TEMPLATES_ROOT / "frames.iso.json"


def load_frame_config(config_path=None):
    """优先加载用户自定义图框配置；未配置时自动降级为内置国标 ISO 通用纸幅。"""
    if config_path is not None:
        cfg_file = Path(config_path)
    elif USER_CONFIG.is_file():
        cfg_file = USER_CONFIG
    else:
        cfg_file = ISO_CONFIG

    data = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
    mode = data.get("mode", "custom" if data.get("dwg") else "iso_generic")
    if mode == "custom" and data.get("dwg"):
        dwg_rel = str(data["dwg"]).strip()
        dwg_raw = Path(dwg_rel)
        if not dwg_rel or dwg_raw.is_absolute() or ".." in dwg_raw.parts:
            raise ValueError(f"用户图框路径非法（禁止绝对路径或目录穿越）：{dwg_rel}")
        cfg_dir = cfg_file.parent.resolve(strict=True)
        dwg_path = cfg_file.parent / dwg_raw
        if dwg_path.is_symlink():
            raise ValueError(f"用户图框禁止使用符号链接：{dwg_rel}")
        if not dwg_path.is_file():
            raise ValueError(f"未找到用户配置的图框 DWG：{dwg_path}")
        resolved_dwg = dwg_path.resolve(strict=True)
        if not resolved_dwg.is_relative_to(cfg_dir):
            raise ValueError(f"用户图框路径越界：{dwg_rel}")
        expected_sha = data.get("sha256")
        if expected_sha:
            actual_sha = hashlib.sha256(resolved_dwg.read_bytes()).hexdigest()
            if actual_sha != expected_sha:
                raise ValueError("用户图框文件与索引哈希不一致，请重新运行 setup_titleblock.py 登记")
    data["_mode"] = mode
    data["_config_path"] = str(cfg_file)
    return data


def catalogue(config_path=None):
    """返回可用图框幅面列表（用户自配优先，否则返回国标 ISO 12 种通用纸幅）。"""
    return load_frame_config(config_path)["options"]


def positive(*values):
    if not all(type(v) in (int, float) and isfinite(v) and v > 0 for v in values):
        raise ValueError("宽、高与比例分母须为有限正数")


def coords(v, n=4):
    if not isinstance(v, (list, tuple)) or len(v) != n or not all(
        type(i) in (int, float) and isfinite(i) for i in v
    ):
        raise ValueError("坐标不完整")
    if n == 4:
        positive(v[2] - v[0], v[3] - v[1])
    return v


def choose_frame(options, width, height, scale):
    """先用排版总宽高初选最小面积可用幅面。避让盖章位和图签需另按各区实测复核。"""
    positive(width, height, scale)
    candidates = []
    for opt in options:
        x, y, X, Y = coords(opt["usable"])
        w, h = coords(opt["paper"], 2)
        positive(w, h)
        if width <= (X - x) * scale and height <= (Y - y) * scale:
            candidates.append((w * h, opt["name"]))
    if not candidates:
        raise ValueError("给定幅面无法按原比例排下，须重新排版或分幅")
    return min(candidates)[1]


def audit_frame(option, scale, origin, boxes):
    positive(scale)
    x, y = coords(origin, 2)
    if not isinstance(boxes, dict) or not boxes:
        return ["缺少重开实测排版区域"]

    def paper(rect):
        u, v, U, V = coords(rect)
        return x + u * scale, y + v * scale, x + U * scale, y + V * scale

    def overlap(a, b):
        return all(min(a[i + 2], b[i + 2]) - max(a[i], b[i]) > 0.01 for i in (0, 1))

    u, v, U, V = paper(option["usable"])
    errors = []
    for name, box in boxes.items():
        a, b, A, B = coords(box)
        if min(a - u, b - v, U - A, V - B) < -0.01:
            errors.append(f"{name} 侵入图签、装订边或超出有效范围")
        if any(overlap(box, paper(r)) for r in option.get("reserved", [])):
            errors.append(f"{name} 占用预留区")
    for i, j in combinations(boxes, 2):
        if overlap(boxes[i], boxes[j]):
            errors.append(f"{i} 与 {j} 分区重叠")
    return errors


def verify_sheet(frame, config_path=None):
    """校验成图套框与分区回读结果；兼容用户自定义图框与内置 ISO 通用模式。"""
    try:
        if not isinstance(frame, dict):
            return ["缺套框回读"]
        cfg = load_frame_config(config_path)
        options = cfg["options"]
        mode = cfg["_mode"]
        option = next((o for o in options if o["name"] == frame.get("name")), None)
        if not option:
            return ["缺有效图框名称，或与已配置图框索引不符"]

        scale = frame["scale"]
        x, y, X, Y = coords(frame["outer"])
        issues = audit_frame(option, scale, [x, y], frame["boxes"])
        w, h = option["paper"]
        if max(abs(X - x - w * scale), abs(Y - y - h * scale)) > 0.01:
            issues.append("图框外廓与幅面或比例不符")

        expected_frame_layer = cfg.get("frame_layer", "A-图框")
        if expected_frame_layer and frame.get("frame_layer") != expected_frame_layer:
            issues.append(f"图框图层应为 {expected_frame_layer}")

        title = frame.get("title", "")
        if not isinstance(title, str) or not title.strip():
            issues.append("缺少主图名")

        stamp = frame.get("stamp")
        if mode == "custom":
            if not isinstance(stamp, dict):
                issues.append("已配置自定义图框但缺少图签回读")
            else:
                u, v = coords(stamp["point"], 2)
                exp_name = option.get("stamp_block") or cfg.get("stamp_name")
                exp_layer = cfg.get("stamp_layer")
                if exp_name and stamp.get("name") != exp_name:
                    issues.append(f"图签块名应为 {exp_name}")
                if exp_layer and stamp.get("layer") != exp_layer:
                    issues.append(f"图签图层应为 {exp_layer}")
                if max(abs(u - X), abs(v - y)) > 0.01:
                    issues.append("图签基点未对齐外框右下角")
                attrs = stamp.get("attrs", {})
                placeholders = set(cfg.get("placeholder_values", ["必填", "非必填", "选填", "TBD", "待填"]))
                if not isinstance(attrs, dict) or not attrs:
                    issues.append("图签属性为空")
                elif any(not isinstance(t, str) or t.strip() in placeholders for t in attrs.values()):
                    issues.append("图签属性残留占位词")
                else:
                    title_key = cfg.get("title_attr")
                    disc_key = cfg.get("discipline_attr")
                    if title_key and title_key in attrs and attrs.get(title_key) != title:
                        issues.append("主图名与图签属性不一致")
                    if disc_key and disc_key in attrs and not attrs.get(disc_key, "").strip():
                        issues.append("图签缺少专业字段")
        elif stamp is not None:
            # ISO generic mode: if user still supplied a stamp object, validate non-placeholder values
            attrs = stamp.get("attrs", {}) if isinstance(stamp, dict) else {}
            if isinstance(attrs, dict) and any(
                not isinstance(t, str) or t.strip() in ("必填", "非必填", "选填") for t in attrs.values()
            ):
                issues.append("图签属性残留占位词")

        if not frame["boxes"].get("主图") or len(frame["boxes"]) < 2:
            issues.append("将主图与图名等独立内容分区回读")
        return issues
    except (KeyError, TypeError, AttributeError, OSError, ValueError) as exc:
        return [f"套框字段或配置错误 {exc}"]


if __name__ == "__main__":
    raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    cfg_arg = sys.argv[2] if len(sys.argv) > 2 else None
    problems = verify_sheet(raw, config_path=cfg_arg)
    print(json.dumps({"issues": problems}, ensure_ascii=False))
    sys.exit(int(bool(problems)))
