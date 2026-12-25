# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""楼梯大样同部位图元验收：audit_components(data) -> list[str]。"""
import math


def _text(x):
    return isinstance(x, str) and bool(x.strip())


def _attr_ok(v):
    return (isinstance(v, (bool, str, int))
            or isinstance(v, float) and math.isfinite(v))


def _num_eq(a, b):
    na, da = (a, 1) if isinstance(a, int) else a.as_integer_ratio()
    nb, db = (b, 1) if isinstance(b, int) else b.as_integer_ratio()
    return abs(na * db - nb * da) * 1_000_000 <= da * db


def _val_eq(a, b):
    if isinstance(a, (bool, str)) or isinstance(b, (bool, str)):
        return type(a) is type(b) and a == b
    return _num_eq(a, b)


def _attrs_eq(a, b):
    return a.keys() == b.keys() and all(_val_eq(a[k], b[k]) for k in a)


def _matches(sample, actual):
    attrs = actual["attrs"]
    return (sample["type"] == actual["type"] and sample["layer"] == actual["layer"]
            and all(k in attrs and _val_eq(v, attrs[k]) for k, v in sample["attrs"].items()))


def _obj_problem(o):
    if not isinstance(o, dict):
        return "须为字典"
    for key in ("h", "type", "layer"):
        if not _text(o.get(key)):
            return "句柄非法" if key == "h" else f"{key} 非法"
    attrs = o.get("attrs")
    if not isinstance(attrs, dict):
        return "attrs 须为字典"
    for k, v in attrs.items():
        if not _text(k):
            return "attrs 字段名非法"
        if not _attr_ok(v):
            return f"attrs.{k} 值非法"


def _check(data):
    if not isinstance(data, dict):
        return ["data 须为字典"]
    scope = data.get("scope")
    if not isinstance(scope, list):
        return ["scope 须为句柄列表"]
    errs, handles = [], set()
    for i, h in enumerate(scope):
        if not _text(h):
            errs.append(f"scope 第{i + 1}项句柄非法")
        elif h in handles:
            errs.append(f"scope 句柄重复: {h}")
        else:
            handles.add(h)
    groups = data.get("groups")
    if not isinstance(groups, list) or not groups:
        return errs + ["groups 须为非空列表"]
    ids = set()
    for gi, g in enumerate(groups):
        if not isinstance(g, dict):
            errs.append(f"组[{gi}] 须为字典")
            continue
        gid = g.get("id")
        label = gid if _text(gid) else f"[{gi}]"
        if not _text(gid):
            errs.append(f"组[{gi}] id 非法")
        elif gid in ids:
            errs.append(f"组 {gid} id 重复")
        else:
            ids.add(gid)
        for kind in ("sample", "actual"):
            items = g.get(kind)
            if not isinstance(items, list) or not items:
                errs.append(f"组 {label} {kind} 须为非空列表")
                continue
            for j, o in enumerate(items):
                prob = _obj_problem(o)
                if prob:
                    h = f" h={o['h']!r}" if isinstance(o, dict) and "h" in o else ""
                    errs.append(f"组 {label} {kind}[{j}]{h} {prob}")
    return errs


def audit_components(data):
    """返回差异/错误定位列表；无差异返回 []，任何坏输入均返回错误而不抛出。"""
    errs = _check(data)
    if errs:
        return errs
    scope, groups = data["scope"], data["groups"]
    scope_set, out, seen = set(scope), [], {}
    for g in groups:
        gid, styles = g["id"], []
        for s in g["sample"]:
            for st in styles:
                if ((st["type"], st["layer"]) == (s["type"], s["layer"])
                        and _attrs_eq(st["attrs"], s["attrs"])):
                    if s["h"] not in st["hs"]:
                        st["hs"].append(s["h"])
                    break
            else:
                styles.append({"type": s["type"], "layer": s["layer"],
                               "attrs": s["attrs"], "hs": [s["h"]]})
        hits = [False] * len(styles)
        for a in g["actual"]:
            h, matched = a["h"], False
            if h not in scope_set:
                out.append(f"组 {gid} 成图 {h} 越界")
            elif h in seen:
                out.append(f"组 {gid} 成图 {h} 重复")
            else:
                seen[h] = gid
            for i, st in enumerate(styles):
                if _matches(st, a):
                    hits[i] = matched = True
            if not matched:
                out.append(f"组 {gid} 成图 {h} 不匹配样本")
        for st, hit in zip(styles, hits):
            if not hit:
                out.append(f"组 {gid} 缺样式 样本 {'/'.join(st['hs'])}")
    gids = "/".join(g["id"] for g in groups)
    out.extend(f"组 {gids} 缺漏 {h}" for h in scope if h not in seen)
    return out
