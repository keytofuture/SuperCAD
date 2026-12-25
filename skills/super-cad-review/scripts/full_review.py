# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import json, sys
STATES = tuple("RYBNPXU")
REQ_REF = set("RYBN")
NEED = {"R": ("rule",), "Y": ("rule", "signal", "missing", "next"), "B": ("missing", "next"), "P": ("rule",), "X": ("exclusion",)}
def _text(v): return isinstance(v, str) and bool(v.strip())
def _has(v): return bool(v.strip()) if isinstance(v, str) else bool(v)
def _scope(rows):
    out = []
    for r in rows:
        if not isinstance(r, dict) or not all(_text(r.get(x)) for x in ("id", "check", "family")): raise ValueError("scope row/fields")
        s = r.get("sources")
        if not (isinstance(s, list) and s and all(_text(x) for x in s)): raise ValueError("scope sources")
        out.append((r["id"], r["check"]))
    return out
def _decisions(rows):
    out = []
    for d in rows:
        if not isinstance(d, dict) or not (_text(d.get("id")) and _text(d.get("check"))): raise ValueError("decision row/id/check")
        if not isinstance(d.get("state"), str) or d.get("state") not in STATES or not _text(d.get("evidence")): raise ValueError("decision state/evidence")
        out.append(d)
    return out
def _issues(rows):
    out = []
    for r in rows:
        if not isinstance(r, dict) or not (_text(r.get("id")) and _text(r.get("status"))): raise ValueError("issue row/id/status")
        i, st, ks = r["id"], r["status"], r.get("keys")
        if st not in REQ_REF: raise ValueError("issue status")
        if not isinstance(ks, list) or not ks: raise ValueError("issue keys")
        parsed = [(k[0], k[1]) for k in ks if isinstance(k, (list, tuple)) and len(k) == 2 and _text(k[0]) and _text(k[1])]
        if len(parsed) != len(ks): raise ValueError("issue key")
        out.append((i, st, parsed))
    return out
def audit(scope, decisions, issues):
    if not all(isinstance(x, list) for x in (scope, decisions, issues)): raise ValueError("inputs must be arrays")
    skeys, decs, irows = _scope(scope), _decisions(decisions), _issues(issues)
    gaps = []
    counts = {s: 0 for s in STATES}
    for d in decs: counts[d["state"]] += 1
    sc = {}
    for k in skeys: sc[k] = sc.get(k, 0) + 1
    gaps += ["duplicate scope key: %s/%s" % k for k, n in sc.items() if n > 1]
    if not skeys: gaps.append("scope is empty")
    sset = set(sc)
    by_key = {}
    for d in decs: by_key.setdefault((d["id"], d["check"]), []).append(d)
    gaps += ["duplicate decision key: %s/%s" % k for k, ds in by_key.items() if len(ds) > 1]
    gaps += ["extra decision key: %s/%s" % k for k in by_key if k not in sset]
    gaps += ["missing decision key: %s/%s" % k for k in sset if k not in by_key]
    for d in decs:
        st, k = d["state"], (d["id"], d["check"])
        tag = "%s/%s" % k
        if st == "U": gaps.append("U must fail: " + tag)
        for f in NEED.get(st, ()):
            if not _text(d.get(f)): gaps.append("missing %s: %s" % (f, tag))
        if st in REQ_REF and not _text(d.get("ref")): gaps.append("missing ref: " + tag)
        elif st not in REQ_REF and _has(d.get("ref")): gaps.append("forbidden ref: " + tag)
    by_issue = {}
    for i, st, ks in irows: by_issue.setdefault(i, []).append((st, ks))
    gaps += ["duplicate issue id: " + i for i, rs in by_issue.items() if len(rs) > 1]
    owners = {}
    for i, st, ks in irows:
        seen = set()
        for k in ks:
            if k in seen: gaps.append("duplicate issue key: %s/%s in %s" % (k[0], k[1], i))
            seen.add(k)
            owners.setdefault(k, []).append(i)
            if k not in sset: gaps.append("extra issue key: %s/%s in %s" % (k[0], k[1], i))
    gaps += ["duplicate issue key across issues: %s/%s" % k for k, ids in owners.items() if len(ids) > 1]
    for d in decs:
        st = d["state"]
        if st not in REQ_REF or not _text(d.get("ref")): continue
        ref, k = d["ref"], (d["id"], d["check"])
        if ref not in by_issue:
            gaps.append("ref to missing issue: %s/%s -> %s" % (k[0], k[1], ref)); continue
        for ist, iks in by_issue[ref]:
            if k not in iks: gaps.append("ref key not in issue keys: %s/%s -> %s" % (k[0], k[1], ref))
            if ist != st: gaps.append("status mismatch: %s/%s is %s, issue %s is %s" % (k[0], k[1], st, ref, ist))
    for i, st, ks in irows:
        if not any(d["state"] in REQ_REF and d.get("ref") == i for d in decs): gaps.append("unreferenced issue: " + i)
        for k in ks:
            if k in sset and not any(d["state"] in REQ_REF and d.get("ref") == i for d in by_key.get(k, [])):
                gaps.append("issue key has no matching decision: %s/%s -> %s" % (k[0], k[1], i))
    return {"ok": not gaps, "gaps": gaps, "counts": counts}
def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        print("usage: full_review.py scope.json decisions.json issues.json", file=sys.stderr); return 2
    try:
        with open(args[0], "r", encoding="utf-8-sig") as a, open(args[1], "r", encoding="utf-8-sig") as b, open(args[2], "r", encoding="utf-8-sig") as c:
            result = audit(json.load(a), json.load(b), json.load(c))
    except (OSError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr); return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1
if __name__ == "__main__": sys.exit(main())
