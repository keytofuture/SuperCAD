# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Candidate locations only. Separate full text, references and non-text pages."""
import re, unicodedata, json

def clean(s):
    s=unicodedata.normalize("NFKC",s).translate(str.maketrans("‐‑–—−","-----"))
    return re.sub(r"\s*\.\s*",".",s).strip()

def locate(pages,identifier):
    ident=re.sub(r"^([图表])\s+",r"\1",clean(identifier))
    if not re.fullmatch(r"[图表]?(?:[A-Z]|\d+)(?:\.\d+){1,6}[A-Z]?(?:-\d+)?",ident):
        raise ValueError("invalid identifier")
    match=re.compile(r"(?<![A-Za-z0-9.])"+re.escape(ident)+r"(?![A-Za-z0-9]|[.-]\d)")
    result=[]
    commentary=False
    for page,raw in enumerate(pages,1):
        if not raw.strip():
            result.append(dict(page=page,line=1,text="",role="scan"))
            continue
        lines=raw.splitlines()
        contents=any(re.sub(r"\s","",s) in {"目录","目次","条文说明目录"} for s in lines)
        for n,line in enumerate(lines,1):
            s=re.sub(r"([图表])\s+(?=[\dA-Z])",r"\1",clean(line))
            if re.sub(r"\s","",s)=="条文说明" and not contents:
                commentary=True
            m=match.search(s)
            if not m:continue
            if commentary or "条文说明" in s:role="commentary"
            elif contents or re.search(r"目\s*[录次]|\.{2,}|…|·{2,}",s):role="contents"
            elif m.start()==0 and not re.search(r"\s+\d+\s*$",s):role="heading"
            else:role="reference"
            result.append(dict(page=page,line=n,text=line,role=role))
    return result

if __name__=="__main__":
    import sys
    from pathlib import Path
    print(json.dumps(locate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")),sys.argv[2]),ensure_ascii=False))
