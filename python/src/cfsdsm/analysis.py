"""One-call pipeline used by the GUI, the CLI and future optimisation loops:

geometry -> checks -> section properties -> FSM signature curves (+ cFSM) -> critical
points -> global buckling at the member length -> DSM (AISI S100-16).

``analyse(spec)`` takes and returns plain JSON-compatible dictionaries, so the same call
works in CPython, in Pyodide (browser) and from other tools. The returned ``input`` echo
plus ``versions`` is enough to reproduce a run.
"""
from __future__ import annotations

import math
import time

import numpy as np

from . import __version__, dsm, fsm, geometry, global_buckling, manufacturing

DEFAULT_SPEC = {
    "section": {
        "family": "lipped_c",
        "params": {"H": 200.0, "B": 65.0, "D": 18.0, "lip_angle": 0.0},
        "t": 1.5,
        "r": 3.0,
        "out_to_out": False,
        "mesh": {"flat_size": 10.0, "min_flat": 2, "arc": 4},
    },
    "material": {"E": 203000.0, "nu": 0.3, "fy": 350.0, "density": 7850.0, "name": "S350GD (fy 350 MPa)"},
    "analysis": {"lmin": None, "lmax": None, "n_lengths": 50, "n_eigs": 3, "pure_modes": "LDG", "classify": True},
    "member": {
        "length": 3000.0,
        "bc": "S-S",
        "K": {"x": 1.0, "y": 1.0, "t": 1.0},
        "Cb": 1.0,
        "braced": False,
        "global_source": "fsm",
        "distortional_brace": None,
    },
    "actions": ["P", "Mxx"],
    "bending": {"restrained": True, "sign": 1},
    "dsm": {"edition": "S100-16"},
}

K_FROM_BC = {"S-S": 1.0, "C-C": 0.5, "S-C": 0.7, "C-F": 2.0, "C-G": 1.0}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def build_section(s: dict) -> geometry.Section:
    mesh = geometry.Mesh(**s.get("mesh", {}))
    if s.get("family", "custom") == "custom":
        c = s["custom"]
        sec = geometry.custom(c["nodes"], c["elements"], t=s.get("t"), name=c.get("name", "custom"))
        if c.get("max_element"):
            sec = geometry.refine_custom(sec, float(c["max_element"]))
        return sec
    return geometry.build(s["family"], s.get("params", {}), t=float(s["t"]), r=float(s.get("r", 0.0)), mesh=mesh,
                          out_to_out=bool(s.get("out_to_out", False)), name=s.get("name"))


def _clean(x):
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, np.ndarray):
        return _clean(x.tolist())
    if isinstance(x, (np.floating, float)):
        v = float(x)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(x, np.integer):
        return int(x)
    return x


def section_only(spec: dict) -> dict:
    """Geometry, checks, properties and manufacturing screen only (fast, for live preview)."""
    spec = _merge(DEFAULT_SPEC, spec)
    out = {"input": spec}
    try:
        sec = build_section(spec["section"])
    except geometry.GeometryError as e:
        return _clean({**out, "ok": False, "error": str(e)})
    findings = geometry.check(sec)
    props = fsm.section_properties(sec) if not any(f["level"] == "error" for f in findings) else None
    mat = fsm.Material(**{k: v for k, v in spec["material"].items() if k in ("E", "nu", "fy", "fu", "density", "name")})
    res = {
        "ok": not any(f["level"] == "error" for f in findings),
        "section": sec.to_dict(),
        "checks": findings,
        "properties": None if props is None else fsm.public_properties(props),
        "mass_per_m": sec.mass_per_m(mat.density),
        "developed_width": sec.developed_width(),
        "bends": geometry.bend_count(sec),
        "bend_angles": geometry.bend_angles(sec),
        "manufacturing": manufacturing.screen(sec, spec.get("manufacturing")),
    }
    if props is not None:
        for lt in ("P", "Mxx", "Myy"):
            try:
                ref, _ = fsm.yield_reference(sec, props, fsm.Load(lt, spec["bending"]["restrained"]), mat.fy)
                res.setdefault("yield", {})[lt] = ref
            except ValueError:
                pass
    return _clean({**out, **res})


