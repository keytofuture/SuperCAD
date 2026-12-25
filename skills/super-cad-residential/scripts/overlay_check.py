# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Overlay actual exported CAD wall/opening geometry; does not edit CAD or the source image."""
import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

COLORS = {"wall": (255, 35, 35, 215), "window": (0, 230, 255, 230),
          "door": (0, 230, 255, 230), "opening": (0, 230, 255, 230)}


def point(value):
    if len(value) != 2:
        raise ValueError("Points must be 2D [x, y], in the exported CAD plane.")
    xy = tuple(float(v) for v in value)
    if not all(math.isfinite(v) for v in xy):
        raise ValueError("Non-finite coordinate.")
    return xy


def calibration(spec):
    cad = [point(v) for v in spec["cad_points"]]
    pixels = [point(v) for v in spec["image_points"]]
    if len(cad) != 2 or len(pixels) != 2:
        raise ValueError("Provide two corresponding CAD-mm and image-pixel anchors.")
    a, b = (complex(*v) for v in cad)
    # Convert raster y-down to mathematical y-up before solving a similarity.
    u, v = (complex(x, -y) for x, y in pixels)
    if abs(b - a) < 1e-9 or abs(v - u) < 1e-9:
        raise ValueError("Calibration anchors must be distinct.")
    factor = (v - u) / (b - a)

    def project(xy):
        z = u + (complex(*point(xy)) - a) * factor
        return z.real, -z.imag

    checks = []
    for item in spec.get("check_points", []):
        predicted = project(item["cad"])
        expected = point(item["image"])
        error = math.dist(predicted, expected)
        checks.append({"name": item.get("name", ""), "predicted_pixel": predicted,
                       "expected_pixel": expected, "error_px": error,
                       "error_mm": error / abs(factor)})
    return project, abs(factor), checks


def arc_points(center, radius, start_radians, sweep, px_per_mm, segment_px):
    radius = float(radius)
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("Arc radius must be positive.")
    count = max(2, math.ceil(abs(sweep) * radius * px_per_mm / segment_px))
    if count > 200000:
        raise ValueError("Arc sampling exceeds 200000 segments; check units/calibration.")
    cx, cy = point(center)
    return [(cx + radius * math.cos(start_radians + sweep * i / count),
             cy + radius * math.sin(start_radians + sweep * i / count))
            for i in range(count + 1)]


def entity_points(entity, px_per_mm, segment_px=2.0):
    kind = entity["type"].lower()
    if kind == "line":
        return [point(entity["start"]), point(entity["end"])]
    if kind in ("arc", "circle"):
        if kind == "circle":
            start, sweep = 0.0, 2 * math.pi
        else:
            start = math.radians(float(entity["start_deg"]))
            delta = float(entity["end_deg"]) - float(entity["start_deg"])
            if not math.isfinite(delta) or not math.isfinite(start):
                raise ValueError("Non-finite arc angle.")
            sweep_deg = -((-delta) % 360) if entity.get("clockwise", False) else delta % 360
            if abs(sweep_deg) < 1e-10:
                raise ValueError("Zero/full arc: use type=circle for a full circle.")
            sweep = math.radians(sweep_deg)
        return arc_points(entity["center"], entity["radius"], start, sweep,
                          px_per_mm, segment_px)
    if kind != "polyline":
        raise ValueError(f"Unsupported geometry type: {kind}; export actual curves first.")
    vertices = [point(v) for v in entity["points"]]
    closed = bool(entity.get("closed", False))
    if len(vertices) < (3 if closed else 2):
        raise ValueError("Insufficient polyline vertices.")
    bulges = entity.get("bulges", [0.0] * len(vertices))
    if len(bulges) != len(vertices):
        raise ValueError("bulges needs one value per vertex; last value ignored for open paths.")
    output = [vertices[0]]
    for i in range(len(vertices) if closed else len(vertices) - 1):
        x1, y1 = vertices[i]
        x2, y2 = vertices[(i + 1) % len(vertices)]
        bulge = float(bulges[i])
        if not math.isfinite(bulge):
            raise ValueError("Non-finite bulge.")
        if abs(bulge) < 1e-12:
            output.append((x2, y2))
            continue
        dx, dy = x2 - x1, y2 - y1
        chord = math.hypot(dx, dy)
        if chord < 1e-9:
            raise ValueError("Zero-length curved polyline segment.")
        offset = (1 - bulge * bulge) / (4 * bulge)
        center = ((x1 + x2) / 2 - dy * offset, (y1 + y2) / 2 + dx * offset)
        radius = chord * (1 + bulge * bulge) / (4 * abs(bulge))
        start = math.atan2(y1 - center[1], x1 - center[0])
        output.extend(arc_points(center, radius, start, 4 * math.atan(bulge),
                                 px_per_mm, segment_px)[1:])
    return output


def render(image_path, geometry, spec, output, width=2):
    output = Path(output)
    report_path = output.with_suffix(".report.json")
    source_path = Path(image_path)
    if output.resolve() == source_path.resolve():
        raise ValueError("Output must not overwrite the source image.")
    if report_path.resolve() == source_path.resolve():
        raise ValueError("Report must not overwrite the source image.")
    if output.resolve() == report_path.resolve():
        raise ValueError("Output image and report paths must differ.")
    for path, label in ((output, "output image"), (report_path, "report")):
        if path.exists() or path.is_symlink():
            raise ValueError(f"Refusing to overwrite existing {label}: {path}")
    if width < 1:
        raise ValueError("Line width must be positive.")
    project, scale, checks = calibration(spec)
    with Image.open(image_path) as source:
        base = source.convert("RGBA")
    ink = Image.new("RGBA", base.size)
    draw = ImageDraw.Draw(ink)
    counts = {}
    outside = 0
    entities = geometry["entities"]
    if not entities:
        raise ValueError("No geometry exported.")
    for e in entities:
        role = e["role"].lower()
        if role not in COLORS:
            raise ValueError(f"Unknown role {role}; explicitly export walls/doors/windows/openings.")
        points = [project(p) for p in entity_points(e, scale)]
        outside += sum(not (0 <= x < base.width and 0 <= y < base.height) for x, y in points)
        draw.line(points, fill=COLORS[role], width=width)
        counts[role] = counts.get(role, 0) + 1
    output.parent.mkdir(parents=True, exist_ok=True)
    Image.alpha_composite(base, ink).convert("RGB").save(output)
    report = {"pixels_per_mm": scale, "mm_per_pixel": 1 / scale,
              "entity_counts": counts, "check_points": checks,
              "sampled_points_outside_image": outside,
              "note": "仅验证坐标变换及独立尺寸检查点；轮廓吻合仍须原图与最终CAD逐处目视校核。"}
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--geometry", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("overlay_check.png"))
    parser.add_argument("--line-width", type=int, default=2)
    args = parser.parse_args()
    report = render(args.image,
                    json.loads(args.geometry.read_text(encoding="utf-8-sig")),
                    json.loads(args.calibration.read_text(encoding="utf-8-sig")),
                    args.output, args.line_width)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
