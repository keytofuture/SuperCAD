# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Check scope from the sample independently of reopened objects. No DWG I/O."""
import argparse
import json
from pathlib import Path
import sys

if __package__:
    from .area_check import audit_area
    from .stair_check import audit_stair
    from .rail_style import audit_rail_style
    from .component_style import audit_components
    from .closeup_check import audit_closeups
    from .plan_objects import inspect_core, inspect_plan
    from .frame_check import verify_sheet
    from .joint_check import audit_joints
    from .room_check import audit_rooms
else:
    from area_check import audit_area
    from stair_check import audit_stair
    from rail_style import audit_rail_style
    from component_style import audit_components
    from closeup_check import audit_closeups
    from plan_objects import inspect_core, inspect_plan
    from frame_check import verify_sheet
    from joint_check import audit_joints
    from room_check import audit_rooms


def equal(a, b):
    if type(a) in (float, int) and type(b) in (float, int):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equal(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    return a == b


def audit(manifest):
    if not isinstance(manifest, dict):
        return ['根节点须为对象']
    errors, handles = [], set()

    def records(side):
        rows, index = manifest.get(side), {}
        if not isinstance(rows, list) or not rows:
            errors.append(f'{side} 缺少非空清单')
            return index
        for n, row in enumerate(rows, 1):
            ref = 'sample' if side == 'expected' else 'handle'
            if not isinstance(row, dict) or any(
                not isinstance(row.get(k), str) or not row[k].strip()
                for k in ('id', 'class', 'layer', ref)
            ) or not isinstance(row.get('props', {}), dict):
                errors.append(f'{side} 第 {n} 项缺字段或格式有误')
                continue
            key = row['id'].strip()
            if key in index:
                errors.append(f'{side} 重复编号 {key}')
            index[key] = row
            if 'PROXY' in row['class'].upper() or row.get('proxy', False) is not False:
                errors.append(f'{key} 代理对象或代理状态异常')
            if side == 'actual':
                if 'proxy' not in row:
                    errors.append(f'{key} 未回读代理状态')
                h = row[ref].strip().upper()
                if h in handles:
                    errors.append(f'{key} 重复句柄 {h}')
                handles.add(h)
        return index

    expected, actual = records('expected'), records('actual')
    for key in sorted(expected.keys() | actual.keys()):
        if key not in expected or key not in actual:
            errors.append(key + (' 多出' if key in actual else ' 缺失'))
            continue
        exp, obs = expected[key], actual[key]
        for field in ('class', 'layer'):
            if exp[field] != obs[field]:
                errors.append(f'{key} {field} 预期 {exp[field]}，实测 {obs[field]}')
        for k, value in exp.get('props', {}).items():
            if k not in obs.get('props', {}) or not equal(value, obs['props'][k]):
                errors.append(f'{key} 属性 {k} 缺失或不符')
    return errors


# These are prompts for inspection. Add every other applicable sample element.
COMMON = '图名比例 轴网定位 尺寸 标高 索引说明'
SHEETS = {
    '平面': '柱 剪力墙 普通墙 门窗 门窗编号 楼梯 电梯 房间 设备与构造 投影填充',
    '立面': '轮廓层次 门窗分格 外挑构件 材料分界 室外地坪',
    '剖面': '剖切位置 剖切构件 可见投影 构造填充 净高与高差',
    '大样': '定位与引出 连接收口 材料与构造 细部标注',
    '门窗表': '编号 洞口尺寸 数量 开启与分格 性能与备注',
}


def template(sheet):
    names = (COMMON + ' ' + SHEETS[sheet]).split()
    result = dict(sheet=sheet, coverage={k: [] for k in names},
                  pending=[], expected=[], actual=[])
    if sheet == '平面':
        result['joints'] = dict(space='WCS-mm', rules=[], isolated={})
        result['rooms'] = dict(plan={}, observed={})
        result['wall_exceptions'] = {}
        result['lifts'] = {}
    return result


def audit_sheet(manifest, joint_report=None, *, base_dir=None, frame_config_path=None):
    issues = audit(manifest)
    if not isinstance(manifest, dict):
        return issues
    if base_dir is not None or 'delivery' in manifest or 'closeups' in manifest:
        issues.extend(audit_closeups(manifest, base_dir or Path.cwd()))
    if 'frame' in manifest or manifest.get('delivery') == '成图':
        issues.extend(verify_sheet(manifest.get('frame'), config_path=frame_config_path))
    frame = manifest.get('frame')
    boxes = frame.get('boxes') if isinstance(frame, dict) else None
    stair = manifest.get('stair')
    rows = manifest.get('actual')
    has_rail = isinstance(rows, list) and any(
        isinstance(row, dict) and row.get('layer') == 'A-特殊栏杆' for row in rows
    )
    if 'rail_style' in manifest or (
        manifest.get('sheet') == '大样' and isinstance(stair, dict)
        and (stair.get('protection') or has_rail)
    ):
        cases = manifest.get('rail_style')
        issues.extend('栏杆样式 ' + error for error in audit_rail_style(cases))
        if isinstance(cases, list):
            runs = stair.get('runs') if isinstance(stair, dict) else None
            ids = [item.get('id') for item in cases if isinstance(item, dict)]
            if isinstance(runs, list):
                for run in runs:
                    if isinstance(run, dict) and run.get('id') not in ids:
                        issues.append(f"栏杆样式未覆盖 {run.get('id')}")
            evidence = manifest.get('closeups')
            shots = evidence.get('observed') if isinstance(evidence, dict) else None
            bound = {row['shot']:row.get('sha256') for row in shots.values()
                     if isinstance(row, dict) and isinstance(row.get('shot'), str)} if isinstance(shots, dict) else {}
            for item in cases:
                if not isinstance(item, dict):
                    continue
                pair = [item.get(side) for side in ('sample', 'actual')]
                if not all(isinstance(x, dict) and isinstance(x.get('shot'), str) for x in pair):
                    continue
                a, b = [bound.get(x['shot']) for x in pair]
                if not a or not b or a == b:
                    issues.append(f"栏杆样式 {item.get('id')} 缺两张独立且已登记的对应图证")
    if 'component_style' in manifest or (
        manifest.get('sheet') == '大样' and 'stair' in manifest
        and any(isinstance(row, dict) and row.get('class') == 'TDbSymbSection'
                for row in (rows if isinstance(rows, list) else []))
    ):
        issues.extend('图元表达 ' + msg for msg in audit_components(manifest.get('component_style')))
    if 'stair' in manifest:
        issues.extend(audit_stair(manifest['stair']))
    elif manifest.get('sheet') == '大样' and isinstance(manifest.get('actual'), list) and any(
            isinstance(row, dict) and row.get('class') == 'TDbRectStair' for row in manifest['actual']
    ) and any(isinstance(row, dict) and row.get('class') == 'TDbSymbSection' for row in manifest['actual']):
        issues.append('楼梯平剖大样缺少逐跑复核数据 stair')
    if 'area_table' in manifest or (isinstance(boxes, dict) and any('面积' in k and '表' in k for k in boxes)):
        area = manifest.get('area_table')
        issues.extend(audit_area(area))
        if isinstance(area, dict) and isinstance(area.get('rows'), list):
            if not manifest.get('pending') and any(
                isinstance(r, dict) and r.get('pending') for r in [*area['rows'], area.get('total')]
            ):
                issues.append('面积待核项未列入总清单')
    actual = manifest.get('actual')
    for row in actual if isinstance(actual, list) else []:
        if not isinstance(row, dict) or row.get('class') != 'TDbSymbElevation':
            continue
        props = row.get('props')
        value = props.get('Text') if isinstance(props, dict) else None
        if not isinstance(value, str) or not any(c.isdecimal() for c in value):
            issues.append(f"{row.get('id', '?')} 标高未回读到数字")
    sheet = manifest.get('sheet')
    if not isinstance(sheet, str) or sheet not in SHEETS:
        return issues + ['缺少有效图种及范图覆盖清单，逐件相符不能证明施工图完整']
    if manifest.get('pending') != []:
        issues.append('仍有待定项或未核对待定清单')
    groups = manifest.get('coverage')
    if not isinstance(groups, dict):
        return issues + ['缺少独立的范图覆盖清单']
    for key in template(sheet)['coverage']:
        if key not in groups:
            issues.append(f'范图漏查类别 {key}')
    rows = manifest.get('expected')
    specs = {r['id'].strip(): r for r in rows if isinstance(r, dict)
             and isinstance(r.get('id'), str)} if isinstance(rows, list) else {}
    used = set()
    plan_members = set()
    for role, ids in groups.items():
        if isinstance(ids, dict) and set(ids) == {'exclude'}:
            reason = ids['exclude']
            if not isinstance(reason, str) or not reason.strip():
                issues.append(f'{role} 缺不适用依据')
            continue
        if not isinstance(ids, list) or not ids:
            issues.append(f'{role} 未落实到对象')
            continue
        for key in ids:
            if not isinstance(key, str) or key not in specs:
                issues.append(f'{role} 引用未列入预期的对象 {key}')
                continue
            used.add(key)
            row = specs[key]
            if sheet == '平面' and role in ('柱', '剪力墙', '普通墙'):
                if key in plan_members:
                    issues.append(f'{key} 重复归入柱墙类别')
                plan_members.add(key)
                kind = 'TDbColumn' if role == '柱' else 'TDbWall'
                structural = role != '普通墙'
                layer = 'A-柱子、梁板边线' if structural else 'A-墙体'
                props = row.get('props')
                style = props.get('Style') if isinstance(props, dict) else None
                if row.get('class') != kind or row.get('layer') != layer:
                    issues.append(f'{role} {key} 与公司平面原生类或分层不符')
                if not isinstance(style, str) or not style.strip() or (structural and style == '砖'):
                    issues.append(f'{role} {key} 缺材料样式或误套砖墙')
            if sheet == '平面' and role == '门窗编号' and row.get('class') in ('TDbOpening', 'TDbCornerWin'):
                props = row.get('props')
                if (not isinstance(props, dict) or props.get('HideLabel') != '否'
                        or not isinstance(props.get('Label'), str) or not props['Label'].strip()):
                    issues.append(f'{key} 门窗编号隐藏、为空或未经核实')
    if sheet == '平面':
        records = [v for v in actual if isinstance(v, dict)
                   and isinstance(v.get('id'), str)] if isinstance(actual, list) else []
        exemptions, lifts = manifest.get('wall_exceptions', {}), manifest.get('lifts', {})
        if not isinstance(exemptions, dict) or not isinstance(lifts, dict):
            issues.append('墙厚例外和电梯证据须按构件编号登记')
            exemptions, lifts = {}, {}
        issues.extend(inspect_plan(records, {}, exemptions))
        issues.extend(inspect_core(records, groups, lifts))
        for key, spec in specs.items():
            if spec.get('class') in ('TDbColumn', 'TDbWall') and key not in plan_members:
                issues.append(f'{key} 未按柱、剪力墙或普通墙区分')
    if 'rooms' in manifest:
        rooms = manifest['rooms']
        if not isinstance(rooms, dict):
            issues.append('逐间检查格式有误')
        else:
            issues.extend(audit_rooms(rooms.get('plan'), rooms.get('observed')))
    if sheet == '平面' or 'joints' in manifest:
        result = audit_joints(manifest)
        issues.extend(result['issues'])
        if joint_report is not None:
            joint_report.update(result)
    if not used:
        issues.append('未核对任何适用内容')
    for key in sorted(specs.keys() - used):
        issues.append(f'{key} 未归入范图清单')
    return issues


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', nargs='?')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--template', choices=SHEETS)
    mode.add_argument('--objects-only', action='store_true', help='仅作局部对象核查')
    mode.add_argument('--closeups-only', action='store_true', help='仅核交付前局部放大记录和文件')
    args = parser.parse_args()
    if args.template and not args.manifest:
        draft = template(args.template)
        draft.update(delivery='成图', frame={}, closeups=dict(files={}, plan=[], observed={}))
        print(json.dumps(draft, ensure_ascii=False, indent=2))
        sys.exit(0)
    if not args.manifest or args.template:
        parser.error('请提供清单文件，或单独使用 --template 图种')
    try:
        source = Path(args.manifest)
        data = json.loads(source.read_text(encoding='utf-8-sig'))
        joints = {}
        if args.objects_only:
            scope, issues = '仅逐件', audit(data)
        elif args.closeups_only:
            scope, issues = '仅局部放大记录', audit_closeups(data, source.parent)
        else:
            scope = '范图覆盖、逐件与局部放大记录'
            issues = audit_sheet(data, joints, base_dir=source.parent)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    report = {'scope': scope, 'issues': issues}
    if joints:
        report['joints'] = joints
    print(json.dumps(report, ensure_ascii=False))
    sys.exit(int(bool(issues)))
