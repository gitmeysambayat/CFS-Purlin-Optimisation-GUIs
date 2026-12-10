"""Constrained finite strip method (cFSM): base vectors, pure-mode solutions and modal
classification.

This is a line-by-line Python port of the cFSM routines of CUFSM v5
(https://github.com/thinwalled/cufsm-git, ``analysis/cFSM``, commit ab449ce, MIT licence,
B. W. Schafer, S. Adany, Z. Li and co-workers). It was written because pyCUFSM's cFSM port
gives pure-mode curves and classifications that disagree with CUFSM (see docs/audit.md).

Scope of the port: open sections, uncoupled basis (``couple = 1``), ``ospace = 1``,
natural basis (``orth = 1``), with no normalisation (solution) or vector-norm
normalisation (classification). Stiffness and geometric stiffness matrices, the
longitudinal integrals and the eigen-solution reuse pyCUFSM's conventional FSM routines,
which agree with CUFSM to better than 1e-5 (python/validation).

Index convention: the "meta" structures (m_node, m_elem, node_prop) keep CUFSM's 1-based
numbering, including signed element references, so that the port can be checked line by
line against the MATLAB source. Arrays indexed with them subtract 1 explicitly.

Validated against CUFSM v5 run in GNU Octave: tests/test_cfsm.py, python/validation.
"""
from __future__ import annotations

import math

import numpy as np
import scipy.linalg as spla

from . import _vendor  # noqa: F401
from pycufsm.solve import analysis as _an  # noqa: E402

_A = _an.analysis


# ---------------------------------------------------------------------------------------------
# Element and meta-element properties (elemprop.m, meta_elems.m, node_class.m, mode_nr.m)
# ---------------------------------------------------------------------------------------------


def elemprop(node: np.ndarray, elem: np.ndarray) -> np.ndarray:
    """[i width alpha] per element; node/elem in CUFSM 1-based layout."""
    out = np.zeros((len(elem), 3))
    for k, e in enumerate(elem):
        ni, nj = int(e[1]) - 1, int(e[2]) - 1
        dx = node[nj, 1] - node[ni, 1]
        dz = node[nj, 2] - node[ni, 2]
        out[k] = [k + 1, math.hypot(dx, dz), math.atan2(dz, dx)]
    return out


def meta_elems(node, elem):
    nnode, nelem = len(node), len(elem)
    node_prop = np.zeros((nnode, 4))
    node_prop[:, 0] = np.arange(1, nnode + 1)
    for i in range(1, nnode + 1):
        els = [j + 1 for j in range(nelem) if elem[j, 1] == i or elem[j, 2] == i]
        mel = len(els)
        node_prop[i - 1, 2] = mel
        if mel == 1:
            node_prop[i - 1, 3] = 2
        if mel >= 2:
            node_prop[i - 1, 3] = 1
        if mel == 2:
            n1 = i
            n2 = int(elem[els[0] - 1, 1])
            if n2 == n1:
                n2 = int(elem[els[0] - 1, 2])
            n3 = int(elem[els[1] - 1, 1])
            if n3 == n1:
                n3 = int(elem[els[1] - 1, 2])
            a1 = math.atan2(node[n2 - 1, 2] - node[n1 - 1, 2], node[n2 - 1, 1] - node[n1 - 1, 1])
            a2 = math.atan2(node[n1 - 1, 2] - node[n3 - 1, 2], node[n1 - 1, 1] - node[n3 - 1, 1])
            if abs(a1 - a2) < 1e-7:
                node_prop[i - 1, 2] = 0
                node_prop[i - 1, 3] = 3
    # meta-elements: m_el rows [id n1 n2 nsub sub1 sub2 ...] (dynamic width)
    m_el = [[float(elem[j, 0]), float(elem[j, 1]), float(elem[j, 2]), 0.0] for j in range(nelem)]
    for i in range(1, nnode + 1):
        if node_prop[i - 1, 2] == 0:
            els = [j for j in range(nelem) if m_el[j][1] == i or m_el[j][2] == i]
            e1, e2 = els[0], els[1]
            no1 = m_el[e1][1]
            if no1 == i:
                no1 = m_el[e1][2]
            no2 = m_el[e2][1]
            if no2 == i:
                no2 = m_el[e2][2]
            m_el[e1][1] = no1
            m_el[e1][2] = no2
            m_el[e2][1] = 0
            m_el[e2][2] = 0
            m_el[e1][3] += 1
            pos = 4 + int(m_el[e1][3]) - 1
            while len(m_el[e1]) <= pos:
                m_el[e1].append(0.0)
            m_el[e1][pos] = i
    width = max(len(r) for r in m_el)
    m_elem = []
    for r in m_el:
        if r[1] != 0 and r[2] != 0:
            rr = r + [0.0] * (width - len(r))
            rr[0] = len(m_elem) + 1
            m_elem.append(rr)
    m_elem = np.array(m_elem, float)
    nmel = len(m_elem)
    m_node = []
    for i in range(1, nnode + 1):
        if node_prop[i - 1, 2] != 0:
            nmno = len(m_node) + 1
            m_node.append([nmno, node[i - 1, 1], node[i - 1, 2], i, node_prop[i - 1, 2]])
            node_prop[i - 1, 1] = nmno
    for i in range(1, nnode + 1):
        if node_prop[i - 1, 2] != 0:
            for j in range(nmel):
                if m_elem[j, 1] == i:
                    m_elem[j, 1] = node_prop[i - 1, 1]
                if m_elem[j, 2] == i:
                    m_elem[j, 2] = node_prop[i - 1, 1]
    nmno = len(m_node)
    for i in range(1, nmno + 1):
        for j in range(1, nmel + 1):
            if m_elem[j - 1, 1] == i:
                m_node[i - 1].append(j)
            if m_elem[j - 1, 2] == i:
                m_node[i - 1].append(-j)
    w = max(len(r) for r in m_node)
    m_node = np.array([r + [0.0] * (w - len(r)) for r in m_node], float)
    nsno = 0
    for i in range(1, nnode + 1):
        if node_prop[i - 1, 2] == 0:
            nsno += 1
            node_prop[i - 1, 1] = nmno + nsno
    return m_node, m_elem, node_prop


