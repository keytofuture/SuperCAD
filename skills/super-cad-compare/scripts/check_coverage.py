# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""离线检查 scan/report 的格式与候选覆盖，返回中文错误列表。"""
import json, re, sys

STATUSES = ("已核", "受限", "无同层参照")
ITEM_ID = re.compile(r"R[0-9]{3,}")


def _text(v):
    return isinstance(v, str) and v.strip() != ""


def _list(obj, key, where, errors):
    if key not in obj: errors.append(f"{where} 缺少必填字段: {key}")
    elif not isinstance(obj[key], list): errors.append(f"{where}.{key} 必须是列表")
    else: return obj[key]
    return None


def _objects(raw, where, errors):
    for i, obj in enumerate(raw):
        if isinstance(obj, dict): yield f"{where}[{i}]", obj
        else: errors.append(f"{where}[{i}] 必须是对象")


def _field(obj, key, where, errors):
    if key not in obj: errors.append(f"{where} 缺少必填字段: {key}")
    elif not _text(obj[key]): errors.append(f"{where}.{key} 必须是非空字符串")
    else: return obj[key]
    return None


def _mark(used, cid, kind, where, errors):
    if cid not in used: used[cid] = kind
    elif kind == "ref": errors.append(f"{where} {'重复引用' if used[cid] == 'ref' else '引用了已排除'}候选: {cid}")
    else: errors.append(f"{where} {'重复排除' if used[cid] == 'excluded' else '排除了已引用'}候选: {cid}")


def _check_scan(scan, errors):
    areas = candidates = None
    raw = _list(scan, "areas", "scan", errors)
    if raw is not None:
        areas = set()
        if not raw: errors.append("scan.areas 不能为空")
        for i, area in enumerate(raw):
            if not _text(area): errors.append(f"scan.areas[{i}] 必须是非空字符串")
            elif area in areas: errors.append(f"scan.areas 存在重复区域: {area}")
            else: areas.add(area)
    raw = _list(scan, "candidates", "scan", errors)
    if raw is not None:
        candidates = set()
        for w, cand in _objects(raw, "scan.candidates", errors):
            cid = _field(cand, "id", w, errors)
            carea = _field(cand, "area", w, errors)
            if cid is not None:
                if cid in candidates: errors.append(f"scan.candidates 存在重复候选 id: {cid}")
                candidates.add(cid)
            if carea is not None and areas is not None and carea not in areas:
                errors.append(f"{w}.area 不属于 scan.areas: {carea}")
    return areas, candidates


def _check_report(report, scan_areas, candidates, errors):
    used = {}
    raw = _list(report, "areas", "report", errors)
    if raw is not None:
        seen = set()
        for w, entry in _objects(raw, "report.areas", errors):
            area = _field(entry, "area", w, errors)
            status = _field(entry, "status", w, errors)
            _field(entry, "note", w, errors)
            if area is not None:
                if area in seen: errors.append(f"report.areas 区域重复: {area}")
                else:
                    seen.add(area)
                    if scan_areas is not None and area not in scan_areas:
                        errors.append(f"report.areas 存在未知区域: {area}")
            if status is not None and status not in STATUSES:
                errors.append(f"{w}.status 非法: {status!r}")
        if scan_areas is not None:
            for area in sorted(scan_areas - seen): errors.append(f"report.areas 缺少区域: {area}")
    raw = _list(report, "items", "report", errors)
    if raw is not None:
        item_ids = set()
        for w, item in _objects(raw, "report.items", errors):
            iid = _field(item, "id", w, errors)
            if iid is not None:
                if not ITEM_ID.fullmatch(iid): errors.append(f"{w}.id 格式非法（应为 R 加至少三位数字）: {iid}")
                else:
                    if iid in item_ids: errors.append(f"report.items 存在重复事项 id: {iid}")
                    item_ids.add(iid)
            refs = item.get("refs")
            if "refs" not in item: errors.append(f"{w} 缺少必填字段: refs")
            elif not isinstance(refs, list): errors.append(f"{w}.refs 必须是列表")
            elif not refs: errors.append(f"{w}.refs 不能为空")
            else:
                for j, ref in enumerate(refs):
                    rw = f"{w}.refs[{j}]"
                    if not _text(ref): errors.append(f"{rw} 必须是非空字符串")
                    elif candidates is None: continue
                    elif ref not in candidates: errors.append(f"{rw} 引用了未知候选: {ref}")
                    else: _mark(used, ref, "ref", rw, errors)
    raw = _list(report, "excluded", "report", errors)
    if raw is not None:
        for w, entry in _objects(raw, "report.excluded", errors):
            eid = _field(entry, "id", w, errors)
            _field(entry, "reason", w, errors)
            if eid is not None and candidates is not None:
                if eid not in candidates: errors.append(f"{w}.id 排除了未知候选: {eid}")
                else: _mark(used, eid, "excluded", f"{w}.id", errors)
    if candidates is not None:
        for cid in sorted(candidates - set(used)): errors.append(f"候选未被引用或排除（漏判）: {cid}")


def check(scan: dict, report: dict) -> list[str]:
    errors = []
    if not isinstance(scan, dict): errors.append("scan 根节点必须是对象")
    if not isinstance(report, dict): errors.append("report 根节点必须是对象")
    areas = candidates = None
    if isinstance(scan, dict): areas, candidates = _check_scan(scan, errors)
    if isinstance(report, dict): _check_report(report, areas, candidates, errors)
    return errors


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 2:
        print("用法: python -B check_coverage.py scan.json report.json", file=sys.stderr)
        return 2
    try:
        with open(args[0], "r", encoding="utf-8-sig") as fh: scan = json.load(fh)
        with open(args[1], "r", encoding="utf-8-sig") as fh: report = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"读取输入失败: {exc}", file=sys.stderr)
        return 1
    errors = check(scan, report)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"检查通过：范围 {len(scan['areas'])} 个，候选 {len(scan['candidates'])} 个，事项 {len(report['items'])} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
