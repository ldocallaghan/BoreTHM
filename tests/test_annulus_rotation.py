"""Development entry 17: the rotation option of the annulus films.

With the option off, or at zero rpm, the films are the current ones bit for
bit; each candidate reproduces a value calculated by hand from Tachibana and
Fukui (1964); the option is refused where it does not apply.
"""
import math

import numpy as np
import pytest

from borethm import annulus_rotation as rot, fluids, model1_coupled as m1
from borethm import well_geometry as wg
from borethm.programme import HydraulicProgramme
from borethm import site_evaluation as se

pytestmark = pytest.mark.default_physics


def _state():
    geometry = wg.WellGeometry.single(3000.0, wg.CONVENTIONAL)
    z = np.linspace(10.0, 2990.0, 7)
    g = geometry.at(z)
    g["tvd"] = geometry.survey.tvd(z)
    tu = np.linspace(40.0, 120.0, 7)
    P = m1.P_of_z(g["tvd"])
    fluid = fluids.with_default_rheology(fluids.Mud(1200.0))
    return g, tu, P, fluid


def _current_films(m_dot, g, tu, P, fluid, band, viscosity):
    """The film calculation as it stood before entry 17, written out."""
    rho, cp, mu, k = m1.fluid_props(tu, P, fluid)
    area, dh = g["A_ann"], g["Dh_ann"]
    a = np.clip(g["r_out"] / g["r_wall"], m1._LAMINAR_R[0], 0.999)
    v = m_dot / (rho * area)
    tau0, K, n = fluid.rheology.at(tu, mu, fluid)
    state = fluids.hb_annulus(rho, tau0, K, n, v, dh, band=band, kappa=g["r_out"] / g["r_wall"])
    blend, mu_w = state["blend"], (state["mu_w"] if viscosity == "wall" else mu)
    re_w = np.maximum(rho * v * dh / mu_w, 2300.0)
    pr_w = cp * mu_w / k
    out = []
    for wall, table in (("inner", m1._LAMINAR_NU_II), ("outer", m1._LAMINAR_NU_OO)):
        laminar = np.interp(a, m1._LAMINAR_R, table)
        turbulent = m1.gnielinski_annulus(re_w, pr_w, a, wall)
        out.append(((1.0 - blend) * laminar + blend * turbulent) * k / dh)
    return out


@pytest.mark.parametrize("band,viscosity", [("erge", "plastic"), ("founargiotakis", "wall")])
@pytest.mark.parametrize("m_dot", [15.0, 30.0, 60.0])
def test_option_off_and_zero_rpm_give_the_current_films_bit_for_bit(band, viscosity, m_dot):
    g, tu, P, fluid = _state()
    expected = _current_films(m_dot, g, tu, P, fluid, band, viscosity)
    for kwargs in (dict(), dict(rotation=None, rpm=90.0), dict(rotation="tf-additive", rpm=0.0),
                   dict(rotation="tf-effective-velocity", rpm=0.0)):
        inner, outer = m1.annulus_films(m_dot, g, tu, P, fluid, band, viscosity, **kwargs)
        assert np.array_equal(inner, expected[0]) and np.array_equal(outer, expected[1])


def test_candidates_change_only_the_inner_wall():
    g, tu, P, fluid = _state()
    inner0, outer0 = m1.annulus_films(20.0, g, tu, P, fluid, "erge", "plastic")
    for name in rot.CANDIDATES:
        inner, outer = m1.annulus_films(20.0, g, tu, P, fluid, "erge", "plastic", rotation=name, rpm=90.0)
        assert np.array_equal(outer, outer0)
        assert np.all(inner >= inner0)


def test_tf_additive_reproduces_eq_11_by_hand():
    # Ta = 1000 and Pr = 0.73: (1e6 x 0.73)^(1/3) = 90.041, so U delta / lambda = 0.046 x 90.041 = 4.1419;
    # on the hydraulic diameter 2 delta, Nu_rot = 8.2838.
    r_i, r_o, rho = 0.05, 0.07, 1.2
    delta = r_o - r_i
    nu = 1.0e-5
    v_r = 1000.0 / math.sqrt(delta / r_i) * nu / delta
    rpm = v_r / (2.0 * math.pi * r_i) * 60.0
    mu = nu * rho
    k = 0.026
    cp = 0.73 * k / mu
    assert rot.taylor(rpm, r_i, r_o, rho, mu) == pytest.approx(1000.0, rel=1e-12)
    assert float(rot.rotational_nusselt(rpm, r_i, r_o, rho, cp, k, mu)) == pytest.approx(8.2838, abs=5e-4)


