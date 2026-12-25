# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Check independently planned room contents against reopened drawing evidence."""


def _valid_id(value):
    return isinstance(value, str) and bool(value.strip())


def audit_rooms(plan, observed):
    """Report mismatches by room and role. An opening may serve two rooms."""
    if not all(isinstance(side, dict) and side for side in (plan, observed)):
        return ['逐间清单缺少设计依据或重开记录']
    if not all(_valid_id(key) for side in (plan, observed) for key in side):
        return ['房间编号无效']
    errors = []
    for room in sorted(plan.keys() | observed.keys()):
        if room not in observed or room not in plan:
            errors.append(f'{room} 缺重开记录' if room in plan else f'{room} 多出房间')
            continue
        spec, actual = plan[room], observed[room]
        if not all(isinstance(v, dict) for v in (spec, actual)):
            errors.append(f'{room} 房间记录格式错误')
            continue
        for key in ('shot', 'sample'):
            if not _valid_id(actual.get(key)):
                errors.append(f'{room} 缺少图证 {key}')
        for key in ('doors', 'windows', 'fixtures'):
            contents = []
            for side, entry in [('设计', spec), ('重开', actual)]:
                items = entry.get(key)
                if not isinstance(items, list) or not all(map(_valid_id, items)):
                    errors.append(f'{room} {side} {key} 须为编号列表')
                    break
                ids = {item.strip() for item in items}
                if len(ids) != len(items):
                    errors.append(f'{room} {side} {key} 编号重复')
                contents.append(ids)
            if len(contents) == 2:
                expected, found = contents
                for action, ids in [('遗漏', expected - found), ('多出', found - expected)]:
                    if ids:
                        errors.append(f'{room} {key} {action} ' + '、'.join(sorted(ids)))
    return errors
