# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""复核逐张出图计划，按已核实的 PDF 图框范围生成分张、预览和合册。"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict

import pymupdf as pdf

TOPICS = ("目录图签", "文字", "尺寸标高", "漏标归属", "索引表格", "跨图", "图形碰撞", "图层外参", "版面比例", "打印回读")
PRINT_TOPICS = ("目录图签", "图层外参", "版面比例", "打印回读")
MM = 25.4 / 72
PLACEHOLDER = re.compile(r"�|#{3,}|\?{3,}|待填写|此处填|图名样例|XXX工程|未定义|待定|TBD\b|<[^<>]{1,20}图号[^<>]*>", re.I)


def canonical(value):
    return unicodedata.normalize("NFKC", str(value or "")).strip().casefold()


def valid_number(v):
    return type(v) in (int, float) and math.isfinite(v) and v > 0


def has_evidence(value):
    if not isinstance(value, str):
        return False
    text = canonical(value)
    return bool(text and text not in {"通过","已查","ok","正常","无","无误","不适用","n/a","未委托","-"}
                and not text.startswith(("待查","待核","待复核","待处理","待补","未查","未核","未完成","未解决","无法核实")))


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def source_path(root, row):
    path = (root / row["source"]).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != ".pdf":
        raise ValueError("输入应为原生单页或已核对的整版 PDF")
    return path


