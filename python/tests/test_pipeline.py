"""End-to-end pipeline and global buckling cross-checks."""
import math

import pytest

from cfsdsm import analysis, fsm, global_buckling as gb, manufacturing

FAST = {"analysis": {"n_lengths": 24, "n_eigs": 2}}


@pytest.fixture(scope="module")
def default_result():
    return analysis.analyse(FAST)


def test_pipeline_runs(default_result):
    r = default_result
    assert r["ok"]
    for act in ("P", "Mxx"):
        d = r["actions"][act]["dsm"]
        assert "error" not in d, d
        assert 0 < d["Rn"] <= d["yield"] * (1 + 1e-9)
        assert d["governing_mode"] in ("local", "distortional", "global")
    assert r["versions"]["cfsdsm"]


def test_column_cubic_matches_hand_calculation():
    """Singly symmetric lipped channel: AISI E2.2 closed form by hand."""
    sec = analysis.build_section(analysis.DEFAULT_SPEC["section"])
    p = fsm.section_properties(sec)
    E, G, L = 203000.0, 203000.0 / 2.6, 3000.0
    sx = math.pi**2 * E / (L / p["rx"]) ** 2
    sy = math.pi**2 * E / (L / p["ry"]) ** 2
    ro2 = p["rx"] ** 2 + p["ry"] ** 2 + p["xo"] ** 2
    st = (G * p["J"] + math.pi**2 * E * p["Cw"] / L**2) / (p["A"] * ro2)
    beta = 1 - p["xo"] ** 2 / ro2
    ft = ((sx + st) - math.sqrt((sx + st) ** 2 - 4 * beta * sx * st)) / (2 * beta)
    assert gb.column_fcre(p, E, G, L, L, L)["Fcre"] == pytest.approx(min(sy, ft), rel=1e-9)


def test_global_fsm_close_to_closed_form(default_result):
    for act in ("P", "Mxx"):
        g = default_result["actions"][act]["global"]
        assert g["fsm"]["load_factor_global"] == pytest.approx(g["analytical"]["load_factor"], rel=0.03)


def test_section_only_is_fast_and_screens():
    r = analysis.section_only({})
    assert r["ok"] and r["manufacturing"]["summary"]["unconfirmed_rules"]
    assert all(f["basis"] in ("standard", "manufacturer", "assumption") for f in r["manufacturing"]["findings"])


def test_manufacturing_flags_tight_radius():
    from cfsdsm import geometry as G
    sec = G.build("lipped_c", {}, t=2.0, r=1.0)
    f = {x["rule"]: x for x in manufacturing.screen(sec)["findings"]}
    assert f["min_inside_radius"]["ok"] is False
