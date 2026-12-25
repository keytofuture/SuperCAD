# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import unittest, sys, json
from tempfile import TemporaryDirectory
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from knowledge_access import Reader, reconcile_pages
from clause_locator import locate
from review_basis import candidates,compare,verified,audit,seal,width_needed

class Boundary(unittest.TestCase):
    def setUp(self):
        self.g=dict(principal="a",tenant="t",policy="x",snapshot="v",project="p",revision="1",
            expires="2099-01-01T00:00:00+00:00",active=True,sources={"s":"a"*64})
        self.client=Reader(lambda:self.g,self,"p")
        self.item=dict(source_id="s",source_sha256="a"*64,locator=dict(clause_no="1.2"),
            source_release_id="b",evidence_id="e",tenant_id="t",acl_policy_id="x",
            acl_decision="allow",review_status="approved",verbatim_text="text",effective_status="unknown")
    def standard_read_clause(self,entry_id,clause_no):
        return dict(code=0,data=dict(entry_id=entry_id,requested_clause_no=clause_no,
            found_in_structured_chunks=True,chunks=[dict(id="e",entry_id="s",locator={"clause_no":"1.2"},content="text")]))
    def evidence_get(self,evidence_id):return dict(evidence=self.item)
    def test_identity(self):
        self.assertEqual(self.client.read("s","1.2")[0]["effective_status"],"unknown")
        with self.assertRaises(PermissionError):self.client.read("other","1.2")
        self.item["source_sha256"]="b"*64
        with self.assertRaises(ValueError):self.client.read("s","1.2")
        self.g["revision"]="2"
        with self.assertRaises(PermissionError):self.client.read("s","1.2")
        self.g["active"]=False
        with self.assertRaises(PermissionError):self.client.read("s","1.2")
    def test_expiry_and_midread_revocation(self):
        self.g['expires']='2001-01-01T00:00:00+00:00'
        with self.assertRaises(PermissionError):self.client.read("s","1.2")
        self.g['expires']='2099-01-01T00:00:00+00:00'
        def revoke(evidence_id):
            self.g['active']=False
            return dict(evidence=self.item)
        self.evidence_get=revoke
        with self.assertRaises(PermissionError):self.client.read("s","1.2")
    def test_fallback_is_not_body(self):
        def pages(entry_id,clause_no):
            return dict(code=0,data=dict(entry_id=entry_id,requested_clause_no=clause_no,
                found=True,found_in_original_pages=True,found_in_structured_chunks=False))
        self.standard_read_clause=pages
        with self.assertRaises(ValueError):self.client.read("s","1.2")
    def test_pages(self):
        ids={str(i):"d" for i in range(103)}
        def page(start,end):
            return dict(total=103,returned=end-start,truncated=end<103,
                standards=[dict(entry_id=str(i),source_sha256="d") for i in range(start,end)])
        p,q=page(0,100),page(100,103)
        self.assertEqual(len(reconcile_pages([p,q],ids)),103)
        for pages in ([p],[p,p],[q],[p,dict(q,total=104)]):
            with self.assertRaises(ValueError):reconcile_pages(pages,ids)
    def test_location(self):
        self.assertFalse(locate(["1.2.30 11.2.3 1.2.3A 1.2.3.1 1.2.3—1"],"1.2.3"))
        pages=["目录\n1.2.3 ... 54","参见 1.2.3","","１. ２. ３ 正文","条文说明\n1.2.3 注"]
        self.assertEqual([x["role"] for x in locate(pages,"1.2.3")],
                         ["contents","reference","scan","heading","commentary"])
        for k in ("A.1.2","表2.1.2","1.2.3A"):
            self.assertEqual(locate([k+" 标题"],k)[0]["role"],"heading")
    def test_crosswalk(self):
        from clause_index import index,lookup
        b=index()
        rows=lookup("GB55037-2022 第 7. 1. 4条、7.1.7条和GB 55019-2021 第2.5.4条",b)
        self.assertEqual(len(rows),3)
        self.assertTrue(all(r['candidate'] for r in rows))
        for r in lookup("GB55037-2022 第7.1.4A、表7.1.4-1、A.1.2",b):
            self.assertIsNone(r["candidate"])
        for r in lookup("GB55037-2010 第7.1.4条 GB55037-2022 7.1.40",b):
            self.assertIsNone(r["candidate"])
    def test_comparisons(self):
        for rule in candidates().values():
            n=rule["limit"]
            sample=dict(unit=rule["unit"],low=n,high=n)
            self.assertEqual(compare(rule,sample),"P")
            with self.assertRaises(ValueError):compare(rule,dict(sample,unit="other"))
            with self.assertRaises(ValueError):compare(rule,dict(sample,low=float("nan")))
        self.assertEqual(width_needed(125,0.8),1000)
        with self.assertRaises(ValueError):width_needed(1,None)
    def test_audit(self):
        ctx=dict(region="X",as_of="2024-06-01",date_basis="test",checked_by="test")
        b=candidates()
        ref=dict(b["exit_door"],id="ref",template="exit_door",locator="article",
            status="verified",checked="2025-05-01",role="body",origin="public",force="mandatory",
            complete=True,region="CN",review="reviewed",exceptions="tested")
        for bad in (dict(region="Z"),dict(end="2024-06-01"),dict(status="pending"),
            dict(role="contents"),dict(clause="7.1.40"),dict(complete=False),dict(origin="hermes")):
            with self.assertRaises(ValueError):verified(dict(ref,**bad),ctx,b,None)
        k=dict(id="object",check="width")
        scope=[dict(k,family="opening")]
        v=ref["limit"]
        d=dict(k,state="P",evidence="observed",rule=ref["edition"],refs=["ref"],applies="applicable",
               readings={"ref":dict(low=v,high=v,unit="mm")})
        ledger=dict(context=ctx,refs=[ref],obligations=[dict(k,refs=["ref"])])
        with TemporaryDirectory() as root:
            p=Path(root)
            for file,obj in (("sources",{}),("basis",ledger),("scope",scope)):
                (p/(file+".json")).write_text(json.dumps(obj),encoding="utf8")
            seal(p)
            self.assertTrue(audit(p,scope,[d])["ok"])
            for bad in (dict(refs=[]),dict(rule="GB 12345"),dict(rule="GB55037-2022 第7.1.40条"),
                        dict(rule="GB55037-2011 第7.1.4条"),dict(state="R"),dict(applies="")):
                self.assertFalse(audit(p,scope,[dict(d,**bad)])["ok"])
            self.assertFalse(audit(p,scope,[dict(d,state="PASS")])["ok"])
            self.assertFalse(audit(p,scope,[d,d])["ok"])
            self.assertFalse(audit(p,scope,[])["ok"])
            neg=dict(d,readings={"ref":dict(low=v-10,high=v-10,unit="mm")})
            self.assertTrue(audit(p,scope,[dict(neg,state="R")])["ok"])
            suspect=dict(neg,state="Y",signal="short",missing="use",next="trace")
            self.assertFalse(audit(p,scope,[suspect])["ok"])
            self.assertTrue(audit(p,scope,[dict(suspect,uncertainty="alternative designation")])["ok"])
            d["readings"]["ref"]["low"]=0
            self.assertFalse(audit(p,scope,[d])["ok"])
            (p/"basis.json").write_text("{}")
            self.assertFalse(audit(p,scope,[d])["ok"])

