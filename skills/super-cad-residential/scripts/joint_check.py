# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""柱、剪力墙与填充墙的平面接缝。读毫米实测值，返回偏差和原生修正目标。"""
from math import isfinite

TOL = 0.01  # 毫米，消除同源模型数值噪声，不是施工允许偏差
STRUCTURE = ('柱', '剪力墙')
ROLES = (*STRUCTURE, '普通墙')


def number(value):
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError('需要有限数值')
    return value


def rectangle(box):
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        raise ValueError('需要 [xmin, ymin, xmax, ymax]')
    x, y, X, Y = map(number, box)
    if x >= X or y >= Y:
        raise ValueError('截面退化或坐标逆序')
    return x, y, X, Y


def measure(boxes, rule, tol):
    if not isinstance(rule, (list, tuple)) or len(rule) not in (4, 5):
        raise ValueError('接缝需两个编号、方向、对齐方式及可选偏位')
    a, b, axis, align = rule[:4]
    if not all(isinstance(k, str) and k in boxes for k in (a, b)) or a == b:
        raise ValueError(f'对象缺失或自接 {a} / {b}')
    if axis not in ('x', 'y') or align not in ('min', 'max', 'both', 'cover'):
        raise ValueError('接合轴或控制面无效')
    if len(rule) == 5 and align != 'cover':
        raise ValueError('仅 cover 可另定偏位')
    A, B = boxes[a], boxes[b]
    i = 0 if axis == 'x' else 1
    j = 1 - i
    gap = B[i] - A[i + 2]
    low, high = A[j] - B[j], A[j + 2] - B[j + 2]
    overlap = max(0, min(A[j+2], B[j+2]) - max(A[j], B[j]))
    narrow = min(A[j+2] - A[j], B[j+2] - B[j])
    faults = []
    if gap > tol:
        faults.append('脱开')
    if gap < -tol:
        faults.append('穿入' if overlap > tol and A[i] < B[i+2] - tol else '轴向越位')
    if overlap <= tol:
        faults.append('无有效接面')
    elif overlap < narrow - tol:
        faults.append('未全宽承接')
    if align in ('min', 'both') and abs(low) > tol:
        faults.append('小坐标边错台')
    if align in ('max', 'both') and abs(high) > tol:
        faults.append('大坐标边错台')
    if len(rule) == 5 and abs(low - number(rule[4])) > tol:
        faults.append('设计偏位不符')
    return dict(a=a, b=b, axis=axis, alignment=align, gap=gap, overlap=overlap,
                low=low, high=high, ok=not faults, faults=faults)


def check(boxes, rules, tol=TOL):
    """独立预检。按正方向 A 的末面接 B 的起面，gap 正为缝，负为投影越位。"""
    if number(tol) < 0:
        raise ValueError('容差不可为负')
    rects = {key: rectangle(box) for key, box in boxes.items()}
    return [measure(rects, rule, tol) for rule in rules]


def read_section(row, role):
    kind = 'TDbColumn' if role == '柱' else 'TDbWall'
    if row.get('class') != kind or row.get('proxy') is not False:
        raise ValueError(f'缺可读的原生 {kind}')
    bounds = row.get('bounds')
    if not (isinstance(bounds, list) and len(bounds) == 2 and
            all(isinstance(p, list) and len(p) in (2, 3) for p in bounds)):
        raise ValueError('缺重开实测的 WCS bounds')
    box = rectangle(bounds[0][:2] + bounds[1][:2])
    if row.get('section') == 'outline':
        return box, False
    if row.get('section') != 'rect':
        raise ValueError('未核截面类型 rect / outline')
    p = row.get('props')
    if not isinstance(p, dict):
        raise ValueError('缺原生截面参数')
    spans = sorted([box[2]-box[0], box[3]-box[1]])
    if row.get('class') == 'TDbWall':
        if p.get('IsArc') != '直墙':
            raise ValueError('弧墙或未确认直墙，不能用矩形代替')
        thickness = number(p.get('LeftWidth')) + number(p.get('RightWidth'))
        if min(abs(t - thickness) for t in spans) > TOL:
            raise ValueError('外包尺寸与实测墙厚不符，查斜墙、块变换及修剪')
    else:
        dims = sorted([number(p.get('Width')), number(p.get('Deep'))])
        if any(abs(t-d) > TOL for t, d in zip(spans, dims)):
            raise ValueError('外包尺寸与实测柱截面不符，查旋转、块变换及异形柱')
    return box, True