def analyse(spec: dict, progress=None) -> dict:
    t0 = time.time()
    spec = _merge(DEFAULT_SPEC, spec)
    base = section_only(spec)
    if not base.get("ok"):
        return base
    sec = build_section(spec["section"])
    props = fsm.section_properties(sec)
    m = spec["material"]
    mat = fsm.Material(E=m["E"], nu=m["nu"], fy=m["fy"], fu=m.get("fu"), density=m.get("density", 7850.0),
                       name=m.get("name", "steel"))
    a = spec["analysis"]
    lengths = fsm.default_lengths(sec, n=int(a["n_lengths"]), lmin=a.get("lmin"), lmax=a.get("lmax"))
    mem = spec["member"]
    out = dict(base)
    out["actions"] = {}
    actions = list(spec["actions"])
    nact = max(1, len(actions))
    for ai, act in enumerate(actions):
        load = fsm.Load(act, restrained=bool(spec["bending"]["restrained"]), sign=int(spec["bending"]["sign"]))

        def prog(msg, frac, _ai=ai, _act=act):
            if progress:
                progress(f"{_act}: {msg}", (_ai + frac * 0.85) / nact)

        sig = fsm.signature_curve(sec, mat, load, lengths=lengths, n_eigs=int(a["n_eigs"]),
                                  pure_modes=a.get("pure_modes", "LDG"), classify=bool(a.get("classify", True)),
                                  props=props, progress=prog)
        crit = fsm.identify_critical(sig)
        if progress:
            progress(f"{act}: global buckling at member length", (ai + 0.9) / nact)
        glob = global_member(sec, props, mat, load, mem)
        res_act = {
            "signature": sig.to_dict(shapes=True),
            "critical": crit,
            "global": glob,
            "ref_load": sig.ref_load,
        }
        res_act["dsm"] = run_dsm(act, sig.ref_load, crit, glob, mem, spec["dsm"].get("edition", "S100-16"),
                                 curve=(sig.lengths, sig.load_factor))
        out["actions"][act] = res_act
    out["versions"] = {"cfsdsm": __version__, "pycufsm": fsm.pycufsm_version(), "numpy": np.__version__}
    out["runtime_s"] = time.time() - t0
    if progress:
        progress("Done", 1.0)
    return _clean(out)


def global_member(sec, props, mat, load, mem) -> dict:
    """Elastic global buckling for the member length and end conditions: FSM and closed form."""
    L = float(mem["length"])
    bc = mem.get("bc", "S-S")
    res = {"length": L, "bc": bc, "fsm": None, "analytical": None, "source": mem.get("global_source", "fsm")}
    try:
        res["fsm"] = fsm.global_at_length(sec, mat, load, L, B_C=bc, props=props)
    except Exception as e:  # pragma: no cover
        res["fsm_error"] = str(e)
    K = mem.get("K") or {}
    kdef = K_FROM_BC.get(bc, 1.0)
    Kx, Ky, Kt = float(K.get("x", kdef)), float(K.get("y", kdef)), float(K.get("t", kdef))
    ref = res["fsm"]["ref_load"] if res["fsm"] else fsm.yield_reference(sec, props, load, mat.fy)[0]
    if load.type == "P":
        c = global_buckling.column_fcre(props, mat.E, mat.G, L, L, L, Kx, Ky, Kt)
        c["Pcre"] = c["Fcre"] * props["A"]
        c["load_factor"] = c["Pcre"] / ref
        c["K"] = {"x": Kx, "y": Ky, "t": Kt}
        res["analytical"] = c
    elif load.type == "Mxx":
        Sf = ref / mat.fy
        b = global_buckling.beam_fcre(props, mat.E, mat.G, Sf, L, L, Ky, Kt, float(mem.get("Cb", 1.0)),
                                      family=sec.family, depth=float(np.ptp(sec.nodes[:, 1])),
                                      Iyc=global_buckling.iyc_about_web_axis(sec, props))
        if b.get("Fcre"):
            b["Mcre"] = b["Fcre"] * Sf
            b["load_factor"] = b["Mcre"] / ref
        b["K"] = {"y": Ky, "t": Kt}
        res["analytical"] = b
    # Cb applies to the FSM uniform-moment solution
    if res["fsm"] and load.type != "P" and res["fsm"].get("load_factor_global"):
        res["fsm"]["load_factor_global_Cb"] = res["fsm"]["load_factor_global"] * float(mem.get("Cb", 1.0))
    return res