def node_class(node_prop):
    t = node_prop[:, 3]
    ncno = int((t == 1).sum())
    neno = int((t == 2).sum())
    nsno = int((t == 3).sum())
    return ncno + neno, ncno, nsno


def mode_nr(nmno, ncno, nsno, m_node):
    ndm = nmno - 4
    for i in range(nmno):
        if m_node[i, 4] > 2:
            ndm -= int(m_node[i, 4] - 2)
    ndm = max(ndm, 0)
    neno = nmno - ncno
    nlm = nmno + 2 * nsno + neno
    return ndm, nlm


def dof_ordering(node_prop):
    nno = len(node_prop)
    t = node_prop[:, 3]
    ncno, neno, nsno = int((t == 1).sum()), int((t == 2).sum()), int((t == 3).sum())
    nmno = ncno + neno
    P = np.zeros((4 * nno, 4 * nno))
    ic = ie = is_ = 0
    for i in range(1, nno + 1):
        if t[i - 1] == 1:
            ic += 1
            P[2 * i - 2, nmno + ic - 1] = 1
        if t[i - 1] == 2:
            ie += 1
            P[2 * i - 2, nmno + 2 * ncno + ie - 1] = 1
        if t[i - 1] == 3:
            is_ += 1
            P[2 * i - 2, 4 * nmno + is_ - 1] = 1
    ic = is_ = 0
    for i in range(1, nno + 1):
        if t[i - 1] in (1, 2):
            ic += 1
            P[2 * i - 1, ic - 1] = 1
        if t[i - 1] == 3:
            is_ += 1
            P[2 * i - 1, 4 * nmno + 3 * nsno + is_ - 1] = 1
    ic = ie = is_ = 0
    for i in range(1, nno + 1):
        if t[i - 1] == 1:
            ic += 1
            P[2 * nno + 2 * i - 2, nmno + ncno + ic - 1] = 1
        if t[i - 1] == 2:
            ie += 1
            P[2 * nno + 2 * i - 2, nmno + 2 * ncno + neno + ie - 1] = 1
        if t[i - 1] == 3:
            is_ += 1
            P[2 * nno + 2 * i - 2, 4 * nmno + nsno + is_ - 1] = 1
    ic = is_ = 0
    for i in range(1, nno + 1):
        if t[i - 1] in (1, 2):
            ic += 1
            P[2 * nno + 2 * i - 1, 3 * nmno + ic - 1] = 1
        if t[i - 1] == 3:
            is_ += 1
            P[2 * nno + 2 * i - 1, 4 * nmno + 2 * nsno + is_ - 1] = 1
    return P


def base_properties(node, elem):
    elprop = elemprop(node, elem)
    m_node, m_elem, node_prop = meta_elems(node, elem)
    nmno, ncno, nsno = node_class(node_prop)
    ndm, nlm = mode_nr(nmno, ncno, nsno, m_node)
    perm = dof_ordering(node_prop)
    return elprop, m_node, m_elem, node_prop, nmno, ncno, nsno, ndm, nlm, perm


# ---------------------------------------------------------------------------------------------
# Constraint matrices
# ---------------------------------------------------------------------------------------------


