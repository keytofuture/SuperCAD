# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Finish a headless proof with real bookmarks, then re-open and audit every page."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import fitz
from report_text import check_body


def compact(txt):
    return "".join(txt.split())


def destination(doc, link):
    # Chromium normally emits GoTo. Some PDF engines expose Fit as a named link.
    if link["kind"]==fitz.LINK_GOTO or (link.get("nameddest") and type(link.get("page")) is int):
        return link["page"]+1
    typ, target=doc.xref_get_key(link["xref"],"Dest")
    if typ=="array" and re.match(r"^\[\d+ 0 R",target):
        ref=int(target.split()[0][1:])
        return next(i+1 for i in range(len(doc)) if doc.page_xref(i)==ref)
    raise ValueError("unresolved local link")


def audit(doc, rows):
    n=len(rows)
    if not n or len(doc)!=n:
        raise ValueError("physical page count mismatch")
    if doc.get_toc()!=[[1,row["title"],i] for i,row in enumerate(rows,1)]:
        raise ValueError("missing or misdirected bookmarks")
    total=0
    for i,(page,row) in enumerate(zip(doc,rows),1):
        raw=page.get_text()
        if row.get("appendix") is not True:
            check_body(raw,f"第 {i} 页")
        txt=compact(raw)
        w,h=page.rect.width,page.rect.height
        if not (830<w<850 and 585<h<605) or compact(row["title"]) not in txt or f"{i:02}/{n:02}" not in txt:
            raise ValueError(f"page {i} layout / title / footer")
        if "\ufffd" in txt or "\x00" in txt:
            raise ValueError(f"page {i} unreadable text")
        if row["scene"] and not any(q["type"] in ("s","fs") and max(q["rect"].width,q["rect"].height)>5
                and q["rect"].x1<w*.7 for q in page.get_drawings()):
            raise ValueError(f"page {i} no visible drawing strokes")
        links=page.get_links()
        targets=Counter(destination(doc,a) for a in links)
        if all(a.get("nameddest") for a in links):
            expected=Counter(zip(row["anchors"],row["links"],strict=True))
            actual=Counter((a["nameddest"],destination(doc,a)) for a in links)
            if actual!=expected:
                raise ValueError(f"page {i} wrong link anchor")
        if not links or targets!=Counter(row["links"]) or any(t<1 or t>n for t in targets):
            raise ValueError(f"page {i} links {targets} vs {row['links']}")
        total+=len(links)
        pix=page.get_pixmap(matrix=fitz.Matrix(1.25,1.25),colorspace=fitz.csGRAY,alpha=False)
        if pix.is_unicolor:
            raise ValueError(f"page {i} blank")
    return dict(pages=n,bookmarks=n,links=total)


def finish(directory):
    rows=json.loads((directory/"layout.json").read_text(encoding="utf8"))
    with fitz.open(directory/"review.pdf") as proof:
        proof.set_toc([[1,row["title"],i] for i,row in enumerate(rows,1)])
        data=proof.tobytes(garbage=3,deflate=True)
    with fitz.open(stream=data,filetype="pdf") as doc:
        audit(doc,rows)
    target=directory/"review-book.pdf"
    with target.open("xb") as f:
        f.write(data)
    with fitz.open(target) as doc:
        return audit(doc,rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    print(json.dumps(finish(parser.parse_args().folder)))
