"""A solution is accepted only when its energy balance closes (model1_coupled.energy_closure)."""
import numpy as np
import pytest

from borethm import fluids, geo_constants as C, model1_coupled as m1, site_evaluation as se
from borethm import well_geometry as wg
from borethm.programme import HydraulicProgramme


def vertical(friction_heat=True, hydraulics_model='v1.6.0'):
    g = wg.WellGeometry.single(2000.0, wg.CONVENTIONAL)
    return m1.solve(m_dot=30.0, T_inj=40.0, geometry=g, geotherm=lambda d: 15.0 + 0.035 * np.asarray(d, float),
                    target_rock_T=85.0, Q_face=30000.0, friction_heat=friction_heat,
                    hydraulics_model=hydraulics_model, verbose=False,
                    exposure=lambda s: np.full_like(np.asarray(s, float), 86400.0))


def test_a_converged_solution_closes():
    r = vertical()
    e = r["energy_closure"]
    assert r["success"] and e["evaluated"] and e["passed"]
    assert e["closure_scale_fraction"] < 1e-4
    assert e["face_W"] == 30000.0 and e["friction_W"] > 0 and e["nozzle_W"] > 0


def test_a_balance_that_does_not_close_is_rejected():
    r = vertical()
    g = r["geometry"]
    trock = lambda z: 15.0 + 0.035 * g.survey.tvd(z)
    exposure = lambda s: np.full_like(np.asarray(s, float), 86400.0)
    e = m1.energy_closure(r, 30.0, 1.0, C.K_ROCK, g, exposure, None, C.RHO_ROCK * C.CP_ROCK, 1.0, m1.P_SURF,
                          r["rock_response"], r["annulus_model"], trock, 30000.0 + 1.0e6, True, None)
    assert e["evaluated"] and not e["passed"]
    assert e["closure_scale_fraction"] > m1.ENERGY_CLOSURE_TOL


def test_legacy_friction_is_not_evaluated():
    r = vertical(hydraulics_model='v1.5.0')
    assert r["success"]
    assert r["energy_closure"] == dict(evaluated=False, passed=True, status='no recorded friction terms',
                                       tolerance=m1.ENERGY_CLOSURE_TOL)


@pytest.mark.slow
@pytest.mark.default_physics
def test_the_spurious_horizontal_solution_is_rejected():
    """A 3.5 km deep well with an 8 km lateral at 2.5 m3/min, 32.2 C inlet and 2 m/h exposure.

    Started from the 1/12-year uniform-exposure solve, the solve returns
    465.6 C at the bit, within the 480 C bound, with an energy balance that
    misses by 0.37 % of its scale. The seeded solve rejects that seed, whose
    own balance does not close, and reaches the solution near 227 C, which
    closes.
    """
    tvd, lateral = 3500.0, 8000.0
    radius = 30.0 / np.radians(3.0)
    theta = np.radians(np.arange(0.0, 90.5, 0.5))
    landing = tvd - radius + radius * np.pi / 2
    md_td = landing + lateral
    survey = wg.Survey(np.r_[0.0, tvd - radius + radius * theta, md_td],
                       np.r_[0.0, tvd - radius + radius * np.sin(theta), tvd])
    shoes = tuple(min(s, f * tvd) for s, f in zip(wg.WU_SHOES, (0.05, 0.25, 0.5)))
    programme = HydraulicProgramme.reference_programme()
    g = programme.geometry(md_td, wg.CONVENTIONAL, survey, shoes=shoes)
    mud = fluids.Mud(1200.0)
    rho = float(m1.fluid_props(np.array([32.2]), np.array([m1.P_SURF]), mud)[0][0])
    md = np.linspace(0.0, md_td, 2001)
    time_s = md / (2.0 / 3600.0)
    exposure = m1.smooth_exposure(m1.exposure_from_history(time_s, md, time_s[-1]), md_td)
    kw = dict(m_dot=rho * 2.5 / 60.0, T_inj=32.2, geometry=g, target_rock_T=196.0, Q_face=se.Q_FACE_SITE,
              geotherm=lambda z: 15.0 + 181.0 * np.minimum(np.asarray(z, float), tvd) / tvd,
              friction_heat=True, fluid=mud, verbose=False, hydraulics_model=programme.hydraulics_model,
              surface=programme.surface, transitions=programme.transitions, physics=programme.physics,
              annulus_model=programme.annulus_model, friction=programme.friction, roughness=programme.roughness)
    breaks = m1.exposure_breaks(exposure, md_td)
    seed = m1.solve(**kw, t_years=1 / 12)
    r = m1.solve(**kw, exposure=exposure, breaks=breaks, init=seed)
    assert r["T_bottom_delivered"] > 400.0
    assert not r["success"]
    assert r["energy_closure"]["status"] == 'energy balance does not close'
    s = m1.solve_seeded(exposure, breaks, **kw)
    assert s["success"]
    assert float(s["Tu"][-1]) == pytest.approx(227.0, abs=1.0)