def _m_el_dat(m_node, m_elem):
    d = np.zeros((len(m_elem), 5))
    for i, r in enumerate(m_elem):
        n1, n2 = int(r[1]) - 1, int(r[2]) - 1
        x1, x2 = m_node[n1, 1], m_node[n2, 1]
        z1, z2 = m_node[n1, 2], m_node[n2, 2]
        bi = math.hypot(x2 - x1, z2 - z1)
        d[i] = [bi, 1 / bi, math.atan2(z2 - z1, x2 - x1), (z2 - z1) / bi, (x2 - x1) / bi]
    return d


def _corner_geometry(i, m_node, m_elem, dat):
    """Shared part of constr_xz_y / constr_yu_yd for main node i (1-based)."""
    row = m_node[i - 1]
    elem1 = int(row[5])
    j = 7
    while math.sin(dat[abs(int(row[j - 1])) - 1, 2] - dat[abs(elem1) - 1, 2]) == 0:
        j += 1
    elem2 = int(row[j - 1])
    mnode2 = i
    mnode1 = int(m_elem[elem1 - 1, 2]) if elem1 > 0 else int(m_elem[-elem1 - 1, 1])
    mnode3 = int(m_elem[elem2 - 1, 2]) if elem2 > 0 else int(m_elem[-elem2 - 1, 1])
    r1, alfa1, sin1, cos1 = dat[abs(elem1) - 1, 1:5]
    if elem1 > 0:
        alfa1, sin1, cos1 = alfa1 - math.pi, -sin1, -cos1
    r2, alfa2, sin2, cos2 = dat[abs(elem2) - 1, 1:5]
    if elem2 < 0:
        alfa2, sin2, cos2 = alfa2 - math.pi, -sin2, -cos2
    det = math.sin(alfa2 - alfa1)
    return elem1, elem2, mnode1, mnode2, mnode3, r1, sin1, cos1, r2, sin2, cos2, det


def constr_xz_y(m_node, m_elem):
    dat = _m_el_dat(m_node, m_elem)
    nmno = len(m_node)
    corners = [i for i in range(1, nmno + 1) if m_node[i - 1, 4] > 1]
    Rx = np.zeros((len(corners), nmno))
    Rz = np.zeros((len(corners), nmno))
    for k, i in enumerate(corners):
        _, _, mn1, mn2, mn3, r1, sin1, cos1, r2, sin2, cos2, det = _corner_geometry(i, m_node, m_elem, dat)
        Rx[k, mn1 - 1] = sin2 * r1 / det
        Rx[k, mn2 - 1] = (-sin1 * r2 - sin2 * r1) / det
        Rx[k, mn3 - 1] = sin1 * r2 / det
        Rz[k, mn1 - 1] = -cos2 * r1 / det
        Rz[k, mn2 - 1] = (cos1 * r2 + cos2 * r1) / det
        Rz[k, mn3 - 1] = -cos1 * r2 / det
    return Rx, Rz


