# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import math

EPS = 0.01
TOL = 1e-9


def _num_problem(value):
    if isinstance(value, bool):
        return "不能为布尔值"
    if not isinstance(value, (int, float)):
        return "必须为数字"
    try:
        ok = math.isfinite(value)
    except (OverflowError, ValueError):
        ok = False
    if not ok:
        return "必须为有限数字"
    return None


def _cut_count(edges, x):
    ys = []
    for x1, y1, x2, y2 in edges:
        dx = x2 - x1
        dy = y2 - y1
        if abs(dx) <= TOL or abs(dy) <= TOL:
            continue
        lo, hi = (x1, x2) if x1 < x2 else (x2, x1)
        if lo <= x < hi:
            y = y1 + dy * (x - x1) / dx
            if math.isfinite(y):
                ys.append(y)
    ys.sort()
    count = 0
    anchor = None
    for y in ys:
        if anchor is None or y - anchor > EPS:
            count += 1
            anchor = y
    return count


def _has_vertical(span, edges):
    a, b = span
    for x1, y1, x2, y2 in edges:
        if abs(x2 - x1) <= TOL and abs(y2 - y1) > TOL:
            x = (x1 + x2) / 2.0
            if a < x < b:
                return True
    return False


def _has_horizontal(span, edges):
    a, b = span
    runs = []
    for x1, y1, x2, y2 in edges:
        if abs(y2 - y1) <= TOL and abs(x2 - x1) > TOL:
            lo, hi = (x1, x2) if x1 < x2 else (x2, x1)
            runs.append(((y1 + y2) / 2.0, lo, hi))
    runs.sort(key=lambda run: (run[0], run[1]))
    i = 0
    while i < len(runs):
        y0 = runs[i][0]
        intervals = []
        while i < len(runs) and abs(runs[i][0] - y0) <= TOL:
            intervals.append((runs[i][1], runs[i][2]))
            i += 1
        intervals.sort()
        merged = []
        cur_lo, cur_hi = intervals[0]
        for lo, hi in intervals[1:]:
            if lo <= cur_hi + TOL:
                if hi > cur_hi:
                    cur_hi = hi
            else:
                merged.append((cur_lo, cur_hi))
                cur_lo, cur_hi = lo, hi
        merged.append((cur_lo, cur_hi))
        for lo, hi in merged:
            overlap = min(hi, b) - max(lo, a)
            if hi - lo > EPS and overlap > EPS:
                return True
    return False


def _audit_geometry(label, sample, actual):
    errors = []
    counts = {}
    for name, (span, edges) in (("sample", sample), ("actual", actual)):
        a, b = span
        side_counts = []
        for frac, pct in ((0.25, 25), (0.5, 50), (0.75, 75)):
            cut = a + (b - a) * frac
            n = _cut_count(edges, cut)
            side_counts.append(n)
            if n == 0:
                errors.append(
                    f"{label} {name} {pct}% 竖向剖切(x={cut:g}): "
                    "非水平斜线交点数为0，每处至少一根"
                )
        counts[name] = side_counts

    for i, pct in enumerate((25, 50, 75)):
        ns = counts["sample"][i]
        na = counts["actual"][i]
        if ns != na:
            errors.append(
                f"{label} {pct}% 竖向剖切: sample 交点数为 {ns}，"
                f"actual 为 {na}，两边数量不一致"
            )

    sv = _has_vertical(sample[0], sample[1])
    av = _has_vertical(actual[0], actual[1])
    if sv != av:
        errors.append(
            f"{label} span严格内部竖直杆件: sample {'有' if sv else '无'}，"
            f"actual {'有' if av else '无'}，两边不一致"
        )

    sh = _has_horizontal(sample[0], sample[1])
    ah = _has_horizontal(actual[0], actual[1])
    if sh != ah:
        errors.append(
            f"{label} span严格内部水平横档: sample {'有' if sh else '无'}，"
            f"actual {'有' if ah else '无'}，两边不一致"
        )
    return errors