def touches(A, B):
    dx, dy = sorted(min(A[i+2], B[i+2]) - max(A[i], B[i]) for i in (0, 1))
    return dx >= -TOL and dy > TOL


def wall_end(rule, roles, boxes, rows):
    """只有普通墙的横截面与接合面同向时，才按砌体端部处理。"""
    a, b, axis = rule[:3]
    wall = a if roles[a] == '普通墙' else b
    if roles[wall] != '普通墙':
        return None
    j = 1 if axis == 'x' else 0
    p = rows[wall]['props']
    width = p['LeftWidth'] + p['RightWidth']
    if abs(boxes[wall][j+2] - boxes[wall][j] - width) <= TOL:
        return wall


def fit_end(rule, result, wall, boxes):
    """只拟合单个普通墙端。无可靠解时不猜。不得据此改动重开实测记录。"""
    a, b, axis, align = rule[:4]
    support = b if wall == a else a
    i = 0 if axis == 'x' else 1
    j = 1 - i
    new, fixed = list(boxes[wall]), boxes[support]
    thickness = new[j+2] - new[j]
    if new[i+2] - new[i] <= thickness + TOL or fixed[j+2] - fixed[j] < thickness - TOL:
        return None
    end = i+2 if wall == a else i
    if abs(result['gap']) > TOL:
        new[end] = fixed[i if wall == a else i+2]
    if align == 'cover' and len(rule) == 4:
        shift = 0  # 无偏位依据，只允许原位伸缩
    else:
        diff = result['high'] if align == 'max' else result['low']
        shift = ((rule[4] if len(rule) == 5 else 0) - diff) * (1 if wall == a else -1)
    if abs(shift) <= TOL:
        shift = 0
    new[j] += shift
    new[j+2] += shift
    if new[i+2] - new[i] <= TOL or not measure({support: fixed, wall: new}, rule, TOL)['ok']:
        return None
    return dict(wall=wall, face=('xmin','ymin','xmax','ymax')[end],
                target_mm=new[end], shift_axis='xy'[j], shift_mm=shift)


def refit(boxes, structures, rules, tests, outline):
    """合并同墙两端的约束，在副本上复算，冲突解不下发。"""
    changes = {}
    for test in tests:
        fit = test.pop('fit', None)
        if fit:
            changes.setdefault(fit['wall'], []).append(fit)
    proposals = {}
    for wall, edits in changes.items():
        peers = [r for r in rules if wall in r[:2]]
        adjacent = {k for r in peers for k in r[:2]} - {wall}
        if adjacent & outline:
            continue
        new = list(boxes[wall])
        j = 'xy'.index(edits[0]['shift_axis'])
        shift = edits[0]['shift_mm']
        new[j] += shift
        new[j+2] += shift
        for edit in edits:
            new[('xmin', 'ymin', 'xmax', 'ymax').index(edit['face'])] = edit['target_mm']
        if new[0] >= new[2] or new[1] >= new[3]:
            continue
        trial = {**boxes, wall: new}
        if not all(measure(trial, r, TOL)['ok'] for r in peers):
            continue
        if any(touches(new, boxes[k]) for k in structures - adjacent):
            continue
        proposals[wall] = dict(before=boxes[wall], target=new, ends=edits)
    return proposals

