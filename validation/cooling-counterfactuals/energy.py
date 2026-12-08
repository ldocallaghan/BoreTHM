"""Energy balance of a BoreTHM 1.9.0 circulation result, from quantities the package already computes.

The heat the mud gains is set against its sources: heat from the rock, the
friction heat in the string and the annulus, and the heat at the bit (nozzle
pressure drop and bit-face heat). The result has no field for the rock heat;
it is the integral of the per-length conductance between rock and
annulus (`model1_coupled.conductances`, the function the solve itself uses)
times the rock-to-annulus temperature difference. The friction terms are
those of the result's own `energy_check`. Nothing in the package is changed.
"""
import numpy as np

from borethm import fluids, model1_coupled as m1

GRID_M = 0.5      # spacing of the integration grid, m


def _grid(L):
    n = max(int(np.ceil(L/GRID_M)), 2)
    x, w = np.polynomial.legendre.leggauss(4)
    edges = np.linspace(0.0, L, n+1)
    half = np.diff(edges)/2
    z = ((edges[:-1]+edges[1:])[:, None]/2+half[:, None]*x).ravel()
    return z, (half[:, None]*w).ravel()


def balance(result, kw, exposure):
    """Energy terms in W, the closure, and diagnostics of one solved run.

    kw are the keyword arguments the run was solved with (as passed to
    `solve_seeded`), and exposure its exposure function.
    """
    g = kw["geometry"]
    L = g.md_bit
    m_dot = kw["m_dot"]
    P_s = kw.get("P_surface", m1.P_SURF)
    fluid = kw.get("fluid")
    settings = result["physics_settings"]
    if settings["rheology_from_pv_yp"] and result["annulus_model"] in m1._ANNULUS_SETTINGS:
        fluid = fluids.with_default_rheology(fluid)
    z, w = _grid(L)
    td, tu = result["sol"].sol(z)
    dtd, dtu = result["sol"].sol(z, 1)
    P = m1.P_of_z(g.survey.tvd(z), P_s)
    cpd, cpu = m1._cp(td, P, fluid), m1._cp(tu, P, fluid)
    string_gain = float(np.sum(m_dot*cpd*dtd*w))
    annulus_gain = float(np.sum(-m_dot*cpu*dtu*w))
    t_in, t_ret = float(result["Td"][0]), float(result["Tu"][0])
    t_bit_d, t_bit_u = float(result["Td"][-1]), float(result["Tu"][-1])
    P_L = float(m1.P_of_z(g.survey.tvd(L), P_s))
    cp_bit = float(m1._cp(np.array([t_bit_d]), np.array([P_L]), fluid)[0])
    turnaround = m_dot*cp_bit*(t_bit_u-t_bit_d)
    gain_path = string_gain+turnaround+annulus_gain
    cp_mean = float(m1._cp(np.array([0.5*(t_in+t_ret)]), np.array([P_s]), fluid)[0])
    gain_simple = m_dot*cp_mean*(t_ret-t_in)
    UAi, UAo, _ = m1.conductances(z, td, tu, m_dot, kw.get("t_years", 1.0), kw.get("k_rock", m1.C.K_ROCK), g,
                                exposure, fluid, kw.get("rhocp_rock", m1.C.RHO_ROCK*m1.C.CP_ROCK),
                                None, kw.get("film_mult", 1.0), P_s, result["rock_response"], result["annulus_model"])
    t_rock = kw["geotherm"](g.survey.tvd(z))
    rock = float(np.sum(UAo*(t_rock-tu)*w))
    exchange = float(np.sum(UAi*(tu-td)*w))
    ec = result.get("energy_check", {})
    bore_f = float(ec.get("applied_bore_W", 0.0))
    ann_f = float(ec.get("applied_annulus_W", 0.0))
    nozzle = float(ec.get("nozzle_W", 0.0))
    face = float(kw.get("Q_face", 0.0))
    sources = rock+bore_f+ann_f+nozzle+face
    closure = gain_path-sources
    excess_u = tu-t_rock
    i = int(np.argmax(excess_u))
    sol = result["sol"]
    out = dict(
        gain_W=gain_path, gain_simple_W=gain_simple, string_gain_W=string_gain, annulus_gain_W=annulus_gain,
        turnaround_W=turnaround, exchange_W=exchange, rock_W=rock, friction_string_W=bore_f, friction_annulus_W=ann_f,
        nozzle_W=nozzle, face_W=face, sources_W=sources, closure_W=closure,
        closure_fraction=closure/abs(gain_path) if gain_path else np.nan,
        closure_scale_fraction=abs(closure)/max(abs(gain_path), abs(rock)+bore_f+ann_f+nozzle+abs(face), 1.0),
        max_annulus_excess_K=float(excess_u[i]), max_excess_md_m=float(z[i]),
        max_string_excess_K=float(np.max(td-t_rock)),
        solver_status=int(sol.status), solver_message=str(sol.message), solver_iterations=int(sol.niter),
        solver_max_rms_residual=float(np.max(sol.rms_residuals)), solver_nodes=int(len(sol.x)),
        success=bool(result["success"]), energy_check_status=ec.get("status", ""),
        energy_check_relative_residual=ec.get("relative_residual", np.nan))
    # The annulus against the hottest formation in the well: rock heat alone cannot take the mud
    # above it, so heat for any excess comes from friction or the bit (inferred from the balance).
    j = int(np.argmax(tu))
    hottest = float(np.max(t_rock))
    out |= dict(hottest_formation_C=hottest, max_annulus_C=float(tu[j]), max_annulus_md_m=float(z[j]),
                excess_over_hottest_K=float(tu[j])-hottest)
    out["friction_annulus_below_max_W"] = _annulus_friction_below(result, kw, fluid, z[j])
    out["friction_below_max_W"] = out["friction_annulus_below_max_W"]+nozzle+face
    cp_x = float(m1._cp(np.array([tu[j]]), np.array([P[j]]), fluid)[0])
    out["excess_heat_W"] = m_dot*cp_x*max(out["excess_over_hottest_K"], 0.0)
    return out


