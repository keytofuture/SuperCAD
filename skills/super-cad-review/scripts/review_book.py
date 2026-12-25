# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Build a priority-ordered book without modifying review or CAD identifiers."""
import argparse
from collections import Counter
from html import escape
from html.parser import HTMLParser
from pathlib import Path

from clear_view import validate_svg
from joint_audit import validate, read, file_set
from report_text import check_body

LABELS = {"R":"违反规范","Y":"疑似不符合","N":"图面矛盾","B":"缺资料"}
GRADES = {"A":"高风险或重大错漏","B":"一般矛盾与专业配合","C":"局部待核或文字差错"}
INDEX = "附录：CAD 圈注坐标索引"


def e(value):
    if not isinstance(value,str) or not value.strip():
        raise ValueError("missing report content")
    return escape(value)


def link(dest, number, label, style=""):
    return f'<a class="{style}" href="#{dest}" data-page="{number}">{label}</a>'


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []

    def handle_data(self, data):
        self.lines.append(data)


def graded(issues):
    counts=Counter()
    for issue in issues:
        if issue.get("severity") not in GRADES or issue.get("status") not in LABELS:
            raise ValueError("Every issue needs its own severity A/B/C and evidence status")
        if issue["status"]=="N" and not issue["id"].startswith("Y"):
            raise ValueError("drawing conflicts use yellow Y identifiers")
    for a in sorted(issues,key=lambda a:a["severity"]):
        g=a["severity"]
        counts[g]+=1
        yield a, f"{g}{counts[g]:02}"


def scene(a):
    view,pin=a["view"],a["pin"]
    if a.get("figure_role")!="conflict" or not a.get("focus"):
        raise ValueError("main view must identify the conflict and comparison points")
    for svg in (view,pin):
        validate_svg(svg)
        if not any(t in svg for t in ("<path ","<line ","<polyline ")):
            raise ValueError("blank graphic")
    return (f'<article class="card scene"><strong>{e(a["focus"])}</strong>'
            f'<div class="graphic">{view}</div><p class="small">{e(a["legend"])}</p>'
            f'<div class="position">{pin}<div>{e(a["source"])}　{e(a["floor"])}<br>{e(a["location"])}</div></div></article>')


