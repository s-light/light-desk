#!/usr/bin/env python3
"""Flatten every cut part of the case into nested 2D layouts (SVG).

Runs headless against the saved model, so the FreeCAD GUI session is not
needed:

    flatpak run --command=FreeCADCmd org.freecad.FreeCAD case/export_panels.py

Output (case/export/panels_<T>mm/, T = material_thickness of the model),
1 user unit = 1 mm, stroke-only, one <g id=body> per part:
  plywood_<T>mm_auto_sheetN.svg  poplar panels, button spacers + levers, nested on
                          SHEET_W x SHEET_H (copy before hand-nesting: the
                          "auto" files are rewritten on every run, nothing else is)
  acrylic_<A>mm.svg       front/back label acrylic (A = label_params.thickness)
  boards_1mm.svg          protoboards (1 mm wood) incl. pin holes of the
                          buttons (from the switch model's Sketch_PinHoles) and
                          the rotary encoder (slice of the Alps model)
  <name>_template.svg     outline of a part with an empty "markings" layer, to
                          draw engraving/marks in Inkscape (see MARKINGS)
  panels_report.txt

Plywood/acrylic: largest planar face, viewed from the outside of the case,
axis-aligned with the case X axis where possible, nested with 90 deg rotation.

MARKINGS: Inkscape workflow for engraving on a panel. Open <name>_template.svg,
draw on the layer "markings" (text -> Path), save as case/markings/<name>.svg.
The layer is merged into that panel on every export, anchored to the panel's
own corner - so re-exporting never needs the manual step again.
"""
import glob
import math
import os
import random
import time
import xml.etree.ElementTree as ET

import numpy as np

import FreeCAD
import Part

V = FreeCAD.Vector
HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else "/home/stefan/mydata/github/light-desk/case"
MODEL = os.path.join(HERE, "box", "case_4mm_fingerjoints.FCStd")
SWITCH_MODEL = os.path.join(HERE, "manufacture_models", "ITT DT6R SPST Momentary Key Switches.FCStd")
ENCODER_MODEL = os.path.join(HERE, "manufacture_models", "Alps_rotary.FCStd")
EXPORT_DIR = os.path.join(HERE, "export")
DISPLAY_MODEL = os.path.join(HERE, "manufacture_models", "2.8inch Capacitive Touch LCD",
                             "2_8inch-capacitive-touch-lcd.FCStd")
# display mounting parts per material thickness: id in the SVG -> body label in DISPLAY_MODEL
DISPLAY_PARTS = {"4mm": {"display_mounting_plate": "mounting_plate_3mm001",  # 4 mm despite its label
                         "display_spacer": "mounting_spacer_4mm"}}
MARK_DIR = os.path.join(HERE, "markings")

SHEET_W, SHEET_H = 1200.0, 600.0  # mm, plywood panel of the laser service
SMALL_W, SMALL_H = 600.0, 400.0   # mm, acrylic and board sheets
MARGIN = 3.0                      # mm, sheet edge to parts
GAP = 3.0                         # mm between parts (outlines, 1 mm grid -> 3..4 mm in practice)
TRIALS = int(os.environ.get("LIGHTDESK_TRIALS", 1))  # 1 = one quick pass (sheets get sorted by hand); ~300 = search for tight nesting
ENC_SLICE_Z = -6.0                # model z where the encoder pins/tabs are sliced (board plane is z=-3.6)
ENC_CLEARANCE = 0.15              # mm per side around encoder pins/tabs
# body label -> file in MARK_DIR; label of the SVG layer holding the marks
MARKINGS = {"top_Body": "front_markings.svg"}
MARK_LAYER = "markings"

# Body labels. Templates (side_base_Body, top_hinge_base_Body) are cloned by the others
# and are not cut themselves.
PLYWOOD = [
    "bottom_Body", "bottom_b_Body",
    "back_Body", "back_b_Body", "back_connector_panel_Body",
    "front_Body", "front_b_Body",
    "topback_Body", "topback_b_Body",
    "top_Body", "top_b_Body",
    "side_left_Body", "side_right_Body", "side_left_b_Body", "side_right_b_Body",
    "top_hinge_left_Body", "top_hinge_right_Body",
    "top_hinge_left_b_Body", "top_hinge_right_b_Body",
    "label_lever_left_Body", "label_lever_right_Body",
    "buttons_spacer_grid_Body", "buttons_spacer_rotary_Body",
]
ACRYLIC = ["label_front_acrylic_Body", "label_back_acrylic_Body"]
BOARDS = ["buttons_board_grid_Body", "buttons_board_rotary_Body"]

