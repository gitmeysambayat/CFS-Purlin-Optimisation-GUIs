"""Thin-walled gross section properties (centreline model), implemented independently.

Why this exists: pyCUFSM's CUTWP port returns a warping constant Cw = 0 and a zero
normalised warping function for open sections (checked against closed-form results for a
plain channel; see docs/audit.md). Cw and the warping function are needed for torsional,
flexural-torsional and lateral-torsional buckling and for cFSM's global base vectors, so they
are computed here from Vlasov thin-walled theory.

Scope: open sections made of straight elements (any number of branches for A and I; shear
centre, warping and Cw require a single-branch open section, i.e. one path from end to end).
Thickness-squared terms are neglected, as in CUFSM/CUTWP.
"""
from __future__ import annotations

import math

import numpy as np

from .geometry import Section


def _path_order(sec: Section) -> list[tuple[int, int, float]] | None:
    """Elements ordered from one free end to the other (node_i, node_j, t), or None if the
    section is not a single open branch."""
    els = sec.elements
    n = len(sec.nodes)
    deg = np.bincount(els[:, :2].astype(int).ravel(), minlength=n)
    ends = [k for k in range(n) if deg[k] == 1]
    if len(ends) != 2 or np.any(deg > 2):
        return None
    adj: dict[int, list[tuple[int, int, float]]] = {}
    for i, j, t in els:
        i, j = int(i), int(j)
        adj.setdefault(i, []).append((j, i, t))
        adj.setdefault(j, []).append((i, j, t))
    order = []
    cur, prev = ends[0], -1
    while True:
        nxt = [(a, b, t) for (a, b, t) in adj[cur] if a != prev]
        if not nxt:
            break
        a, _, t = nxt[0]
        order.append((cur, a, float(t)))
        prev, cur = cur, a
    if len(order) != len(els):
        return None
    return order


def thin_walled_properties(sec: Section) -> dict:
    x = sec.nodes[:, 0]
    y = sec.nodes[:, 1]
    els = sec.elements
    i = els[:, 0].astype(int)
    j = els[:, 1].astype(int)
    t = els[:, 2]
    L = np.hypot(x[j] - x[i], y[j] - y[i])
    dA = L * t
    A = float(dA.sum())
    cx = float((dA * (x[i] + x[j]) / 2).sum() / A)
    cy = float((dA * (y[i] + y[j]) / 2).sum() / A)
    xi, xj, yi, yj = x[i] - cx, x[j] - cx, y[i] - cy, y[j] - cy
    Ixx = float((dA * (yi**2 + yi * yj + yj**2) / 3).sum())
    Iyy = float((dA * (xi**2 + xi * xj + xj**2) / 3).sum())
    Ixy = float((dA * (2 * xi * yi + xi * yj + xj * yi + 2 * xj * yj) / 6).sum())
    if abs(Ixy) < 1e-12 * (Ixx + Iyy):
        Ixy = 0.0
    # principal axes (angle of axis 1 from x, counter-clockwise)
    phi = 0.5 * math.atan2(-2 * Ixy, Ixx - Iyy)
    c, s = math.cos(phi), math.sin(phi)
    I11 = Ixx * c * c + Iyy * s * s - 2 * Ixy * s * c
    I22 = Ixx * s * s + Iyy * c * c + 2 * Ixy * s * c
    J = float((L * t**3 / 3).sum())
    out = {
        "A": A, "cx": cx, "cy": cy, "Ixx": Ixx, "Iyy": Iyy, "Ixy": Ixy,
        "phi": phi, "I11": I11, "I22": I22, "J": J,
        "x0": None, "y0": None, "Cw": None, "wn": None, "single_branch": False,
    }
    order = _path_order(sec)
    if order is None:
        return out
    out["single_branch"] = True
    # sectorial coordinate about the centroid, walking the branch
    w = np.zeros(len(x))
    start = order[0][0]
    w[start] = 0.0
    for a, b, _ in order:
        w[b] = w[a] + ((x[a] - cx) * (y[b] - cy) - (x[b] - cx) * (y[a] - cy))

    def integ(f, g):
        tot = 0.0
        for a, b, tt in order:
            Le = math.hypot(x[b] - x[a], y[b] - y[a])
            tot += tt * Le / 6 * (2 * f[a] * g[a] + f[a] * g[b] + f[b] * g[a] + 2 * f[b] * g[b])
        return tot

    X = x - cx
    Y = y - cy
    Iwx = integ(w, X)
    Iwy = integ(w, Y)
    # pole shift to the shear centre S: w_S = w_C - xs*(Y - Y0) + ys*(X - X0)
    # conditions  int w_S X dA = 0, int w_S Y dA = 0  (centroidal axes: int X = int Y = 0)
    M = np.array([[-Ixy, Iyy], [-Ixx, Ixy]])
    rhs = np.array([-Iwx, -Iwy])
    xs, ys = np.linalg.solve(M, rhs)
    wS = w - xs * (Y - Y[start]) + ys * (X - X[start])
    ones = np.ones(len(x))
    wn = wS - integ(wS, ones) / A
    Cw = integ(wn, wn)
    out.update({"x0": float(cx + xs), "y0": float(cy + ys), "xo": float(xs), "yo": float(ys),
                "Cw": float(Cw), "wn": wn})
    return out