def klocal_transv(Ex, Ey, vx, vy, G, t, a, b, m, BC):
    """Transverse-only stiffness used to condense the edge-node in-plane DOFs (CUFSM v5)."""
    E1 = Ex / (1 - vx * vy) * 100000000
    E2 = Ey / (1 - vx * vy)
    Dx = Ex * t**3 / (12 * (1 - vx * vy))
    Dy = Ey * t**3 / (12 * (1 - vx * vy))
    D1 = vx * Ey * t**3 / (12 * (1 - vx * vy))
    Dxy = G * t**3 / 12
    um = up = m * math.pi
    c1, c2 = um / a, up / a
    I1, I2, I3, I4, I5 = _A.bc_i1_5(BC, m, m, a)
    I2 = I3 = I4 = I5 = 0.0
    km = np.zeros((4, 4))
    km[0, 0] = E1 * I1 / b + G * b * I5 / 3
    km[0, 1] = E2 * vx * (-1 / 2 / c2) * I3 - G * I5 / 2 / c2
    km[0, 2] = -E1 * I1 / b + G * b * I5 / 6
    km[0, 3] = E2 * vx * (-1 / 2 / c2) * I3 + G * I5 / 2 / c2
    km[1, 0] = E2 * vx * (-1 / 2 / c1) * I2 - G * I5 / 2 / c1
    km[1, 1] = E2 * b * I4 / 3 / c1 / c2 + G * I5 / b / c1 / c2
    km[1, 2] = E2 * vx * (1 / 2 / c1) * I2 - G * I5 / 2 / c1
    km[1, 3] = E2 * b * I4 / 6 / c1 / c2 - G * I5 / b / c1 / c2
    km[2, 0] = -E1 * I1 / b + G * b * I5 / 6
    km[2, 1] = E2 * vx * (1 / 2 / c2) * I3 - G * I5 / 2 / c2
    km[2, 2] = E1 * I1 / b + G * b * I5 / 3
    km[2, 3] = E2 * vx * (1 / 2 / c2) * I3 + G * I5 / 2 / c2
    km[3, 0] = E2 * vx * (-1 / 2 / c1) * I2 + G * I5 / 2 / c1
    km[3, 1] = E2 * b * I4 / 6 / c1 / c2 - G * I5 / b / c1 / c2
    km[3, 2] = E2 * vx * (1 / 2 / c1) * I2 + G * I5 / 2 / c1
    km[3, 3] = E2 * b * I4 / 3 / c1 / c2 + G * I5 / b / c1 / c2
    km *= t
    kf = np.zeros((4, 4))
    b2, b3, b4, b5, b6 = b**2, b**3, b**4, b**5, b**6
    kf[0, 0] = (5040 * Dx * I1 - 504 * b2 * D1 * I2 - 504 * b2 * D1 * I3 + 156 * b4 * Dy * I4 + 2016 * b2 * Dxy * I5) / 420 / b3
    kf[0, 1] = (2520 * b * Dx * I1 - 462 * b3 * D1 * I2 - 42 * b3 * D1 * I3 + 22 * b5 * Dy * I4 + 168 * b3 * Dxy * I5) / 420 / b3
    kf[0, 2] = (-5040 * Dx * I1 + 504 * b2 * D1 * I2 + 504 * b2 * D1 * I3 + 54 * b4 * Dy * I4 - 2016 * b2 * Dxy * I5) / 420 / b3
    kf[0, 3] = (2520 * b * Dx * I1 - 42 * b3 * D1 * I2 - 42 * b3 * D1 * I3 - 13 * b5 * Dy * I4 + 168 * b3 * Dxy * I5) / 420 / b3
    kf[1, 0] = (2520 * b * Dx * I1 - 462 * b3 * D1 * I3 - 42 * b3 * D1 * I2 + 22 * b5 * Dy * I4 + 168 * b3 * Dxy * I5) / 420 / b3
    kf[1, 1] = (1680 * b2 * Dx * I1 - 56 * b4 * D1 * I2 - 56 * b4 * D1 * I3 + 4 * b6 * Dy * I4 + 224 * b4 * Dxy * I5) / 420 / b3
    kf[1, 2] = (-2520 * b * Dx * I1 + 42 * b3 * D1 * I2 + 42 * b3 * D1 * I3 + 13 * b5 * Dy * I4 - 168 * b3 * Dxy * I5) / 420 / b3
    kf[1, 3] = (840 * b2 * Dx * I1 + 14 * b4 * D1 * I2 + 14 * b4 * D1 * I3 - 3 * b6 * Dy * I4 - 56 * b4 * Dxy * I5) / 420 / b3
    kf[2, 0] = kf[0, 2]
    kf[2, 1] = kf[1, 2]
    kf[2, 2] = (5040 * Dx * I1 - 504 * b2 * D1 * I2 - 504 * b2 * D1 * I3 + 156 * b4 * Dy * I4 + 2016 * b2 * Dxy * I5) / 420 / b3
    kf[2, 3] = (-2520 * b * Dx * I1 + 462 * b3 * D1 * I2 + 42 * b3 * D1 * I3 - 22 * b5 * Dy * I4 - 168 * b3 * Dxy * I5) / 420 / b3
    kf[3, 0] = kf[0, 3]
    kf[3, 1] = kf[1, 3]
    kf[3, 2] = (-2520 * b * Dx * I1 + 462 * b3 * D1 * I3 + 42 * b3 * D1 * I2 - 22 * b5 * Dy * I4 - 168 * b3 * Dxy * I5) / 420 / b3
    kf[3, 3] = (1680 * b2 * Dx * I1 - 56 * b4 * D1 * I2 - 56 * b4 * D1 * I3 + 4 * b6 * Dy * I4 + 224 * b4 * Dxy * I5) / 420 / b3
    k = np.zeros((8, 8))
    k[:4, :4] = km
    k[4:, 4:] = kf
    return k


def _trans_single(alpha, k):
    c, s = math.cos(alpha), math.sin(alpha)
    g = np.array(
        [
            [c, 0, 0, 0, -s, 0, 0, 0],
            [0, 1, 0, 0, 0, 0, 0, 0],
            [0, 0, c, 0, 0, 0, -s, 0],
            [0, 0, 0, 1, 0, 0, 0, 0],
            [s, 0, 0, 0, c, 0, 0, 0],
            [0, 0, 0, 0, 0, 1, 0, 0],
            [0, 0, s, 0, 0, 0, c, 0],
            [0, 0, 0, 0, 0, 0, 0, 1],
        ]
    )
    return g @ k @ g.T


