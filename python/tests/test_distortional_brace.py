"""Distortional critical value at a brace spacing shorter than L_crd (AISI S100-16 App. 2, 2.3.3.3)."""
import math

import pytest

from cfsdsm import analysis

ZED = {
    "section": {"family": "stiffened_zed", "t": 1.6, "r": 2.8},
    "material": {"E": 205000.0, "nu": 0.3, "fy": 520.0},
    "member": {"length": 3000.0, "braced": True},
    "actions": ["Mxx"],
    "analysis": {"n_lengths": 40},
}


def _run(brace):
    spec = analysis._merge(ZED, {"member": {"distortional_brace": brace}})
    return analysis.analyse(spec)["actions"]["Mxx"]


def test_brace_shorter_than_lcrd_raises_mcrd_and_reports_it():
    free, braced = _run(None), _run(400.0)
    Lcrd = free["dsm"]["critical_half_wavelengths"]["distortional"]
    assert Lcrd > 400.0
    assert braced["dsm"]["critical_half_wavelengths"]["distortional"] == pytest.approx(400.0)
    assert braced["dsm"]["elastic"]["Mcrd"] > free["dsm"]["elastic"]["Mcrd"]
    assert braced["dsm"]["nominal"]["distortional"] >= free["dsm"]["nominal"]["distortional"]
    assert braced["dsm"]["distortional_brace"]["free_length"] == pytest.approx(Lcrd)
    # read from the conventional curve at L_m
    sig = braced["signature"]
    lf = braced["dsm"]["distortional_brace"]["load_factor"]
    xs, ys = sig["lengths"], sig["load_factor"]
    i = max(k for k in range(len(xs)) if xs[k] <= 400.0)
    assert min(ys[i], ys[i + 1]) - 1e-9 <= lf <= max(ys[i], ys[i + 1]) + 1e-9
    # local result unchanged
    assert braced["dsm"]["elastic"]["Mcrl"] == pytest.approx(free["dsm"]["elastic"]["Mcrl"])


def test_brace_longer_than_lcrd_is_ignored():
    free, wide = _run(None), _run(5000.0)
    assert wide["dsm"]["elastic"]["Mcrd"] == pytest.approx(free["dsm"]["elastic"]["Mcrd"])
    assert "distortional_brace" not in wide["dsm"]
    assert any("not shorter" in n for n in wide["dsm"]["notes"])