NS = {"svg": "http://www.w3.org/2000/svg", "inkscape": "http://www.inkscape.org/namespaces/inkscape",
      "sodipodi": "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"}
for k, v in NS.items():
    ET.register_namespace("" if k == "svg" else k, v)


def body_by_label(doc, label):
    objs = doc.getObjectsByLabel(label)
    return objs[0] if objs and not objs[0].Shape.isNull() else None


def global_shape(body):
    s = body.Shape.copy()
    s.Placement = body.getGlobalPlacement()
    return s


# ---------------------------------------------------------------- flattening

def finish(face):
    """Move a flat face so its bbox min is at the origin (z=0)."""
    f = face.copy()
    bb = f.BoundBox
    f.translate(V(-bb.XMin, -bb.YMin, -bb.ZMin))
    return {"w": f.BoundBox.XLength, "h": f.BoundBox.YLength, "edges": list(f.Edges),
            "wires": list(f.Wires), "area": f.Area}


def flat_plate(body, center):
    """Largest planar face, outer side toward the viewer, axis-aligned to the case X where possible."""
    shp = global_shape(body)
    planar = [f for f in shp.Faces if f.Surface.__class__.__name__ == "Plane"]
    amax = max(f.Area for f in planar)
    big = [f for f in planar if f.Area > 0.9 * amax]

    def outwardness(f):
        n = f.normalAt(0, 0)
        return n.dot(f.CenterOfMass - center)
    face = max(big, key=outwardness)
    n = face.normalAt(0, 0)
    ref = V(1, 0, 0) if abs(n.x) < 0.9 else V(0, 1, 0)
    xa = ref - n * ref.dot(n)
    xa.normalize()
    ya = n.cross(xa)
    m = FreeCAD.Matrix(xa.x, xa.y, xa.z, 0, ya.x, ya.y, ya.z, 0, n.x, n.y, n.z, 0, 0, 0, 0, 1)
    f = face.copy()
    f.transformShape(m)
    # keep the natural orientation unless a rotation saves >2 % bbox area
    pts = f.OuterWire.discretize(Deflection=0.2)
    def area(a):
        r = FreeCAD.Rotation(V(0, 0, 1), a)
        q = [r.multVec(p) for p in pts]
        return (max(p.x for p in q) - min(p.x for p in q)) * (max(p.y for p in q) - min(p.y for p in q))
    a0 = area(0)
    best = min(((area(a / 2.0), a / 2.0) for a in range(0, 180)), key=lambda t: t[0])
    if best[0] < 0.98 * a0:
        f.Placement = FreeCAD.Placement(V(), FreeCAD.Rotation(V(0, 0, 1), best[1])).multiply(f.Placement)
    return finish(f)


def flat_board(body, holes):
    """Component-side (+Z, body frame) face of a board; holes = list of Part edges in body frame."""
    shp = body.Shape
    tops = [f for f in shp.Faces if f.Surface.__class__.__name__ == "Plane" and f.normalAt(0, 0).z > 0.99]
    face = max(tops, key=lambda f: f.CenterOfMass.z)
    f = face.copy()
    f.translate(V(0, 0, -f.BoundBox.ZMin))
    bb = f.BoundBox
    d = V(-bb.XMin, -bb.YMin, 0)
    f.translate(d)
    edges, wires = list(f.Edges), list(f.Wires)
    for h in holes:
        h = h.copy()
        h.translate(d)
        edges += h.Edges
        wires.append(h)
    return {"w": f.BoundBox.XLength, "h": f.BoundBox.YLength, "edges": edges, "wires": wires, "area": f.Area}


# ---------------------------------------------------------------- pin holes

def switch_pin_holes():
    d = FreeCAD.openDocument(SWITCH_MODEL)
    sk = d.getObject("Sketch_PinHoles")
    return [(g.Center.x, g.Center.y, g.Radius) for g in sk.Geometry if g.__class__.__name__ == "Circle"]


def encoder_pin_rects():
    d = FreeCAD.openDocument(ENCODER_MODEL)
    part = d.getObjectsByLabel("Alps_rotary")[0]
    rects = []
    for w in part.Shape.slice(V(0, 0, 1), ENC_SLICE_Z):
        bb = w.BoundBox
        rects.append((bb.XMin - ENC_CLEARANCE, bb.YMin - ENC_CLEARANCE, bb.XMax + ENC_CLEARANCE, bb.YMax + ENC_CLEARANCE))
    return rects


