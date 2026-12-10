"""Finite strip analysis through pyCUFSM: section properties, reference stresses,
signature curves, constrained (cFSM) pure-mode curves, modal participation and
global buckling at a physical member length.

Every number produced here comes from pyCUFSM's solver (a port of CUFSM v5); this module
only prepares inputs and organises outputs. Load factors are relative to the reference
load, which is the first-yield load (P_y, M_y), so a load factor of 0.67 means
M_cr = 0.67 M_y.

Sign convention: positive stress is compression (as in CUFSM).
"""
from __future__ import annotations

import math
import warnings
from dataclasses import dataclass, field

import numpy as np

from .geometry import Section
from . import cfsm as _cf
from .properties import thin_walled_properties

from . import _vendor  # noqa: F401  (puts the pinned, vendored pyCUFSM first on sys.path)

try:  # pyCUFSM prints warnings with print(); keep library output quiet
    import contextlib
    import io

    from pycufsm import fsm as _pfsm
    PYCUFSM_AVAILABLE = True
except Exception as exc:  # pragma: no cover
    PYCUFSM_AVAILABLE = False
    _IMPORT_ERROR = exc


def _quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return fn(*a, **k)


def pycufsm_version() -> str:
    try:
        from pycufsm._version import __version__

        return __version__
    except Exception:  # pragma: no cover
        return "unknown"


# ---------------------------------------------------------------------------------------------
# Material and loads
# ---------------------------------------------------------------------------------------------


@dataclass
class Material:
    E: float = 203000.0  # MPa (AISI uses 203 GPa / 29,500 ksi; EN 1993 uses 210 GPa)
    nu: float = 0.3
    fy: float = 350.0  # MPa
    fu: float | None = None
    density: float = 7850.0  # kg/m3
    name: str = "steel"

    @property
    def G(self) -> float:
        return self.E / (2 * (1 + self.nu))

    def to_dict(self) -> dict:
        return {"E": self.E, "nu": self.nu, "fy": self.fy, "fu": self.fu, "density": self.density, "name": self.name}


LOAD_TYPES = {
    "P": "Axial compression",
    "Mxx": "Bending about the x axis (major axis for C and Z; top fibre in compression for +)",
    "Myy": "Bending about the y axis (minor axis; + compresses the side with larger x)",
}


@dataclass
class Load:
    """Reference loading. ``type``: P, Mxx or Myy. ``restrained``: bending about the
    geometric axis with the perpendicular deflection restrained (stress = M y / I),
    the usual assumption for laterally supported Z purlins; otherwise unrestrained
    (biaxial) bending. ``sign``: +1 or -1 flips the bending direction."""

    type: str = "P"
    restrained: bool = True
    sign: int = 1

    def to_dict(self) -> dict:
        return {"type": self.type, "restrained": self.restrained, "sign": self.sign}


# ---------------------------------------------------------------------------------------------
# Section properties
# ---------------------------------------------------------------------------------------------


def section_properties(sec: Section) -> dict:
    """Gross thin-walled properties (centreline model) from ``cfsdsm.properties``.

    Keys follow CUFSM: A, cx, cy, Ixx, Iyy, Ixy, phi (rad), I11, I22, J, x0, y0 (shear centre),
    Cw, wn (nodal normalised warping). Derived: xo, yo (shear centre from centroid), ro, rx,
    ry, r1, r2 and elastic moduli to the extreme fibres.
    """
    out = thin_walled_properties(sec)
    A = out["A"]
    x, y = sec.nodes[:, 0], sec.nodes[:, 1]
    out["rx"] = math.sqrt(out["Ixx"] / A)
    out["ry"] = math.sqrt(out["Iyy"] / A)
    out["r1"] = math.sqrt(out["I11"] / A)
    out["r2"] = math.sqrt(out["I22"] / A)
    if out.get("x0") is not None:
        out["ro"] = math.sqrt(out["rx"] ** 2 + out["ry"] ** 2 + out["xo"] ** 2 + out["yo"] ** 2)
    out["Sx_top"] = out["Ixx"] / max(y.max() - out["cy"], 1e-12)
    out["Sx_bot"] = out["Ixx"] / max(out["cy"] - y.min(), 1e-12)
    out["Sy_right"] = out["Iyy"] / max(x.max() - out["cx"], 1e-12)
    out["Sy_left"] = out["Iyy"] / max(out["cx"] - x.min(), 1e-12)
    out["phi_deg"] = math.degrees(out["phi"])
    return out


