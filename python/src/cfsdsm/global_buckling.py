"""Closed-form elastic global buckling for a member of given length and end restraint.

Implements the classical thin-walled member expressions used in AISI S100-16 Section E2
(columns) and F2 (beams). Effective length factors K express the end conditions:
K = 1.0 pinned-pinned, 0.5 fixed-fixed, 0.7 fixed-pinned, 2.0 cantilever (theoretical values).

Units: any consistent set (N, mm, MPa in the GUI).
"""
from __future__ import annotations

import math

import numpy as np


def _principal(props):
    """Principal radii and shear-centre offsets in the principal axes."""
    phi = props["phi"]
    c, s = math.cos(phi), math.sin(phi)
    xo, yo = props.get("xo", 0.0) or 0.0, props.get("yo", 0.0) or 0.0
    # rotate shear-centre offset into principal axes (1 = major, along x rotated by phi)
    x1 = xo * c + yo * s
    y1 = -xo * s + yo * c
    return props["I11"], props["I22"], x1, y1


def column_fcre(props: dict, E: float, G: float, Lx: float, Ly: float, Lt: float,
                Kx: float = 1.0, Ky: float = 1.0, Kt: float = 1.0) -> dict:
    """Elastic global buckling stress of a column (flexural, torsional, flexural-torsional).

    Solves the general cubic for an open section in principal axes (Timoshenko and Gere;
    AISI S100-16 Eq. E2.3-1 for non-symmetric sections), which reduces to E2.1 (doubly
    and point-symmetric) and E2.2 (singly symmetric) where applicable.

    Lx and Kx refer to buckling about the principal 1-axis (the x axis for C sections, the
    major principal axis for Z sections). For Z sections the principal axes are inclined to
    the web; this is the standard assumption for an unbraced point-symmetric column.
    """
    A = props["A"]
    I1, I2, x1, y1 = _principal(props)
    r1, r2 = math.sqrt(I1 / A), math.sqrt(I2 / A)
    ro2 = r1**2 + r2**2 + x1**2 + y1**2
    s1 = math.pi**2 * E / (Kx * Lx / r1) ** 2  # flexural about axis 1
    s2 = math.pi**2 * E / (Ky * Ly / r2) ** 2  # flexural about axis 2
    Cw = props.get("Cw") or 0.0
    st = (G * props["J"] + math.pi**2 * E * Cw / (Kt * Lt) ** 2) / (A * ro2)
    # Timoshenko and Gere cubic in principal axes:
    # (s-s1)(s-s2)(s-st) - s^2 (s-s2) (x1^2/ro2) - s^2 (s-s1) (y1^2/ro2) = 0
    # A shear-centre offset x1 along axis 1 couples torsion with buckling ABOUT axis 1
    # (deflection along axis 2), so x1 multiplies (s - s2); y1 multiplies (s - s1).
    a = x1**2 / ro2
    b = y1**2 / ro2
    # expand to coefficients of s^3, s^2, s, 1
    c3 = 1 - a - b
    c2 = -(s1 + s2 + st) + a * s2 + b * s1
    c1 = s1 * s2 + s1 * st + s2 * st
    c0 = -s1 * s2 * st
    roots = np.roots([c3, c2, c1, c0])
    real = sorted(float(r.real) for r in roots if abs(r.imag) < 1e-6 * max(1, abs(r.real)) and r.real > 0)
    fcre = real[0] if real else min(s1, s2, st)
    symmetric_x = abs(y1) < 1e-9 * math.sqrt(ro2)
    symmetric_y = abs(x1) < 1e-9 * math.sqrt(ro2)
    if symmetric_x and symmetric_y:
        kind = "doubly or point-symmetric: flexural or torsional"
    elif symmetric_x or symmetric_y:
        kind = "singly symmetric: flexural or flexural-torsional"
    else:
        kind = "non-symmetric: flexural-torsional (cubic)"
    mode = "flexural-torsional"
    for val, name in ((s1, "flexural about axis 1"), (s2, "flexural about axis 2"), (st, "torsional")):
        if abs(val - fcre) <= 1e-6 * fcre:
            mode = name
    return {
        "Fcre": fcre, "sigma_1": s1, "sigma_2": s2, "sigma_t": st, "ro": math.sqrt(ro2),
        "x1": x1, "y1": y1, "mode": mode, "classification": kind,
        "equation": "AISI S100-16 E2 (general cubic, Eq. E2.3-1)",
    }


