# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Readback checks for wall widths and specifically requested native components."""
from math import isfinite


def inspect_plan(rows, expected, exceptions):
    problems, found = [], {}
    for row in rows:
        key = row.get('id')
        if not key or key in found:
            problems.append(f'构件编号缺失或重复 {key}')
            continue
        found[key] = row
        kind = str(row.get('class', ''))
        if row.get('proxy') is not False or 'PROXY' in kind.upper():
            problems.append(f'{key} 代理对象或未确认代理状态')
        if kind != 'TDbWall':
            continue
        p = row['props'] if isinstance(row.get('props'), dict) else {}
        widths = [p.get(k) for k in ('LeftWidth', 'RightWidth')]
        if not all(type(x) in (float, int) and isfinite(x) for x in widths):
            problems.append(f'{key} 缺左右墙宽')
            continue
        width = sum(widths)
        if min(abs(width - ref) for ref in (100, 200)) <= .001:
            continue
        permit = exceptions.get(key)
        if not isinstance(permit, dict):
            permit = {}
        ref = permit.get('width')
        reason = permit.get('evidence')
        if not (width > 0 and type(ref) in (int, float) and abs(width-ref) <= .001
                and permit.get('basis') in ('图示', '结构', '委托')
                and isinstance(reason, str) and reason.strip()):
            problems.append(f'{key} 墙厚 {width:g} 缺对应的特殊依据')
    for key, kinds in expected.items():
        actual = str(found.get(key, {}).get('class', ''))
        if not isinstance(kinds, list) or not actual.startswith('TDb') or actual not in kinds:
            problems.append(f'{key} 缺原生构件或类型不符 {actual}')
    for key in exceptions:
        if found.get(key, {}).get('class') != 'TDbWall':
            problems.append(f'墙厚例外没有对应墙体 {key}')
    return problems

def inspect_core(rows, coverage, lifts):
    """Coverage lists stair bodies and elevator doors, never just symbols."""
    issues = []
    items = {r['id']: r for r in rows}
    seen = set()
    for role in ('楼梯', '电梯'):
        targets = coverage.get(role)
        if not isinstance(targets, list):
            continue
        for key in targets:
            if not isinstance(key, str):
                issues.append(f'{role} 构件位置无效')
                continue
            item = items.get(key, {})
            cls = str(item.get('class', ''))
            if role == '楼梯':
                if not (cls.startswith('TDb') and 'Stair' in cls):
                    issues.append(f'{key} 楼梯主体缺天正楼梯对象')
                continue
            if cls.startswith('TDb') and 'Elevator' in cls:
                continue
            proof = lifts.get(key)
            if cls != 'TDbOpening' or not isinstance(proof, dict):
                issues.append(f'{key} 缺天正电梯或原生命令生成记录')
                continue
            trace = proof.get('trace')
            if (proof.get('command') != 'TElevator' or not isinstance(trace, str)
                    or not trace.strip() or not isinstance(proof.get('host'), str) or proof.get('host') not in items
                    or items[proof['host']].get('class') != 'TDbWall'
                    or proof.get('door3d') != '$TCHSYS$LDOOR3D'):
                issues.append(f'{key} 电梯命令、专用层门或宿主记录不符')
            for group in ('cab', 'weight'):
                parts = proof.get(group)
                if not isinstance(parts, list) or not parts:
                    issues.append(f'{key} 未记录电梯部件 {group}')
                    continue
                for h in parts:
                    if (not isinstance(h, str) or h in seen or h not in items
                            or items[h].get('class') not in ('AcDbLine', 'AcDbPolyline')
                            or items[h].get('layer') != 'A-楼梯'):
                        issues.append(f'{key} 部件 {h} 缺失、重复或类型图层有误')
                    else:
                        seen.add(h)
    return issues