def _assemble_single(K, k, ni, nj, nnodes):
    """ni, nj 1-based."""
    skip = 2 * nnodes
    ii = [ni * 2 - 2, ni * 2 - 1]
    jj = [nj * 2 - 2, nj * 2 - 1]
    blocks = [ii, jj, [skip + x for x in ii], [skip + x for x in jj]]
    for p in range(4):
        for q in range(4):
            K[np.ix_(blocks[p], blocks[q])] += k[2 * p : 2 * p + 2, 2 * q : 2 * q + 2]
    return K


def kglobal_transv(node, elem, prop, m, a, BC):
    nnode = len(node)
    ep = elemprop(node, elem)
    K = np.zeros((4 * nnode, 4 * nnode))
    for i, e in enumerate(elem):
        t = e[3]
        b = ep[i, 1]
        row = np.where(prop[:, 0] == e[4])[0][0]
        Ex, Ey, vx, vy, G = prop[row, 1:6]
        kl = klocal_transv(Ex, Ey, vx, vy, G, t, a, b, m, BC)
        k = _trans_single(ep[i, 2], kl)
        K = _assemble_single(K, k, int(e[1]), int(e[2]), nnode)
    return K


def constr_planar_xz(node, elem, prop, node_prop, perm, m, a, BC):
    t = node_prop[:, 3]
    ncno, neno, nsno = int((t == 1).sum()), int((t == 2).sum()), int((t == 3).sum())
    nmno = ncno + neno
    ndof = 4 * len(node_prop)
    K = kglobal_transv(node, elem, prop, m, a, BC)
    K = perm.T @ K @ perm
    s0, s1 = nmno + 2 * ncno, ndof - nsno
    Kpp = K[s0:s1, s0:s1]
    Kpc = K[s0:s1, nmno : nmno + 2 * ncno]
    # Kpp carries CUFSM's 1e8 membrane penalty and is badly conditioned; symmetric diagonal
    # equilibration keeps the solve accurate (MATLAB's backslash does similar scaling).
    d = 1.0 / np.sqrt(np.abs(np.diag(Kpp)))
    z = spla.solve((Kpp * d[:, None]) * d[None, :], Kpc * d[:, None], assume_a="sym")
    return -(z * d[:, None])


def constr_ys_ym(node, m_node, m_elem, node_prop):
    nsno = int((node_prop[:, 3] == 3).sum())
    nmno = len(m_node)
    Rys = np.zeros((nsno, nmno))
    for r in m_elem:
        if r[3] > 0:
            nod1 = int(m_node[int(r[1]) - 1, 3])
            nod3 = int(m_node[int(r[2]) - 1, 3])
            x1, z1 = node[nod1 - 1, 1], node[nod1 - 1, 2]
            x3, z3 = node[nod3 - 1, 1], node[nod3 - 1, 2]
            bm = math.hypot(x3 - x1, z3 - z1)
            nnew1 = int(node_prop[nod1 - 1, 1])
            nnew3 = int(node_prop[nod3 - 1, 1])
            for j in range(1, int(r[3]) + 1):
                nod2 = int(r[j + 3])
                x2, z2 = node[nod2 - 1, 1], node[nod2 - 1, 2]
                bs = math.hypot(x2 - x1, z2 - z1)
                nnew2 = int(node_prop[nod2 - 1, 1])
                Rys[nnew2 - nmno - 1, nnew1 - 1] = (bm - bs) / bm
                Rys[nnew2 - nmno - 1, nnew3 - 1] = bs / bm
    return Rys


def constr_yd_yg(node, elem, node_prop, Rys, nmno):
    nnode = len(node)
    A = np.zeros((nnode, nnode))
    for e in elem:
        n1, n2 = int(e[1]), int(e[2])
        dA = math.hypot(node[n2 - 1, 1] - node[n1 - 1, 1], node[n2 - 1, 2] - node[n1 - 1, 2]) * e[3]
        a1 = int(node_prop[np.where(node_prop[:, 0] == n1)[0][0], 1]) - 1
        a2 = int(node_prop[np.where(node_prop[:, 0] == n2)[0][0], 1]) - 1
        A[a1, a1] += 2 * dA
        A[a2, a2] += 2 * dA
        A[a1, a2] += dA
        A[a2, a1] += dA
    Rysm = np.zeros((nnode, nmno))
    Rysm[:nmno, :nmno] = np.eye(nmno)
    Rysm[nmno:, :] = Rys
    return Rysm.T @ A @ Rysm


