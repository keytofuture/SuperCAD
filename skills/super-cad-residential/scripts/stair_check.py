# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import json
import math
import sys

GEOM_TOL = 0.01
_FLOAT_EPS = 1e-9


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def _within_tolerance(lhs, rhs):
    try:
        if isinstance(lhs, float) and not math.isfinite(lhs):
            return False
        if isinstance(rhs, float) and not math.isfinite(rhs):
            return False
        return abs(lhs - rhs) <= GEOM_TOL + _FLOAT_EPS
    except (ArithmeticError, ValueError):
        return False


def _check_id(item, path, seen_ids, issues):
    if "id" not in item:
        return
    ident = item["id"]
    if not isinstance(ident, str) or not ident.strip():
        issues.append(f"{path}.id 必须为非空字符串")
    elif ident in seen_ids:
        issues.append(
            f"{path}.id 重复：{ident!r}（已出现在 {seen_ids[ident]}）"
        )
    else:
        seen_ids[ident] = path


def audit_stair(data):
    issues = []
    if not isinstance(data, dict):
        return ["根对象必须为 JSON 对象"]

    runs = data.get("runs")
    if "runs" not in data:
        issues.append("根对象 缺少字段 runs")
    elif not isinstance(runs, list) or not runs:
        issues.append("runs 必须为非空列表")

    landings = data.get("landings")
    if "landings" not in data:
        issues.append("根对象 缺少字段 landings")
    elif not isinstance(landings, list) or not landings:
        issues.append("landings 必须为非空列表")

    seen_ids = {}

    if isinstance(runs, list):
        prev_hi = None
        prev_path = None
        for i, run in enumerate(runs):
            path = f"runs[{i}]"
            if not isinstance(run, dict):
                issues.append(f"{path} 必须为对象")
                prev_hi = None
                prev_path = None
                continue

            for field in (
                "id", "n", "r", "tread", "length",
                "lo", "hi", "min_clear", "checks",
            ):
                if field not in run:
                    issues.append(f"{path} 缺少字段 {field}")
            _check_id(run, path, seen_ids, issues)

            n_value = None
            if "n" in run:
                n = run["n"]
                if isinstance(n, bool) or not isinstance(n, int) or n < 2:
                    issues.append(f"{path}.n 必须为 >=2 的整数")
                else:
                    n_value = n

            values = {}
            for field in ("r", "tread", "length", "lo", "hi", "min_clear"):
                if field not in run:
                    continue
                value = run[field]
                if not _is_finite_number(value):
                    issues.append(f"{path}.{field} 必须为有限实数")
                elif field in ("lo", "hi"):
                    values[field] = value
                elif value <= 0:
                    issues.append(f"{path}.{field} 必须为正数")
                else:
                    values[field] = value

            if "checks" in run:
                checks = run["checks"]
                if not isinstance(checks, list) or not checks:
                    issues.append(f"{path}.checks 必须为非空列表")
                else:
                    for j, pair in enumerate(checks):
                        cpath = f"{path}.checks[{j}]"
                        if not isinstance(pair, list) or len(pair) != 2:
                            issues.append(
                                f"{cpath} 必须为包含两个标高的数值对"
                            )
                            continue
                        bottom, top = pair
                        if not (
                            _is_finite_number(bottom)
                            and _is_finite_number(top)
                        ):
                            issues.append(
                                f"{cpath} 两个标高必须为有限实数"
                            )
                            continue
                        if "min_clear" in values:
                            clear = top - bottom
                            if clear < values["min_clear"]:
                                issues.append(
                                    f"{cpath} 净空不足：障碍物底标高-踏步完成面标高="
                                    f"{clear} < min_clear={values['min_clear']}"
                                )

            if n_value is not None and "tread" in values and "length" in values:
                try:
                    computed = (n_value - 1) * values["tread"]
                except ArithmeticError:
                    computed = None
                if computed is None or not _within_tolerance(
                    computed, values["length"]
                ):
                    shown = "计算溢出" if computed is None else str(computed)
                    issues.append(
                        f"{path} 不满足 (n-1)*tread=length："
                        f"(n-1)*tread={shown}，length={values['length']}"
                        f"（容差 0.01mm）"
                    )

            if (
                n_value is not None
                and "r" in values
                and "lo" in values
                and "hi" in values
            ):
                try:
                    rise = n_value * values["r"]
                    height = values["hi"] - values["lo"]
                except ArithmeticError:
                    rise = None
                    height = None
                if (
                    rise is None
                    or height is None
                    or not _within_tolerance(rise, height)
                ):
                    rise_text = "计算溢出" if rise is None else str(rise)
                    height_text = "计算溢出" if height is None else str(height)
                    issues.append(
                        f"{path} 不满足 n*r=hi-lo："
                        f"n*r={rise_text}，hi-lo={height_text}"
                        f"（容差 0.01mm）"
                    )

            if i > 0 and prev_hi is not None and "lo" in values:
                if not _within_tolerance(prev_hi, values["lo"]):
                    issues.append(
                        f"{path}.lo 与前跑 {prev_path}.hi 不一致："
                        f"{values['lo']} != {prev_hi}（容差 0.01mm）"
                    )

            if "hi" in values:
                prev_hi = values["hi"]
                prev_path = path
            else:
                prev_hi = None
                prev_path = None

    if isinstance(landings, list):
        for i, landing in enumerate(landings):
            path = f"landings[{i}]"
            if not isinstance(landing, dict):
                issues.append(f"{path} 必须为对象")
                continue

            for field in ("id", "span", "left", "right", "clear_min"):
                if field not in landing:
                    issues.append(f"{path} 缺少字段 {field}")
            _check_id(landing, path, seen_ids, issues)

            values = {}
            for field in ("span", "left", "right", "clear_min"):
                if field not in landing:
                    continue
                value = landing[field]
                if not _is_finite_number(value):
                    issues.append(f"{path}.{field} 必须为有限实数")
                elif field in ("left", "right"):
                    if value < 0:
                        issues.append(f"{path}.{field} 必须为非负数")
                    else:
                        values[field] = value
                elif value <= 0:
                    issues.append(f"{path}.{field} 必须为正数")
                else:
                    values[field] = value

            if all(
                field in values
                for field in ("span", "left", "right", "clear_min")
            ):
                try:
                    clear = values["span"] - values["left"] - values["right"]
                except ArithmeticError:
                    issues.append(f"{path} 平台净宽计算溢出")
                    continue
                if clear < values["clear_min"]:
                    issues.append(
                        f"{path} 平台净宽不足："
                        f"span-left-right={clear} < clear_min={values['clear_min']}"
                    )

    if "protection" in data:
        guards = data["protection"]
        if not isinstance(guards, list) or not guards:
            issues.append("protection 须包含实际防护测量记录")
            return issues
        for i, guard in enumerate(guards):
            path = f"protection[{i}]"
            if not isinstance(guard, dict):
                issues.append(f"{path} 必须为对象")
                continue
            _check_id(guard, path, seen_ids, issues)
            if "id" not in guard:
                issues.append(f"{path} 缺少 id")
            heights = guard.get("heights")
            if (not isinstance(heights, list) or len(heights) < 2
                    or not all(_is_finite_number(v) and v > 0 for v in heights)):
                issues.append(f"{path} 至少需要两项同基准的扶手高度")
            elif not _within_tolerance(max(heights), min(heights)):
                issues.append(f"{path} 扶手高度不一致 {heights}")
            if "feet" not in guard:
                continue
            feet = guard["feet"]
            if not isinstance(feet, list) or not feet:
                issues.append(f"{path}.feet 缺少杆脚实测点")
                continue
            for j, pair in enumerate(feet):
                if (not isinstance(pair, list) or len(pair) != 2
                        or not all(_is_finite_number(v) for v in pair)):
                    issues.append(f"{path}.feet[{j}] 须为两项标高")
                elif not _within_tolerance(*pair):
                    issues.append(f"{path}.feet[{j}] 杆脚与支承标高不符 {pair}")
    return issues


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        issues = ["命令行参数错误：需要且仅需要一个输入 JSON 文件路径"]
    else:
        try:
            with open(args[0], "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
        except (OSError, UnicodeError, ValueError, RecursionError) as exc:
            issues = [f"输入文件 {args[0]} 无法读取或解析：{exc}"]
        else:
            issues = audit_stair(data)

    print(json.dumps({"issues": issues}, ensure_ascii=False))
    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