def audit_joints(manifest):
    """核对独立设计关系，反扫重开实测中的额外交接。"""
    issues, tests = [], []
    report = dict(issues=issues, checks=tests)
    groups = manifest.get('coverage', {})
    if not isinstance(groups, dict):
        issues.append('缺柱墙分类')
        return report
    roles = {k: role for role in ROLES if isinstance(groups.get(role), list)
             for k in groups[role] if isinstance(k, str)}
    structures = {k for k in roles if roles[k] in STRUCTURE}
    if not structures or len(roles) < 2:
        return report
    spec = manifest.get('joints')
    if not isinstance(spec, dict) or spec.get('space') != 'WCS-mm':
        issues.append('缺画前交接清单 joints 或未统一到 WCS-mm')
        return report
    rules, isolated, local = spec.get('rules'), spec.get('isolated', {}), spec.get('local', [])
    if not (isinstance(rules, list) and isinstance(isolated, dict) and isinstance(local, list)):
        issues.append('交接清单格式错误')
        return report
    actual = manifest.get('actual')
    rows = {r['id'].strip(): r for r in actual if isinstance(r, dict)
            and isinstance(r.get('id'), str)} if isinstance(actual, list) else {}
    boxes, outline = {}, set()
    for key in roles:
        try:
            boxes[key], rect = read_section(rows.get(key, {}), roles[key])
            if not rect:
                outline.add(key)
        except ValueError as exc:
            issues.append(f'{key} {exc}')

    # 斜、弧、异形仅以真实局部接触截面判定。全局外包仅用于筛选。
    sections = {}
    for entry in local:
        if not isinstance(entry, dict) or any(not isinstance(entry.get(k), str)
                or not entry[k].strip() for k in ('a', 'b', 'source')):
            issues.append('局部实测缺编号或证据')
            continue
        pair = (entry['a'], entry['b'])
        if pair in sections or not outline.intersection(pair):
            issues.append(f'{pair} 重复或不适用的局部实测')
            continue
        sections[pair] = entry

    planned, linked = set(), set()
    for n, rule in enumerate(rules, 1):
        try:
            if not isinstance(rule, list) or len(rule) < 2 or not all(
                    isinstance(k, str) and k in boxes for k in rule[:2]):
                raise ValueError('缺少可量测的柱墙对')
            a, b = rule[:2]
            pair = frozenset((a, b))
            if not structures.intersection(pair) or pair in planned:
                raise ValueError(f'{a} / {b} 无结构端或重复接缝')
            targets, interference = boxes, 0
            if outline.intersection(pair):
                section = sections.pop((a, b), {})
                if 'boxes' not in section or not isinstance(section['boxes'], list) or len(section['boxes']) != 2:
                    raise ValueError(f'{a} / {b} 缺实际局部接合面')
                interference = number(section.get('intersection_mm2'))
                if interference < 0:
                    raise ValueError('相交面积不可为负')
                targets = {a: rectangle(section['boxes'][0]), b: rectangle(section['boxes'][1])}
            result = measure(targets, rule, TOL)
            wall = wall_end(rule, roles, boxes, rows) if targets is boxes else None
            if wall:
                j = 1 if result['axis'] == 'x' else 0
                if result['overlap'] < boxes[wall][j+2] - boxes[wall][j] - TOL:
                    result['faults'].append('砌体端未完全承接')
            if interference:
                result['faults'].append('实体存在交叠')
            if targets is not boxes and any(
                    min(boxes[a][i+2], boxes[b][i+2]) < max(boxes[a][i], boxes[b][i]) - TOL
                    for i in (0, 1)):
                result['faults'].append('全局截面分离，复核局部坐标')
            result['ok'] = not result['faults']
            planned.add(pair)
            linked.update(pair)
            tests.append(result)
            if not result['ok']:
                if wall:
                    result['fit'] = fit_end(rule, result, wall, boxes)
                issues.append(f"{a} / {b} {'、'.join(result['faults'])}，端距 {result['gap']:.4f} mm，"
                              f"两边差 {result['low']:.4f} / {result['high']:.4f} mm")
        except ValueError as exc:
            issues.append(f'接缝 {n} {exc}')
    for k, reason in isolated.items():
        if k not in structures or k in linked or not isinstance(reason, str) or not reason.strip():
            issues.append(f'{k} 独立构件说明缺失、无效或与预设相矛盾')
    for k in sorted(structures - linked - isolated.keys()):
        issues.append(f'{k} 未指定接头，也无独立依据')
    scanned = 0
    candidates = ((a, b) for a in sorted(structures & boxes.keys()) for b in boxes
                  if b not in structures or a < b)
    for a, b in candidates:
        pair = frozenset((a, b))
        scanned += 1
        if pair in planned or not touches(boxes[a], boxes[b]):
            continue
        if outline.intersection(pair):
            section = sections.pop((a, b), None) or sections.pop((b, a), {})
            try:
                if number(section.get('clearance_mm')) > TOL:
                    continue
            except ValueError:
                pass
            issues.append(f'{a} / {b} 异形候选需复核真实净距或接面')
        else:
            issues.append(f'{a} / {b} 计划外交接或穿插')
    for a, b in sections:
        issues.append(f'{a} / {b} 局部实测未匹配')
    if len(tests) == len(rules) and boxes.keys() == roles.keys():
        report['refit'] = refit(boxes, structures, rules, tests, outline)
    else:
        for test in tests:
            test.pop('fit', None)
    report.update(scanned=scanned, planned=len(rules), passed=sum(r['ok'] for r in tests))
    return report