def constr_yu_yd(m_node, m_elem):
    dat = _m_el_dat(m_node, m_elem)
    nmno = len(m_node)
    node_reg = np.ones(nmno)
    for i in range(1, nmno + 1):
        if m_node[i - 1, 4] > 2:
            _, elem2, *_ = _corner_geometry(i, m_node, m_elem, dat)
            for j in range(2, int(m_node[i - 1, 4]) + 1):
                elem3 = abs(int(m_node[i - 1, j + 4]))
                if elem3 != abs(elem2):
                    if m_elem[elem3 - 1, 1] != i:
                        node_reg[int(m_elem[elem3 - 1, 1]) - 1] = 0
                    else:
                        node_reg[int(m_elem[elem3 - 1, 2]) - 1] = 0
    Rud = np.diag(node_reg.copy())
    for i in range(1, nmno + 1):
        if m_node[i - 1, 4] > 2:
            elem1, elem2, mn1, mn2, mn3, r1, sin1, cos1, r2, sin2, cos2, det = _corner_geometry(i, m_node, m_elem, dat)
            r = np.array([[r1, -r1, 0], [0, r2, -r2]])
            cs = np.array([[sin2, -sin1], [-cos2, cos1]])
            csr = cs @ r / det
            for j in range(2, int(m_node[i - 1, 4]) + 1):
                elem3 = int(m_node[i - 1, j + 4])
                if abs(elem3) != abs(elem2):
                    mnode4 = int(m_elem[abs(elem3) - 1, 1]) if m_elem[abs(elem3) - 1, 1] != i else int(m_elem[abs(elem3) - 1, 2])
                    r3, alfa3, sin3, cos3 = dat[abs(elem3) - 1, 1:5]
                    if elem3 < 0:
                        sin3, cos3 = -sin3, -cos3
                    rud = -1 / r3 * (np.array([cos3, sin3]) @ csr)
                    rud[1] += 1
                    Rud[mnode4 - 1, mn1 - 1] = rud[0]
                    Rud[mnode4 - 1, mn2 - 1] = rud[1]
                    Rud[mnode4 - 1, mn3 - 1] = rud[2]
    k = 1
    while k == 1:
        k = 0
        for i in range(nmno):
            if node_reg[i] == 0:
                ind = np.nonzero(Rud[:, i])[0]
                if len(ind):
                    k = 1
                    for jj in ind:
                        Rud[jj, :] = Rud[jj, :] + Rud[i, :] * Rud[jj, i]
                        Rud[jj, i] = 0
    return Rud


def mode_constr(node, elem, prop, node_prop, m_node, m_elem, perm, m, a, BC):
    Rx, Rz = constr_xz_y(m_node, m_elem)
    Rp = constr_planar_xz(node, elem, prop, node_prop, perm, m, a, BC)
    Rys = constr_ys_ym(node, m_node, m_elem, node_prop)
    Ryd = constr_yd_yg(node, elem, node_prop, Rys, len(m_node))
    Rud = constr_yu_yd(m_node, m_elem)
    return Rx, Rz, Rp, Ryd, Rys, Rud


# ---------------------------------------------------------------------------------------------
# Warping-based y DOFs and base vectors
# ---------------------------------------------------------------------------------------------


def y_dofs(node, elem, m_node, nmno, ndm, Ryd, Rud, sect):
    """yDOFs.m. ``sect`` supplies A, cx, cy, phi and the nodal normalised warping ``wn``
    (computed by cfsdsm.properties, equivalent to CUFSM's cutwp_prop2)."""
    th = sect["phi"]
    rot = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    cg = np.array([sect["cx"], sect["cy"]]) @ rot
    wn = np.asarray(sect["wn"])
    dy = np.zeros((nmno, 4))
    for i in range(nmno):
        xz = np.array([m_node[i, 1], m_node[i, 2]]) @ rot
        dy[i] = [1.0, xz[1] - cg[1], xz[0] - cg[0], wn[int(m_node[i, 3]) - 1]]
    keep = [k for k in range(4) if np.any(dy[:, k] != 0)]
    ngm = len(keep)
    dy = dy[:, keep]
    if ndm > 0:
        ch = np.linalg.cholesky(Ryd).T
        junk = spla.null_space((ch @ dy[:, :ngm]).T)
        junk2 = np.linalg.solve(ch, junk)
        jj1 = spla.null_space(junk2.T)
        jj2 = spla.null_space(Rud.T)
        jj3 = np.hstack([jj1, jj2])
        jj4 = spla.null_space(jj3.T)
        junk3 = jj4.T @ Ryd @ jj4
        _, V = np.linalg.eigh((junk3 + junk3.T) / 2)
        dy = np.hstack([dy, (jj4 @ V)[:, :ndm]])
    return dy, ngm