def rect_wire(x0, y0, x1, y1):
    return Part.makePolygon([V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0), V(x0, y0, 0)])


def board_holes(doc, boards):
    """{board label: [hole edges in the board's own frame]} for button + encoder pins."""
    sw = switch_pin_holes()
    enc = encoder_pin_rects()
    holes = {b.Label: [] for b in boards}
    sk = doc.getObjectsByLabel("button_positions")[0]
    for i, g in enumerate(sk.Geometry):
        if g.__class__.__name__ != "Point" or sk.getConstruction(i):
            continue
        gp = sk.getGlobalPlacement().multVec(V(g.X, g.Y, 0))
        for b in boards:
            p = b.getGlobalPlacement().inverse().multVec(gp)
            bb = b.Shape.BoundBox
            if bb.XMin <= p.x <= bb.XMax and bb.YMin <= p.y <= bb.YMax:
                for (dx, dy, r) in sw:
                    holes[b.Label].append(Part.Wire(Part.makeCircle(r, V(p.x + dx, p.y + dy, 0))))
    rot = doc.getObjectsByLabel("top_rotary")[0]
    for b in boards:
        bb = b.Shape.BoundBox
        p0 = b.getGlobalPlacement().inverse().multVec(rot.getGlobalPlacement().multVec(V(0, 0, 0)))
        if bb.XMin <= p0.x <= bb.XMax and bb.YMin <= p0.y <= bb.YMax:
            for (x0, y0, x1, y1) in enc:
                holes[b.Label].append(rect_wire(p0.x + x0, p0.y + y0, p0.x + x1, p0.y + y1))
    return holes


# ---------------------------------------------------------------- packing

ROTS = (0, 90, 180, 270)


def rot_dims(p, rot):
    return (p["w"], p["h"]) if rot in (0, 180) else (p["h"], p["w"])


def rasterise(loops, rw, rh, pad):
    """Even-odd fill of closed loops (SVG-local mm coords, already inside [0,rw]x[0,rh]) on a 1 mm grid."""
    nx, ny = int(math.ceil(rw)) + 2 * pad, int(math.ceil(rh)) + 2 * pad
    mask = np.zeros((ny, nx), bool)
    segs = []
    for L in loops:
        L = np.asarray(L) + pad
        segs.append(np.hstack([L, np.roll(L, -1, axis=0)]))   # x0 y0 x1 y1
    seg = np.vstack(segs)
    x0, y0, x1, y1 = seg.T
    for j in range(ny):
        yc = j + 0.5
        hit = (y0 <= yc) != (y1 <= yc)
        if not hit.any():
            continue
        xs = np.sort(x0[hit] + (yc - y0[hit]) * (x1[hit] - x0[hit]) / (y1[hit] - y0[hit]))
        for a_, b_ in zip(xs[0::2], xs[1::2]):
            mask[j, max(0, int(math.floor(a_ + 0.5))):max(0, int(math.floor(b_ + 0.5)))] = True
    return mask


def dilate(mask, r):
    k = int(math.ceil(r))
    out = np.zeros_like(mask)
    padded = np.pad(mask, k)
    ny, nx = mask.shape
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            if dx * dx + dy * dy <= r * r:
                out |= padded[k + dy:k + dy + ny, k + dx:k + dx + nx]
    return out


def part_masks(p):
    """{rot: (mask incl. gap padding, pad)} - the part's true outline (holes stay free), dilated by GAP/2."""
    if "masks" in p:
        return p["masks"]
    R = GAP / 2.0 + 0.75          # + rounding slack of the 1 mm grid
    pad = int(math.ceil(R))
    loops = [np.array([(v.x, p["h"] - v.y) for v in w.discretize(Deflection=0.3)]) for w in p["wires"]]
    masks = {}
    for rot in ROTS:
        w, h = p["w"], p["h"]
        t = {0: lambda L: L,
             90: lambda L: np.column_stack([h - L[:, 1], L[:, 0]]),
             180: lambda L: np.column_stack([w - L[:, 0], h - L[:, 1]]),
             270: lambda L: np.column_stack([L[:, 1], w - L[:, 0]])}[rot]
        rw, rh = rot_dims(p, rot)
        masks[rot] = (dilate(rasterise([t(L) for L in loops], rw, rh, pad), R), pad)
    p["masks"] = masks
    return masks


