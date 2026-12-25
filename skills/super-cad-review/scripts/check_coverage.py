# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Strict inventory/findings coverage checker.

Usage: python check_coverage.py inventory.json findings.json
Exit 0 only when both inputs are valid, every inventory check is covered
exactly once, and no finding is unreviewed (state U).
"""

import json
import sys

STATES = ("R", "Y", "P", "N", "U", "B", "X")
BASE = {"id", "check", "state", "evidence"}
EXTRA = {"rule", "missing", "next"}
ALLOWED = {"R": {"rule"}, "P": {"rule"}, "Y": {"missing", "next"},
           "N": set(), "U": set(), "B":{"missing","next"}, "X": set()}


def _text(value):
    return isinstance(value, str) and value.strip() != ""


def _err(errors, location, message):
    errors.append({"location": location, "message": message})


def _no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate object key %r" % key)
        obj[key] = value
    return obj


def _reject_constant(name):
    raise ValueError("invalid JSON constant %s" % name)


def _load(path, errors):
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle, object_pairs_hook=_no_duplicate_keys,
                             parse_constant=_reject_constant)
        return True, data
    except OSError as exc:
        _err(errors, path, "cannot read file: %s" % exc)
    except UnicodeDecodeError as exc:
        _err(errors, path, "invalid UTF-8: %s" % exc)
    except json.JSONDecodeError as exc:
        _err(errors, path, "invalid JSON at line %d column %d: %s"
             % (exc.lineno, exc.colno, exc.msg))
    except ValueError as exc:
        _err(errors, path, "invalid JSON: %s" % exc)
    return False, None


def _inventory(data, path, errors):
    if not isinstance(data, list):
        _err(errors, path, "top-level value must be an array")
        return None
    if not data:
        _err(errors, path, "inventory array must not be empty")
    expected, first_id = set(), {}
    for index, row in enumerate(data):
        loc = "%s[%d]" % (path, index)
        if not isinstance(row, dict):
            _err(errors, loc, "row must be an object")
            continue
        for key in ("id", "checks"):
            if key not in row:
                _err(errors, "%s.%s" % (loc, key), "missing required key")
        for key in sorted(set(row) - {"id", "checks"}):
            _err(errors, "%s.%s" % (loc, key), "unexpected key")
        ident, checks = row.get("id"), row.get("checks")
        id_ok = _text(ident)
        if "id" in row and not id_ok:
            _err(errors, loc + ".id", "must be a non-empty string")
        if id_ok:
            if ident in first_id:
                _err(errors, loc + ".id", "duplicate id %r (first at %s[%d])"
                     % (ident, path, first_id[ident]))
            else:
                first_id[ident] = index
        if "checks" in row and not isinstance(checks, list):
            _err(errors, loc + ".checks", "must be an array")
        if not isinstance(checks, list):
            continue
        if not checks:
            _err(errors, loc + ".checks", "must not be empty")
        seen = {}
        for pos, check in enumerate(checks):
            cloc = "%s.checks[%d]" % (loc, pos)
            if not _text(check):
                _err(errors, cloc, "must be a non-empty string")
            elif check in seen:
                _err(errors, cloc, "duplicate check %r (first at checks[%d])"
                     % (check, seen[check]))
            else:
                seen[check] = pos
                if id_ok:
                    expected.add((ident, check))
    return expected


def _findings(data, path, errors):
    if not isinstance(data, list):
        _err(errors, path, "top-level value must be an array")
        return None
    if not data:
        _err(errors, path, "findings array must not be empty")
    valid = []
    for index, row in enumerate(data):
        loc = "%s[%d]" % (path, index)
        before = len(errors)
        if not isinstance(row, dict):
            _err(errors, loc, "row must be an object")
            continue
        for key in sorted(BASE):
            if key not in row:
                _err(errors, "%s.%s" % (loc, key), "missing required key")
        for key in sorted(set(row) - BASE - EXTRA):
            _err(errors, "%s.%s" % (loc, key), "unexpected key")
        ident, check, state = row.get("id"), row.get("check"), row.get("state")
        for key, value in (("id", ident), ("check", check),
                           ("evidence", row.get("evidence"))):
            if key in row and not _text(value):
                _err(errors, "%s.%s" % (loc, key), "must be a non-empty string")
        state_ok = isinstance(state, str) and state in ALLOWED
        if "state" in row and not state_ok:
            _err(errors, loc + ".state", "must be one of R, Y, P, N, U, B, X")
        for key in ("rule", "missing", "next"):
            if key in row and not _text(row[key]):
                _err(errors, "%s.%s" % (loc, key), "must be a non-empty string")
        if state_ok:
            allowed = ALLOWED[state]
            for key in sorted((set(row) & EXTRA) - allowed):
                _err(errors, "%s.%s" % (loc, key), "not allowed for state %s" % state)
            for key in sorted(allowed):
                if key not in row:
                    _err(errors, "%s.%s" % (loc, key),
                         "missing required key for state %s" % state)
        if len(errors) == before:
            valid.append((ident, check, state, loc))
    return valid


def check_coverage(inventory_path, findings_path):
    errors = []
    inv_ok, inv_data = _load(inventory_path, errors)
    fin_ok, fin_data = _load(findings_path, errors)
    expected = _inventory(inv_data, inventory_path, errors) if inv_ok else None
    rows = _findings(fin_data, findings_path, errors) if fin_ok else None

    first, dup_locs = {}, {}
    for ident, check, state, loc in rows or []:
        key = (ident, check)
        if key in first:
            dup_locs.setdefault(key, [first[key][1]]).append(loc)
        else:
            first[key] = (state, loc)
    duplicates = [{"id": i, "check": c, "locations": locs}
                  for (i, c), locs in sorted(dup_locs.items())]
    unreviewed = [{"id": i, "check": c}
                  for (i, c), (state, _) in sorted(first.items()) if state == "U"]
    missing, extra, covered = [], [], 0
    if expected is not None and rows is not None:
        found = set(first)
        missing = [{"id": i, "check": c} for i, c in sorted(expected - found)]
        extra = [{"id": i, "check": c} for i, c in sorted(found - expected)]
        reviewed = {k for k, (state, _) in first.items() if state != "U"}
        covered = len(expected & reviewed)

    stats = {
        "inventory_rows": len(inv_data) if inv_ok and isinstance(inv_data, list) else 0,
        "inventory_pairs": len(expected) if expected is not None else 0,
        "finding_rows": len(fin_data) if fin_ok and isinstance(fin_data, list) else 0,
        "finding_pairs": len(first),
        "covered": covered,
        "missing": len(missing),
        "extra": len(extra),
        "duplicates": len(duplicates),
        "unreviewed": len(unreviewed),
        "errors": len(errors),
    }
    ok = (not errors and not missing and not extra and not duplicates
          and not unreviewed and expected is not None and rows is not None)
    return {"ok": ok, "stats": stats, "missing": missing, "extra": extra,
            "duplicates": duplicates, "unreviewed": unreviewed, "errors": errors}


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 2:
        report = {"ok": False, "errors": [{
            "location": "cli",
            "message": "usage: python check_coverage.py inventory.json findings.json",
        }]}
        print(json.dumps(report, separators=(",", ":")))
        return 2
    report = check_coverage(args[0], args[1])
    print(json.dumps(report, separators=(",", ":")))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
