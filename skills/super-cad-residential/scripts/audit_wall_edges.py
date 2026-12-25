# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Read-only topology check of a planar, millimetre, exploded Tianzheng DXF.
Requires ezdxf and Shapely 2. No DXF writes or inference of door seals.
Pass --wall-layer explicitly; INSUNITS=0 is accepted only with --assume-mm.
"""
import argparse
from collections import Counter
import json
from math import dist
from pathlib import Path
import sys

import ezdxf
from ezdxf.math import Matrix44
from ezdxf.path import make_path
from shapely import get_parts, polygonize_full, union_all
from shapely.geometry import LineString, Point


def extract(doc, layers, projected, raw):
    """Resolve model-space INSERTs, including zero layer, base point and mirrors."""
    rows = []
    ignored = Counter()
    curved = 0
    max_delta = 0.0
    z = None

    def visit(space, parent, inherited, stack):
        nonlocal z, curved, max_delta
        for entity in space:
            kind = entity.dxftype()
            if kind.startswith(("TCH_", "ACAD_PROXY_ENTITY")):
                raise ValueError(f"Unresolved {kind} in {stack or 'model space'}. "
                                 "Use a native exploded analysis copy.")
            layer = getattr(entity.dxf, "layer", "0")
            if layer == "0":
                layer = inherited
            if kind == "INSERT":
                name = entity.dxf.name
                if not stack and name in projected:
                    ignored[name] += 1
                    continue
                block = entity.block()
                if block is None or name in stack or block.block.is_xref:
                    raise ValueError(f"Unresolved or cyclic block {name}")
                refs = entity.multi_insert() if entity.mcount > 1 else (entity,)
                for ref in refs:
                    visit(block, ref.matrix44() @ parent, layer, stack + (name,))
                continue
            if layer not in layers or kind in ("HATCH", "TEXT", "MTEXT", "ATTRIB", "ATTDEF"):
                continue
            label = f"{kind} #{entity.dxf.handle} on {layer}"
            if kind not in ("LINE", "LWPOLYLINE", "POLYLINE", "CIRCLE", "ARC", "ELLIPSE"):
                raise ValueError(f"Unsupported edge {label}")
            if kind in ("LWPOLYLINE", "POLYLINE") and entity.has_width:
                raise ValueError(f"Expand wide polylines to actual edges first: {label}")
            path = make_path(entity).transform(parent)
            curved += int(path.has_curves)
            points = list(path.flattening(0.05))
            if z is None and points:
                z = points[0].z
            if any(abs(p.z - z) > 1e-7 for p in points):
                raise ValueError(f"Non-planar input {label}")
            xy = [(p.x, p.y) for p in points]
            if not raw and xy:
                # Avoid phantom breaks from ~1e-11 mm DXF export noise.
                rounded = [(round(x, 8), round(y, 8)) for x, y in xy]
                max_delta = max(max_delta, max(map(dist, xy, rounded)))
                xy = rounded
            line = LineString(xy)
            if line.is_empty or line.length == 0 or not line.is_valid:
                raise ValueError(f"Degenerate edge {label}")
            if not line.is_simple:
                raise ValueError(f"Self-intersecting edge {label}")
            rows.append((layer, line))

    visit(doc.modelspace(), Matrix44(), "0", ())
    missing = layers - {layer for layer, _ in rows}
    if missing or projected - set(ignored):
        raise ValueError(f"No geometry for layers {sorted(missing)} or unmatched projected "
                         f"blocks {sorted(projected - set(ignored))}")
    return rows, dict(ignored), curved, max_delta


def partition(lines):
    network = union_all(lines)
    parts = get_parts(network)
    faces, cuts, dangles, invalid = polygonize_full(parts)
    degrees = Counter(p for g in parts for p in (g.coords[0], g.coords[-1]))
    return list(faces.geoms), {
        "faces": len(faces.geoms),
        "loose_endpoints": sorted(p for p, n in degrees.items() if n == 1),
        "cut_bounds": [g.bounds for g in cuts.geoms],
        "dangle_bounds": [g.bounds for g in dangles.geoms],
        "invalid_bounds": [g.bounds for g in invalid.geoms],
        "overlap_length_mm": max(0, sum(g.length for g in lines) - network.length),
    }


def check_zones(walls, extra, spec, raw):
    """Only the room check includes explicit opening seals and window lines."""
    if not spec.get("zones"):
        raise ValueError("Define zones with at least one interior XY point per zone")
    lines = walls + extra
    perimeter = union_all(lines)
    wall_edges = union_all(walls) if extra else perimeter
    seals, errors = [], []
    for a, b in spec.get("seals", []):
        if len(a) != 2 or len(b) != 2 or a == b:
            raise ValueError("Each seal needs two distinct XY points")
        seal = LineString([a, b] if raw else [(round(x, 8), round(y, 8)) for x, y in (a, b)])
        if seal.length == 0:
            raise ValueError("Degenerate seal")
        if not perimeter.covers(seal.boundary):
            errors.append(f"Seal {len(seals)+1} has an endpoint off the exported edges")
        if not seal.relate_pattern(wall_edges, "FF*******"):
            errors.append(f"Seal {len(seals)+1} intersects a wall edge inside the opening")
        seals.append(seal)
    faces, _ = partition(lines + seals)
    report = {}
    used = {}
    for name, samples in spec["zones"].items():
        if not samples or any(len(p) != 2 for p in samples):
            raise ValueError(f"Missing or invalid XY sample for {name}")
        ids = [next((i for i, f in enumerate(faces) if f.contains(Point(p))), None)
               for p in samples]
        report[name] = ids
        if None in ids:
            errors.append(f"{name} has a sample outside every face or on an edge")
        if len(set(ids)) != 1:
            errors.append(f"{name} split into multiple regions")
        for i in set(ids) - {None}:
            if i in used:
                errors.append(f"{name} and {used[i]} share a region")
            used[i] = name
    return {"seal_count": len(seals), "sample_face_ids": report, "errors": errors}


def audit(filename, wall_layers, projected, spec=None, raw=False, assume_mm=False):
    wall_layers = set(wall_layers)
    if not wall_layers:
        raise ValueError("At least one --wall-layer is required")
    doc = ezdxf.readfile(filename)
    if doc.units == 0:
        if not assume_mm:
            raise ValueError("Drawing units are unspecified (INSUNITS=0); "
                             "pass --assume-mm to treat the drawing as millimetres")
        units_assumed = True
    elif doc.units == 4:
        units_assumed = False
    else:
        raise ValueError("Use a millimetre DXF (INSUNITS=4, or INSUNITS=0 with --assume-mm)")
    extra = set(spec.get("extra_layers", [])) if spec is not None else set()
    rows, ignored, curves, delta = extract(doc, wall_layers | extra, projected, raw)
    wall_lines = [g for layer, g in rows if layer in wall_layers]
    faces, wall = partition(wall_lines)
    ok = bool(faces) and not any(wall[k] for k in (
        "cut_bounds", "dangle_bounds", "invalid_bounds", "loose_endpoints"))
    result = {"drawing_units": doc.units, "units_assumed": units_assumed,
              "layers": dict(Counter(l for l, _ in rows)),
              "excluded_projected_refs": ignored, "approximated_curves": curves,
              "raw": raw, "max_edge_rounding_mm": delta,
              "wall_edges": wall, "room_check": None}
    if spec is not None:
        other = [g for layer, g in rows if layer not in wall_layers]
        result["room_check"] = check_zones(wall_lines, other, spec, raw)
        ok = ok and not result["room_check"]["errors"]
    result["topology_ok"] = ok
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dxf", type=Path)
    parser.add_argument("--raw", action="store_true", help="Keep DXF precision. By default "
                        "round XY to 8 decimal places in mm for analysis only.")
    parser.add_argument("--wall-layer", action="append", required=True,
                        help="Wall/column edge layer. Repeat for multiple layers.")
    parser.add_argument("--assume-mm", action="store_true",
                        help="Treat an unspecified drawing unit (INSUNITS=0) as millimetres.")
    parser.add_argument("--projected-block", action="append", default=[],
                        help="Skip a top-level block only when its edges are already "
                             "exported to model space for ALL its instances.")
    parser.add_argument("--rooms", type=Path, help="UTF-8 JSON with zones, seals and extra_layers")
    args = parser.parse_args()
    try:
        spec = json.loads(args.rooms.read_text(encoding="utf-8-sig")) if args.rooms else None
        if args.rooms and not isinstance(spec, dict):
            raise ValueError("Room specification must be a JSON object")
        result = audit(args.dxf, set(args.wall_layer), set(args.projected_block), spec,
                       args.raw, args.assume_mm)
    except Exception as exc:
        print(json.dumps({"input_error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["topology_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