def try_place(sheet, label, p, SW, SH, variant):
    """Best position of part p on this sheet over the 4 rotations; commits it. -> bool"""
    best = None
    for rot, (m, pad) in part_masks(p).items():
        mh, mw = m.shape
        M = int(math.ceil(MARGIN))
        x0, x1 = max(0, M - pad), SW - M + pad - mw
        y0, y1 = max(0, M - pad), SH - M + pad - mh
        if x1 < x0 or y1 < y0:
            continue
        key = (rot, SW, SH)
        if key not in p.setdefault("ffts", {}):
            k = np.zeros((SH, SW))
            k[:mh, :mw] = m
            p["ffts"][key] = np.conj(np.fft.rfft2(k))
        corr = np.fft.irfft2(sheet["F"] * p["ffts"][key], s=(SH, SW))[y0:y1 + 1, x0:x1 + 1]
        ys, xs = np.nonzero(corr < 0.5)
        if not len(ys):
            continue
        ys, xs = ys + y0, xs + x0
        rw, rh = rot_dims(p, rot)
        if variant == 0:      # smallest bounding rectangle anchored at the sheet corner
            cost = (xs + pad + rw) * (ys + pad + rh)
        elif variant == 1:    # bottom-left: fill row by row
            cost = (ys + pad + rh) * 1000.0 + xs
        else:                 # fill column by column
            cost = (xs + pad + rw) * 1000.0 + ys
        i = int(np.argmin(cost))
        if best is None or cost[i] < best[0]:
            best = (cost[i], rot, int(xs[i]), int(ys[i]), m, pad)
    if best is None:
        return False
    _, rot, x, y, m, pad = best
    sheet["occ"][y:y + m.shape[0], x:x + m.shape[1]] |= m
    sheet["F"] = np.fft.rfft2(sheet["occ"].astype(float))
    sheet["items"].append((label, p, float(x + pad), float(y + pad), rot))
    return True


def pack_once(order, sw, sh, variant):
    """First fit over sheets, parts in the given order, true-outline placement.
    -> [[(label, part, X, Y, rot)]] with (X, Y) = top-left of the rotated bbox."""
    SW, SH = int(sw), int(sh)
    sheets = []
    for label, p in order:
        for sheet in sheets + [None]:
            if sheet is None:
                occ = np.zeros((SH, SW), bool)
                sheet = {"occ": occ, "F": np.fft.rfft2(occ.astype(float)), "items": []}
                if not try_place(sheet, label, p, SW, SH, variant):
                    raise SystemExit("%s (%.0f x %.0f) does not fit on the sheet" % (label, p["w"], p["h"]))
                sheets.append(sheet)
                break
            if try_place(sheet, label, p, SW, SH, variant):
                break
    return [s["items"] for s in sheets]


def extent(sheet):
    """Bounding box (w, h) of the used part of a sheet, margin included."""
    w = max(x + rot_dims(p, rot)[0] for _, p, x, y, rot in sheet) + MARGIN
    h = max(y + rot_dims(p, rot)[1] for _, p, x, y, rot in sheet) + MARGIN
    return w, h


def nest(parts, sw, sh, trials=TRIALS):
    """Search over part orders/variants: fewest sheets first, then the smallest used area on the
    emptiest sheet (the rest of it stays one usable offcut). Deterministic (fixed seed)."""
    rng = random.Random(1)
    best = None
    for i in range(trials):
        if i == 0:
            order = sorted(parts, key=lambda t: -t[1]["w"] * t[1]["h"])
        else:
            # every other trial: the awkward triangular side plates first, so they can interlock
            boost = lambda t: 4.0 if (i % 2 == 0 and t[0].startswith("side_")) else 1.0
            order = sorted(parts, key=lambda t: -(t[1]["w"] * t[1]["h"]) * rng.uniform(0.4, 1.0) * boost(t))
        sheets = pack_once(order, sw, sh, i % 3)
        areas = sorted(extent(s)[0] * extent(s)[1] for s in sheets)
        cost = (len(sheets), areas[0] if len(sheets) > 1 else areas[-1], sum(areas))
        if best is None or cost < best[0]:
            best = (cost, sheets)
    return sorted(best[1], key=lambda s: -sum(p["w"] * p["h"] for _, p, _, _, _ in s))


# ---------------------------------------------------------------- SVG

