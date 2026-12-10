"""Import and export of sections and results: JSON, CSV (nodes/elements) and DXF (R12 text).

Formats
-------
* Section JSON: ``Section.to_dict()`` (nodes, elements with 0-based node indices, tags,
  polyline, family and parameters).
* Section CSV: one table with a ``kind`` column: ``node,id,x,y`` rows then
  ``element,i,j,t`` rows (ids 0-based). Lines starting with ``#`` are comments.
* DXF: centreline polyline as LINE entities on layer ``CENTRELINE`` (ASCII R12; opens in
  most CAD programs). DXF import reads LINE and LWPOLYLINE/POLYLINE vertices only.
"""
from __future__ import annotations

import csv
import io as _io
import json

import numpy as np

from .geometry import GeometryError, Section, custom


def section_to_json(sec: Section) -> str:
    return json.dumps(sec.to_dict(), indent=1)


def section_from_json(text: str) -> Section:
    d = json.loads(text)
    if "nodes" not in d or "elements" not in d:
        raise GeometryError("JSON section needs 'nodes' and 'elements'.")
    return Section.from_dict(d)


def section_to_csv(sec: Section) -> str:
    buf = _io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    buf.write(f"# cfsdsm section: {sec.name}; units mm; node ids 0-based\n")
    w.writerow(["kind", "a", "b", "c"])
    for k, (x, y) in enumerate(sec.nodes):
        w.writerow(["node", k, f"{x:.6f}", f"{y:.6f}"])
    for i, j, t in sec.elements:
        w.writerow(["element", int(i), int(j), f"{t:.6f}"])
    return buf.getvalue()


def section_from_csv(text: str, t: float | None = None) -> Section:
    nodes: dict[int, tuple[float, float]] = {}
    els = []
    rows = [r for r in csv.reader(line for line in text.splitlines() if line.strip() and not line.startswith("#"))]
    for r in rows:
        if not r or r[0].strip().lower() in ("kind", "type"):
            continue
        kind = r[0].strip().lower()
        if kind == "node":
            nodes[int(float(r[1]))] = (float(r[2]), float(r[3]))
        elif kind == "element":
            tt = float(r[3]) if len(r) > 3 and r[3].strip() else t
            els.append([int(float(r[1])), int(float(r[2])), tt])
        else:
            raise GeometryError(f"Unknown row kind '{r[0]}' (use node or element).")
    if not nodes or not els:
        raise GeometryError("CSV needs node and element rows.")
    ids = sorted(nodes)
    if ids != list(range(len(ids))):
        raise GeometryError("Node ids must be 0, 1, 2, ... without gaps.")
    return custom([nodes[k] for k in ids], els, t=t)


def section_to_dxf(sec: Section) -> str:
    out = ["0", "SECTION", "2", "ENTITIES"]
    for i, j, _t in sec.elements:
        (x1, y1), (x2, y2) = sec.nodes[int(i)], sec.nodes[int(j)]
        out += ["0", "LINE", "8", "CENTRELINE", "10", f"{x1:.6f}", "20", f"{y1:.6f}", "30", "0.0",
                "11", f"{x2:.6f}", "21", f"{y2:.6f}", "31", "0.0"]
    out += ["0", "ENDSEC", "0", "EOF"]
    return "\n".join(out) + "\n"


def section_from_dxf(text: str, t: float, tol: float = 1e-6) -> Section:
    """Read LINE / LWPOLYLINE / POLYLINE (VERTEX) entities as centreline elements."""
    lines = [s.strip() for s in text.splitlines()]
    pairs = list(zip(lines[0::2], lines[1::2]))
    segs = []
    k = 0
    while k < len(pairs):
        code, val = pairs[k]
        if code == "0" and val in ("LINE", "LWPOLYLINE", "POLYLINE"):
            ent = val
            k += 1
            data = []
            while k < len(pairs) and not (pairs[k][0] == "0" and pairs[k][1] not in ("VERTEX",)):
                data.append(pairs[k])
                k += 1
            if ent == "LINE":
                d = {c: float(v) for c, v in data if c in ("10", "20", "11", "21")}
                segs.append(((d["10"], d["20"]), (d["11"], d["21"])))
            else:
                xs = [float(v) for c, v in data if c == "10"]
                ys = [float(v) for c, v in data if c == "20"]
                pts = list(zip(xs, ys))
                segs += list(zip(pts[:-1], pts[1:]))
            continue
        k += 1
    if not segs:
        raise GeometryError("No LINE or POLYLINE entities found in the DXF.")
    nodes: list[tuple[float, float]] = []

    def nid(p):
        for q, n in enumerate(nodes):
            if abs(n[0] - p[0]) <= tol and abs(n[1] - p[1]) <= tol:
                return q
        nodes.append(p)
        return len(nodes) - 1

    els = [[nid(a), nid(b), t] for a, b in segs]
    return custom(nodes, els, t=t)


def curves_to_csv(res: dict) -> str:
    """Signature curves of one action from ``analyse`` output."""
    sig = res["signature"]
    cols = ["half_wavelength_mm", "load_factor_conventional"]
    pure = sig.get("pure") or {}
    cols += [f"load_factor_pure_{k}" for k in pure]
    part = sig.get("participation")
    if part:
        cols += ["part_G_%", "part_D_%", "part_L_%", "part_O_%"]
    buf = _io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    buf.write(f"# reference load (yield) = {res['ref_load']:.6g}; critical = load_factor x reference\n")
    w.writerow(cols)
    for i, L in enumerate(sig["lengths"]):
        row = [L, sig["curves"][i][0]]
        row += [pure[k][i] for k in pure]
        if part:
            row += list(part[i])
        w.writerow([("" if v is None else f"{v:.8g}") for v in row])
    return buf.getvalue()


def as_array(x):
    return np.asarray(x, float)