def public_properties(props: dict) -> dict:
    """JSON-friendly copy (drops the nodal warping array)."""
    return {k: v for k, v in props.items() if k != "wn"}


def _is_single_branch(sec: Section) -> bool:
    deg = np.bincount(sec.elements[:, :2].astype(int).ravel(), minlength=len(sec.nodes))
    return bool(np.all(deg <= 2)) and int((deg == 1).sum()) == 2


# ---------------------------------------------------------------------------------------------
# Reference stresses
# ---------------------------------------------------------------------------------------------


def unit_stress(sec: Section, props: dict, load: Load) -> np.ndarray:
    """Nodal stress (compression +) for a unit load of the given type."""
    x = sec.nodes[:, 0] - props["cx"]
    y = sec.nodes[:, 1] - props["cy"]
    if load.type == "P":
        return np.full(len(x), 1.0 / props["A"])
    Mxx = load.sign if load.type == "Mxx" else 0.0
    Myy = load.sign if load.type == "Myy" else 0.0
    Ixx, Iyy, Ixy = props["Ixx"], props["Iyy"], props["Ixy"]
    if load.restrained:
        # bending about the geometric axis, deflection in the other direction restrained
        # +Mxx compresses y > cy ; +Myy compresses x > cx
        return Mxx * y / Ixx + Myy * x / Iyy
    det = Ixx * Iyy - Ixy**2
    # unrestrained (biaxial) bending, same sign convention as CUFSM stress_gen
    return -((Myy * Ixx + Mxx * Ixy) * x - (Myy * Ixy + Mxx * Iyy) * y) / det


def yield_reference(sec: Section, props: dict, load: Load, fy: float) -> tuple[float, np.ndarray]:
    """First-yield load for ``load`` (P_y or M_y) and the nodal stresses at that load.

    M_y is the moment at which the extreme fibre (tension or compression) reaches f_y,
    i.e. S_f F_y with S_f the elastic modulus to the extreme fibre, as used by DSM.
    """
    s = unit_stress(sec, props, load)
    smax = float(np.max(np.abs(s)))
    if smax <= 0:
        raise ValueError("Reference load produces no stress.")
    ref = fy / smax
    return ref, s * ref


# ---------------------------------------------------------------------------------------------
# Solver input assembly
# ---------------------------------------------------------------------------------------------


def solver_arrays(sec: Section, mat: Material, stress: np.ndarray):
    n = len(sec.nodes)
    nodes = np.zeros((n, 8))
    nodes[:, 0] = np.arange(n)
    nodes[:, 1] = sec.nodes[:, 0]
    nodes[:, 2] = sec.nodes[:, 1]
    nodes[:, 3:7] = 1
    nodes[:, 7] = stress
    m = len(sec.elements)
    els = np.zeros((m, 5))
    els[:, 0] = np.arange(m)
    els[:, 1:3] = sec.elements[:, :2]
    els[:, 3] = sec.elements[:, 2]
    els[:, 4] = 100
    G = mat.E / (2 * (1 + mat.nu))
    props = np.array([[100, mat.E, mat.E, mat.nu, mat.nu, G]], float)
    return props, nodes, els


def _sect_props_for_pycufsm(props: dict) -> dict:
    keys = ["A", "cx", "cy", "Ixx", "Iyy", "Ixy", "phi", "I11", "I22", "J", "x0", "y0", "Cw"]
    sp = {k: props[k] for k in keys if k in props}
    sp["B1"], sp["B2"] = 0.0, 0.0
    sp["wn"] = np.asarray(props["wn"]) if props.get("wn") is not None else np.array([])
    return sp