def edge_svg(e, H):
    """One SVG element for an edge in part-local coords (y flipped: SVG y points down)."""
    c = e.Curve
    P = lambda v: "%.4f %.4f" % (v.x, H - v.y)
    name = c.__class__.__name__
    if name == "Line":
        return '<path d="M%s L%s"/>' % (P(e.Vertexes[0].Point), P(e.Vertexes[-1].Point))
    if name == "Circle":
        if e.isClosed():
            return '<circle cx="%.4f" cy="%.4f" r="%.4f"/>' % (c.Center.x, H - c.Center.y, c.Radius)
        a, b = e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)
        large = 1 if (e.LastParameter - e.FirstParameter) > math.pi else 0
        return '<path d="M%s A%.4f %.4f 0 %d %d %s"/>' % (P(a), c.Radius, c.Radius, large, 0 if c.Axis.z > 0 else 1, P(b))
    return '<path d="M%s"/>' % " L".join(P(p) for p in e.discretize(Deflection=0.02))


def marks_layer(label):
    """Children of the MARK_LAYER layer from markings/<file>, as ET elements (or [])."""
    fn = MARKINGS.get(label)
    path = os.path.join(MARK_DIR, fn) if fn else None
    if not path or not os.path.exists(path):
        return []
    root = ET.parse(path).getroot()
    for g in root.iter("{%s}g" % NS["svg"]):
        if g.get("{%s}label" % NS["inkscape"]) == MARK_LAYER or g.get("id") == MARK_LAYER:
            return list(g)
    return []


def part_group(label, p, transform=None):
    attrs = ' id="%s"' % label + (' transform="%s"' % transform if transform else "")
    out = ["<g%s>" % attrs]
    out += [edge_svg(e, p["h"]) for e in p["edges"]]
    marks = marks_layer(label)
    if marks:
        out.append('<g id="%s_marks" stroke="#f00" stroke-width="0.1" fill="none">' % label)
        out += [ET.tostring(m, encoding="unicode") for m in marks]
        out.append("</g>")
    out.append("</g>")
    return out


def svg_doc(w, h, body):
    return "\n".join(['<?xml version="1.0" encoding="UTF-8"?>',
                      '<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" viewBox="0 0 %.2f %.2f">' % (w, h, w, h),
                      '<g fill="none" stroke="#000" stroke-width="0.1">'] + body + ['</g>', '</svg>']) + "\n"


def write_sheet(path, sheet, sw, sh):
    body = []
    for label, p, x, y, rot in sheet:
        w, h = p["w"], p["h"]
        tr = {0: "translate(%.4f,%.4f)" % (x, y),
              90: "translate(%.4f,%.4f) rotate(90)" % (x + h, y),
              180: "translate(%.4f,%.4f) rotate(180)" % (x + w, y + h),
              270: "translate(%.4f,%.4f) rotate(270)" % (x, y + w)}[rot]
        body += part_group(label, p, tr)
    open(path, "w").write(svg_doc(sw, sh, body))


def write_template(path, label, p):
    """Inkscape-friendly: locked outline layer + empty (or current) markings layer, units = mm."""
    ink, sod = "{%s}" % NS["inkscape"], "{%s}" % NS["sodipodi"]
    outline = "\n".join(edge_svg(e, p["h"]) for e in p["edges"])
    marks = "\n".join(ET.tostring(m, encoding="unicode") for m in marks_layer(label))
    open(path, "w").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="%s" xmlns:sodipodi="%s" '
        'width="%.2fmm" height="%.2fmm" viewBox="0 0 %.2f %.2f">\n'
        '<g id="outline" inkscape:groupmode="layer" inkscape:label="outline" sodipodi:insensitive="true" '
        'fill="none" stroke="#888" stroke-width="0.1">\n%s\n</g>\n'
        '<g id="markings" inkscape:groupmode="layer" inkscape:label="%s" fill="none" stroke="#f00" stroke-width="0.1">\n%s\n</g>\n'
        '</svg>\n' % (NS["inkscape"], NS["sodipodi"], p["w"], p["h"], p["w"], p["h"], outline, MARK_LAYER, marks))


# ---------------------------------------------------------------- main

