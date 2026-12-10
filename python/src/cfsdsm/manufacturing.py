"""Manufacturing constraint screen for roll-formed sections.

Every rule carries a ``basis`` that says where its limit comes from:

* ``standard``      a limit taken from a design standard (the clause is named in ``source``);
* ``manufacturer``  a limit confirmed by a manufacturer (``confirmed`` must be true);
* ``assumption``    a placeholder chosen for screening only. It is NOT a verified limit.

All default rules below are ``assumption`` with ``confirmed: false``. They mirror the
placeholder rule file in the cfsopt research code. Replace them with confirmed values
(pass a ``rules`` dictionary) before using the screen for any decision.

The screen never changes the structural result; it only reports findings.
"""
from __future__ import annotations

import copy
import math

import numpy as np

from .geometry import Section, bend_angles, bend_count

DEFAULT_RULES: dict = {
    "coil_width": {
        "label": "Developed (coil) width",
        "mode": "max",  # "max" or "exact"
        "max_mm": 450.0,
        "widths_mm": [300.0, 350.0, 400.0, 450.0],
        "tolerance_mm": 2.0,
        "k_factor": 0.5,
        "basis": "assumption",
        "source": "Placeholder (cfsopt manufacturing_rules.json)",
        "confirmed": False,
    },
    "thickness": {
        "label": "Stock thickness",
        "values_mm": [1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2.0, 2.3, 2.5, 3.0],
        "tolerance_mm": 0.005,
        "basis": "assumption",
        "source": "Placeholder gauge list",
        "confirmed": False,
    },
    "min_inside_radius": {
        "label": "Minimum inside bend radius / t",
        "over_t": 1.0,
        "basis": "assumption",
        "source": "Placeholder",
        "confirmed": False,
    },
    "bend_angle": {
        "label": "Bend angle range",
        "min_deg": 0.0,
        "max_deg": 135.0,
        "basis": "assumption",
        "source": "Placeholder (very tight folds need special tooling)",
        "confirmed": False,
    },
    "max_bends": {
        "label": "Number of bends",
        "value": 12,
        "basis": "assumption",
        "source": "Placeholder (roll stations)",
        "confirmed": False,
    },
    "min_flat": {
        "label": "Minimum flat between bends",
        "absolute_mm": 4.0,
        "over_t": 2.0,
        "basis": "assumption",
        "source": "Placeholder",
        "confirmed": False,
    },
    "min_lip": {
        "label": "Minimum lip length",
        "value_mm": 10.0,
        "basis": "assumption",
        "source": "Placeholder",
        "confirmed": False,
    },
    "material_use": {
        "label": "Material use",
        "density_kg_m3": 7850.0,
        "coating_g_m2_total": 0.0,
        "basis": "assumption",
        "source": "Steel density; coating mass optional (e.g. 275 for Z275)",
        "confirmed": False,
    },
    "cost": {
        "label": "Indicative material cost",
        "price_per_tonne": None,
        "currency": "GBP",
        "basis": "assumption",
        "source": "User input; no price is assumed by default",
        "confirmed": False,
    },
}


def _merge(base: dict, over: dict | None) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def flats_and_bends(sec: Section) -> dict:
    """Flat lengths between bend tangent points, using the sharp-corner polyline and the
    centreline bend radius r + t/2. Falls back to the meshed tags for custom sections."""
    t = sec.t
    r = float(sec.params.get("r", 0.0))
    if sec.polyline is not None:
        p = sec.polyline
        seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
        ang = bend_angles(sec)
        rc = r + t / 2 if r > 0 else 0.0
        tang = [rc * math.tan(math.radians(a) / 2) for a in ang]
        flats = []
        for k, s in enumerate(seg):
            cut = (tang[k - 1] if k >= 1 else 0.0) + (tang[k] if k < len(tang) else 0.0)
            flats.append(float(s - cut))
        arcs = [rc * math.radians(a) for a in ang]
        return {"flats": flats, "angles": ang, "arc_lengths": arcs, "rc": rc, "end_segments": [float(seg[0]), float(seg[-1])]}
    # custom: consecutive elements in a chain
    L = sec.element_lengths()
    return {"flats": [float(x) for x in L], "angles": [], "arc_lengths": [], "rc": 0.0,
            "end_segments": [float(L[0]), float(L[-1])]}