def base_vectors(dy, elem, elprop, a, m, node_prop, nmno, ncno, nsno, ngm, ndm, nlm, Rx, Rz, Rp, Rys, perm):
    km = m * math.pi / a
    nno = len(node_prop)
    ndof = 4 * nno
    neno = nmno - ncno
    g = ngm + ndm
    b = np.zeros((ndof, ndof))
    b[:nmno, :g] = dy[:, :g]
    b[nmno : nmno + ncno, :g] = Rx @ b[:nmno, :g]
    b[nmno + ncno : nmno + 2 * ncno, :g] = Rz @ b[:nmno, :g]
    b[nmno + 2 * ncno : ndof - nsno, :g] = Rp @ b[nmno : nmno + 2 * ncno, :g]
    if nsno > 0:
        b[ndof - nsno :, :g] = Rys @ b[:nmno, :g]
    b[nmno : ndof - nsno, :g] = b[nmno : ndof - nsno, :g] / km
    for i in range(g):
        b[:, i] = b[:, i] / np.linalg.norm(b[:, i])
    b[:, g : g + nlm] = 0
    b[3 * nmno : 4 * nmno, g : g + nmno] = np.eye(nmno)
    if nsno > 0:
        b[4 * nmno + 2 * nsno : 4 * nmno + 3 * nsno, g + nmno : g + nmno + nsno] = np.eye(nsno)
    k = 0
    for i in range(1, nno + 1):
        if node_prop[i - 1, 3] == 2:
            k += 1
            el = [j for j in range(len(elem)) if elem[j, 1] == i or elem[j, 2] == i]
            alfa = elprop[el[0], 2]
            b[nmno + 2 * ncno + k - 1, g + nmno + nsno + k - 1] = -math.sin(alfa)
            b[nmno + 2 * ncno + neno + k - 1, g + nmno + nsno + k - 1] = math.cos(alfa)
    if nsno > 0:
        k = 0
        for i in range(1, nno + 1):
            if node_prop[i - 1, 3] == 3:
                k += 1
                el = [j for j in range(len(elem)) if elem[j, 1] == i or elem[j, 2] == i]
                alfa = elprop[el[0], 2]
                b[4 * nmno + k - 1, g + nmno + nsno + neno + k - 1] = -math.sin(alfa)
                b[4 * nmno + nsno + k - 1, g + nmno + nsno + neno + k - 1] = math.cos(alfa)
    nel = len(elem)
    b[:, g + nlm : g + nlm + 2 * nel] = 0
    for i in range(nel):
        alfa = elprop[i, 2]
        n1, n2 = int(elem[i, 1]), int(elem[i, 2])
        b[(n1 - 1) * 2 + 1, g + nlm + i] = 0.5
        b[(n2 - 1) * 2 + 1, g + nlm + i] = -0.5
        b[(n1 - 1) * 2, g + nlm + nel + i] = -0.5 * math.cos(alfa)
        b[(n2 - 1) * 2, g + nlm + nel + i] = 0.5 * math.cos(alfa)
        b[2 * nno + (n1 - 1) * 2, g + nlm + nel + i] = 0.5 * math.sin(alfa)
        b[2 * nno + (n2 - 1) * 2, g + nlm + nel + i] = -0.5 * math.sin(alfa)
    b[:, : g + nlm] = perm @ b[:, : g + nlm]
    return b


class Basis:
    """Length-independent cFSM data for one section (base_properties + section data)."""

    def __init__(self, node, elem, prop, sect):
        self.node = np.asarray(node, float).copy()
        self.node[:, 7] = 1.0  # base_column: unit stress for axial modes
        self.elem = np.asarray(elem, float)
        self.prop = np.asarray(prop, float)
        self.sect = sect
        (self.elprop, self.m_node, self.m_elem, self.node_prop, self.nmno, self.ncno, self.nsno,
         self.ndm, self.nlm, self.perm) = base_properties(self.node, self.elem)
        self.Rx, self.Rz = constr_xz_y(self.m_node, self.m_elem)
        self.Rys = constr_ys_ym(self.node, self.m_node, self.m_elem, self.node_prop)
        self.Ryd = constr_yd_yg(self.node, self.elem, self.node_prop, self.Rys, self.nmno)
        self.Rud = constr_yu_yd(self.m_node, self.m_elem)
        self.dy, self.ngm = y_dofs(self.node, self.elem, self.m_node, self.nmno, self.ndm, self.Ryd, self.Rud, sect)
        self.ndof_m = 4 * len(self.node)

    @property
    def counts(self):
        return {"G": self.ngm, "D": self.ndm, "L": self.nlm, "O": self.ndof_m - self.ngm - self.ndm - self.nlm}

    def base_column(self, a, BC, m_a, normalise: bool = False):
        nd = self.ndof_m
        tot = len(m_a)
        B = np.zeros((nd * tot, nd * tot))
        for ml, m in enumerate(m_a):
            Rp = constr_planar_xz(self.node, self.elem, self.prop, self.node_prop, self.perm, m, a, BC)
            b = base_vectors(self.dy, self.elem, self.elprop, a, m, self.node_prop, self.nmno, self.ncno,
                             self.nsno, self.ngm, self.ndm, self.nlm, self.Rx, self.Rz, Rp, self.Rys, self.perm)
            if normalise:  # base_update with normal = 1 (vector norm), orth = 1
                b = b / np.linalg.norm(b, axis=0, keepdims=True)
            B[nd * ml : nd * (ml + 1), nd * ml : nd * (ml + 1)] = b
        return B

    def select(self, B, include: str, m_a):
        """mode_select.m for whole classes ("G", "D", "L", "O" or combinations)."""
        nd = self.ndof_m
        c = self.counts
        bounds = {"G": (0, c["G"]), "D": (c["G"], c["G"] + c["D"]),
                  "L": (c["G"] + c["D"], c["G"] + c["D"] + c["L"]), "O": (c["G"] + c["D"] + c["L"], nd)}
        cols = []
        for ml in range(len(m_a)):
            for cls in "GDLO":
                if cls in include:
                    lo, hi = bounds[cls]
                    cols.extend(range(nd * ml + lo, nd * ml + hi))
        return B[:, cols]