def compose(project,issues,scope):
    if not scope:
        raise ValueError("empty review scope")
    items=list(graded(issues))
    ids={a["id"]:i for i,(a,code) in enumerate(items,1)}
    if len(ids)!=len(items):
        raise ValueError("duplicate issue ID")
    codes={a["id"]:code for a,code in items}
    priority=[(a,code) for a,code in items if code.startswith("A")]
    stride=max(14,(len(priority)+1)//2)
    pages=[]
    starts={}
    coords=[]
    positions=set()

    def add(title,sub,body,kind="section",ident="",code="",toc=False):
        pages.append((title,sub,body,kind,ident,code,toc))

    def annex(key):
        for table in project.get(key,[]):
            if not table["rows"]:
                raise ValueError("empty "+key)
            size=6 if key=="coordination" else 8
            for start in range(0,len(table["rows"]),size):
                body=""
                for k,txt,val in table["rows"][start:start+size]:
                    if key=="supply" and k not in supply_ids:
                        raise ValueError("unknown supply ID")
                    label=codes.get(k,k)
                    body+=f'<div class="mini"><strong>{e(label)}</strong><span>{e(txt)}</span><span>{e(val)}</span></div>'
                name=table["heading"]+(f"（{start//size+1}）" if len(table["rows"])>size else "")
                add(name,table["sub"],body,toc=start==0)

    supply_ids={a["id"] for a,c in items if a["status"]=="B"}
    listed={r[0] for t in project.get("supply",[]) for r in t["rows"]}
    for a,code in items:
        ident=a["id"]
        starts[ident]=len(pages)
        unlocated=a["status"]=="B" and not a.get("view")
        if unlocated and ident not in listed:
            raise ValueError("unlocated supply missing from register")
        for seq,delta in enumerate([{}]+a.get("continuations",[])):
            item=dict(a,**delta)
            if any(item[k]!=a[k] for k in ("id","status","severity")):
                raise ValueError("continuation changed issue identity")
            if unlocated:
                graphic=f'<article class="card"><h3>补证范围</h3><p>{e(item["location"])}</p><p>{e(item["calc"])}</p></article>'
            else:
                graphic=scene(item)
            label=LABELS[a["status"]]
            orig=("补件号 " if unlocated else "原圈号 ")+e(ident)
            right=f'<article class="card info"><div class="line"><strong>{orig}</strong><span>{label}</span></div>'
            for title,field,more in [("图面问题","evidence","calc"),("规范或交圈影响","reason","rule"),("修改建议","next","accept")]:
                right+=f'<h4>{title}</h4><p>{e(item[field])}</p><div class="read-note">{e(item[more])}</div>'
            right+="</article>"
            caption=code+"　"+item["title"]+("（续）"if seq else "")
            add(caption,code[0]+" 级　"+GRADES[code[0]]+"　/　"+item["discipline"],f'<div class="split">{graphic}{right}</div>',
                "issue" if not seq else "continuation",ident if not seq else "",code,not seq)
        places=a.get("cad_positions")
        if places is None:
            places=[dict(id=ident,source=a["source"],coords=a["coords"],handles=a["handles"])]
        if not places:
            raise ValueError("missing CAD location or reason")
        for pos in places:
            if pos["id"] in positions:
                raise ValueError("duplicate location")
            positions.add(pos["id"])
            coords.append((a,code,pos))

    for k in ("studies","comparisons","coordination"):
        annex(k)
    add("整改与复核要求","专业协调",f'<div class="panel">{e(project["actions"])}</div>',toc=True)
    for k in ("supply","calculations","company","codes"):
        if k!="supply" and not project.get(k):
            raise ValueError("missing "+k)
        annex(k)

    entries=[(i,p[0]) for i,p in enumerate(pages) if p[-1]]
    if len(entries)+1>48:
        entries=[(starts[a["id"]],code[0]+" 级　"+GRADES[code[0]]) for a,code in items if code[1:]=="01"]+[(i,t) for i,t in entries if pages[i][3]=="section"]
    if len(entries)+1>48:
        entries=[(i,t) for i,t in entries if pages[i][3]!="section"]+[(next(i for i,p in enumerate(pages) if p[3]=="section"),"专题、配合与复核附表")]
    entries.append((len(pages),INDEX))
    toc_count=1 if len(entries)<=24 else 2
    quick_count=2 if len(priority)>14 else 1
    first_toc=3+quick_count
    start=first_toc+toc_count

    for offset in range(0,max(len(coords),1),9):
        body=""
        for a,code,pos in coords[offset:offset+9]:
            ident=a["id"]
            jump=link("item-"+str(ids[ident]),start+starts[ident],e(code))
            body+=f'<div class="coordrow">{jump}<strong>{e(pos["id"])}</strong><span>{e(pos["source"])}</span><span>{e(pos["coords"])}</span><span>{e(pos["handles"])}</span></div>'
        add(INDEX+f"（{offset//9+1}）","编号　/　原位置号　/　图号　/　WCS　/　句柄",
            body or "<p>本次无圈注位置。</p>","appendix")

    metrics='<div class="kpis">'
    for g,desc in GRADES.items():
        n=sum(code.startswith(g) for a,code in items)
        metrics+=f'<div class="kpi grade-{g}"><strong>{g} 级　{n} 项</strong><p>{desc}</p></div>'
    metrics+='</div>'
    count=Counter(a["status"] for a,code in items)
    status="　".join(label+f" {count[s]} 项" for s,label in LABELS.items())
    cover=f'<div class="panel">{e(project["scope"])}</div>'+metrics+'<div class="opentoc">'+link("page-3",3,"重大问题速览　03")+link(f"page-{first_toc}",first_toc,"目录")+ '</div>'
    front=[]
    def intro(head,sub,body,kind):
        front.append((head,sub,body,kind,"","",False))
    intro(project["title"],"住宅校审",cover,"cover")
    summary=f'<p>{status}</p><p>分级表示处理优先级，条文判定与原圈号分别保留。</p><div class="panel"><h3>先改什么</h3><p>{e(project["priorities"])}</p><h3>范围与分布</h3><p>{e(project["distribution"])}</p></div>'
    intro("审查综述","项目范围",summary,"summary")
    for num in range(quick_count):
        suffix=f"（{num+1}）" if quick_count>1 else ""
        body='<div class="quick labels"><span>编号</span><span>原圈号</span><span>楼栋、层及部位</span><span>核心问题</span><span>专业</span><span>页</span></div>'
        for a,code in priority[num*stride:num*stride+stride]:
            n=start+starts[a["id"]]
            row="".join(f'<span>{e(txt)}</span>' for txt in (code,a["id"],a["floor"]+" "+a["location"],a["title"],a["discipline"],str(n)))
            body+=link("page-"+str(n),n,row,"quick")
        if stride>14:
            body='<div class="dense-summary">'+body+'</div>'
        intro("重大问题速览表（先看先改）"+suffix,"A级",body if priority else "<p>本轮无 A 级主项。</p>","priority")
    for num in range(toc_count):
        group=entries[num*24:num*24+24]
        body='<div class="tocgrid">'
        half=(len(group)+1)//2
        for j in range(len(group)):
            ix,head=group[j//2+j%2*half]
            n=ix+start
            label=f'<span>{e(head)}</span><b>{n:02}</b>'
            body+=link(f"page-{n}",n,label,"tocline")
        intro(f"目录　{num+1} / {toc_count}","点击查阅",body+"</div>","contents")

    result=[]
    full=front+pages
    for n,(head,sub,body,kind,ident,code,_) in enumerate(full,1):
        home=first_toc+int(len(entries)>24 and n>=entries[24][0]+start)
        nav="　".join(link("page-"+str(p),p,label) for p,label in [(3,"重大问题"),(home,"目录"),(n-1,"上一页"),(n+1,"下一页")] if p!=n and 0<p<=len(full))
        tag=f'<span class="anchor" id="item-{ids[ident]}"></span>' if ident else ""
        caption=f'<div class="top"><div><div class="cap">{e(project["discipline"])}　/　{e(sub)}</div><h2>{e(head)}</h2></div><div class="stamp">{e(project["title"])}<br>{e(project["edition"])}</div></div>'
        section=f'<div class="page" id="page-{n}" data-kind="{kind}" data-code="{code}" data-level="{code[:1]}">{tag}{caption}<div class="printbody">{body}</div><div class="bottom"><span>{e(project["units"])}</span><span>{nav}</span><span>{n:02}　/　{len(full):02}</span></div></div>'
        if kind!="appendix":
            reader=Visible()
            reader.feed(section)
            check_body(" ".join(reader.lines),f"第 {n} 页")
        result.append(section)
    css=(Path(__file__).resolve().parents[1]/"assets/review.css").read_text(encoding="utf8")
    return '<!doctype html><html lang="zh"><meta charset="utf-8"><style>'+css+'</style><div id="paper">'+"".join(result)+'</div></html>'



if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder",type=Path);ap.add_argument("inputs",type=Path)
    a=ap.parse_args();d=a.folder
    report=validate(d,file_set(d,a.inputs))
    if not report["ok"]:raise SystemExit("incomplete review: "+str(len(report["gaps"])))
    project=read(d/"book.json")
    h=read(d/"roster.json")["housing"]
    label="住宅专项校审 · "+h["request"] if h["mode"]=="special" else "住宅建筑施工图校审"
    boundary=h["boundary"] if h["use"]=="mixed" else "限住宅及其配套接口"
    project["scope"]=f'{label}。{boundary}。{project["scope"]}'
    pairs=report["coordination"]["rows"]
    if pairs:
        if not project.get("coordination"):
            raise ValueError("missing technical coordination chapter")
        first=project["coordination"][0]
        if first["heading"]!="跨专业联合校审":
            first["sub"]=first["heading"]+"　/　"+first["sub"]
            first["heading"]="跨专业联合校审"
        project["coordination"].append(dict(heading="逐层专业配合表",sub="跨专业联合校审",rows=pairs))
    if h["mode"]=="full" and not project.get("studies"):
        raise ValueError("missing residential studies")
    html=compose(project,read(d/"issues.json"),read(d/"scope.json"))
    with (d/"print.html").open("x",encoding="utf8") as f:f.write(html)