def beam_fcre(props: dict, E: float, G: float, Sf: float, Ly: float, Lt: float, Ky: float = 1.0,
              Kt: float = 1.0, Cb: float = 1.0, family: str = "", depth: float | None = None,
              Iyc: float | None = None) -> dict:
    """Elastic lateral-torsional buckling stress F_cre for bending about the x axis.

    * Singly or doubly symmetric sections bent about the symmetry axis (x for C, sigma, hat
      with vertical web axis): AISI S100-16 Eq. F2.1.1-1, F_cre = Cb ro A / Sf sqrt(sigma_ey sigma_t).
    * Point-symmetric Z sections: Eq. F2.1.2-1, F_cre = Cb pi^2 E d I_yc / (Sf (Ky Ly)^2).
    Other cases are not covered and return None with a reason.
    """
    A = props["A"]
    ry = math.sqrt(props["Iyy"] / A)
    xo, yo = props.get("xo") or 0.0, props.get("yo") or 0.0
    ro = math.sqrt(props["Ixx"] / A + props["Iyy"] / A + xo**2 + yo**2)
    sey = math.pi**2 * E / (Ky * Ly / ry) ** 2
    Cw = props.get("Cw") or 0.0
    st = (G * props["J"] + math.pi**2 * E * Cw / (Kt * Lt) ** 2) / (A * ro**2)
    point_sym = abs(xo) < 1e-6 * ro and abs(yo) < 1e-6 * ro and abs(props["Ixy"]) > 1e-9 * props["Ixx"]
    if point_sym or family in ("plain_z", "lipped_z", "stiffened_zed"):
        if depth is None or Iyc is None:
            return {"Fcre": None, "reason": "Z section needs depth and I_yc for Eq. F2.1.2-1."}
        f = Cb * math.pi**2 * E * depth * Iyc / (Sf * (Ky * Ly) ** 2)
        return {"Fcre": f, "equation": "AISI S100-16 Eq. F2.1.2-1 (point-symmetric Z)", "sigma_ey": sey,
                "sigma_t": st, "ro": ro}
    if abs(yo) > 1e-6 * ro or abs(props["Ixy"]) > 1e-9 * props["Ixx"]:
        return {"Fcre": None, "reason": "Bending axis is not an axis of symmetry; closed form not applicable. "
                "Use the finite strip global value."}
    f = Cb * ro * A / Sf * math.sqrt(sey * st)
    return {"Fcre": f, "equation": "AISI S100-16 Eq. F2.1.1-1", "sigma_ey": sey, "sigma_t": st, "ro": ro}


def iyc_about_web_axis(sec, props) -> float:
    """Moment of inertia of the compression half (y > cy) about the centroidal axis
    parallel to the web (vertical), for Eq. F2.1.2-1. Elements are split at y = cy."""
    cx, cy = props["cx"], props["cy"]
    tot = 0.0
    for i, j, t in sec.elements:
        a, b = sec.nodes[int(i)].copy(), sec.nodes[int(j)].copy()
        if a[1] < cy and b[1] < cy:
            continue
        if a[1] < cy or b[1] < cy:  # split
            lam = (cy - a[1]) / (b[1] - a[1])
            p = a + lam * (b - a)
            if a[1] < cy:
                a = p
            else:
                b = p
        L = float(np.hypot(*(b - a)))
        xa, xb = a[0] - cx, b[0] - cx
        tot += t * L * (xa * xa + xa * xb + xb * xb) / 3
    return tot


def euler(E: float, I: float, L: float, K: float = 1.0) -> float:
    return math.pi**2 * E * I / (K * L) ** 2