def _validate_side(obj, name, label, errors):
    for field in ("span", "edges", "shot"):
        if field not in obj:
            errors.append(f"{label} {name}.{field}: 缺少必需字段")

    span = None
    if "span" in obj:
        raw = obj["span"]
        if not isinstance(raw, (list, tuple)) or len(raw) != 2:
            errors.append(f"{label} {name}.span: 必须为含2个数字的列表")
        else:
            vals = []
            bad = False
            for j, value in enumerate(raw):
                problem = _num_problem(value)
                if problem:
                    errors.append(f"{label} {name}.span[{j}]: {problem}")
                    bad = True
                else:
                    vals.append(float(value))
            if not bad:
                if vals[0] < vals[1]:
                    span = (vals[0], vals[1])
                else:
                    errors.append(
                        f"{label} {name}.span: 必须升序（xmin < xmax）"
                    )

    edges = None
    if "edges" in obj:
        raw = obj["edges"]
        if not isinstance(raw, (list, tuple)):
            errors.append(f"{label} {name}.edges: 必须为线段列表")
        elif len(raw) == 0:
            errors.append(f"{label} {name}.edges: 不能为空列表")
        else:
            parsed = []
            all_ok = True
            for ei, edge in enumerate(raw):
                part = f"{name}.edges[{ei}]"
                if not isinstance(edge, (list, tuple)) or len(edge) != 4:
                    errors.append(
                        f"{label} {part}: 必须为含4个数字的线段 [x1,y1,x2,y2]"
                    )
                    all_ok = False
                    continue
                vals = []
                for ci, value in enumerate(edge):
                    problem = _num_problem(value)
                    if problem:
                        errors.append(f"{label} {part}[{ci}]: {problem}")
                        all_ok = False
                    else:
                        vals.append(float(value))
                if len(vals) == 4:
                    parsed.append(tuple(vals))
            if all_ok:
                edges = parsed

    shot = None
    if "shot" in obj:
        raw = obj["shot"]
        if not isinstance(raw, str) or not raw.strip():
            errors.append(f"{label} {name}.shot: 必须为非空字符串")
        else:
            shot = raw

    return span, edges, shot


def audit_rail_style(data):
    if not isinstance(data, list) or not data:
        return ["数据: 必须为非空列表"]

    errors = []
    seen_ids = {}
    for index, item in enumerate(data, 1):
        base_label = f"第{index}项"
        if not isinstance(item, dict):
            errors.append(f"{base_label} item: 必须是对象")
            continue

        label = base_label
        if "id" not in item:
            errors.append(f"{base_label} id: 缺少必需字段")
        else:
            rid = item["id"]
            if not isinstance(rid, str) or not rid.strip():
                errors.append(f"{base_label} id: 必须为非空字符串")
            else:
                label = f"第{index}项(id={rid})"
                if rid in seen_ids:
                    errors.append(
                        f"{label} id: 与第{seen_ids[rid]}项重复"
                    )
                else:
                    seen_ids[rid] = index

        sides = {}
        for name in ("sample", "actual"):
            if name not in item:
                errors.append(f"{label} {name}: 缺少必需字段")
                sides[name] = (None, None, None)
            elif not isinstance(item[name], dict):
                errors.append(f"{label} {name}: 必须是对象")
                sides[name] = (None, None, None)
            else:
                sides[name] = _validate_side(
                    item[name], name, label, errors
                )

        s_span, s_edges, s_shot = sides["sample"]
        a_span, a_edges, a_shot = sides["actual"]
        if s_shot is not None and a_shot is not None and s_shot == a_shot:
            errors.append(f"{label} shot: sample.shot 与 actual.shot 不能同名")

        if (s_span is not None and s_edges is not None
                and a_span is not None and a_edges is not None):
            errors.extend(
                _audit_geometry(
                    label,
                    (s_span, s_edges),
                    (a_span, a_edges),
                )
            )

    return errors