def test_tf_additive_range_rules():
    r_i, r_o, rho, mu, cp, k = 0.05, 0.07, 1000.0, 1.0e-3, 4000.0, 0.6
    slow = 1e-4
    assert float(rot.rotational_nusselt(slow, r_i, r_o, rho, cp, k, mu)) == 0.0
    fast = rot.rotational_nusselt(5000.0, r_i, r_o, rho, cp, k, mu)
    faster = rot.rotational_nusselt(9000.0, r_i, r_o, rho, cp, k, mu)
    assert rot.taylor(5000.0, r_i, r_o, rho, mu) > rot.TF_TAYLOR_MAX
    assert float(fast) == float(faster) == pytest.approx(2 * 0.046 * (3415.0 ** 2 * cp * mu / k) ** (1 / 3))


def test_tf_effective_velocity_by_hand():
    # v_a = 1 m/s, v_r = 0.6 m/s: v_e = (1 + 0.09)^(1/2) = 1.04403; v_r = 1.0 m/s gives 1.118, held at 1.1.
    r_i = 0.05
    rpm_06 = 0.6 / (2 * math.pi * r_i) * 60
    rpm_10 = 1.0 / (2 * math.pi * r_i) * 60
    assert float(rot.effective_velocity(rpm_06, r_i, 1.0)) == pytest.approx(1.04403, abs=1e-5)
    assert float(rot.effective_velocity(rpm_10, r_i, 1.0)) == pytest.approx(1.1, abs=1e-12)


def test_solve_option_off_is_unchanged_and_misuse_is_refused():
    geometry = wg.WellGeometry.single(2500.0, wg.CONVENTIONAL)
    base = dict(m_dot=30.0, T_inj=40.0, geometry=geometry, fluid=fluids.Mud(1200.0), verbose=False,
                target_rock_T=150.0)
    plain = m1.solve(**base)
    off = m1.solve(**base, annulus_rotation=None, rotary_rpm=0.0)
    zero = m1.solve(**base, annulus_rotation="tf-additive", rotary_rpm=0.0)
    for r in (off, zero):
        assert np.array_equal(r["Td"], plain["Td"]) and np.array_equal(r["Tu"], plain["Tu"])
    assert "annulus_rotation" not in plain and zero["annulus_rotation"] == "tf-additive"
    on = m1.solve(**base, annulus_rotation="tf-additive", rotary_rpm=90.0)
    assert on["success"] and not np.array_equal(on["Tu"], plain["Tu"])
    with pytest.raises(ValueError, match="annulus_rotation"):
        m1.solve(**base, annulus_rotation="other", rotary_rpm=90.0)
    with pytest.raises(ValueError, match="rotary_rpm"):
        m1.solve(**base, annulus_rotation="tf-additive", rotary_rpm=-1.0)
    with pytest.raises(ValueError, match="Herschel-Bulkley"):
        m1.solve(**base, annulus_rotation="tf-additive", rotary_rpm=60.0, physics="v1.7.0")


def test_programme_record_is_unchanged_when_the_option_is_off():
    plain = HydraulicProgramme.reference_programme()
    record = se._configuration_record(plain, "v1.8.0")
    assert "annulus_rotation" not in record and "rotary_rpm" not in record
    on = HydraulicProgramme.reference_programme(annulus_rotation="tf-additive", rotary_rpm=90.0)
    assert se._configuration_record(on, "v1.8.0")["rotary_rpm"] == 90.0
    with pytest.raises(ValueError, match="rotary_rpm"):
        HydraulicProgramme.reference_programme(rotary_rpm=60.0)
    with pytest.raises(ValueError, match="annulus_rotation"):
        HydraulicProgramme.reference_programme(annulus_rotation="other", rotary_rpm=60.0)