def scan_text(page, area, substitutions, issue):
    spans = []
    for b in page.get_text("dict", flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in b.get("lines", []):
            for span in line["spans"]:
                rect = pdf.Rect(span["bbox"])
                word = span["text"].strip()
                if not word or not rect.intersects(area):
                    continue
                if not area.contains(rect):
                    issue("复核", "越界", f"{word[:50]} 字框跨出图窗口", list(rect))
                if PLACEHOLDER.search(word):
                    issue("复核", "文字", f"占位或乱码候选 {word[:60]}", list(rect))
                for wrong, right in substitutions.items():
                    if wrong and wrong in word:
                        issue("复核", "用词", f"{wrong} → {right}，原文 {word[:60]}", list(rect))
                spans.append((rect, word))
    if not spans:
        issue("复核", "文字", "未提取到文本，核对 SHX、曲线字、扫描件或空框")
    active = []
    for rect, word in sorted(spans, key=lambda s: s[0].y0):
        active = [(r, t) for r, t in active if r.y1 > rect.y0]
        for other, text in active:
            overlap = rect & other
            area_min = min(rect.get_area(), other.get_area())
            if area_min > 0 and overlap.get_area() / area_min > .25:
                issue("复核", "压叠", f"{text[:40]} / {word[:40]}，PDF 字框候选", list(overlap))
        active.append((rect, word))


def inspect_objects(row, issue):
    """只对有核定应标项的实例下判断。定位证据保留到清单。"""
    for obj in row.get("objects", []):
        name = f"{obj['kind']} {obj['id']} @ {obj['position']}"
        labels = obj["labels"]
        for field in obj["required"]:
            values = labels.get(field, [])
            if not isinstance(values, list):
                raise ValueError(f"{name} 的 {field} 应为关联标注列表")
            found = {canonical(v) for v in values if canonical(v)}
            if not found:
                issue("复核", "漏标候选", f"{name} 未找到 {field}，复核共用标注及可见性")
            elif field in obj.get("unique", []) and len(found) > 1:
                issue("复核", "归属冲突", f"{name} 的 {field} 值冲突 {values}")
    for chain in row.get("chains", []):
        parts = chain["parts"]
        tol = chain["tolerance"]
        if (not parts or not all(valid_number(n) for n in [*parts,chain["total"]])
                or not (valid_number(tol) or tol == 0)):
            raise ValueError("尺寸链须提供同单位的正数和非负容差")
        delta = math.fsum(parts) - chain["total"]
        if abs(delta) > tol:
            issue("复核", "尺寸链", f"{chain['id']} 分段 {parts} 与总长 {chain['total']} 差 {delta:g}，容差 {tol}")


def check(plan, root):
    if plan.get("scope", "full") not in ("full", "export"):
        raise ValueError("scope 仅接受 full 或 export")
    required = PRINT_TOPICS if plan.get("scope")=="export" else TOPICS
    rows = plan.get("sheets", [])
    if not isinstance(rows, list) or not rows:
        raise ValueError("缺少 sheets")
    issues, windows, hashes = [], defaultdict(list), {}
    numbers = Counter(canonical(r.get("number")) for r in rows)
    catalog = plan.get("catalog", [])
    expected = {canonical(r["number"]): r for r in catalog}
    def issue(level, topic, text, pos=None):
        issues.append([level, number, topic, text, json.dumps(pos if pos is not None else frame, ensure_ascii=False)])
    number, frame = "全套", []
    if len(expected) != len(catalog):
        issue("阻断", "目录", "目录含重复图号")
    if not catalog:
        issue("复核", "目录", "缺少独立目录，不能确认是否漏图")
    for k in expected.keys() - numbers.keys():
        issue("阻断", "漏图", f"目录有图而未列入出图 {expected[k]['number']}")
    order = [r.get("order") for r in rows]
    if not all(type(i) is int for i in order) or sorted(order) != list(range(1, len(rows) + 1)):
        issue("阻断", "页序", "order 需为不重复的 1 至 N，与图号是否连续无关")
    for i, row in enumerate(rows, 1):
        number = str(row.get("number") or f"未编号·{i}")
        key = canonical(row.get("number"))
        frame = row.get("frame", [])
        if not key or not isinstance(row.get("number"), str) or numbers[key] > 1:
            issue("阻断", "图号", "图号空缺、非文本或同一册内重号")
        if not isinstance(row.get("title"), str) or not canonical(row.get("title")):
            issue("阻断", "图名", "缺少图名")
        if catalog and key not in expected:
            issue("复核", "目录", "目录外图纸，核对附图和旧版")
        for field in ("title", "revision", "order", "discipline", "project", "scale"):
            if field in expected.get(key, {}) and canonical(row.get(field)) != canonical(expected[key][field]):
                issue("复核", "目录冲突", f"{field} 图签 {row.get(field)}，目录 {expected[key][field]}")
        for target in row.get("references", []):
            if canonical(target) not in numbers:
                issue("复核", "索引", f"本册无目标 {target}，核对跨册索引")
        for item in row.get("missing", []):
            issue("复核", "漏标候选", str(item))
        for detail in row.get("findings", []):
            issue("复核", "专项", str(detail))
        for detail in row.get("blockers", []):
            issue("阻断", "出图风险", str(detail))
        inspect_objects(row, issue)
        if row.get("verified_frame") is not True:
            issue("阻断", "框界", "未核定纸张外框、方向和图签对应关系")
        checks = row.get("checks", {})
        todo = [t for t in required if not has_evidence(checks.get(t))]
        if todo:
            issue("待查", "覆盖", "、".join(todo))
        try:
            src = source_path(root, row)
            if src not in hashes:
                hashes[src] = digest(src)
            if row.get("source_sha256", "").lower() != hashes[src]:
                raise ValueError("源文件哈希缺失或与核对版本不同")
            wh = [row.get("width_mm"), row.get("height_mm")]
            if not all(map(valid_number, wh)):
                raise ValueError("纸张尺寸应为正数，单位毫米")
            pg = row.get("page", 1)
            with pdf.open(src) as doc:
                if doc.needs_pass or type(pg) is not int or not 1 <= pg <= len(doc):
                    raise ValueError("页码越界或源文件加密")
                page = doc[pg-1]
                if page.rotation:
                    page.remove_rotation()
                if not isinstance(frame, list) or len(frame) != 4 or not all(type(n) in (float,int) and math.isfinite(n) for n in frame):
                    raise ValueError("缺少有效矩形坐标")
                area = pdf.Rect(frame)
                if area.is_empty or area.is_infinite or not page.rect.contains(area):
                    raise ValueError("出图窗口越界或退化")
                if abs(area.width * MM - wh[0]) > 0.5 or abs(area.height * MM - wh[1]) > 0.5:
                    raise ValueError("框与实际纸张宽高不符，禁止拉伸或自动适配")
                for old, num in windows[src,pg]:
                    if area.intersects(old) and (area & old).get_area() > .001 * min(area.get_area(),old.get_area()):
                        issue("阻断", "叠框", f"与 {num} 重复、嵌套或交叠")
                windows[src,pg].append((area, number))
                if page.first_annot or page.first_widget or doc.get_ocgs():
                    issue("复核", "图层批注", "存在批注、表单或可选图层，核对设计内容、SHX 与 QA，合册不转移批注表单")
                if doc.get_sigflags() > 0:
                    issue("阻断", "签名", "源文件存在签名字段，应使用签署前文件，避免破坏签名")
                scan_text(page, area, plan.get("terms", {}), issue)
        except (KeyError, OSError, ValueError, RuntimeError) as exc:
            issue("阻断", "文件或窗口", str(exc))
    return issues, hashes


def issue_id(row, version):
    return "Q" + hashlib.sha256(json.dumps([version,row],ensure_ascii=False).encode()).hexdigest()[:12]


def split_sheet(src, sheet, target, thumb):
    with pdf.open(src) as doc, pdf.open() as one:
        page = doc[sheet.get("page", 1) - 1]
        if page.rotation:
            page.remove_rotation()
        area = pdf.Rect(sheet["frame"])
        if page.rect != area:
            page.clip_to_rect(area)
        dest = one.new_page(width=area.width, height=area.height)
        dest.show_pdf_page(dest.rect, doc, page.number, clip=area)
        one.save(target, garbage=4, deflate=True)
    with pdf.open(target) as result:
        pg = result[0]
        factor = min(1.0, 1600 / max(pg.rect.width, pg.rect.height))
        pix = pg.get_pixmap(matrix=pdf.Matrix(factor, factor), alpha=False)
        if pix.is_unicolor:
            raise ValueError("单色空页，检查框位和外参")
        pix.save(thumb)
        return hashlib.sha256(pix.samples).hexdigest()


def safe_name(s):
    return re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", s.strip())[:72].rstrip(". ")


def csv_safe(values):
    return ["'"+v if v.lstrip().startswith(("=","+","-","@")) else v for v in map(str, values)]


def write_issues(path, issues, decisions, version):
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f)
        w.writerow(["编号","等级","图号","检查项","证据或待查内容","区域或坐标","处置依据"])
        for row in issues:
            k = issue_id(row, version)
            w.writerow(csv_safe([k,*row,decisions.get(k,"") if row[0]=="复核" else ""]))


