"""Thin-walled cross-section geometry: parametric families, fillets, meshing and checks.

Conventions
-----------
* Units: mm. Coordinates (x, y) with y vertical (CUFSM's x, z).
* Parametric dimensions are **centreline** dimensions unless a builder says otherwise.
  ``out_to_out=True`` converts outside dimensions to centreline for the families where the
  conversion is exact (all flats parallel or perpendicular to each other).
* ``r`` is the **internal** bend radius; the centreline radius is ``r + t/2``.
* Lip angle ``lip_angle`` is the lip's inclination from the perpendicular to its flange in
  degrees, positive outwards (away from the web), as in cfsopt's ``zed4pb`` model.
  0 gives a lip perpendicular to the flange.

A section is stored as a node list and an element list (node i, node j, thickness). That
graph is what the finite strip solver receives, so the drawn section and the analysed
section are the same object.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

# ---------------------------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------------------------


@dataclass
class Section:
    """A discretised thin-walled section (what the solver sees)."""

    nodes: np.ndarray  # (n, 2) x, y [mm]
    elements: np.ndarray  # (m, 3) node_i, node_j, t [mm]  (node indices 0-based)
    name: str = "section"
    family: str = "custom"
    params: dict[str, Any] = field(default_factory=dict)
    polyline: np.ndarray | None = None  # sharp-corner centreline (parametric families)
    tags: list[str] = field(default_factory=list)  # per element: "flat" or "bend"

    @property
    def t(self) -> float:
        return float(self.elements[0, 2])

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "family": self.family,
            "params": self.params,
            "nodes": self.nodes.round(6).tolist(),
            "elements": [[int(a), int(b), float(t)] for a, b, t in self.elements],
            "tags": list(self.tags),
            "polyline": None if self.polyline is None else self.polyline.round(6).tolist(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> Section:
        nodes = np.asarray(d["nodes"], dtype=float)
        els = np.asarray(d["elements"], dtype=float)
        poly = d.get("polyline")
        return cls(
            nodes=nodes,
            elements=els,
            name=d.get("name", "section"),
            family=d.get("family", "custom"),
            params=d.get("params", {}),
            polyline=None if poly is None else np.asarray(poly, dtype=float),
            tags=list(d.get("tags", [])),
        )

    def element_lengths(self) -> np.ndarray:
        i = self.elements[:, 0].astype(int)
        j = self.elements[:, 1].astype(int)
        return np.linalg.norm(self.nodes[j] - self.nodes[i], axis=1)

    def developed_width(self) -> float:
        """Centreline developed width (approximate coil width for a single-strip section)."""
        return float(self.element_lengths().sum())

    def area(self) -> float:
        return float((self.element_lengths() * self.elements[:, 2]).sum())

    def mass_per_m(self, density_kg_m3: float = 7850.0) -> float:
        return self.area() * 1e-6 * density_kg_m3  # mm2 -> m2, x kg/m3 = kg/m


# ---------------------------------------------------------------------------------------------
# Fillets and meshing of a sharp-corner polyline
# ---------------------------------------------------------------------------------------------


@dataclass
class Mesh:
    """Discretisation controls.

    ``flat_size``: target element length on flats [mm]; ``min_flat``: minimum elements per
    flat; ``arc``: elements per bend (0 means sharp corners). Defaults follow common CUFSM
    practice (several elements per plate, 4 per corner) and are checked by the mesh
    convergence study in ``python/validation``.
    """

    flat_size: float = 10.0
    min_flat: int = 2
    arc: int = 4

    def to_dict(self) -> dict:
        return {"flat_size": self.flat_size, "min_flat": self.min_flat, "arc": self.arc}


def fillet_polyline(poly: np.ndarray, rc: float | list[float], mesh: Mesh) -> tuple[np.ndarray, list[str]]:
    """Insert circular fillets of centreline radius ``rc`` at the interior vertices of
    ``poly`` and discretise into nodes along the path. Returns (nodes, tags).

    Raises GeometryError if a fillet does not fit on the adjacent flats.
    """
    poly = np.asarray(poly, dtype=float)
    n = len(poly)
    if n < 2:
        raise GeometryError("A section needs at least two points.")
    radii = [float(rc)] * (n - 2) if np.isscalar(rc) else [float(r) for r in rc]
    if len(radii) != n - 2:
        raise GeometryError("One radius per interior vertex is required.")

    # tangent lengths, checked against both neighbouring flats
    tls = [0.0] * n
    arcs: list[tuple | None] = [None] * n
    for k in range(1, n - 1):
        p0, p1, p2 = poly[k - 1], poly[k], poly[k + 1]
        u = p0 - p1
        v = p2 - p1
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if lu < 1e-9 or lv < 1e-9:
            raise GeometryError(f"Zero-length segment at vertex {k}.")
        u, v = u / lu, v / lv
        cosang = float(np.clip(np.dot(u, v), -1.0, 1.0))
        ang = math.acos(cosang)  # interior angle between the two flats
        R = radii[k - 1]
        if R <= 0 or mesh.arc == 0 or abs(math.pi - ang) < 1e-6:
            continue  # sharp corner, or collinear
        if ang < math.radians(5):
            raise GeometryError(f"Fold at vertex {k} is too tight ({math.degrees(ang):.1f} deg) for a bend.")
        tl = R / math.tan(ang / 2)
        tls[k] = tl
        bis = (u + v) / np.linalg.norm(u + v)
        c = p1 + bis * (R / math.sin(ang / 2))
        a = p1 + u * tl
        b = p1 + v * tl
        a0 = math.atan2(a[1] - c[1], a[0] - c[0])
        a1 = math.atan2(b[1] - c[1], b[0] - c[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        arcs[k] = (c, R, a0, da, a, b)
    for k in range(n - 1):
        seg = np.linalg.norm(poly[k + 1] - poly[k])
        used = tls[k] + tls[k + 1]
        if used > seg + 1e-9:
            raise GeometryError(
                f"Bends do not fit on segment {k + 1} (length {seg:.2f} mm, bends need {used:.2f} mm). "
                "Reduce the bend radius or lengthen the segment."
            )

    nodes = [poly[0].copy()]
    tags: list[str] = []

    def add_line(a, b):
        L = float(np.linalg.norm(b - a))
        if L < 1e-9:
            return
        m = max(mesh.min_flat, int(math.ceil(L / mesh.flat_size - 1e-9)))
        for j in range(1, m + 1):
            nodes.append(a + (b - a) * j / m)
            tags.append("flat")

    start = poly[0]
    for k in range(1, n - 1):
        if arcs[k] is None:
            add_line(start, poly[k])
            start = poly[k]
            continue
        c, R, a0, da, a, b = arcs[k]
        add_line(start, a)
        for j in range(1, mesh.arc + 1):
            th = a0 + da * j / mesh.arc
            nodes.append(c + R * np.array([math.cos(th), math.sin(th)]))
            tags.append("bend")
        start = b
    add_line(start, poly[-1])
    return np.array(nodes), tags


def section_from_polyline(poly, t: float, r: float, mesh: Mesh | None = None, **meta) -> Section:
    mesh = mesh or Mesh()
    rc = r + t / 2 if r > 0 else 0.0
    nodes, tags = fillet_polyline(poly, rc, mesh)
    els = np.array([[k, k + 1, t] for k in range(len(nodes) - 1)], dtype=float)
    sec = Section(nodes=nodes, elements=els, polyline=np.asarray(poly, float), tags=tags, **meta)
    sec.params = dict(sec.params)
    sec.params["_mesh"] = mesh.to_dict()
    return sec


# ---------------------------------------------------------------------------------------------
# Parametric families (centreline polylines)
# ---------------------------------------------------------------------------------------------


def _lip_dir(flange_dir: np.ndarray, towards_web_side: np.ndarray, angle_deg: float) -> np.ndarray:
    """Unit vector of a lip leaving the flange tip.

    ``flange_dir`` points from the web along the flange to its tip; ``towards_web_side`` is
    the perpendicular pointing to the inside of the section (where a 0-degree lip goes).
    Positive angle rotates the lip outwards (towards ``flange_dir``).
    """
    a = math.radians(angle_deg)
    d = math.cos(a) * towards_web_side + math.sin(a) * flange_dir
    return d / np.linalg.norm(d)


def _oto(out_to_out, t, H=None, B=None, D=None):
    """Convert out-to-out dimensions to centreline (exact for right-angle families)."""
    if not out_to_out:
        return H, B, D
    H = None if H is None else H - t
    B = None if B is None else B - t
    D = None if D is None else D - t / 2
    return H, B, D


def poly_plain_c(H, B, **_):
    return np.array([[B, H], [0, H], [0, 0], [B, 0]], float)


def poly_lipped_c(H, B, D, lip_angle=0.0, **_):
    top_tip = np.array([B, H]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, -1.0]), lip_angle)
    bot_tip = np.array([B, 0]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, 1.0]), lip_angle)
    return np.array([top_tip, [B, H], [0, H], [0, 0], [B, 0], bot_tip], float)


def poly_plain_z(H, B, B2=None, **_):
    B2 = B if B2 is None else B2
    return np.array([[B, H], [0, H], [0, 0], [-B2, 0]], float)


def poly_lipped_z(H, B, D, B2=None, D2=None, lip_angle=0.0, **_):
    B2 = B if B2 is None else B2
    D2 = D if D2 is None else D2
    top_tip = np.array([B, H]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, -1.0]), lip_angle)
    bot_tip = np.array([-B2, 0]) + D2 * _lip_dir(np.array([-1.0, 0]), np.array([0, 1.0]), lip_angle)
    return np.array([top_tip, [B, H], [0, H], [0, 0], [-B2, 0], bot_tip], float)


def poly_sigma(H, B, D, S1, S2, lip_angle=0.0, **_):
    """Sigma: lipped C whose web has a trapezoidal outward-pointing indentation.

    ``S1`` = straight web length at top and bottom (from flange line to the start of the
    sloping part), ``S2`` = depth of the indentation (horizontal offset towards +x).
    The middle vertical part of the web is the remaining height.
    """
    if 2 * S1 >= H:
        raise GeometryError("Sigma: 2*S1 must be smaller than the depth H.")
    mid = H - 2 * S1
    slope_h = mid / 4  # sloping parts each take a quarter of the remaining height
    top_tip = np.array([B, H]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, -1.0]), lip_angle)
    bot_tip = np.array([B, 0]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, 1.0]), lip_angle)
    return np.array(
        [
            top_tip,
            [B, H],
            [0, H],
            [0, H - S1],
            [S2, H - S1 - slope_h],
            [S2, S1 + slope_h],
            [0, S1],
            [0, 0],
            [B, 0],
            bot_tip,
        ],
        float,
    )


def poly_hat(H, B, F, **_):
    """Hat (top-hat) section: top flange width ``B``, webs of height ``H``, outstanding
    bottom flanges ``F`` (centreline), webs vertical."""
    return np.array([[-F, 0], [0, 0], [0, H], [B, H], [B, 0], [B + F, 0]], float)


def poly_c_web_stiffener(H, B, D, Sw, Sd, Sp=None, lip_angle=0.0, **_):
    """Lipped C with one V-shaped intermediate web stiffener.

    ``Sw`` = stiffener height along the web, ``Sd`` = depth (indentation towards +x),
    ``Sp`` = position of the stiffener centre from the bottom flange (default mid-depth).
    """
    Sp = H / 2 if Sp is None else Sp
    if not (Sw / 2 < Sp < H - Sw / 2):
        raise GeometryError("Web stiffener does not fit within the web.")
    top_tip = np.array([B, H]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, -1.0]), lip_angle)
    bot_tip = np.array([B, 0]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, 1.0]), lip_angle)
    return np.array(
        [top_tip, [B, H], [0, H], [0, Sp + Sw / 2], [Sd, Sp], [0, Sp - Sw / 2], [0, 0], [B, 0], bot_tip],
        float,
    )


def poly_c_flange_stiffener(H, B, D, Fw, Fd, lip_angle=0.0, **_):
    """Lipped C with a V-shaped intermediate stiffener at the middle of each flange
    (width ``Fw`` along the flange, depth ``Fd`` into the section)."""
    m = B / 2
    if Fw >= B * 0.9:
        raise GeometryError("Flange stiffener is too wide for the flange.")
    top_tip = np.array([B, H]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, -1.0]), lip_angle)
    bot_tip = np.array([B, 0]) + D * _lip_dir(np.array([1.0, 0]), np.array([0, 1.0]), lip_angle)
    return np.array(
        [
            top_tip,
            [B, H],
            [m + Fw / 2, H],
            [m, H - Fd],
            [m - Fw / 2, H],
            [0, H],
            [0, 0],
            [m - Fw / 2, 0],
            [m, Fd],
            [m + Fw / 2, 0],
            [B, 0],
            bot_tip,
        ],
        float,
    )


def poly_c_return_lip(H, B, D, E, **_):
    """Lipped C with an inward return on each lip (lip folded twice): lip ``D`` then a
    return ``E`` parallel to the flange, pointing back towards the web."""
    return np.array(
        [[B - E, H - D], [B, H - D], [B, H], [0, H], [0, 0], [B, 0], [B, D], [B - E, D]], float
    )


def poly_stiffened_zed(H, B, D, B2, D2, A, Zd, Zr, lip_angle=20.0, **_):
    """cfsopt stiffened zed (Z-W170T1.6 family), centreline, as in ``cfsopt.models.zed4pb``:
    bottom lip tip -> ... -> top lip tip, with two web stiffeners of indentation ``A`` within a
    zone ``Zd`` from each flange and a return fold of vertical extent ``Zr``."""
    th = math.radians(lip_angle)
    dv1 = Zd - Zr
    return np.array(
        [
            (-B2 - D2 * math.sin(th), D2 * math.cos(th)),
            (-B2, 0.0),
            (0.0, 0.0),
            (-A, dv1),
            (0.0, Zd),
            (0.0, H - Zd),
            (A, H - dv1),
            (0.0, H),
            (B, H),
            (B + D * math.sin(th), H - D * math.cos(th)),
        ],
        float,
    )


FAMILIES: dict[str, dict] = {
    "plain_c": {
        "label": "Plain C (channel)",
        "fn": poly_plain_c,
        "params": {"H": 150.0, "B": 60.0},
        "oto": ("H", "B", None),
    },
    "lipped_c": {
        "label": "Lipped C",
        "fn": poly_lipped_c,
        "params": {"H": 200.0, "B": 65.0, "D": 18.0, "lip_angle": 0.0},
        "oto": ("H", "B", "D"),
    },
    "plain_z": {
        "label": "Plain Z",
        "fn": poly_plain_z,
        "params": {"H": 150.0, "B": 60.0, "B2": 60.0},
        "oto": ("H", "B", None),
    },
    "lipped_z": {
        "label": "Lipped Z",
        "fn": poly_lipped_z,
        "params": {"H": 200.0, "B": 65.0, "D": 18.0, "B2": 60.0, "D2": 18.0, "lip_angle": 0.0},
        "oto": ("H", "B", "D"),
    },
    "sigma": {
        "label": "Sigma",
        "fn": poly_sigma,
        "params": {"H": 200.0, "B": 62.0, "D": 18.0, "S1": 45.0, "S2": 20.0, "lip_angle": 0.0},
        "oto": None,
    },
    "hat": {
        "label": "Hat (top hat)",
        "fn": poly_hat,
        "params": {"H": 60.0, "B": 80.0, "F": 25.0},
        "oto": None,
    },
    "c_web_stiffener": {
        "label": "Lipped C, web stiffener",
        "fn": poly_c_web_stiffener,
        "params": {"H": 200.0, "B": 65.0, "D": 18.0, "Sw": 30.0, "Sd": 8.0, "Sp": 100.0, "lip_angle": 0.0},
        "oto": None,
    },
    "c_flange_stiffener": {
        "label": "Lipped C, flange stiffeners",
        "fn": poly_c_flange_stiffener,
        "params": {"H": 200.0, "B": 80.0, "D": 18.0, "Fw": 20.0, "Fd": 6.0, "lip_angle": 0.0},
        "oto": None,
    },
    "c_return_lip": {
        "label": "C with return lips (multiple folds)",
        "fn": poly_c_return_lip,
        "params": {"H": 200.0, "B": 70.0, "D": 22.0, "E": 10.0},
        "oto": None,
    },
    "stiffened_zed": {
        "label": "Stiffened zed (cfsopt Z-W170T1.6 family)",
        "fn": poly_stiffened_zed,
        # Z-W170T1.6 measured outside dims converted to centreline as zed4pb does
        "params": {
            "H": 168.4, "B": 67.48, "D": 14.18, "B2": 59.41, "D2": 12.60,
            "A": 10.0, "Zd": 24.2, "Zr": 5.0, "lip_angle": 20.0,
        },
        "oto": None,
    },
}


def build(family: str, params: dict, t: float, r: float, mesh: Mesh | None = None,
          out_to_out: bool = False, name: str | None = None) -> Section:
    """Build a parametric section. ``params`` override the family defaults."""
    if family not in FAMILIES:
        raise GeometryError(f"Unknown family '{family}'. Choose from {sorted(FAMILIES)}.")
    if t <= 0:
        raise GeometryError("Thickness must be positive.")
    if r < 0:
        raise GeometryError("Internal bend radius cannot be negative.")
    spec = FAMILIES[family]
    p = dict(spec["params"])
    p.update({k: float(v) for k, v in params.items() if v is not None})
    q = dict(p)
    if out_to_out:
        if spec["oto"] is None:
            raise GeometryError(f"Out-to-out input is not supported for '{family}'; use centreline dimensions.")
        if family in ("lipped_c", "lipped_z") and abs(p.get("lip_angle", 0.0)) > 1e-9:
            raise GeometryError("Out-to-out conversion is exact only for perpendicular lips (lip_angle = 0).")
        for key in ("H", "B", "B2"):
            if key in q:
                q[key] = q[key] - t
        for key in ("D", "D2"):
            if key in q:
                q[key] = q[key] - t / 2
    for key, val in q.items():
        if key != "lip_angle" and key not in ("Sp",) and val <= 0:
            raise GeometryError(f"Dimension {key} must be positive (got {val}).")
    poly = spec["fn"](**q)
    sec = section_from_polyline(
        poly, t=t, r=r, mesh=mesh, name=name or spec["label"], family=family,
        params={**p, "t": t, "r": r, "out_to_out": out_to_out},
    )
    return sec


def custom(nodes, elements, t: float | None = None, name: str = "custom") -> Section:
    """Arbitrary section from nodes (x, y) and elements (i, j[, t])."""
    nodes = np.asarray(nodes, float)
    els = []
    for e in elements:
        if len(e) >= 3:
            els.append([int(e[0]), int(e[1]), float(e[2])])
        else:
            if t is None:
                raise GeometryError("Element thickness missing and no default thickness given.")
            els.append([int(e[0]), int(e[1]), float(t)])
    return Section(nodes=nodes, elements=np.array(els, float), name=name, family="custom",
                   tags=["flat"] * len(els))


def refine_custom(sec: Section, max_len: float) -> Section:
    """Subdivide every element of a custom section so that no element exceeds ``max_len``."""
    nodes = [tuple(p) for p in sec.nodes]
    els = []
    for i, j, t in sec.elements:
        i, j = int(i), int(j)
        a, b = sec.nodes[i], sec.nodes[j]
        L = float(np.linalg.norm(b - a))
        m = max(1, int(math.ceil(L / max_len - 1e-9)))
        prev = i
        for k in range(1, m):
            nodes.append(tuple(a + (b - a) * k / m))
            cur = len(nodes) - 1
            els.append([prev, cur, t])
            prev = cur
        els.append([prev, j, t])
    return Section(nodes=np.array(nodes), elements=np.array(els, float), name=sec.name,
                   family=sec.family, params=sec.params, tags=["flat"] * len(els))


# ---------------------------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------------------------


class GeometryError(ValueError):
    pass


def _segments_intersect(p1, p2, p3, p4) -> bool:
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    d1, d2 = orient(p3, p4, p1), orient(p3, p4, p2)
    d3, d4 = orient(p1, p2, p3), orient(p1, p2, p4)
    return (d1 * d2 < -1e-12) and (d3 * d4 < -1e-12)


def check(sec: Section, min_element: float = 0.05, min_flat: float | None = None) -> list[dict]:
    """Return a list of findings {level: error|warning, code, message}. Errors block analysis."""
    out: list[dict] = []
    n = len(sec.nodes)
    els = sec.elements
    if n < 2 or len(els) < 1:
        return [{"level": "error", "code": "empty", "message": "Section has no elements."}]
    if not np.all(np.isfinite(sec.nodes)):
        out.append({"level": "error", "code": "nan", "message": "Non-finite node coordinates."})
    if np.any(els[:, 2] <= 0):
        out.append({"level": "error", "code": "thickness", "message": "Every element needs a positive thickness."})
    idx = els[:, :2].astype(int)
    if idx.min() < 0 or idx.max() >= n:
        return out + [{"level": "error", "code": "index", "message": "Element refers to a missing node."}]
    L = sec.element_lengths()
    if np.any(L < 1e-9):
        out.append({"level": "error", "code": "zero_length", "message": "Zero-length element (duplicate nodes)."})
    elif np.any(L < min_element):
        out.append({"level": "warning", "code": "short_element",
                    "message": f"Element shorter than {min_element} mm; check the mesh."})
    # duplicate nodes
    for a in range(n):
        d = np.linalg.norm(sec.nodes[a + 1:] - sec.nodes[a], axis=1)
        if np.any(d < 1e-6):
            out.append({"level": "error", "code": "duplicate_node", "message": f"Node {a} is duplicated."})
            break
    # connectivity (union-find)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i, j in idx:
        parent[find(i)] = find(j)
    used = set(idx.flatten().tolist())
    roots = {find(a) for a in used}
    if len(roots) > 1:
        out.append({"level": "error", "code": "disconnected",
                    "message": f"Section has {len(roots)} disconnected parts; the solver needs one connected section."})
    if len(used) < n:
        out.append({"level": "warning", "code": "orphan_node", "message": f"{n - len(used)} node(s) not used by any element."})
    # intersections between non-adjacent elements
    for a in range(len(idx)):
        for b in range(a + 1, len(idx)):
            if len(set(idx[a]) & set(idx[b])):
                continue
            if _segments_intersect(sec.nodes[idx[a, 0]], sec.nodes[idx[a, 1]], sec.nodes[idx[b, 0]], sec.nodes[idx[b, 1]]):
                out.append({"level": "error", "code": "intersection",
                            "message": f"Elements {a} and {b} cross each other."})
                return out
    # minimum clearance between non-adjacent walls (thickness overlap)
    tmax = float(els[:, 2].max())
    mids = 0.5 * (sec.nodes[idx[:, 0]] + sec.nodes[idx[:, 1]])
    for a in range(len(idx)):
        d = np.linalg.norm(mids - mids[a], axis=1)
        near = np.where(d < tmax)[0]
        for b in near:
            if abs(int(b) - a) > 3 and not len(set(idx[a]) & set(idx[b])):
                out.append({"level": "warning", "code": "wall_clearance",
                            "message": "Two non-adjacent walls are closer than the thickness (material overlap)."})
                break
        else:
            continue
        break
    if min_flat is not None and sec.polyline is not None:
        seg = np.linalg.norm(np.diff(sec.polyline, axis=0), axis=1)
        if np.any(seg < min_flat):
            out.append({"level": "warning", "code": "min_flat",
                        "message": f"A centreline segment is shorter than {min_flat} mm."})
    # slenderness sanity
    if sec.polyline is not None:
        seg = np.linalg.norm(np.diff(sec.polyline, axis=0), axis=1)
        wt = seg.max() / sec.t
        if wt > 500:
            out.append({"level": "warning", "code": "slender", "message": f"Flat width-to-thickness {wt:.0f} > 500."})
    return out


def bend_count(sec: Section) -> int:
    if sec.polyline is None:
        return 0
    p = sec.polyline
    c = 0
    for k in range(1, len(p) - 1):
        u, v = p[k] - p[k - 1], p[k + 1] - p[k]
        cross = u[0] * v[1] - u[1] * v[0]
        if abs(cross) > 1e-9 * np.linalg.norm(u) * np.linalg.norm(v):
            c += 1
    return c


def bend_angles(sec: Section) -> list[float]:
    """Bend (fold) angles in degrees at each interior vertex (0 = straight, 90 = right-angle fold)."""
    if sec.polyline is None:
        return []
    p = sec.polyline
    out = []
    for k in range(1, len(p) - 1):
        u, v = p[k] - p[k - 1], p[k + 1] - p[k]
        cosang = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v)))
        out.append(math.degrees(math.acos(max(-1, min(1, cosang)))))
    return out
