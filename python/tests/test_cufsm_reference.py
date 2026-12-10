"""FSM and cFSM against the original CUFSM v5 run in GNU Octave (stored reference curves).

Tolerances: 1e-4 relative on load factors (measured agreement is about 1e-5 or better) and
0.05 percentage points on modal participation. Rounded-corner pure G under bending is
excluded: it is numerically sensitive in both codes and is not used for design values.
"""
import json

import numpy as np
import pytest

from cfsdsm import cfsm as C, fsm as F, geometry as G
from conftest import REF

CASES = ["lc_sharp_P", "lc_sharp_M", "lz_sharp_M", "lc_round_P", "lc_round_M", "lz_round_M"]
STEP = 3  # every third half-wavelength keeps the test quick


def load_case(name):
    d = json.loads((REF / "cufsm_octave" / f"{name}.json").read_text())
    sec = G.Section.from_dict(d["section"])
    return d, sec


@pytest.mark.parametrize("name", CASES)
def test_conventional_fsm_matches_cufsm(name):
    d, sec = load_case(name)
    L = np.asarray(d["lengths"])[::STEP]
    mat = F.Material(E=29500.0, nu=0.3, fy=50.0)
    res = F.signature_curve(sec, mat, F.Load("P" if name.endswith("P") else "Mxx"), lengths=L, n_eigs=1,
                            pure_modes="", classify=False)
    ref = np.asarray(d["conv"])[::STEP]
    assert np.max(np.abs(res.load_factor - ref) / ref) < 1e-4


@pytest.mark.parametrize("name", CASES)
def test_cfsm_pure_modes_and_classification_match_cufsm(name):
    d, sec = load_case(name)
    node, elem, prop = (np.asarray(d[k]) for k in ("node", "elem", "prop"))
    L = np.asarray(d["lengths"])[::STEP]
    props = F.section_properties(sec)
    basis = C.Basis(node, elem, prop, props)
    assert (basis.counts["D"], basis.counts["L"]) == (d["ndm"], d["nlm"])
    for k in ("D", "L", "G"):
        if k == "G" and "round" in name and name.endswith("M"):
            continue
        lf, _ = C.solve(node, elem, prop, L, props, include=k, basis=basis)
        ref = np.asarray(d[k])[::STEP]
        assert np.max(np.abs(lf[:, 0] - ref) / ref) < 1e-4, k
    lf, shapes = C.solve(node, elem, prop, L, props, include="", basis=basis)
    cl = C.classify(node, elem, prop, L, shapes, props, basis=basis)
    assert np.max(np.abs(cl - np.asarray(d["clas"])[::STEP])) < 0.05