def solve(node, elem, prop, lengths, sect, include: str = "", BC: str = "S-S", m_all=None, n_eigs: int = 1,
          basis: Basis | None = None):
    """FSM eigen-solution, conventional (include="") or constrained to the mode classes in
    ``include``. node/elem/prop in CUFSM 1-based layout (node stress in column 8).
    Returns (load_factors (n_len, n_eigs), shapes (n_len, n_eigs, ndof))."""
    node = np.asarray(node, float)
    elem = np.asarray(elem, float)
    nn = len(node)
    # pyCUFSM routines use 0-based node numbers
    node0 = node.copy()
    node0[:, 0] -= 1
    elem0 = elem.copy()
    elem0[:, 0] -= 1
    elem0[:, 1:3] -= 1
    el_props = _A.elem_prop(nodes=node0, elements=elem0)
    if include and basis is None:
        basis = Basis(node, elem, prop, sect)
    lengths = np.asarray(lengths, float)
    m_all = np.ones((len(lengths), 1)) if m_all is None else m_all
    lf_out = np.full((len(lengths), n_eigs), np.nan)
    sh_out = None
    for li, a in enumerate(lengths):
        m_a = np.asarray(m_all[li], float)
        K, Kg = _A.k_kg_global(nodes=node0, elements=elem0, el_props=el_props, props=prop, length=a, B_C=BC, m_a=m_a)
        if include:
            B = basis.base_column(a, BC, m_a)
            R = basis.select(B, include, m_a)
        else:
            R = np.eye(4 * nn * len(m_a))
        Kff = R.T @ K @ R
        Kgff = R.T @ Kg @ R
        lf, modes = spla.eig((Kff + Kff.T) / 2, (Kgff + Kgff.T) / 2)
        ok = (np.real(lf) > 0) & (np.abs(np.imag(lf)) < 1e-5) & np.isfinite(lf)
        lf = np.real(lf[ok])
        modes = np.real(modes[:, ok])
        order = np.argsort(lf)
        lf = lf[order][:n_eigs]
        modes = modes[:, order][:, :n_eigs]
        full = R @ modes
        for j in range(full.shape[1]):
            k = np.argmax(np.abs(full[:, j]))
            full[:, j] = full[:, j] / full[k, j]
        if sh_out is None:
            sh_out = np.zeros((len(lengths), n_eigs, full.shape[0]))
        lf_out[li, : len(lf)] = lf
        sh_out[li, : full.shape[1], :] = full.T
    return lf_out, sh_out


def classify(node, elem, prop, lengths, shapes, sect, BC="S-S", m_all=None, basis: Basis | None = None,
             mode: int = 0):
    """Modal participation [%] (G, D, L, O) of ``shapes[:, mode]`` at each length
    (classify.m + mode_class.m, natural basis, vector norm, L2 norm per class)."""
    basis = basis or Basis(node, elem, prop, sect)
    lengths = np.asarray(lengths, float)
    m_all = np.ones((len(lengths), 1)) if m_all is None else m_all
    nd = basis.ndof_m
    c = basis.counts
    bounds = [0, c["G"], c["G"] + c["D"], c["G"] + c["D"] + c["L"], nd]
    out = np.zeros((len(lengths), 4))
    for li, a in enumerate(lengths):
        m_a = np.asarray(m_all[li], float)
        B = basis.base_column(a, BC, m_a, normalise=True)
        disp = np.asarray(shapes[li, mode, :])
        coeff: list[list[float]] = [[], [], [], []]
        for ml in range(len(m_a)):
            blk = B[nd * ml : nd * (ml + 1), nd * ml : nd * (ml + 1)]
            cc = np.linalg.solve(blk, disp[nd * ml : nd * (ml + 1)])
            for k in range(4):
                coeff[k].extend(cc[bounds[k] : bounds[k + 1]].tolist())
        norms = np.array([np.linalg.norm(x) for x in coeff])
        out[li] = 100 * norms / norms.sum()
    return out
