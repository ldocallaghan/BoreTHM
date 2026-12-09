"""Development entry 18: the `forge-median` mud preset, and the default mud left unchanged."""
import pytest

from borethm import fluids


def test_default_mud_is_unchanged():
    mud = fluids.Mud(1200.0)
    assert mud.pv_ref == pytest.approx(27.0e-3, rel=1e-12)
    assert mud.yield_point == 28.0 * fluids.LBF_100FT2
    assert (fluids.PV_REF, fluids.YP_REF, fluids.PV_REF_T) == (27.0e-3, 28.0 * fluids.LBF_100FT2, 26.7)


def test_forge_median_preset():
    mud = fluids.Mud.preset("forge-median", 1050.0)
    assert mud.rho_surface == 1050.0
    assert mud.pv_ref == pytest.approx(15.0e-3, rel=1e-12)
    assert mud.yield_point == pytest.approx(14.0 * 0.4788026)
    reference = fluids.Mud(1050.0, pv_ref=15.0e-3, yield_point=14.0 * fluids.LBF_100FT2, pv_ref_T=48.9)
    T, P = [30.0, 90.0], [1.0e5, 2.0e7]
    for a, b in zip(mud.props(T, P), reference.props(T, P)):
        assert list(a) == list(b)


def test_preset_keywords_and_unknown_name():
    assert fluids.Mud.preset("forge-median", 1050.0, conserve_mass=False).conserve_mass is False
    with pytest.raises(ValueError, match="preset"):
        fluids.Mud.preset("other", 1050.0)