def distortional_at_brace(crit_D: dict | None, Lm, curve) -> dict | None:
    """Distortional critical point read at the brace spacing ``Lm``.

    AISI S100-16 Appendix 2 (2.3.3.3, symbol L_m): where discrete restraints that restrict
    distortional buckling are closer than the free distortional half-wavelength
    (L_m < L_crd), the distortional critical value may be taken from the conventional
    signature curve at L_m. Returns None when no brace is given or L_m >= L_crd.
    """
    if not Lm or crit_D is None or curve is None:
        return None
    Lm = float(Lm)
    if Lm <= 0 or Lm >= float(crit_D["length"]):
        return None
    x, y = (np.asarray(v, float) for v in curve)
    if Lm < x[0] or Lm > x[-1]:
        return None
    lf = float(np.interp(math.log(Lm), np.log(x), y))
    return {"length": Lm, "load_factor": lf, "free_length": float(crit_D["length"]),
            "free_load_factor": float(crit_D["load_factor"]), "source": "conventional FSM at brace spacing L_m"}


def run_dsm(act, ref, crit, glob, mem, edition, curve=None) -> dict:
    if act not in ("P", "Mxx", "Myy"):
        return {"error": "DSM not available for this action."}
    notes = []
    L = crit.get("L")
    D = crit.get("D")
    if L is None:
        return {"error": "No local critical point identified; extend the half-wavelength range."}
    lcrl = L["load_factor"] * ref
    braceD = distortional_at_brace(D, mem.get("distortional_brace"), curve) if act != "P" else None
    if braceD is not None:
        notes.append(f"Distortional critical value read at the brace spacing L_m = {braceD['length']:.0f} mm, shorter than "
                     f"the free half-wavelength L_crd = {braceD['free_length']:.0f} mm (AISI S100-16 App. 2, 2.3.3.3).")
        D = braceD
    elif mem.get("distortional_brace") and D is not None and act != "P":
        notes.append(f"Brace spacing L_m = {float(mem['distortional_brace']):.0f} mm is not shorter than L_crd = "
                     f"{D['length']:.0f} mm: free distortional minimum used.")
    lcrd = D["load_factor"] * ref if D else None
    if D is None:
        notes.append("No distortional critical point found: distortional check omitted.")
    # global
    braced = bool(mem.get("braced")) and act != "P"
    src = mem.get("global_source", "fsm")
    lcre = None
    if braced:
        lcre = math.inf
        notes.append("Member treated as fully braced against lateral-torsional buckling (Mcre = ∞).")
    else:
        if src == "fsm" and glob.get("fsm") and glob["fsm"].get("load_factor_global"):
            lf = glob["fsm"].get("load_factor_global_Cb", glob["fsm"]["load_factor_global"])
            lcre = lf * ref
            notes.append(f"Global critical value from conventional FSM at the member length ({glob['bc']}), "
                         f"first predominantly global mode" + (", × Cb" if act != "P" else "") + ".")
        an = glob.get("analytical") or {}
        if lcre is None and an.get("load_factor"):
            lcre = an["load_factor"] * ref
            notes.append(f"Global critical value from closed form: {an.get('equation')}.")
        if lcre is None:
            return {"error": "No global critical value available (FSM found no global mode; closed form not applicable)."}
    try:
        if act == "P":
            r = dsm.compression(ref, lcrl, lcrd, lcre, edition=edition)
        else:
            r = dsm.flexure(ref, lcrl, lcrd, lcre, edition="S100-16")
    except ValueError as e:
        return {"error": str(e)}
    d = r.to_dict()
    d["notes"] = notes + list(crit.get("warnings", []))
    d["critical_half_wavelengths"] = {"local": L["length"], "distortional": D["length"] if D else None}
    if braceD is not None:
        d["distortional_brace"] = braceD
    return d
