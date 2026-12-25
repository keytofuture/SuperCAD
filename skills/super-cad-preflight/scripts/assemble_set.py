#!/usr/bin/env python3
# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""按清单将单页 PDF 图纸合并为带中文书签的合册。"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

try:
    import pymupdf
except ImportError:  # 兼容旧版 PyMuPDF
    import fitz as pymupdf

MM_PER_POINT = 25.4 / 72.0
SIZE_TOLERANCE_MM = 1.0
_RENDER_MATRIX = pymupdf.Matrix(144 / 72.0, 144 / 72.0)
_REMOTE_PATH = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_REQUIRED_FIELDS = ("order", "number", "title", "pdf", "width_mm", "height_mm")


class AssembleError(Exception):
    """可直接展示给用户的错误。"""


@dataclass(frozen=True)
class Sheet:
    order: int
    number: str
    title: str
    path: Path
    width_mm: float
    height_mm: float

    @property
    def bookmark(self) -> str:
        return f"{self.number} {self.title}"


def _positive_mm(value: object, index: int, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AssembleError(f"清单第 {index} 项 {field} 必须是正有限数字")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise AssembleError(f"清单第 {index} 项 {field} 必须是正有限数字") from exc
    if not math.isfinite(number) or number <= 0:
        raise AssembleError(f"清单第 {index} 项 {field} 必须是正有限数字")
    return number


def _resolve_pdf_path(root: Path, raw: object, index: int, seen: set[str]) -> Path:
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise AssembleError(f"清单第 {index} 项 pdf 必须是非空的本地相对路径")
    if _REMOTE_PATH.match(raw) or raw.startswith(("/", "\\")):
        raise AssembleError(f"清单第 {index} 项 pdf 必须是清单目录下的本地相对路径：{raw}")
    relative = Path(raw)
    if relative.is_absolute() or relative.drive or relative.root:
        raise AssembleError(f"清单第 {index} 项 pdf 必须是清单目录下的本地相对路径：{raw}")
    try:
        resolved = (root / relative).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise AssembleError(f"清单第 {index} 项 PDF 不存在或无法访问：{raw}") from exc
    if not resolved.is_relative_to(root):
        raise AssembleError(f"清单第 {index} 项 PDF 不在清单目录下：{raw}")
    if not resolved.is_file():
        raise AssembleError(f"清单第 {index} 项 PDF 不是本地文件：{raw}")
    key = os.path.normcase(str(resolved))
    if key in seen:
        raise AssembleError(f"清单第 {index} 项 PDF 与其他图纸重复：{raw}")
    seen.add(key)
    return resolved


def _load_sheets(manifest_arg: str) -> tuple[Path, list[Sheet]]:
    raw_manifest = Path(manifest_arg)
    if not raw_manifest.is_file():
        raise AssembleError(f"清单不存在或不是文件：{manifest_arg}")
    try:
        manifest = raw_manifest.resolve(strict=True)
        text = manifest.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise AssembleError(f"无法以 UTF-8 读取清单：{exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AssembleError(
            f"清单不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列）：{exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise AssembleError("清单根节点必须是 JSON 对象")
    raw_sheets = data.get("sheets")
    if not isinstance(raw_sheets, list):
        raise AssembleError("清单必须包含 sheets 数组")
    if not raw_sheets:
        raise AssembleError("清单为空，至少需要一张图纸")

    root = manifest.parent
    sheets: list[Sheet] = []
    seen_paths: set[str] = set()
    seen_numbers: set[str] = set()
    for index, item in enumerate(raw_sheets, 1):
        if not isinstance(item, dict):
            raise AssembleError(f"清单第 {index} 项必须是对象")
        missing = [field for field in _REQUIRED_FIELDS if field not in item]
        if missing:
            raise AssembleError(f"清单第 {index} 项缺少字段：{', '.join(missing)}")
        order = item["order"]
        if isinstance(order, bool) or not isinstance(order, int):
            raise AssembleError(f"清单第 {index} 项 order 必须是整数")
        number = item["number"]
        if not isinstance(number, str) or not number.strip():
            raise AssembleError(f"清单第 {index} 项图号不能为空")
        number = number.strip()
        if number in seen_numbers:
            raise AssembleError(f"图号重复：{number}")
        title = item["title"]
        if not isinstance(title, str) or not title.strip():
            raise AssembleError(f"清单第 {index} 项标题不能为空")
        width_mm = _positive_mm(item["width_mm"], index, "width_mm")
        height_mm = _positive_mm(item["height_mm"], index, "height_mm")
        path = _resolve_pdf_path(root, item["pdf"], index, seen_paths)
        if "pdf_sha256" in item and hashlib.sha256(path.read_bytes()).hexdigest() != item["pdf_sha256"]:
            raise AssembleError(f"图纸 {number} 单页版本已变化")
        seen_numbers.add(number)
        sheets.append(Sheet(order, number, title.strip(), path, width_mm, height_mm))

    orders = [sheet.order for sheet in sheets]
    if len(set(orders)) != len(orders):
        raise AssembleError("order 存在重复，必须为 1..N 的连续整数")
    if sorted(orders) != list(range(1, len(sheets) + 1)):
        raise AssembleError(f"order 必须为 1..{len(sheets)} 的连续整数且不重复")
    sheets.sort(key=lambda sheet: sheet.order)
    return manifest, sheets


def _prepare_output(output_arg: str) -> Path:
    if "\x00" in output_arg or not output_arg.strip():
        raise AssembleError("输出文件路径无效")
    raw = Path(output_arg)
    if output_arg.endswith(("/", "\\")) or not raw.name or raw.name in (".", ".."):
        raise AssembleError(f"输出路径不是有效文件：{output_arg}")
    try:
        parent = raw.parent.resolve()
    except (OSError, RuntimeError) as exc:
        raise AssembleError(f"输出目录无法访问：{raw.parent}") from exc
    if not parent.is_dir():
        raise AssembleError(f"输出目录不存在：{raw.parent}")
    output = parent / raw.name
    if output.suffix.lower() != ".pdf" or output.exists() or output.is_symlink():
        raise AssembleError(f"请使用新的 PDF 文件名，保留原文件：{output}")
    return output


def _render_page(page):
    try:
        return page.get_pixmap(matrix=_RENDER_MATRIX, alpha=False, colorspace=pymupdf.csRGB)
    except Exception as exc:
        raise AssembleError(f"页面渲染失败：{exc}") from exc


def _is_pure_white(pixmap) -> bool:
    samples = pixmap.samples
    return samples.count(b"\xff") == len(samples)


def _check_single_page(doc, label: str) -> None:
    if not doc.is_pdf:
        raise AssembleError(f"{label} 不是 PDF 文件")
    if doc.needs_pass or getattr(doc, "is_encrypted", False):
        raise AssembleError(f"{label} 已加密，拒绝处理")
    if doc.page_count != 1:
        raise AssembleError(f"{label} 必须是单页 PDF（实际 {doc.page_count} 页）")


def _validate_sheet(sheet: Sheet) -> None:
    label = f"图纸 {sheet.number}（第 {sheet.order} 张）"
    try:
        with pymupdf.open(str(sheet.path)) as doc:
            _check_single_page(doc, label)
            rect = doc[0].rect
            actual_width = rect.width * MM_PER_POINT
            actual_height = rect.height * MM_PER_POINT
            if (
                abs(actual_width - sheet.width_mm) > SIZE_TOLERANCE_MM + 1e-6
                or abs(actual_height - sheet.height_mm) > SIZE_TOLERANCE_MM + 1e-6
            ):
                raise AssembleError(
                    f"{label} 旋转后尺寸为 {actual_width:.2f}×{actual_height:.2f} mm，"
                    f"与清单 {sheet.width_mm:.2f}×{sheet.height_mm:.2f} mm 误差超过 1 mm"
                )
            if _is_pure_white(_render_page(doc[0])):
                raise AssembleError(f"{label} 渲染结果为纯白页，拒绝合册")
    except AssembleError:
        raise
    except Exception as exc:
        raise AssembleError(f"{label} 校验失败：{exc}") from exc


def _build_merged(sheets: list[Sheet], target: Path) -> None:
    toc = []
    try:
        with pymupdf.open() as merged:
            for page_number, sheet in enumerate(sheets, 1):
                with pymupdf.open(str(sheet.path)) as doc:
                    _check_single_page(doc, f"图纸 {sheet.number}")
                    merged.insert_pdf(
                        doc, from_page=0, to_page=0, links=True, annots=True, widgets=True
                    )
                toc.append([1, sheet.bookmark, page_number])
            merged.set_toc(toc)
            merged.save(str(target), garbage=0, deflate=True)
    except AssembleError:
        raise
    except Exception as exc:
        raise AssembleError(f"生成合册失败：{exc}") from exc


def _verify_merged(target: Path, sheets: list[Sheet]) -> None:
    expected_toc = [[1, sheet.bookmark, index] for index, sheet in enumerate(sheets, 1)]
    try:
        with pymupdf.open(str(target)) as merged:
            if not merged.is_pdf:
                raise AssembleError("回读失败：输出不是 PDF 文件")
            if merged.needs_pass or getattr(merged, "is_encrypted", False):
                raise AssembleError("回读失败：输出被加密")
            if merged.page_count != len(sheets):
                raise AssembleError(
                    f"回读页数不符：应有 {len(sheets)} 页，实际 {merged.page_count} 页"
                )
            if merged.get_toc(simple=True) != expected_toc:
                raise AssembleError("回读书签与清单不一致")
            for index, sheet in enumerate(sheets):
                with pymupdf.open(str(sheet.path)) as original:
                    _check_single_page(original, f"图纸 {sheet.number}")
                    expected = _render_page(original[0])
                    actual = _render_page(merged[index])
                if (
                    (actual.width, actual.height, actual.n)
                    != (expected.width, expected.height, expected.n)
                    or actual.samples != expected.samples
                ):
                    raise AssembleError(
                        f"回读第 {index + 1} 页（{sheet.number}）渲染像素与原单页不一致"
                    )
    except AssembleError:
        raise
    except Exception as exc:
        raise AssembleError(f"回读校验失败：{exc}") from exc


def _run(manifest_arg: str, output_arg: str) -> tuple[Path, int]:
    output = _prepare_output(output_arg)
    manifest, sheets = _load_sheets(manifest_arg)
    if os.path.normcase(str(manifest)) == os.path.normcase(str(output)):
        raise AssembleError("输出文件不能与清单文件相同")
    for sheet in sheets:
        if os.path.normcase(str(sheet.path)) == os.path.normcase(str(output)):
            raise AssembleError(f"输出文件不能覆盖源 PDF：{sheet.path.name}")

    for sheet in sheets:
        _validate_sheet(sheet)

    temp_path: Path | None = None
    try:
        try:
            with tempfile.NamedTemporaryFile(
                prefix=f".{output.name}.", suffix=".tmp", dir=str(output.parent), delete=False
            ) as temp:
                temp_path = Path(temp.name)
        except OSError as exc:
            raise AssembleError(f"无法在输出目录创建临时文件：{exc}") from exc
        _build_merged(sheets, temp_path)
        _verify_merged(temp_path, sheets)
        try:
            if os.name == "nt":
                os.rename(temp_path, output)
            else:
                os.link(temp_path, output)
        except OSError as exc:
            raise AssembleError(f"无法写入输出文件 {output}：{exc}") from exc
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
    return output, len(sheets)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="assemble_set.py",
        description=(
            "按清单合并单页 PDF 图纸：校验图号、标题、单页、加密、纯白页和旋转后尺寸，"
            "保留矢量与原纸型，生成中文书签，并回读校验页数与逐页渲染像素。"
        ),
    )
    parser.add_argument("manifest", metavar="清单", help="UTF-8 编码的 sheets.json 清单路径")
    parser.add_argument("output", metavar="输出", help="输出合册 PDF 路径")
    args = parser.parse_args(argv)

    try:
        output, count = _run(args.manifest, args.output)
    except AssembleError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("错误：操作已取消，未写入输出文件", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"错误：处理失败：{exc}", file=sys.stderr)
        return 1
    try:
        print(f"合册成功：{output}（共 {count} 页）")
    except (OSError, UnicodeError):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
