# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Broad-phase review of verified 2D door INSERT families, never a compliance verdict."""
import argparse
import json
import math
import re
import sys
from pathlib import Path
from shapely.geometry import LineString
from shapely.strtree import STRtree
import ezdxf
from plan_checks import dot, sub, unit

EXCLUDED = re.compile(r"云线|校审|校对|审图|批注|回复|审查意见|REVCLOUD|QA[-_]|REVIEW", re.I)


def visible(entity, doc, excluded):
    layer = entity.dxf.layer
    if excluded.search(layer) or entity.dxf.get("invisible", 0):
        return False
    if layer in doc.layers:
        item = doc.layers.get(layer)
        if item.is_off() or item.is_frozen() or not item.dxf.get("plot", 1):
            return False
    return True


def line_parts(entity):
    if entity.dxftype() == "LINE":
        yield tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2]
    elif entity.dxftype() == "LWPOLYLINE" and not entity.has_arc:
        pts = [tuple(v)[:2] for v in entity.vertices_in_wcs()]
        if pts and entity.closed:
            pts.append(pts[0])
        yield from zip(pts, pts[1:])


def boundaries(doc, pattern, excluded):
    lines, handles = [], []
    for e in doc.modelspace().query("LINE LWPOLYLINE"):
        if pattern.search(e.dxf.layer) and visible(e, doc, excluded):
            for a, b in line_parts(e):
                if a != b:
                    lines.append(LineString([a,b]))
                    handles.append(e.dxf.handle)
    if not lines:
        raise ValueError("No selected straight boundaries. Check layers and expansion.")
    return STRtree(lines), handles


def intersections(tree, handles, start, direction, reach, eps):
    end = [start[k] + reach * direction[k] for k in (0,1)]
    ray = LineString([start,end])
    hits = []
    for idx in tree.query(ray):
        edge = tree.geometries[idx]
        pt = edge.intersection(ray)
        if pt.is_empty or pt.geom_type != "Point":
            continue
        delta = math.dist(start, pt.coords[0])
        if delta > eps:
            hits.append((delta,handles[idx],pt.x,pt.y))
    return sorted(hits)


def inspect_door(doc, ref, axis, excluded, tree, handles, reach, eps):
    origin = tuple(ref.dxf.insert)[:2]
    if not ref.dxf.extrusion.isclose((0,0,1)) or ref.mcount != 1:
        raise ValueError("unsupported OCS or array")
    rotation = math.radians(ref.dxf.rotation + (90 if axis=="y" else 0))
    along = unit((math.cos(rotation),math.sin(rotation)))
    normal = (-along[1],along[0])
    skipped = []
    segments = []
    arcs = []
    for child in ref.virtual_entities(skipped_entity_callback=lambda e,why: skipped.append(str(why))):
        if not visible(child,doc,excluded):
            continue
        if child.dxftype()=="INSERT":
            skipped.append("nested reference")
        if child.dxftype()=="ARC":
            arcs.append([tuple(child.start_point)[:2],tuple(child.end_point)[:2]])
        segments.extend(line_parts(child))
    if skipped or not segments:
        raise ValueError("check nested/unsupported geometry or empty block " + str(skipped[:2]))
    samples=[]
    for p,q in segments:
        d = sub(q,p)
        if math.hypot(*d) <= eps or abs(dot(d,along)) > eps:
            continue
        near, far = sorted((p,q),key=lambda a: abs(dot(sub(a,origin),normal)))
        h = dot(sub(far,origin),normal)
        if abs(h) <= eps:
            continue
        n = normal if h>0 else (-normal[0],-normal[1])
        hits = intersections(tree,handles,far,n,reach,eps)
        samples.append({"root":near,"tip":far,"projection":abs(h),"normal":n,
                        "hits":hits,"starts_on_axis":abs(dot(sub(near,origin),normal))<=eps})
    if not samples:
        raise ValueError("no normal segments; inspect actual opening angle")
    return {"axis":along,"arc_ends":arcs,"rays":samples}


def scan(doors, faces, blocks, layers, reach, eps, axis="x", exclude=EXCLUDED):
    if not math.isfinite(reach) or not math.isfinite(eps) or reach<=eps or eps<0:
        raise ValueError("expected finite reach > tolerance >= 0")
    tree,handles=boundaries(faces,layers,exclude)
    found=0
    for e in doors.modelspace().query("INSERT"):
        if not blocks.search(e.dxf.name) or not visible(e,doors,exclude):
            continue
        found+=1
        row={"handle":e.dxf.handle,"name":e.dxf.name,"layer":e.dxf.layer,
             "insert":tuple(e.dxf.insert)[:2]}
        try:
            row.update(inspect_door(doors,e,axis,exclude,tree,handles,reach,eps))
        except (ValueError, ezdxf.DXFError, ZeroDivisionError) as exc:
            row["manual"]=str(exc)
        yield row
    if not found:
        raise ValueError("No matching INSERT. Verify families, layers and nesting.")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("doors",type=Path)
    cli.add_argument("faces",type=Path)
    cli.add_argument("--blocks",required=True)
    cli.add_argument("--layers",required=True)
    cli.add_argument("--axis",choices=("x","y"),default="x")
    cli.add_argument("--reach",type=float,required=True)
    cli.add_argument("--eps",type=float,required=True)
    cli.add_argument("--exclude")
    args=cli.parse_args()
    pattern=EXCLUDED.pattern+("|"+args.exclude if args.exclude else "")
    a=ezdxf.readfile(args.doors)
    b=a if args.doors.samefile(args.faces) else ezdxf.readfile(args.faces)
    if a.units != b.units:
        sys.exit("Different source units; register before scanning")
    for row in scan(a,b,re.compile(args.blocks,re.I),re.compile(args.layers,re.I),
                    args.reach,args.eps,args.axis,re.compile(pattern,re.I)):
        print(json.dumps(row,allow_nan=False))


if __name__=="__main__":
    main()
