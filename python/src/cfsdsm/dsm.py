"""Direct Strength Method (DSM) member resistance, AISI S100-16 (North American
Specification, 2016 edition, reaffirmed 2020), Chapters E and F.

What is implemented (members without holes, gross section, no inelastic reserve):
* Compression: E2 global (flexural, torsional, flexural-torsional) via F_cre from the caller,
  E3.2.1 local-global interaction, E4.1 distortional. Eqs. E2-2/3, E3.2.1-1/2/3, E4.1-1/2/3.
* Flexure (bending about one axis): F2.1 global (lateral-torsional) with M_ne = S_f F_n,
  F3.2.1 local-global interaction, F4.1 distortional. Eqs. F2.1-1 to -5, F3.2.1-1/2/3,
  F4.1-1/2/3. Inelastic reserve (F2.4.2, F3.2.3, F4.2) is not implemented, so M_n <= M_y.
* Design strength: LRFD phi (compression 0.85, flexure 0.90) and ASD Omega (1.80, 1.67).

The same curves appear in AISI S100-12 Appendix 1 (Eqs. 1.2.1 and 1.2.2) with identical
constants, so results also reproduce the 2012 DSM.

Experimental: AISI S100-24 compression curves (E3.2-1, E4-1 in their 2024 form) transcribed
from AISIS100.jl (MIT) ``src/v2024.jl``; not yet checked against the standard text.

Every result carries the equations used and the substituted values, so a report can show them.
Units: any consistent set; the caller supplies P_y or M_y and the elastic critical values.

AISI DSM predictions are NOT Eurocode resistances. See cfsdsm.eurocode for that interface.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

STANDARD = "AISI S100-16 (2020 reaffirmation), Direct Strength Method, Chapters E and F"

FACTORS = {
    "compression": {"LRFD": 0.85, "ASD": 1.80},
    "flexure": {"LRFD": 0.90, "ASD": 1.67},
}

@dataclass
class Step:
    name: str
    symbol: str
    value: float | None
    equation: str
    clause: str
    note: str = ""

    def to_dict(self):
        return {"name": self.name, "symbol": self.symbol, "value": self.value, "equation": self.equation,
                "clause": self.clause, "note": self.note}


@dataclass
class DSMResult:
    action: str  # "compression" | "flexure"
    edition: str
    yield_value: float
    elastic: dict
    nominal: dict  # global/local/distortional nominal strengths
    governing_mode: str
    Rn: float
    design: dict  # LRFD, ASD
    slenderness: dict
    steps: list[Step] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "action": self.action,
            "edition": self.edition,
            "standard": STANDARD if self.edition == "S100-16" else "AISI S100-24 (EXPERIMENTAL transcription)",
            "yield": self.yield_value,
            "elastic": self.elastic,
            "nominal": self.nominal,
            "governing_mode": self.governing_mode,
            "Rn": self.Rn,
            "design": self.design,
            "slenderness": self.slenderness,
            "steps": [s.to_dict() for s in self.steps],
            "warnings": self.warnings,
        }


def _dsm_curve(anchor: float, elastic: float, limit: float, coeff: float, expo: float) -> tuple[float, float]:
    lam = math.sqrt(anchor / elastic)
    if lam <= limit:
        return anchor, lam
    r = (elastic / anchor) ** expo
    return (1 - coeff * r) * r * anchor, lam


def column_global_stress(fy: float, fcre: float) -> tuple[float, float]:
    """AISI S100-16 Eqs. E2-2, E2-3, E2-4: F_n from F_cre."""
    lam = math.sqrt(fy / fcre)
    fn = 0.658 ** (lam**2) * fy if lam <= 1.5 else 0.877 / lam**2 * fy
    return fn, lam


def beam_global_stress(fy: float, fcre: float) -> float:
    """AISI S100-16 Eqs. F2.1-3 to F2.1-5: F_n from F_cre (no inelastic reserve)."""
    if fcre >= 2.78 * fy:
        return fy
    if fcre > 0.56 * fy:
        return 10 / 9 * fy * (1 - 10 * fy / (36 * fcre))
    return fcre


def compression(Py: float, Pcrl: float, Pcrd: float | None, Pcre: float, edition: str = "S100-16") -> DSMResult:
    """DSM nominal axial strength. ``Pcre`` = A_g F_cre for the member length and end
    conditions; ``Pcrd`` may be None for sections without a distortional mode."""
    if min(Py, Pcrl, Pcre) <= 0 or (Pcrd is not None and Pcrd <= 0):
        raise ValueError("Yield and elastic critical loads must be positive.")
    steps: list[Step] = []
    warn: list[str] = []
    fcre_over_fy = Pcre / Py
    lam_c = math.sqrt(Py / Pcre)
    Pne = (0.658 ** (lam_c**2) if lam_c <= 1.5 else 0.877 / lam_c**2) * Py
    steps.append(Step("Global slenderness", "λc", lam_c, "λc = √(Py/Pcre)", "E2-4"))
    steps.append(Step("Global (yielding and global buckling) strength", "Pne", Pne,
                      "Pne = 0.658^(λc²) Py for λc ≤ 1.5;  Pne = (0.877/λc²) Py for λc > 1.5", "E2-2, E2-3"))
    if edition == "S100-16":
        Pnl, lam_l = _dsm_curve(Pne, Pcrl, 0.776, 0.15, 0.4)
        steps.append(Step("Local slenderness", "λℓ", lam_l, "λℓ = √(Pne/Pcrℓ)", "E3.2.1-3"))
        steps.append(Step("Local-global strength", "Pnℓ", Pnl,
                          "Pnℓ = Pne for λℓ ≤ 0.776;  Pnℓ = [1 − 0.15 (Pcrℓ/Pne)^0.4] (Pcrℓ/Pne)^0.4 Pne", "E3.2.1-1, -2"))
    elif edition == "S100-24":
        lam_l = math.sqrt(Pne / Pcrl)
        Pnl = min(1.2 * Pne * (1 + 0.10 * lam_l**2) / (1 + 0.55 * lam_l**2), Pne)
        steps.append(Step("Local-global strength", "Pnℓ", Pnl,
                          "Pnℓ = 1.2 Pne (1 + 0.10 λℓ²)/(1 + 0.55 λℓ²) ≤ Pne", "S100-24 E3.2-1",
                          "EXPERIMENTAL: transcribed from AISIS100.jl"))
        warn.append("S100-24 equations are an experimental transcription and have not been checked against the standard text.")
    else:
        raise ValueError(f"Unknown edition {edition}")
    nominal = {"global": Pne, "local": Pnl}
    slender = {"lambda_c": lam_c, "lambda_l": lam_l}
    if Pcrd is not None:
        if edition == "S100-16":
            Pnd, lam_d = _dsm_curve(Py, Pcrd, 0.561, 0.25, 0.6)
            eq = "Pnd = Py for λd ≤ 0.561;  Pnd = [1 − 0.25 (Pcrd/Py)^0.6] (Pcrd/Py)^0.6 Py"
            cl = "E4.1-1, -2"
        else:
            lam_d = math.sqrt(Py / Pcrd)
            Pnd = min(1.2 * Py * (1 + 0.05 * lam_d**2) / (1 + 0.67 * lam_d**2), Py)
            eq, cl = "Pnd = 1.2 Py (1 + 0.05 λd²)/(1 + 0.67 λd²) ≤ Py", "S100-24 E4-1"
        steps.append(Step("Distortional slenderness", "λd", lam_d, "λd = √(Py/Pcrd)", "E4.1-3" if edition == "S100-16" else "E4-2"))
        steps.append(Step("Distortional strength", "Pnd", Pnd, eq, cl))
        nominal["distortional"] = Pnd
        slender["lambda_d"] = lam_d
        if lam_d > 5 and edition == "S100-24":
            warn.append("λd > 5: outside the S100-24 DSM limit.")
    if edition == "S100-24" and lam_l > 5:
        warn.append("λℓ > 5: outside the S100-24 DSM limit.")
    gov = min(("local", "distortional"), key=lambda k: nominal.get(k, math.inf))
    Rn = nominal[gov]
    if nominal["global"] <= Rn * (1 + 1e-12) and nominal["local"] >= nominal["global"] * (1 - 1e-12):
        gov_mode = "global" if abs(nominal["local"] - nominal["global"]) < 1e-9 * nominal["global"] else gov
    else:
        gov_mode = gov
    steps.append(Step("Nominal axial strength", "Pn", Rn, "Pn = min(Pnℓ, Pnd)  (Pnℓ ≤ Pne already includes global)", "E1"))
    design = {"LRFD": {"phi": 0.85, "value": 0.85 * Rn}, "ASD": {"Omega": 1.80, "value": Rn / 1.80}}
    return DSMResult("compression", edition, Py, {"Pcrl": Pcrl, "Pcrd": Pcrd, "Pcre": Pcre, "Pcre/Py": fcre_over_fy},
                     nominal, gov_mode, Rn, design, slender, steps, warn)


def flexure(My: float, Mcrl: float, Mcrd: float | None, Mcre: float, edition: str = "S100-16") -> DSMResult:
    """DSM nominal flexural strength. ``Mcre`` = S_f F_cre for the member length, end
    conditions and moment gradient (C_b). Use Mcre = inf for a fully braced member."""
    if edition != "S100-16":
        raise ValueError("Flexure is implemented for AISI S100-16 only (S100-24 flexure needs αs, βs, My3).")
    if min(My, Mcrl, Mcre) <= 0 or (Mcrd is not None and Mcrd <= 0):
        raise ValueError("Yield and elastic critical moments must be positive.")
    steps: list[Step] = []
    warn: list[str] = []
    if math.isinf(Mcre):
        Mne = My
        steps.append(Step("Global strength (fully braced)", "Mne", Mne, "Mne = My (no lateral-torsional buckling)", "F2.1"))
    else:
        fcre_r = Mcre / My
        if fcre_r >= 2.78:
            Mne = My
        elif fcre_r > 0.56:
            Mne = 10 / 9 * My * (1 - 10 * My / (36 * Mcre))
        else:
            Mne = Mcre
        steps.append(Step("Global (lateral-torsional) strength", "Mne", Mne,
                          "Mne = My for Mcre ≥ 2.78 My;  (10/9) My (1 − 10 My/(36 Mcre)) for 0.56 My < Mcre < 2.78 My;  Mcre for Mcre ≤ 0.56 My",
                          "F2.1-1 to F2.1-5 (Mne = Sf Fn)"))
    Mnl, lam_l = _dsm_curve(Mne, Mcrl, 0.776, 0.15, 0.4)
    steps.append(Step("Local slenderness", "λℓ", lam_l, "λℓ = √(Mne/Mcrℓ)", "F3.2.1-3"))
    steps.append(Step("Local-global strength", "Mnℓ", Mnl,
                      "Mnℓ = Mne for λℓ ≤ 0.776;  Mnℓ = [1 − 0.15 (Mcrℓ/Mne)^0.4] (Mcrℓ/Mne)^0.4 Mne", "F3.2.1-1, -2"))
    nominal = {"global": Mne, "local": Mnl}
    slender = {"lambda_l": lam_l}
    if not math.isinf(Mcre):
        slender["Mcre/My"] = Mcre / My
    if Mcrd is not None:
        Mnd, lam_d = _dsm_curve(My, Mcrd, 0.673, 0.22, 0.5)
        steps.append(Step("Distortional slenderness", "λd", lam_d, "λd = √(My/Mcrd)", "F4.1-3"))
        steps.append(Step("Distortional strength", "Mnd", Mnd,
                          "Mnd = My for λd ≤ 0.673;  Mnd = [1 − 0.22 (Mcrd/My)^0.5] (Mcrd/My)^0.5 My", "F4.1-1, -2"))
        nominal["distortional"] = Mnd
        slender["lambda_d"] = lam_d
    gov = min(("local", "distortional"), key=lambda k: nominal.get(k, math.inf))
    Rn = nominal[gov]
    gov_mode = gov
    if gov == "local" and abs(nominal["local"] - nominal["global"]) < 1e-9 * nominal["global"] and nominal["global"] < My * (1 - 1e-9):
        gov_mode = "global"
    if gov == "local" and abs(nominal["local"] - My) < 1e-9 * My:
        gov_mode = "yielding"
    steps.append(Step("Nominal flexural strength", "Mn", Rn, "Mn = min(Mnℓ, Mnd)", "F1"))
    design = {"LRFD": {"phi": 0.90, "value": 0.90 * Rn}, "ASD": {"Omega": 1.67, "value": Rn / 1.67}}
    return DSMResult("flexure", edition, My, {"Mcrl": Mcrl, "Mcrd": Mcrd, "Mcre": Mcre}, nominal, gov_mode, Rn,
                     design, slender, steps, warn)
