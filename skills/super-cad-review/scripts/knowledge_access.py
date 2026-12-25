# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Read-only boundary. Credentials and grants always belong to the trusted host.
No network, implicit service identity, project export, shared writes or persistent cache.
"""
from collections import Counter
import re
from datetime import datetime, timezone

def require(value, message):
    if not value:
        raise ValueError(message)

def unique(rows, key):
    result = {}
    for r in rows:
        k = r[key]
        require(isinstance(k,str) and k.strip() and k not in result, "empty or duplicate "+key)
        result[k] = r
    return result

def reconcile_pages(pages, expected):
    """Consume an authorized export, not the top K search hits."""
    seen = {}
    for page in pages:
        require(not seen or len(seen)<len(expected), "unexpected page")
        rows = unique(page["standards"],"entry_id")
        require(rows and len(rows)==page["returned"] and page["total"]==len(expected), "inconsistent catalog")
        require(not rows.keys() & seen.keys(), "repeated source")
        for sid, row in rows.items():
            require(sid in expected and expected[sid]==row["source_sha256"],"scope or edition changed")
        seen.update(rows)
        require(page["truncated"] is (len(seen)<len(expected)), "truncation mismatch")
    require(seen.keys()==expected.keys() and bool(seen), "incomplete catalog")
    return seen

class Reader:
    """Host binds identity on the transport. Refresh grant from authority on each call."""
    def __init__(self, grant, tools, project):
        self.grant, self.tools = grant, tools
        self.project = project
        self.anchor = None
        self._check()
    def _check(self):
        g = self.grant()
        if not g or g.get("project")!=self.project or not self.project or g.get("active") is not True:
            raise PermissionError("missing or revoked project access")
        if datetime.fromisoformat(g["expires"]) <= datetime.now(timezone.utc):
            raise PermissionError("authorization expired")
        fields=("principal","tenant","policy","revision","snapshot")
        stamp=tuple(g[k] for k in fields)
        require(all(isinstance(v,str) and v.strip() for v in stamp), "incomplete identity")
        sources = dict(g["sources"])
        require(sources and all(k and re.fullmatch("[a-f0-9]{64}",h) for k,h in sources.items()),"invalid manifest")
        state=(stamp,sources)
        if self.anchor is not None and self.anchor!=state:
            raise PermissionError("authorization or snapshot changed")
        self.anchor=state
        return sources
    def _call(self, method, **kwargs):
        self._check()
        response=getattr(self.tools,method)(**kwargs)
        self._check()
        if method=="evidence_get":
            return response["evidence"]
        require(response.get("code")==0,"read failed")
        return response["data"]
    def catalog(self, *, pages=None):
        allowed=self._check()
        if pages is None:
            pages=[self._call("standard_list_catalog",limit=100)]
        rows=reconcile_pages(pages,allowed)
        self._check()
        return rows
    def read(self, source, clause):
        allowed=self._check()
        if source not in allowed:
            raise PermissionError("outside authorized sources")
        require(re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,5}",clause),"use reviewed appendix/table locator")
        payload=self._call("standard_read_clause",entry_id=source,clause_no=clause)
        require(payload.get("entry_id")==source and payload.get("requested_clause_no")==clause,"wrong target")
        require(payload.get("found_in_structured_chunks") is True and payload.get("chunks"),
                "unresolved: original page candidates require review")
        result=[]
        for eid,row in unique(payload["chunks"],"id").items():
            require(row["entry_id"]==source and row["locator"]["clause_no"]==clause,"wrong clause")
            item=self._call("evidence_get",evidence_id=eid)
            stamp=self.anchor[0]
            require(item["tenant_id"]==stamp[1] and item["acl_policy_id"]==stamp[2]
                and item["acl_decision"]=="allow" and item["review_status"]=="approved"
                and item["source_id"]==source and item["source_sha256"]==allowed[source]
                and item["source_release_id"] and item["evidence_id"]==eid
                and item["locator"]==row["locator"] and row["content"].strip()
                and row["content"]==item["verbatim_text"],"inconsistent or unapproved evidence")
            result.append({k:item[k] for k in ("evidence_id","source_id","source_release_id",
                "source_sha256","locator","verbatim_text","effective_status")})
        require(len({r["source_release_id"] for r in result})==1,"mixed source releases")
        self._check()
        return result

def inventory(snapshot, metadata):
    """Operator-only offline diagnostic. Output aggregates, never grants or verbatim records."""
    sources=unique(snapshot["sources"],"declared_source_sha256")
    structured={h:s for h,s in sources.items() if s["included_in_rebuild"]}
    pdf=unique(metadata["documents"],"source_sha256")
    require(all(d["publication_status"]=="published" and d["review_status"]=="approved" for d in pdf.values()),"unpublished metadata")
    require(all(h==s["observed_raw_sha256"] for h,s in sources.items()),"source hash mismatch")
    ids=unique(structured.values(),"source_id")
    ev=unique(snapshot["evidence"],"evidence_id")
    counts=Counter()
    for row in ev.values():
        sid=row["source_id"]
        require(row["review_status"]=="approved" and sid in ids and
                row["source_release_id"]==ids[sid]["source_release_id"],"unexpected evidence")
        counts[sid]+=1
    require(all(counts[k]==v["approved_evidence_count"]>0 for k,v in ids.items()),"receipt mismatch")
    return dict(mode="operator_metadata_only",structured=len(structured),original_catalog=len(pdf),
        both=len(structured.keys()&pdf.keys()),unique_sources=len(structured.keys()|pdf.keys()),
        evidence=len(ev),with_catalog_record=sum(counts[v["source_id"]] for h,v in structured.items() if h in pdf),
        unresolved_status=sum(x["effective_status"]=="unknown" or x["jurisdiction"]=="unknown" for x in ev.values()),
        metadata_only_blocked=sum(sources.get(h,{}).get("review_status")=="source_verification_blocked" for h in pdf))

if __name__=="__main__":
    import argparse,json
    from pathlib import Path
    ap=argparse.ArgumentParser(description="Offline metadata counts only. No HERMES identity granted.")
    ap.add_argument("receipt",type=Path)
    ap.add_argument("published",type=Path)
    a=ap.parse_args()
    def read(path):return json.loads(path.read_text(encoding="utf-8-sig"))
    print(json.dumps(inventory(read(a.receipt)["snapshot"],read(a.published))))