def cufsm_layout(nodes: np.ndarray, els: np.ndarray):
    """pyCUFSM (0-based) arrays -> CUFSM 1-based layout used by cfsdsm.cfsm."""
    n1 = nodes.copy()
    n1[:, 0] += 1
    e1 = els.copy()
    e1[:, 0] += 1
    e1[:, 1:3] += 1
    return n1, e1


def gbt_con_off() -> dict:
    return {"glob": [0], "dist": [0], "local": [0], "other": [0], "o_space": 1, "couple": 1, "orth": 1, "norm": 0}


def _strip(props, nodes, els, lengths, sp, gbt, B_C="S-S", m_all=None, n_eigs=10):
    lengths = np.asarray(lengths, float)
    if m_all is None:
        m_all = np.ones((len(lengths), 1))
    return _quiet(
        _pfsm.strip,
        props=props,
        nodes=nodes,
        elements=els,
        lengths=lengths,
        springs=np.array([]),
        constraints=np.array([]),
        GBT_con=gbt,
        B_C=B_C,
        m_all=m_all,
        n_eigs=n_eigs,
        sect_props=sp,
    )


# ---------------------------------------------------------------------------------------------
# Signature curve and modes
# ---------------------------------------------------------------------------------------------


def sharp_companion(sec: Section) -> Section:
    """Same centreline with sharp corners (same flat meshing), or ``sec`` itself if it has no
    bends or no parametric polyline."""
    if sec.polyline is None or "bend" not in sec.tags:
        return sec
    from .geometry import Mesh, fillet_polyline

    fs = sec.params.get("_mesh", {}).get("flat_size", 10.0) if isinstance(sec.params, dict) else 10.0
    mf = sec.params.get("_mesh", {}).get("min_flat", 2) if isinstance(sec.params, dict) else 2
    nodes, tags = fillet_polyline(sec.polyline, 0.0, Mesh(flat_size=fs, min_flat=mf, arc=0))
    els = np.array([[k, k + 1, sec.t] for k in range(len(nodes) - 1)], float)
    return Section(nodes=nodes, elements=els, name=sec.name + " (sharp)", family=sec.family,
                   params=sec.params, polyline=sec.polyline, tags=tags)


def default_lengths(sec: Section, n: int = 60, lmin: float | None = None, lmax: float | None = None) -> np.ndarray:
    """Log-spaced half-wavelengths from about half the smallest flat to ~ 60 x the depth."""
    span = float(np.ptp(sec.nodes, axis=0).max())
    lmin = lmin or max(span / 40.0, 2.0 * sec.t)
    lmax = lmax or max(span * 60.0, 3000.0)
    return np.logspace(math.log10(lmin), math.log10(lmax), n)


@dataclass
class SignatureResult:
    lengths: np.ndarray
    load_factor: np.ndarray  # first mode
    curves: np.ndarray  # (n_len, n_modes)
    shapes: np.ndarray  # (n_len, n_modes, 4n)
    ref_load: float
    stress: np.ndarray
    load: Load
    pure: dict = field(default_factory=dict)  # "L"/"D"/"G" -> load factor arrays
    participation: np.ndarray | None = None  # (n_len, 4) G D L O [%] of mode 1
    cfsm_model: str = "analysed section"

    def to_dict(self, shapes: bool = False) -> dict:
        d = {
            "lengths": self.lengths.tolist(),
            "load_factor": self.load_factor.tolist(),
            "curves": self.curves.tolist(),
            "ref_load": self.ref_load,
            "stress": self.stress.tolist(),
            "load": self.load.to_dict(),
            "pure": {k: v.tolist() for k, v in self.pure.items()},
            "participation": None if self.participation is None else self.participation.tolist(),
            "cfsm_model": self.cfsm_model,
        }
        if shapes:
            d["shapes"] = self.shapes[:, :1, :].tolist()  # first mode at each length
        return d


