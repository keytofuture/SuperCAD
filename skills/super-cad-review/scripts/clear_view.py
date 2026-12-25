# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Report-only extraction. No viewer, CAD session or plotting device is launched."""
import math
import re
from html import escape
from xml.etree import ElementTree as ET

FILL=re.compile(r"底纹|填充|图案|阴影|网纹|HATCH|SOLID[_-]?FILL|GRADIENT|POCHE|PATTERN",re.I)
SKIP={"HATCH","MPOLYGON","GRADIENT","WIPEOUT","IMAGE","RASTERIMAGE","UNDERLAY","OLE2FRAME"}
BOUNDARY={"SOLID","TRACE","3DFACE","REGION"}

def visible_strokes(records):
    """Map CAD primitives after transform, visible layer and clip resolution.
    Yield linework only. Obtain verified separate outer contours for fill-only objects.
    """
    for row in records:
        t=row["type"].upper()
        mixed=FILL.search(row.get("layer",""))
        if t in SKIP or (mixed and not row.get("verified_outline")) or t in BOUNDARY:
            for pts in row.get("verified_boundaries",[]):
                if len(pts)<3:raise ValueError("boundary needs a ring")
                yield dict(type="POLYLINE",points=pts,closed=True,source=row["source"],layer="verified-outline",original_layer=row.get("layer",""))
            continue
        if t not in {"LINE","POLYLINE","LWPOLYLINE","CIRCLE","ARC","TEXT","MTEXT","ELLIPSE","SPLINE"}:
            raise ValueError("expand or verify primitive: "+t)
        if mixed:
            row=dict(row,layer="verified-outline",original_layer=row["layer"])
        yield {k:v for k,v in row.items() if k not in ("fill","hatch","pattern","background","solid","gradient")}

def validate_svg(svg):
    """Validate self-contained ink-only diagrams. CSS/bitmaps require separate review."""
    root=ET.fromstring(svg)
    def visit(e,ink):
        tag=e.tag.split("}")[-1]
        if tag not in {"svg","g","title","desc","line","circle","ellipse","text","tspan","path",
                       "rect","polygon","polyline","clipPath","defs"}:
            raise ValueError("unsupported diagram element "+tag)
        if any(k.lower().startswith("on") or k in ("style","class","filter","mask") for k in e.attrib):
            raise ValueError("use inline stroke attributes only")
        fill=e.get("fill",ink)
        if tag in {"path","circle","ellipse","polygon","rect","polyline"} and fill.lower()!="none":
            raise ValueError("filled report geometry")
        if "url(" in fill or "url(" in e.get("stroke",""):
            raise ValueError("paint server not permitted")
        if FILL.search(e.get("data-layer","")):
            raise ValueError("pattern layer in illustration")
        for child in e:visit(child,fill)
    visit(root,"black")
    if root.tag.split("}")[-1]!="svg":raise ValueError("SVG required")
    return True

def line_view(lines,labels,center,width,height,unit,features=()):
    """lines/labels use plan_symbols records. Call after entity-level hatch removal."""
    from shapely.geometry import box,LineString
    if not all(math.isfinite(z) for z in (*center,width,height,unit)) or min(width,height,unit)<=0:raise ValueError("positive extents required")
    x,y=center
    left=x-width/2
    top=y+height/2
    region=box(left,top-height,left+width,top)
    scale=800/width
    def xy(point):return ((point[0]-left)*scale,(top-point[1])*scale)
    def draw(a,b,color,weight):
        line=LineString([a,b]).intersection(region)
        if line.is_empty or line.geom_type!="LineString":return ""
        u,v=map(xy,line.coords)
        return f'<line x1="{u[0]:.3f}" y1="{u[1]:.3f}" x2="{v[0]:.3f}" y2="{v[1]:.3f}" stroke="{color}" stroke-width="{weight}"/>'
    result=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 {height*scale:.3f}" fill="none">']
    for key,layer,a,b in lines:
        if not FILL.search(layer):result.append(draw(a,b,"#304d60",1.1))
    if not any(result[1:]):raise ValueError("no visible drawing strokes")
    for key,layer,p,text in labels:
        u,v=xy(p)
        if 0<u<800 and 0<v<height*scale and not FILL.search(layer):
            result.append(f'<text x="{u:.3f}" y="{v:.3f}" font-size="13" fill="#304d60">{escape(str(text))}</text>')
    for a,b,color in features:
        for u,v in map(xy,(a,b)):
            if not (0<u<800 and 0<v<height*scale):raise ValueError("clipped measurement")
        result.append(draw(a,b,escape(color,quote=True),3))
    length=10**math.floor(math.log10(width/(5*unit)))
    while length*unit*scale<65:length*=2
    result.append(f'<path d="M20 28 v5 h{length*unit*scale:.2f} v-5" stroke="#25465b" stroke-width="2"/><text x="20" y="23" fill="#25465b" font-size="13">{length:g} m</text></svg>')
    svg="".join(result)
    validate_svg(svg)
    return svg