def screen(sec: Section, rules: dict | None = None) -> dict:
    """Run the manufacturing screen. Returns ``{"rules": ..., "findings": [...], "summary": ...}``."""
    R = _merge(DEFAULT_RULES, rules)
    fb = flats_and_bends(sec)
    t = sec.t
    r = float(sec.params.get("r", 0.0))
    out: list[dict] = []

    def add(key, name, value, limit, ok, unit="", note=""):
        rule = R[key]
        out.append({
            "rule": key, "check": name, "value": None if value is None else float(value), "limit": limit,
            "unit": unit, "ok": None if ok is None else bool(ok),
            "basis": rule.get("basis", "assumption"), "confirmed": bool(rule.get("confirmed", False)),
            "source": rule.get("source", ""), "note": note,
        })

    # developed width with k-factor neutral axis
    cw = R["coil_width"]
    k = float(cw.get("k_factor", 0.5))
    width = sum(fb["flats"]) + sum((r + k * t) * math.radians(a) for a in fb["angles"])
    if cw.get("mode", "max") == "exact":
        near = min(cw["widths_mm"], key=lambda w: abs(w - width))
        add("coil_width", "Developed width matches a coil slit width", width, near,
            abs(near - width) <= cw.get("tolerance_mm", 2.0), "mm")
    else:
        add("coil_width", "Developed width within coil width", width, cw["max_mm"], width <= cw["max_mm"], "mm")

    th = R["thickness"]
    near = min(th["values_mm"], key=lambda v: abs(v - t))
    add("thickness", "Thickness is a stock gauge", t, near, abs(near - t) <= th.get("tolerance_mm", 0.005), "mm")

    if sec.polyline is not None:
        mr = R["min_inside_radius"]
        add("min_inside_radius", "Inside radius / t", r / t, mr["over_t"], r / t >= mr["over_t"] - 1e-9)

        ba = R["bend_angle"]
        if fb["angles"]:
            amax = max(fb["angles"])
            add("bend_angle", "Largest bend angle", amax, ba["max_deg"], amax <= ba["max_deg"] + 1e-9, "deg")

        mb = R["max_bends"]
        nb = bend_count(sec)
        add("max_bends", "Number of bends", nb, mb["value"], nb <= mb["value"])

        mf = R["min_flat"]
        lim = max(mf.get("absolute_mm", 0.0), mf.get("over_t", 0.0) * t)
        fmin = min(fb["flats"])
        add("min_flat", "Shortest flat between tangent points", fmin, lim, fmin >= lim, "mm")

        ml = R["min_lip"]
        if sec.family not in ("plain_c", "plain_z", "hat"):
            lip = min(fb["end_segments"])
            add("min_lip", "Shortest free edge (lip) length", lip, ml["value_mm"], lip >= ml["value_mm"], "mm",
                "Centreline length of the end segment.")
    else:
        out.append({"rule": "custom", "check": "Bend rules", "value": None, "limit": None, "unit": "", "ok": None,
                    "basis": "assumption", "confirmed": False, "source": "",
                    "note": "Custom section: bend, flat and lip rules need a sharp-corner polyline and were skipped."})

    mu = R["material_use"]
    mass = sec.area() * 1e-6 * mu["density_kg_m3"] + mu.get("coating_g_m2_total", 0.0) / 1000.0 * width / 1000.0
    add("material_use", "Mass per metre", mass, None, None, "kg/m")

    c = R["cost"]
    if c.get("price_per_tonne"):
        add("cost", f"Material cost per metre ({c.get('currency', '')})", mass / 1000.0 * float(c["price_per_tonne"]),
            None, None, c.get("currency", ""))

    fails = [f for f in out if f["ok"] is False]
    unconfirmed = sorted({f["rule"] for f in out if not f["confirmed"]})
    return {
        "rules": R,
        "findings": out,
        "developed_width_k": width,
        "mass_per_m": mass,
        "summary": {
            "n_fail": len(fails),
            "all_ok": not fails,
            "unconfirmed_rules": unconfirmed,
            "message": ("All screened rules pass" if not fails else f"{len(fails)} rule(s) not met")
            + ("; limits are placeholders, not confirmed by a manufacturer." if unconfirmed else "."),
        },
    }
