# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Compare the standard company schedule with independent measurements and the print."""
from math import isfinite
from decimal import Decimal, ROUND_HALF_UP

AREAS = ('indoor', 'balcony', 'suite', 'gross', 'share')
KEYS = (*AREAS, 'efficiency', 'balcony_ratio')
WAIT = '待核'


def number(x):
    return type(x) in (float, int) and isfinite(x) and x >= 0


def same(a, b):
    if b == WAIT:
        return a == WAIT
    return number(a) and number(b) and (
        Decimal(str(a)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP) ==
        Decimal(str(b)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))


def calculate_floor(units, core, factor=0.5):
    """One service group. Rows are per dwelling. Only the total includes counts."""
    if not isinstance(units, list) or not units or not number(factor) or factor > 1:
        raise ValueError('请核对户型和阳台计入系数')
    if core is not None and not number(core):
        raise ValueError('核心筒面积无效')
    rows, names = [], set()
    for unit in units:
        if not isinstance(unit, dict):
            raise ValueError('户型数据格式无效')
        name, n = unit.get('name'), unit.get('count')
        x, y = unit.get('indoor'), unit.get('balcony')
        if (not isinstance(name, str) or not name.strip() or name in names or
                type(n) is not int or n <= 0 or not number(x) or x <= 0 or not number(y)):
            raise ValueError('请核对户型名、户数、单户户内和阳台投影')
        names.add(name)
        x, y = Decimal(str(x)), Decimal(str(y))
        rows.append(dict(name=name, count=n, indoor=x, balcony=y,
                         suite=x + y * Decimal(str(factor))))
    total = dict(name='合计', count=sum(r['count'] for r in rows))
    for key in ('indoor', 'balcony', 'suite'):
        total[key] = sum(r[key] * r['count'] for r in rows)
    for row in [*rows, total]:
        row['balcony_ratio'] = row['balcony'] * 100 / row['indoor']
        if core is not None:
            row['share'] = Decimal(str(core)) * row['suite'] / total['suite']
            row['gross'] = row['suite'] + row['share']
            row['efficiency'] = row['suite'] * 100 / row['gross']
    def numeric(r):
        return {k: float(v) if isinstance(v, Decimal) else v for k, v in r.items()}
    return {'rows': [numeric(r) for r in rows], 'total': numeric(total)}


def audit_area(data):
    """All rates in percentage points. A pending row is suitable for draft checks only."""
    if not isinstance(data, dict) or not isinstance(data.get('rows'), list) or not data['rows']:
        return ['面积表缺少逐户型量算及回读']
    rows, total, printed = data['rows'], data.get('total'), data.get('printed')
    if not isinstance(printed, list) or len(printed) != len(rows) + 1:
        return ['面积表印面行数不符']
    # With a different documented project basis, verify the independent measurements.
    basis = data.get('project_basis')
    calculated = None
    if not (isinstance(basis, str) and basis.strip() and basis.strip() != WAIT):
        if 'core' not in data:
            return ['面积表缺本层核心筒量算值，无法量算时填 null 并注明原因']
        units = []
        for r in rows:
            if not isinstance(r, dict) or not isinstance(r.get('measured'), dict):
                return ['缺单户独立量算']
            units.append(dict(name=r.get('name'), count=r.get('count'),
                              indoor=r['measured'].get('indoor'), balcony=r['measured'].get('balcony')))
        try:
            floor = calculate_floor(units, data['core'], data.get('balcony_factor', 0.5))
        except ValueError as exc:
            return [str(exc)]
        calculated = floor['rows'] + [floor['total']]
    elif 'core' in data:
        return ['请区分项目专项分摊与本层核心筒分摊，勿混用两套依据']
    issues, names = [], set()
    sums = dict.fromkeys(AREAS, 0)
    count = 0
    for i, row in enumerate([*rows, total]):
        last = i == len(rows)
        if not isinstance(row, dict) or not isinstance(row.get('values'), dict):
            return issues + [f'面积表第{i+1}行缺回读']
        name, n = row.get('name'), row.get('count')
        if (not isinstance(name, str) or not name.strip() or name in names or
                (name == '合计') != last or type(n) is not int or n <= 0):
            return issues + [f'面积表第{i+1}行名称或户数无效']
        names.add(name)
        m, pending = row.get('measured', {}), row.get('pending', {})
        if not isinstance(m, dict) or not isinstance(pending, dict):
            return issues + [f'{name} 缺量算依据或待核原因']
        if last and n != count:
            issues.append('合计户数不符')
        if not last:
            count += n
        if calculated is not None:
            target = {key: calculated[i].get(key, WAIT) for key in KEYS}
            for key in KEYS:
                if key in m and not same(m[key], target[key]):
                    issues.append(f'{name} {key} 外部量算与本层计算不符')
        else:
            if last:
                target = dict(sums)
            else:
                target = {k: m.get(k, WAIT) for k in AREAS}
                for k, v in target.items():
                    sums[k] = sums[k] + v*n if number(sums[k]) and number(v) else WAIT
            target['efficiency'] = m.get('efficiency', WAIT)
            a, b = target['indoor'], target['balcony']
            target['balcony_ratio'] = 100*b/a if number(a) and a > 0 and number(b) else WAIT
        if target['indoor'] == 0:
            issues.append(f'{name} 户内面积为零')
        if all(number(target[k]) for k in ('gross', 'suite', 'share')):
            if abs(target['gross'] - target['suite'] - target['share']) > .010001:
                issues.append(f'{name} 套内加公摊与建筑面积不符')
        cells = printed[i]
        if not isinstance(cells, list) or len(cells) != 9 or cells[0] != name or type(cells[7]) not in (int, float) or cells[7] != n:
            return issues + [f'{name} 印面列数、户型或户数不符']
        for j, key in zip((1, 2, 3, 4, 5, 6, 8), KEYS):
            expected = target[key]
            if expected == WAIT:
                reason = pending.get(key)
                if not isinstance(reason, str) or not reason.strip() or reason.strip() == WAIT:
                    issues.append(f'{name} {key} 待核缺原因')
            elif key in pending:
                issues.append(f'{name} {key} 可算项仍列待核')
            if not same(row['values'].get(key), expected) or not same(cells[j], expected):
                issues.append(f'{name} {key} 量算、重开值或印面不符')
    return issues
