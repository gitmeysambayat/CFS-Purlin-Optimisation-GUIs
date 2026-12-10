import numpy as np
import pytest

from cfsdsm import geometry as G, io


@pytest.mark.parametrize("family", sorted(G.FAMILIES))
def test_every_family_builds_and_passes_checks(family):
    sec = G.build(family, {}, t=1.5, r=3.0)
    errors = [f for f in G.check(sec) if f["level"] == "error"]
    assert not errors, errors
    assert sec.area() > 0


def test_invalid_dimensions_raise():
    with pytest.raises(G.GeometryError):
        G.build("lipped_c", {"H": -10}, t=1.5, r=3)
    with pytest.raises(G.GeometryError):
        G.build("lipped_c", {}, t=0.0, r=3)


def test_checks_catch_duplicate_and_disconnected():
    sec = G.custom([[0, 0], [0, 100], [0, 100], [50, 100]], [[0, 1], [2, 3]], t=1.0)
    codes = {f["code"] for f in G.check(sec)}
    assert codes & {"duplicate_nodes", "disconnected", "duplicate"}


def test_out_to_out_conversion():
    a = G.build("lipped_c", {"H": 200, "B": 65, "D": 18}, t=2, r=0, out_to_out=True)
    span = np.ptp(a.nodes, axis=0)
    assert span[1] == pytest.approx(198.0)  # centreline depth = H - t


def test_io_roundtrips():
    sec = G.build("sigma", {}, t=1.5, r=3.0)
    for back in (io.section_from_json(io.section_to_json(sec)),
                 io.section_from_csv(io.section_to_csv(sec)),
                 io.section_from_dxf(io.section_to_dxf(sec), t=1.5)):
        assert back.area() == pytest.approx(sec.area(), rel=1e-6)
        assert len(back.elements) == len(sec.elements)