def signature_curve(
    sec: Section,
    mat: Material,
    load: Load,
    lengths=None,
    n_eigs: int = 3,
    pure_modes: str = "LDG",
    classify: bool = True,
    props: dict | None = None,
    progress=None,
) -> SignatureResult:
    """Conventional FSM signature curve (S-S, one half-wave per length), optional cFSM
    pure-mode curves and modal participation of the first mode."""
    props = props or section_properties(sec)
    lengths = default_lengths(sec) if lengths is None else np.asarray(lengths, float)
    ref, stress = yield_reference(sec, props, load, mat.fy)
    pprops, nodes, els = solver_arrays(sec, mat, stress)
    sp = _sect_props_for_pycufsm(props)
    if progress:
        progress("Conventional FSM signature curve", 0.05)
    sig, curve, shapes = _strip(pprops, nodes, els, lengths, sp, gbt_con_off(), n_eigs=n_eigs)
    res = SignatureResult(lengths, np.asarray(sig), np.asarray(curve), np.asarray(shapes), ref, stress, load)
    # cFSM (pure-mode curves and modal participation) runs on the sharp-corner companion
    # model when the section has rounded corners: with rounded corners every arc node becomes
    # a cFSM "main node" and the distortional space absorbs local plate deformation, so
    # classification is unreliable (Li and Schafer; checked in python/validation).
    csec = sharp_companion(sec)
    res.cfsm_model = "sharp-corner companion" if csec is not sec else "analysed section"
    if pure_modes or classify:
        cprops = props if csec is sec else section_properties(csec)
        _, cstress = yield_reference(csec, cprops, load, mat.fy)
        cp, cn, ce = solver_arrays(csec, mat, cstress)
        n1, e1 = cufsm_layout(cn, ce)
        basis = _cf.Basis(n1, e1, cp, cprops)
        k = 0
        for cls in pure_modes:
            k += 1
            if progress:
                progress(f"cFSM pure {cls} curve", 0.05 + 0.6 * k / max(1, len(pure_modes)))
            lf, _ = _cf.solve(n1, e1, cp, lengths, cprops, include=cls, basis=basis)
            res.pure[cls] = lf[:, 0]
        if classify:
            if progress:
                progress("Modal participation", 0.8)
            if csec is sec:
                cshapes = res.shapes
            else:
                _, cshapes = _cf.solve(n1, e1, cp, lengths, cprops, include="", basis=basis)
            res.participation = _cf.classify(n1, e1, cp, lengths, cshapes, cprops, basis=basis)
    if progress:
        progress("Done", 1.0)
    return res


def participation(sec, mat, stress, lengths, shapes, props=None, mode: int = 0, B_C="S-S", m_all=None) -> np.ndarray:
    """cFSM modal participation [%] (G, D, L, O) of the selected mode at each length
    (cfsdsm.cfsm port of CUFSM v5: natural basis, vector norm)."""
    props = props or section_properties(sec)
    pprops, nodes, els = solver_arrays(sec, mat, stress)
    n1, e1 = cufsm_layout(nodes, els)
    return _cf.classify(n1, e1, pprops, lengths, shapes, props, BC=B_C, m_all=m_all, mode=mode)


# ---------------------------------------------------------------------------------------------
# Critical point identification
# ---------------------------------------------------------------------------------------------


def _local_minima(x: np.ndarray, y: np.ndarray) -> list[int]:
    idx = []
    for i in range(1, len(y) - 1):
        if y[i] < y[i - 1] and y[i] <= y[i + 1]:
            idx.append(i)
    return idx


def _refine_min(x, y, i):
    """Parabolic refinement of a minimum in log(x)."""
    if i <= 0 or i >= len(y) - 1:
        return float(x[i]), float(y[i])
    lx = np.log(x[i - 1 : i + 2])
    yy = y[i - 1 : i + 2]
    A = np.vstack([lx**2, lx, np.ones(3)]).T
    try:
        a, b, c = np.linalg.solve(A, yy)
    except np.linalg.LinAlgError:
        return float(x[i]), float(y[i])
    if a <= 0:
        return float(x[i]), float(y[i])
    lmin = -b / (2 * a)
    if not (lx[0] <= lmin <= lx[2]):
        return float(x[i]), float(y[i])
    return float(math.exp(lmin)), float(c - b * b / (4 * a))


