# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Candidate extraction for flattened 2D drawings in LibreDWG-web JSON.
Only common planar symbols are recognized. Inspect raw graphics before disposition.
"""
import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from shapely import Polygon, LineString, Point
from landing_scan import scan

EXCLUDE = re.compile(r"电子签名|AUDIT[_-]|批注|审图|修订|意见|校审|修改云|云线|回复|图审|REVIEW|MARKUP|REVCLOUD|QA[-_]",re.I)
STAIR = re.compile("踏步|楼梯|台阶|STAIR|TREAD|STEP",re.I)
DOOR = re.compile("DORLIB|DOOR|平开门|防火门|门扇",re.I)


def xy(v):
    return v["x"],v["y"]


def insert_map(parent,ref,block):
    x,y=xy(ref["insertionPoint"])
    u,v=xy(block["basePoint"])
    c,s=math.cos(ref["rotation"]),math.sin(ref["rotation"])
    def project(p):
        a,b=(p[0]-u)*ref["xScale"],(p[1]-v)*ref["yScale"]
        return parent((x+c*a-s*b,y+s*a+c*b))
    return project


def symbol(children,project):
    """Local-X standard swing symbol. Require alignment with visible leaf strokes."""
    leaves=[]
    arcs=[e for e in children if e["type"]=="ARC"]
    lines=[(xy(e["startPoint"]),xy(e["endPoint"])) for e in children if e["type"]=="LINE"]
    if not arcs:
        return []
    for arc in arcs:
        x,y=xy(arc["center"])
        radius=arc["radius"]
        if radius<=0:
            return []
        start,end=arc["startAngle"],arc["endAngle"]
        closed,opened=sorted((start,end),key=lambda t:abs(math.sin(t)))
        if abs(math.sin(closed))>.05 or abs(math.sin(opened))<.08:
            return []
        tip=x+radius*math.cos(opened),y+radius*math.sin(opened)
        candidates=[]
        for u,v in lines:
            for a,b in ((u,v),(v,u)):
                if math.dist(a,(x,y))>.09*radius or math.dist(b,tip)>.095*radius:
                    continue
                if abs(math.dist(a,b)-radius)>.08*radius:
                    continue
                candidates.append((math.dist(a,(x,y))+math.dist(b,tip),a,b))
        if not candidates:
            return []
        _,a,b=min(candidates)
        # Preserve the measured slope. For paired panel outlines use hinge centre.
        if abs(b[0]-a[0])<.001*radius:
            leaves.append([project((x,y)),project((x,b[1]))])
        else:
            leaves.append([project(a),project(b)])
    return leaves


def extract(db,exclude=EXCLUDE,door=DOOR):
    layers={r["name"]:r for r in db["tables"]["LAYER"]["entries"]}
    blocks={b["name"]:b for b in db["tables"]["BLOCK_RECORD"]["entries"]}
    objects=db.get("objects",{})
    clips={e["handle"]:e for e in objects.get("SPATIAL_FILTER",[])}
    maps={e["handle"]:e.get("entries",{}) for e in objects.get("DICTIONARY",[])}
    data=dict(doors={},lines=[],texts=[],clips={},warnings=[],unresolved=[],excluded=[])
    types=Counter()
    identity=[1,0,0,0,0,1,0,0,0,0,1,0]
    def allowed(e):
        layer=e.get("layer","")
        r=layers.get(layer,{})
        return e.get("isVisible",True) and not (r.get("off") or r.get("frozen")
                   or r.get("plotFlag")==0 or exclude.search(layer))
    def visit(entities,pr,clip,prefix,stack,inherit):
        for e in entities:
            k=e["type"]
            path=prefix+str(e.get("handle","?"))
            if not allowed(e):
                continue
            lay=e.get("layer","0")
            if lay.split("$")[-1]=="0":
                lay=inherit
            if k=="INSERT":
                n=e["name"]
                if exclude.search(n):
                    data["excluded"].append(path)
                    continue
                b=blocks.get(n)
                if not b or n in stack or max(e.get("rowCount",1),e.get("columnCount",1))>1 or e.get("extrusionDirection",{}).get("z",1)<0:
                    data["warnings"].append([path,"unresolved insertion",n])
                    continue
                if not b.get("entities"):
                    data["warnings"].append([path,"empty reference",n])
                    continue
                project=insert_map(pr,e,b)
                d=maps.get(e.get("ownerDictionaryHardId"),{})
                link=maps.get(d.get("ACAD_FILTER"),{}).get("SPATIAL")
                sub=clip
                if link:
                    f=clips.get(link,{})
                    if f.get("matrix")!=identity or f.get("invertBlockMatrix")!=identity or not f.get("clipBoundaryVisible"):
                        data["warnings"].append([path,"verify nontrivial clip",n])
                    else:
                        pts=[project(xy(p)) for p in f["vertices"]]
                        if len(pts)==2:
                            (x,y),(u,v)=map(xy,f["vertices"])
                            pts=[project(p) for p in [(x,y),(u,y),(u,v),(x,v)]]
                        region=Polygon(pts)
                        if region.is_valid and region.area>0:
                            sub=region if clip is None else clip.intersection(region)
                            data["clips"][path]=pts
                        else:
                            data["warnings"].append([path,"bad clip",n])
                if sub is not None and sub.is_empty:
                    continue
                if door.search(n):
                    children=[z for z in b["entities"] if allowed(z)]
                    leaves=symbol(children,project)
                    origin=pr(xy(e["insertionPoint"]))
                    if sub is not None and not sub.covers(Point(origin)):
                        continue
                    if leaves:
                        points=[xy(z[t]) for z in children if z["type"]=="LINE"
                                for t in ("startPoint","endPoint")]
                        # Single-leaf symbols can draw only the thickness of the open panel.
                        # The arc's closed end supplies the opposite edge.
                        for arc in children:
                            if arc["type"]=="ARC":
                                u,v=xy(arc["center"])
                                a=min((arc["startAngle"],arc["endAngle"]),key=lambda x:abs(math.sin(x)))
                                if abs(math.sin(a))<.01:
                                    points.append((u+arc["radius"]*math.cos(a),v))
                        x0,x1=min(p[0] for p in points),max(p[0] for p in points)
                        y0=next(z["center"]["y"] for z in children if z["type"]=="ARC")
                        jambs=[project((x,y0)) for x in (x0,x1)]
                        if x1>x0:
                            data["doors"][path]=dict(name=n,layer=lay,jambs=jambs,leaves=leaves,origin=origin)
                            continue
                    data["unresolved"].append([path,n,origin])
                visit(b["entities"],project,sub,path+"/",stack+(n,),lay)
                continue
            if k in ("TEXT","MTEXT","ATTRIB"):
                pos=e.get("startPoint") or e.get("insertionPoint")
                if pos:
                    p=pr(xy(pos))
                    if clip is None or clip.covers(Point(p)):
                        data["texts"].append([path,lay,p,e.get("text","")])
                continue
            if k=="LINE":
                pts=[e["startPoint"],e["endPoint"]]
            elif k=="LWPOLYLINE":
                pts=list(e["vertices"])
                if e.get("flag",0)&512:
                    pts+=pts[:1]
            else:
                types[k]+=1
                continue
            for i,(a,b) in enumerate(zip(pts,pts[1:])):
                if a.get("bulge",0):
                    types["bulged_segment"]+=1
                    continue
                p,q=pr(xy(a)),pr(xy(b))
                if math.dist(p,q)==0:
                    continue
                key=path+"#"+str(i)
                if clip is None:
                    data["lines"].append([key,lay,p,q])
                else:
                    cut=clip.intersection(LineString([p,q]))
                    for j,g in enumerate(getattr(cut,"geoms",[cut])):
                        if g.geom_type=="LineString" and g.length:
                            data["lines"].append([key+"."+str(j),lay,*list(g.coords)])
    visit(db["entities"],lambda p:p,None,"",(),"0")
    data["other_types"]=dict(types)
    return data


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--reach",type=float,required=True)
    parser.add_argument("--stairs",default=STAIR.pattern)
    parser.add_argument("--doors",default=DOOR.pattern)
    a=parser.parse_args()
    data=extract(json.loads(a.source.read_text(encoding="utf-8-sig")),door=re.compile(a.doors,re.I))
    stairs=re.compile(a.stairs,re.I)
    edges=[(h,p,q) for h,layer,p,q in data["lines"] if stairs.search(layer)]
    data["screen"]=scan(data["doors"],edges,a.reach)
    with a.output.open("x",encoding="utf8") as out:
        json.dump(data,out,ensure_ascii=True,allow_nan=False)
    print({k:len(v) for k,v in data.items()})

if __name__=="__main__":
    main()

