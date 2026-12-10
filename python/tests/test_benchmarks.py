"""AISI DSM Design Guide (2006) style benchmark: 9CS2.5x059 lipped channel, Fy = 55 ksi.

Guide values are read from published signature curves to two significant figures, so the
tolerance is the reading precision (about 5 %), not a solver tolerance.
"""
import numpy as np
import pytest

from cfsdsm import fsm as F, geometry as G


@pytest.fixture(scope="module")
def section():
    t = 0.059
    return G.build("lipped_c", {"H": 9 - t, "B": 2.5 - t, "D": 0.773 - t / 2}, t=t, r=0.1875,
                   mesh=G.Mesh(flat_size=0.5, min_flat=2, arc=4))


@pytest.mark.parametrize("load,Lcrl,Rl,Lcrd,Rd", [("Mxx", 5.0, 0.67, 26.6, 0.85), ("P", 6.6, 0.12, 28.5, 0.27)])
def test_dsm_guide_9cs(section, load, Lcrl, Rl, Lcrd, Rd):
    mat = F.Material(E=29500, nu=0.3, fy=55)
    res = F.signature_curve(section, mat, F.Load(load), lengths=np.logspace(0, np.log10(200), 36), n_eigs=2)
    crit = F.identify_critical(res)
    assert crit["L"]["load_factor"] == pytest.approx(Rl, rel=0.06)
    assert crit["D"]["load_factor"] == pytest.approx(Rd, rel=0.06)
    assert crit["L"]["length"] == pytest.approx(Lcrl, rel=0.15)
    assert crit["D"]["length"] == pytest.approx(Lcrd, rel=0.15)
