"""Annulus regime, films and conductances along a solved well, and the diagnostic patches of entry 16.

The quantities are those the solve itself uses: `fluids.hb_annulus` with the
arguments of `model1_coupled.annulus_films`, the films of `annulus_films`,
the bore film of `model1_coupled.h_dittus` and the conductances of
`model1_coupled.conductances`.

`patched` replaces one quantity by case A's value at each depth for the
diagnostic runs. It changes functions inside this process only. It is a
diagnostic and is offered as no model.
"""
from contextlib import contextmanager

import numpy as np

from borethm import fluids, model1_coupled as m1, geo_constants as C

LBF = fluids.LBF_100FT2


def solve_fluid(result, fluid):
    """The fluid as the solve used it: with the default rheology attached where the physics does so."""
    if result["physics_settings"]["rheology_from_pv_yp"] and result["annulus_model"] in m1._ANNULUS_SETTINGS:
        return fluids.with_default_rheology(fluid)
    return fluid


def grid(L, step):
    z = np.arange(0.0, L, step)
    return np.r_[z, L] if z[-1] < L else z


def regime(z, tu, m_dot, geometry, fluid, P_surface=m1.P_SURF, band="erge"):
    """Slot-model state of the annulus at measured depths z with annulus temperatures tu.

    fluid must carry a rheology (`solve_fluid`); without one the fluid is Newtonian.
    """
    g = geometry.at(z)
    P = m1.P_of_z(geometry.survey.tvd(z), P_surface)
    rho, cp, mu, k = m1.fluid_props(tu, P, fluid)
    v = m_dot/(rho*g["A_ann"])
    rheology = getattr(fluid, "rheology", None)
    if rheology is None:
        tau0, K, n = np.zeros_like(tu), mu, np.ones_like(tu)
    else:
        tau0, K, n = rheology.at(tu, mu, fluid)
    kappa = g["r_out"]/g["r_wall"]
    state = fluids.hb_annulus(rho, tau0, K, n, v, g["Dh_ann"], band=band, kappa=kappa)
    return dict(P=P, rho=rho, cp=cp, mu=mu, k=k, v=v, tau0=tau0, K=K*np.ones_like(tu), n=n*np.ones_like(tu),
                kappa=kappa, dh=g["Dh_ann"], r_out=g["r_out"], r_wall=g["r_wall"], **state)