def identify_critical(res: SignatureResult) -> dict:
    """Identify local and distortional critical points.

    Method (documented in docs/decisions.md):
    1. Find minima of the conventional FSM signature curve.
    2. Classify each minimum by the cFSM participation of its mode (largest of L and D),
       when participation is available.
    3. If a mode has no conventional minimum (indistinct minima), fall back to the minimum
       of its cFSM pure-mode curve and flag it. Pure-mode values are reported alongside.
    """
    x, y = res.lengths, res.load_factor
    mins = _local_minima(x, y)
    found = {"minima": [], "L": None, "D": None, "warnings": []}
    for i in mins:
        Lr, yr = _refine_min(x, y, i)
        entry = {"index": i, "length": Lr, "load_factor": yr, "length_grid": float(x[i]), "lf_grid": float(y[i])}
        if res.participation is not None:
            g, d, l, o = res.participation[i]
            entry["participation"] = {"G": float(g), "D": float(d), "L": float(l), "O": float(o)}
            entry["class"] = max((("L", l), ("D", d), ("G", g)), key=lambda t: t[1])[0]
        found["minima"].append(entry)
    # assign
    for cls in ("L", "D"):
        cands = [m for m in found["minima"] if m.get("class") == cls]
        if not cands and res.participation is None:
            # without participation: shortest minimum = L, next = D (classic heuristic)
            order = sorted(found["minima"], key=lambda m: m["length"])
            k = 0 if cls == "L" else 1
            if len(order) > k:
                cands = [order[k]]
                found["warnings"].append(f"{cls}: assigned by position (no modal participation available).")
        if cands:
            best = min(cands, key=lambda m: m["load_factor"])
            found[cls] = {**best, "source": "conventional FSM minimum"}
    for cls in ("L", "D"):
        if cls in res.pure:
            py = res.pure[cls]
            j = int(np.argmin(py))
            Lp, yp = _refine_min(x, py, j) if 0 < j < len(py) - 1 else (float(x[j]), float(py[j]))
            found[f"{cls}_pure"] = {"length": Lp, "load_factor": yp}
            if found[cls] is None:
                # conventional curve has no distinct minimum for this mode: take the conventional
                # curve value at the pure-mode critical length (CUFSM/DSM guidance)
                yc = float(np.interp(math.log(Lp), np.log(x), y))
                found[cls] = {"length": Lp, "load_factor": yc, "source": "conventional FSM at cFSM pure-mode critical length"}
                found["warnings"].append(
                    f"No distinct conventional {'local' if cls == 'L' else 'distortional'} minimum; "
                    f"used the conventional curve at the cFSM pure-mode critical half-wavelength ({Lp:.1f})."
                )
            elif j == 0 or j == len(py) - 1:
                found["warnings"].append(f"cFSM pure {cls} minimum is at the end of the length range; extend the range.")
    return found


# ---------------------------------------------------------------------------------------------
# Global buckling at the member length
# ---------------------------------------------------------------------------------------------

BOUNDARY_CONDITIONS = {
    "S-S": "Simply supported (pinned, warping free) both ends",
    "C-C": "Clamped (fixed, warping restrained) both ends",
    "S-C": "Simply supported one end, clamped the other",
    "C-F": "Clamped one end, free the other (cantilever)",
    "C-G": "Clamped one end, guided the other",
}


