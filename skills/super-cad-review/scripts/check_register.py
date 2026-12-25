# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Cross-check all independently generated flags against saved issue/exclusion rows."""
import json
import math
import sys
from pathlib import Path


def label(row, key):
    v = row.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ValueError("missing text " + key)
    return v.strip()


def audit(flags, register):
    expected, owners, refs = set(), {}, set()
    errors = []
    for group in (flags, register):
        if not isinstance(group, list) or not group or not all(isinstance(r, dict) for r in group):
            raise ValueError("expected non-empty arrays of objects")
    for r in flags:
        ident = label(r, "id")
        for key in ("object", "kind", "case"):
            label(r, key)
        if ident in expected:
            errors.append("duplicate flag " + ident)
        expected.add(ident)
    for pos, row in enumerate(register, 1):
        try:
            ref, state = label(row, "ref"), label(row, "state")
            if ref in refs:
                raise ValueError("duplicate ref " + ref)
            refs.add(ref)
            label(row, "basis")
            if state in ("N","X"):
                if row.get("excluded") is not True:
                    raise ValueError("exclusion evidence required")
            elif state in {"R", "Y"}:
                if state == "Y":
                    label(row, "missing")
                    label(row, "next")
                if "xy" in row:
                    p = row["xy"]
                    if not (isinstance(p, list) and len(p)==2 and all(
                            type(v) in (int, float) and math.isfinite(v) for v in p)):
                        raise ValueError("invalid coordinates")
                else:
                    label(row, "reason")
            else:
                raise ValueError("invalid disposition")
            ids = row.get("flags")
            if not isinstance(ids, list) or not ids:
                raise ValueError("expected a nonempty flag list")
            for raw in ids:
                key = label({"flag":raw}, "flag")
                if key not in expected:
                    errors.append("unknown flag " + key)
                elif key in owners:
                    errors.append("double claim " + key)
                else:
                    owners[key] = ref
        except ValueError as e:
            errors.append(f"row {pos}: {e}")
    missing = sorted(expected - owners.keys())
    return dict(ok=not errors and not missing, errors=errors, missing=missing,
                stats=dict(flags=len(expected), claimed=len(owners), records=len(register)))


if __name__ == "__main__":
    try:
        if len(sys.argv) != 3:
            raise ValueError("usage: check_register.py flags.json register.json")
        result = audit(*(json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in sys.argv[1:]))
    except (OSError, ValueError, OverflowError, TypeError) as exc:
        result = dict(ok=False, errors=[str(exc)], missing=[], stats={})
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