def run(path, out, mode):
    root = path.resolve().parent
    plan_bytes = path.read_bytes()
    plan = json.loads(plan_bytes.decode("utf-8-sig"))
    scope = plan.get("scope", "full")
    version = hashlib.sha256(json.dumps([scope,plan.get("catalog"), plan.get("terms"),
        [{k:v for k,v in r.items() if k not in ("checks","findings","missing")}
         for r in plan["sheets"]]],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    issues, hashes = check(plan,root)
    decisions = plan.get("decisions",{})
    out.mkdir(parents=True,exist_ok=False)
    write_issues(out/"问题清单.csv",issues,decisions,version)
    with (out/"逐张覆盖.csv").open("x",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f)
        w.writerow(["页序","图号","图名","来源","源页","框范围",*TOPICS])
        for r in plan["sheets"]:
            w.writerow(csv_safe([r.get(k,"") for k in ("order","number","title","source")] +
                                [r.get("page",1),r.get("frame")] +
                                [r.get("checks",{}).get(t,"未委托" if scope=="export" and t not in PRINT_TOPICS
                                                       else "待查") for t in TOPICS]))
    gaps = [r for r in issues if r[0] in ("待查","阻断") or not has_evidence(decisions.get(issue_id(r,version)))]
    print(f"{len(plan['sheets'])} 张，列出 {len(issues)} 项，未闭合 {len(gaps)} 项")
    blocked = any(r[0] == "阻断" for r in issues)
    if mode == "audit":
        return 2 if blocked else 0
    if blocked or (mode=="publish" and gaps):
        raise ValueError("图框、清单或复核状态未通过，见问题清单。未生成合册")
    pages, previews = out/"分张",out/"预览"
    pages.mkdir()
    previews.mkdir()
    index, failures, seen = [],[],{}
    for r in sorted(plan["sheets"],key=lambda x:x["order"]):
        label = f"{r['order']:04d}_{safe_name(r['number'])}_{safe_name(r['title'])}"
        target = pages/(label+".pdf")
        try:
            src = source_path(root,r)
            key = split_sheet(src,r,target,previews/(label+".png"))
            if key in seen:
                raise ValueError(f"整页画面与 {seen[key]} 相同，复查串页")
            seen[key] = r["number"]
            index.append(dict(r,pdf=target.relative_to(out).as_posix(),pdf_sha256=digest(target)))
        except (ValueError, RuntimeError, OSError) as exc:
            failures.append(f"{r['number']} {exc}")
    if any(digest(p)!=h for p,h in hashes.items()) or path.read_bytes()!=plan_bytes:
        failures.append("源文件在出图期间已变化")
    if failures:
        (out/"未成套.txt").write_text("\n".join(failures),encoding="utf-8")
        raise ValueError("存在出图失败页，未合册。见未成套.txt")
    manifest = out/"出图索引.json"
    manifest.write_text(json.dumps(dict(mode=mode,scope=scope,plan_sha256=hashlib.sha256(plan_bytes).hexdigest(),sheets=index),
                                   ensure_ascii=False,indent=2),encoding="utf-8")
    book = out/("校样_待复核.pdf" if mode=="proof" else "成套图纸.pdf")
    cmd = [sys.executable,"-B","-X","utf8",str(Path(__file__).with_name("assemble_set.py")),str(manifest),str(book)]
    if subprocess.run(cmd).returncode or not book.is_file():
        raise ValueError("合册回读失败，不能交付成套图")
    (out/"合册校验.txt").write_text(digest(book)+"  "+book.name+"\n",encoding="utf-8")
    print(book)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["audit","proof","publish"])
    parser.add_argument("plan",type=Path)
    parser.add_argument("out",type=Path,help="新目录，不覆盖原成果")
    args = parser.parse_args()
    try:
        sys.exit(run(args.plan,args.out,args.mode))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RuntimeError) as exc:
        print(f"未完成：{exc}",file=sys.stderr)
        sys.exit(1)