def global_at_length(sec: Section, mat: Material, load: Load, length: float, B_C: str = "S-S",
                     n_terms: int = 10, props: dict | None = None) -> dict:
    """Elastic buckling at the physical member length.

    Conventional FSM with the chosen end conditions (S-S: one half-wave, m = 1; other end
    conditions: pyCUFSM's general boundary condition solution with m = 1..n_terms). The first
    mode is classified with cFSM; it is reported as global only if global participation
    dominates. The pure-G cFSM value is reported for information: for bending it is known to
    sit above the conventional value (about 8 % for the CUFSM benchmark sections), so it is
    not used for design values (docs/decisions.md).
    """
    props = props or section_properties(sec)
    ref, stress = yield_reference(sec, props, load, mat.fy)
    pprops, nodes, els = solver_arrays(sec, mat, stress)
    sp = _sect_props_for_pycufsm(props)
    m_all = np.ones((1, 1)) if B_C == "S-S" else np.array([np.arange(1, n_terms + 1)], float)
    n_modes = 6
    _, curve, _ = _strip(pprops, nodes, els, [length], sp, gbt_con_off(), B_C=B_C, m_all=m_all, n_eigs=n_modes)
    curve = np.asarray(curve)[0]
    # Classification on the sharp-corner companion (rounded-corner cFSM classification is
    # unreliable; see docs/decisions.md). Mode k of the rounded model is matched to mode k of
    # the sharp model; the match is reported so that a mismatch is visible.
    sh = sharp_companion(sec)
    sprops = props if sh is sec else section_properties(sh)
    sref, sstress = yield_reference(sh, sprops, load, mat.fy)
    spp, snodes, sels = solver_arrays(sh, mat, sstress)
    _, scurve, sshapes = _strip(spp, snodes, sels, [length], _sect_props_for_pycufsm(sprops), gbt_con_off(),
                                B_C=B_C, m_all=m_all, n_eigs=n_modes)
    scurve = np.asarray(scurve)[0]
    n1, e1 = cufsm_layout(snodes, sels)
    basis = _cf.Basis(n1, e1, spp, sprops)
    sshapes = np.asarray(sshapes)
    parts = [_cf.classify(n1, e1, spp, [length], sshapes[:, k:k + 1, :], sprops, BC=B_C, m_all=m_all,
                          basis=basis)[0] for k in range(min(n_modes, len(scurve)))]
    gi = next((k for k, pp in enumerate(parts) if pp[0] >= max(pp[1], pp[2]) and scurve[k] > 0), None)
    lfG, _ = _cf.solve(n1, e1, spp, [length], sprops, include="G", BC=B_C, m_all=m_all, basis=basis)
    lf = None if gi is None or gi >= len(curve) else float(curve[gi])
    return {
        "length": float(length),
        "B_C": B_C,
        "m_terms": m_all.ravel().tolist(),
        "load_factor_first_mode": float(curve[0]),
        "first_mode_participation": parts[0].tolist(),
        "load_factor_global": lf,
        "global_mode_index": gi,
        "global_mode_participation": None if gi is None else parts[gi].tolist(),
        "load_factor_global_sharp": None if gi is None else float(scurve[gi]) * sref / ref,
        "load_factor_pure_G_sharp": float(lfG[0, 0]) * sref / ref,
        "classified_on": "sharp-corner companion" if sh is not sec else "model as given",
        "ref_load": ref,
        "critical_global": None if lf is None else lf * ref,
    }


def mode_shape(res: SignatureResult, index: int, sec: Section, mode: int = 0) -> dict:
    """In-plane (u, w) and longitudinal (v) nodal displacements for one point on the curve,
    normalised to max |d| = 1. CUFSM DOF order per term: [u1 v1 ... un vn, w1 th1 ... wn thn]."""
    n = len(sec.nodes)
    d = np.asarray(res.shapes[index, mode, :]).ravel()
    u = d[0 : 2 * n : 2]
    v = d[1 : 2 * n : 2]
    w = d[2 * n : 4 * n : 2]
    th = d[2 * n + 1 : 4 * n : 2]
    scale = max(np.max(np.abs(np.r_[u, w])), 1e-30)
    return {
        "length": float(res.lengths[index]),
        "load_factor": float(res.curves[index, mode]),
        "u": (u / scale).tolist(),
        "w": (w / scale).tolist(),
        "v": (v / scale).tolist(),
        "theta": th.tolist(),
        "participation": None if res.participation is None else res.participation[index].tolist(),
    }