def _annulus_friction_below(result, kw, fluid, z_top):
    """Friction heat applied to the annulus fluid between z_top and the bit, W."""
    from borethm import hydraulic_losses as hl
    g = kw["geometry"]
    L = g.md_bit
    if z_top >= L:
        return 0.0
    model = hl.LossModel(g, friction=result["friction"], transitions=result["transitions"],
                         regime="herschel-bulkley" if result["annulus_model"] in m1._ANNULUS_SETTINGS
                         else "apparent-viscosity",
                         band=m1._ANNULUS_SETTINGS.get(result["annulus_model"], ("founargiotakis",))[0],
                         roughness=result["roughness"], physics=result["physics"])
    z, w = model.integration_grid(result)
    below = z >= z_top
    z, w = z[below], w[below]
    td = np.interp(z, result["z"], result["Td"])
    tu = np.interp(z, result["z"], result["Tu"])
    P_s = kw.get("P_surface", m1.P_SURF)
    p = m1.P_of_z(g.survey.tvd(z), P_s)
    _, hu = hl.heat_gradients(model, z, td, tu, kw["m_dot"], fluid, P_s)
    return float(np.sum(-kw["m_dot"]*m1._cp(tu, p, fluid)*hu*w))


def pump(result, kw):
    """Standpipe pressure (Pa) of the solved run, as `site_evaluation.circulate` computes it, and the
    share of the annulus length in laminar flow."""
    h = m1.hydraulics(kw["m_dot"], kw["geometry"], result=result, tfa=kw.get("tfa", m1.BIT_TFA_DEFAULT),
                      fluid=kw.get("fluid"), P_surface=kw.get("P_surface", m1.P_SURF))
    length = sum(p["md_bottom"]-p["md_top"] for p in h["pieces"])
    laminar = sum(p["md_bottom"]-p["md_top"] for p in h["pieces"] if p["annulus_regime"] == "laminar")
    return dict(spp_Pa=float(h["spp"]), over_pump_limit=bool(h["spp"] > m1.PUMP_LIMIT),
                annulus_laminar_fraction=laminar/length if length else np.nan)
