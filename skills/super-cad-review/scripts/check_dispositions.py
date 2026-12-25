# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Reconcile adverse measurements against independently reread decisions; no legal defaults."""
import json
import sys
from pathlib import Path
from plan_checks import compare


def required(row, field):
    value = row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("nonempty text required: " + field)
    return value.strip()


def key(row):
    return tuple(required(row, name) for name in ("id", "check", "case"))


def index(rows):
    if not isinstance(rows, list):
        raise ValueError("expected an array")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("expected objects")
        k = key(row)
        if k in result:
            raise ValueError("duplicate measurement key " + str(k))
        result[k] = row
    return result


def audit(measures, decisions):
    source, final = index(measures), index(decisions)
    if not source:
        raise ValueError("empty measurements")
    flags = {}
    for k, row in source.items():
        if type(row.get("limit")) not in (float, int):
            raise ValueError("finite numeric limit required")
        verdict = compare(row["low"], row["high"], row["op"], row["limit"])
        if verdict != "meets":
            flags[k] = verdict
    gaps = []
    for k, verdict in flags.items():
        d = final.get(k)
        reason = None
        if d is None:
            reason = "no disposition"
        elif any(source[k][field] != d.get(field) for field in ("low","high","op","limit")):
            reason = "different measurement or limit"
        elif not all(isinstance(d.get(n), str) and d[n].strip() for n in ("ref","basis")):
            reason = "missing final reference or rationale"
        elif d.get("state") not in ("R", "Y", "N","X"):
            reason = "needs issue or documented exclusion"
        elif d["state"] == "R" and verdict != "fails":
            reason = "interval straddles threshold"
        elif d["state"] in ("N","X") and d.get("excluded") is not True:
            reason = "explicit exclusion required; an index is insufficient"
        elif d["state"] == "Y" and not all(isinstance(d.get(n), str) and d[n].strip()
                                       for n in ("missing","next")):
            reason = "yellow needs missing input and decision step"
        if reason:
            gaps.append(dict(zip(("id","check","case"), k), reason=reason))
    orphan = sorted(set(final) - set(source))
    return {"ok": not gaps and not orphan, "measurements":len(source),
            "flags":len(flags), "unresolved":gaps, "orphan":orphan}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python check_dispositions.py measurements.json decisions.json")
    try:
        report = audit(*(json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in sys.argv[1:]))
    except (ValueError, OSError, TypeError, KeyError, OverflowError) as exc:
        sys.exit(f"invalid input: {exc}")
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
