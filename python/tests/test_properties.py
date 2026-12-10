"""Section properties against closed-form thin-walled results (sharp corners, centreline)."""
import math

import pytest

from cfsdsm import fsm, geometry as G


def sharp(family, params, t):
    return G.build(family, params, t=t, r=0.0, mesh=G.Mesh(flat_size=5, min_flat=4))


def test_plain_channel_closed_form():
    h, b, t = 200.0, 70.0, 2.0
    p = fsm.section_properties(sharp("plain_c", {"H": h, "B": b}, t))
    assert p["A"] == pytest.approx(t * (h + 2 * b), rel=1e-9)
    assert p["Ixx"] == pytest.approx(t * h**3 / 12 + 2 * b * t * (h / 2) ** 2, rel=1e-9)
    e = 3 * b**2 / (6 * b + h)  # shear centre from web centreline
    xc = b**2 / (h + 2 * b)
    assert abs(p["xo"]) == pytest.approx(e + xc, rel=1e-6)
    cw = t * b**3 * h**2 * (3 * b + 2 * h) / (12 * (6 * b + h))
    assert p["Cw"] == pytest.approx(cw, rel=1e-6)
    assert p["J"] == pytest.approx((h + 2 * b) * t**3 / 3, rel=1e-9)


def test_plain_z_closed_form():
    h, b, t = 200.0, 70.0, 2.0
    p = fsm.section_properties(sharp("plain_z", {"H": h, "B": b, "B2": b}, t))
    cw = t * b**3 * h**2 * (b + 2 * h) / (12 * (2 * b + h))
    assert p["Cw"] == pytest.approx(cw, rel=1e-6)
    assert abs(p["xo"]) < 1e-9 and abs(p["yo"]) < 1e-9  # point symmetric


def test_rounded_corners_reduce_area_slightly():
    a = fsm.section_properties(G.build("lipped_c", {}, t=1.5, r=0.0))["A"]
    b = fsm.section_properties(G.build("lipped_c", {}, t=1.5, r=3.0))["A"]
    assert b < a and (a - b) / a < 0.02