def main():
    global START
    START = time.time() - 1
    doc = FreeCAD.openDocument(MODEL)
    thickness = "%gmm" % doc.getObjectsByLabel("base")[0].get("material_thickness").Value
    out_dir = os.path.join(EXPORT_DIR, "panels_" + thickness)
    ply_name = "plywood_%s_auto_sheet" % thickness
    os.makedirs(out_dir, exist_ok=True)
    report, missing = [], []

    def collect(labels):
        return [b for b in (body_by_label(doc, l) for l in labels) if b is not None], \
               [l for l in labels if body_by_label(doc, l) is None]

    ply, miss = collect(PLYWOOD)
    missing += miss
    acr, miss = collect(ACRYLIC)
    missing += miss
    brd, miss = collect(BOARDS)
    missing += miss

    ext = [global_shape(b).BoundBox for b in ply if not b.Label.startswith("label_")]
    center = V(sum(b.Center.x for b in ext) / len(ext), sum(b.Center.y for b in ext) / len(ext), sum(b.Center.z for b in ext) / len(ext))

    parts = {}
    for b in ply + acr:
        parts[b.Label] = flat_plate(b, center)
    display = DISPLAY_PARTS.get(thickness, {})
    if not display:
        missing.append("display mounting parts for " + thickness)
    lcd = FreeCAD.openDocument(DISPLAY_MODEL)
    for name, label in display.items():
        b = body_by_label(lcd, label)
        if b is None:
            missing.append(label)
        else:
            parts[name] = flat_plate(b, global_shape(b).BoundBox.Center)
    ply_ids = [b.Label for b in ply] + [n for n in display if n in parts]
    holes = board_holes(doc, brd)
    for b in brd:
        parts[b.Label] = flat_board(b, holes[b.Label])

    def line(label):
        p = parts[label]
        return "%-28s %8.1f %8.1f %6d" % (label, p["w"], p["h"], len(p["edges"]))

    report.append("%-28s %8s %8s %6s" % ("part", "w mm", "h mm", "edges"))

    sheets = nest([(n, parts[n]) for n in ply_ids], SHEET_W, SHEET_H)
    area = sum(parts[n]["w"] * parts[n]["h"] for n in ply_ids)
    for i, sh in enumerate(sheets, 1):
        write_sheet(os.path.join(out_dir, ply_name + "%d.svg" % i), sh, SHEET_W, SHEET_H)
        used = sum(p["w"] * p["h"] for _, p, _, _, _ in sh)
        report.append("")
        ew, eh = extent(sh)
        true = sum(p["area"] for _, p, _, _, _ in sh)
        report.append("%s%d.svg (%.0f x %.0f; material %.0f %% of the sheet, %.0f %% of the used %.0f x %.0f mm)" % (
            ply_name, i, SHEET_W, SHEET_H, 100 * true / (SHEET_W * SHEET_H), 100 * true / (ew * eh), ew, eh))
        report += ["  " + line(l) + ("  rot %d" % r if r else "") for l, _, _, _, r in sh]

    acrylic_name = "acrylic_%gmm" % doc.getObjectsByLabel("label_params")[0].thickness.Value
    for name, group, w, h in ((acrylic_name, acr, SMALL_W, SMALL_H), ("boards_1mm", brd, SMALL_W, SMALL_H)):
        if not group:
            continue
        sh = nest([(b.Label, parts[b.Label]) for b in group], w, h)
        if len(sh) > 1:
            raise SystemExit("%s does not fit on one %.0f x %.0f sheet" % (name, w, h))
        write_sheet(os.path.join(out_dir, name + ".svg"), sh[0], w, h)
        report += ["", name + ".svg"] + ["  " + line(b.Label) for b in group]

    for label in MARKINGS:
        if label in parts:
            tname = label.replace("_Body", "") + "_template.svg"
            write_template(os.path.join(out_dir, tname), label, parts[label])
            report += ["", "%s -> draw on layer '%s', save as markings/%s (%s)" % (
                tname, MARK_LAYER, MARKINGS[label], "in use" if marks_layer(label) else "not created yet")]

    report.append("")
    report.append("plywood bbox area %.0f mm2 on %d sheet(s)" % (area, len(sheets)))
    if missing:
        report.append("MISSING: " + ", ".join(missing))
    open(os.path.join(out_dir, "panels_report.txt"), "w").write("\n".join(report) + "\n")
    # only now drop auto sheets of earlier runs that this run did not write (e.g. a sheet3
    # that is no longer needed). Never anything else: the folder may hold hand-made files.
    for old in glob.glob(os.path.join(out_dir, ply_name + "*.svg")):
        if os.path.getmtime(old) < START:
            os.remove(old)
    print("\n".join(report))


main()