def profile(result, kw, exposure, z):
    """Regime, rheology, films, conductances and heat flows per unit length at measured depths z."""
    geometry = kw["geometry"]
    fluid = solve_fluid(result, kw.get("fluid"))
    model = result["annulus_model"]
    P_s = kw.get("P_surface", m1.P_SURF)
    td, tu = result["sol"].sol(z)
    # The regime is always that of the default physics, on the fluid's rheology or the default conversion,
    # so that the laminar share means the same under every annulus model.
    st = regime(z, tu, kw["m_dot"], geometry, fluids.with_default_rheology(fluid), P_s, band="erge")
    g = geometry.at(z)
    out = dict(md_m=z, tvd_m=geometry.survey.tvd(z), Td_C=td, Tu_C=tu,
               re_generalised=st["re"], re1=st["re1"], re2=st["re2"], blend=st["blend"], n_prime=st["n_prime"],
               pv_mPa_s=st["mu"]*1e3, K_Pa_sn=st["K"], n=st["n"], tau0_Pa=st["tau0"],
               yp_stored_lbf_100ft2=np.full_like(z, getattr(kw.get("fluid"), "yield_point", 0.0)/LBF),
               mu_wall_mPa_s=st["mu_w"]*1e3, velocity_m_s=st["v"], dh_m=st["dh"], kappa=st["kappa"],
               rho_kg_m3=st["rho"], cp_J_kgK=st["cp"], k_W_mK=st["k"], r_string_m=st["r_out"], r_hole_m=st["r_wall"])
    pv_ref = getattr(fluid, "pv_ref", None)
    if pv_ref:
        # The part of the stress that YP gives scales with PV(T)/PV_ref in the default conversion.
        out["yp_effective_lbf_100ft2"] = out["yp_stored_lbf_100ft2"]*st["mu"]/pv_ref
    if model in m1._ANNULUS_SETTINGS:
        band, viscosity = m1._ANNULUS_SETTINGS[model]
        h_string, h_hole = m1.annulus_films(kw["m_dot"], g, tu, st["P"], fluid, band, viscosity)
        if band != "erge":
            out["blend_model"] = regime(z, tu, kw["m_dot"], geometry, fluid, P_s, band=band)["blend"]
        else:
            out["blend_model"] = st["blend"]
    else:
        h_string = h_hole = m1.h_dittus(kw["m_dot"], g["A_ann"], g["Dh_ann"], tu, st["P"], fluid=fluid)
        re_n = kw["m_dot"]*g["Dh_ann"]/(g["A_ann"]*st["mu"])
        out["blend_model"] = (re_n >= 2300.0).astype(float)
    film_mult = kw.get("film_mult", 1.0)
    out["h_inner_W_m2K"] = film_mult*h_string
    out["h_outer_W_m2K"] = film_mult*h_hole
    rho_d, cp_d, mu_d, k_d = m1.fluid_props(td, st["P"], fluid)
    out["re_bore"] = kw["m_dot"]*g["Dh_bore"]/(g["A_bore"]*mu_d)
    out["h_bore_W_m2K"] = m1.h_dittus(kw["m_dot"], g["A_bore"], g["Dh_bore"], td, st["P"], fluid=fluid)
    UAi, UAo, _ = m1.conductances(z, td, tu, kw["m_dot"], kw.get("t_years", 1.0), kw.get("k_rock", C.K_ROCK),
                                  geometry, exposure, fluid, kw.get("rhocp_rock", C.RHO_ROCK*C.CP_ROCK), None,
                                  film_mult, P_s, result["rock_response"], model)
    t_rock = kw["geotherm"](geometry.survey.tvd(z))
    out |= dict(UA_annulus_string_W_mK=UAi, UA_rock_annulus_W_mK=UAo, T_rock_C=t_rock,
                q_annulus_to_string_W_m=UAi*(tu-td), q_rock_to_annulus_W_m=UAo*(t_rock-tu))
    return out


def shares(prof):
    """Laminar share (blend below 0.5) and length-weighted mean and median blend over a uniform grid."""
    b = np.asarray(prof["blend"])
    return dict(laminar_share=float(np.mean(b < 0.5)), mean_blend=float(np.mean(b)),
                median_blend=float(np.median(b)), blend_at_bit=float(b[-1]))


@contextmanager
def patched(kind, z_ref, values):
    """Diagnostic: give the annulus films case A's value at each depth.

    kind is 'blend' (the weight of the turbulent film), 'inner' (the
    inner-wall film), 'outer' (the outer-wall film) or 'bore' (the bore
    film). z_ref and values are case A's profile in measured depth. The
    friction heat and pressure loss are not changed.
    """
    original_conductances, original_films, original_dittus = m1.conductances, m1.annulus_films, m1.h_dittus
    original_hb = fluids.hb_annulus
    depth = {}

    def at(z):
        return np.interp(np.asarray(z, float), z_ref, values)

    def conductances(z, *args, **kwargs):
        depth["z"] = np.asarray(z, float)
        if kind == "bore":
            m1.h_dittus = lambda *a, **k: at(depth["z"])
            try:
                return original_conductances(z, *args, **kwargs)
            finally:
                m1.h_dittus = original_dittus
        return original_conductances(z, *args, **kwargs)

    def films(*args, **kwargs):
        if kind == "blend":
            def hb(*a, **k):
                state = original_hb(*a, **k)
                state = dict(state)
                state["blend"] = at(depth["z"])*np.ones_like(state["blend"])
                return state
            fluids.hb_annulus = hb
            try:
                return original_films(*args, **kwargs)
            finally:
                fluids.hb_annulus = original_hb
        h_string, h_hole = original_films(*args, **kwargs)
        if kind == "inner":
            return at(depth["z"])*np.ones_like(h_string), h_hole
        if kind == "outer":
            return h_string, at(depth["z"])*np.ones_like(h_hole)
        return h_string, h_hole

    if kind not in ("blend", "inner", "outer", "bore"):
        raise ValueError(kind)
    m1.conductances, m1.annulus_films = conductances, films
    try:
        yield
    finally:
        m1.conductances, m1.annulus_films, m1.h_dittus = original_conductances, original_films, original_dittus
        fluids.hb_annulus = original_hb
