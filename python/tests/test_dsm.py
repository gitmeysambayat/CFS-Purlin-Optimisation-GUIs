"""DSM equations: hand checks at the curve anchors and agreement with Anvilate (MIT)."""
import math

import pytest

from cfsdsm import dsm


def test_compression_anchor_points():
    Py = 100.0
    # very stocky: everything at yield
    r = dsm.compression(Py, 1e9, 1e9, 1e9)
    assert r.Rn == pytest.approx(Py)
    # global: lambda_c = 1.5 boundary gives 0.658^2.25 Py
    r = dsm.compression(Py, 1e9, 1e9, Py / 1.5**2)
    assert r.nominal["global"] == pytest.approx(0.658**2.25 * Py)
    # distortional threshold lambda_d = 0.561
    r = dsm.compression(Py, 1e9, Py / 0.561**2, 1e9)
    assert r.nominal["distortional"] == pytest.approx(Py, rel=1e-9)
    assert dsm.FACTORS["compression"]["LRFD"] == 0.85 and dsm.FACTORS["compression"]["ASD"] == 1.80


def test_flexure_global_regions():
    My = 50.0
    assert dsm.flexure(My, 1e9, 1e9, 2.78 * My * 1.01).nominal["global"] == pytest.approx(My)
    Mcre = 0.4 * My
    assert dsm.flexure(My, 1e9, 1e9, Mcre).nominal["global"] == pytest.approx(Mcre)
    Mcre = 1.5 * My
    exp = 10 / 9 * My * (1 - 10 * My / (36 * Mcre))
    assert dsm.flexure(My, 1e9, 1e9, Mcre).nominal["global"] == pytest.approx(exp)


def test_braced_flexure_global_is_yield():
    assert dsm.flexure(10.0, 5.0, 6.0, math.inf).nominal["global"] == pytest.approx(10.0)


def test_matches_anvilate_random_cases():
    pytest.importorskip("anvilate", reason="Anvilate not installed (optional cross-check)")
    import importlib.util
    from conftest import ROOT
    spec = importlib.util.spec_from_file_location("dva", ROOT / "validation" / "dsm_vs_anvilate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    res = mod.run(n=300)
    assert max(res["max_relative_difference"].values()) < 1e-9
