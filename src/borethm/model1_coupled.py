"""
model1_coupled.py
=================
MODEL 1, STAGE 2 -- coupled 1-D counterflow borehole heat exchanger.

Coaxial well (Eavor-like), z measured DOWNWARD along the hole from surface
(z=0) to bit (z=L). The string and hole come from a WellGeometry
(well_geometry.py); rock temperature and pressure are taken at true vertical
depth through its survey.
  * COLD fluid flows DOWN an insulated central pipe:   T_d(z)
  * HOT  fluid returns UP the annulus, against the rock: T_u(z)
  * rock wall temperature: T_rock(z) = T_surf + G*TVD(z), or a site profile

This routing is the crux of the "one loop does both" thesis: insulate the
downcomer so fluid reaches the bit COLD (tool survival + quench), while the
annulus harvests the rock's heat on the way up (the energy product).

Energy balances (per unit length), m_dot = mass flow in each leg:

  m_dot*cp_d * dT_d/dz =  UAi(z) * (T_u - T_d)
  m_dot*cp_u * dT_u/dz = -UAo(z) * (T_rock(z) - T_u) + UAi(z) * (T_u - T_d)

  UAi(z) [W/m/K] = centre<->annulus conductance per length: bore film, the
                   pipe wall's layers and the annulus film in series, weighted
                   by length between the pipe body and its bare tool joints
  UAo(z) [W/m/K] = rock<->annulus conductance per length: annulus film, any
                   casing and cement, and rock conduction in series

BCs:
  T_d(0) = T_inj
  T_u(L) = T_d(L) + Q_face/(m_dot*cp_L)          (face heat load at turnaround)

Water properties: IAPWS-95 via a precomputed table (water_table.py),
fully vectorized. The approximate property pressure is absolute:
P_of_z = P_surface + 10 MPa/km times true vertical depth, with a default
P_surface of 0.1 MPa absolute. The programme's gauge wall-pressure budget
is calculated separately by pressure.py.
"""
import numpy as np
from scipy.integrate import solve_bvp
from borethm import geo_constants as C
from borethm import rock_response as _rock
from borethm import water_table as wt
from borethm import fluids as fm
from borethm import physics as _physics
from borethm import well_geometry as wg
from borethm.well_geometry import WellGeometry

P_SURF = 1.0e5  # Pa, atmospheric at wellhead
P_OP = 5.0e6    # Pa, loop operating pressure for the surface heat-product calc
                # (keeps the hot return liquid; a pumped loop is pressurized).
                # Used only for that calculation; the drilling loop is open.
P_LIQUID = 5.0e6  # Pa, floor on the pressure at which the friction heating's
                  # liquid properties are taken (_friction_gradient)

def P_of_z(z, P_surface=P_SURF):
    """Hydrostatic pressure [Pa absolute] at true vertical depth z [m]:
    P_surface [Pa absolute] plus 10 MPa/km times z."""
    return P_surface + C.HYDROSTATIC_GRAD * z


def fluid_props(T_C, P_Pa, fluid=None):
    """rho, cp, mu, k of the circulating fluid: IAPWS-95 water, constant
    values from a dict with those keys, or an object with props(T, P)."""
    if fluid is None:
        return wt.props(T_C, P_Pa)
    if hasattr(fluid, "props"):
        return fluid.props(T_C, P_Pa)
    shape = np.broadcast(np.asarray(T_C), np.asarray(P_Pa)).shape
    return tuple(np.full(shape, float(fluid[q])) for q in ("rho", "cp", "mu", "k"))


def _cp(T_C, P_Pa, fluid=None):
    if fluid is None:
        return wt.CP(np.column_stack([np.clip(T_C, 1, 480), np.clip(P_Pa, 1e5, 220e6)]))
    return fluid_props(T_C, P_Pa, fluid)[1]


def h_dittus(m_dot, area, Dh, T_C, P_Pa, n=0.4, fluid=None):
    """Vectorized convective coefficient [W/m^2/K]. Laminar floor Nu=4.36."""
    rho, cp, mu, k = fluid_props(T_C, P_Pa, fluid)
    Gflux = m_dot / area
    Re = Gflux * Dh / mu
    Pr = cp * mu / k
    Nu = np.where(Re < 2300.0, 4.36, 0.023 * np.power(Re, 0.8) * np.power(Pr, n))
    return Nu * k / Dh


G_GRAV = 9.81
PUMP_LIMIT = 51.7e6          # Pa (7,500 psi), the limit used by Wu et al. (2025)
HOLE_CLEANING_V = 1.245      # m/s, around the drill pipe at FORGE 16B, 600 gal/min
                             # in 9-1/2-inch hole at 60-70 deg (data/materials.md)
BIT_TFA_DEFAULT = 7.759e-4   # m^2, eight 14/32-inch nozzles (FORGE 16B trial bits)
NOZZLE_CD = 0.95
SECONDS_PER_YEAR = 3.1536e7
BLEND = 1.0                 # m, width over which a change of geometry is ramped
T_EXPOSURE_FLOOR = 3600.0   # s
# Acceptance of a solution by its energy balance (energy_closure). Over the
# 2,774 FORGE 78B-32 and 58-32 drilling-window solves of the cooling
# counterfactuals the closure scale is at most 2.1e-4, with a median of about
# 1e-5; the solve's collocation tolerance is 1e-4. The tolerance is about five
# times the largest FORGE value.
ENERGY_CLOSURE_TOL = 1.0e-3
ENERGY_CLOSURE_DZ = 0.5     # m, interval of the closure's four-point Gauss-Legendre grid


def exposure_from_rop(md_bit, rop_m_per_h, t_circulating=0.0):
    """Exposure time t(s) [s] when the hole was drilled at a constant rate of
    penetration and has since circulated for t_circulating seconds: the wall at
    s has been exposed since the bit passed it."""
    v = rop_m_per_h / 3600.0
    return lambda s: (md_bit - np.asarray(s, float)) / v + t_circulating


def exposure_from_history(time_s, bit_md, t_now):
    """Exposure time t(s) [s] from a drilling record: times and bit depths. The
    wall at s was first exposed when the bit first reached s, which is taken
    from the running maximum of bit depth (reaming and trips don't reset it)."""
    time_s = np.asarray(time_s, float)
    deepest = np.maximum.accumulate(np.asarray(bit_md, float))

    def t(s):
        s = np.asarray(s, float)
        # first record at or below s, interpolated from the record before it
        i = np.clip(np.searchsorted(deepest, s, side="left"), 1, len(deepest) - 1)
        d0, d1 = deepest[i - 1], deepest[i]
        frac = np.where(d1 > d0, (s - d0) / np.where(d1 > d0, d1 - d0, 1.0), 1.0)
        return t_now - (time_s[i - 1] + np.clip(frac, 0, 1) * (time_s[i] - time_s[i - 1]))
    return t


def smooth_exposure(exposure, md_bit, dz=25.0):
    """A drilling record gives an exposure time with a kink at every record,
    which the collocation solve refines without end. Resample ln t every dz
    metres and join the points with a monotone cubic."""
    from scipy.interpolate import PchipInterpolator
    s = np.linspace(0.0, md_bit, max(int(np.ceil(md_bit / dz)), 2) + 1)
    f = PchipInterpolator(s, np.log(np.maximum(exposure(s), T_EXPOSURE_FLOOR)))
    return lambda z: np.exp(f(np.clip(np.asarray(z, float), 0.0, md_bit)))


# tried in order; the last two converge where the first four do not, as for
# FORGE 16B's BHA13 at 9,600 ft and 675 gal/min (validate_forge_pauses.py)
SEED_YEARS = (1 / 365, 1 / 52, 1 / 12, 1.0, 1 / 730, 3.0)


def solve_seeded(exposure, breaks=(), seeds=SEED_YEARS, **kw):
    """Solve with a depth-varying exposure, seeded from a solve with uniform
    exposure. A collocation solve can fail from one starting profile and
    converge from another; where it converges the answer is the same to
    within 0.01 C. So each seed in turn is tried, and the first converged
    result returned (or the last attempt, flagged unconverged). The uniform
    seed solves are returned too, as "seed"."""
    r = seed = None
    for t in seeds:
        seed = solve(**kw, t_years=t)
        if not seed["success"]:
            continue
        r = solve(**kw, exposure=exposure, breaks=breaks, init=seed)
        if r["success"]:
            break
    if r is None:
        r = solve(**kw, exposure=exposure, breaks=breaks)
    r["seed"] = seed
    return r


def exposure_breaks(exposure, md_bit, dz=1.0, jump=0.3):
    """Depths where an exposure-time function jumps (where the bit paused on a
    trip or a long stop): ln t changes by more than `jump` within dz metres.
    Passed to solve(breaks=...) so the solve is split there."""
    s = np.arange(0.0, md_bit + dz, dz)
    lt = np.log(np.maximum(exposure(s), T_EXPOSURE_FLOOR))
    i = np.nonzero(np.abs(np.diff(lt)) > jump)[0]
    return s[i] + 0.5 * dz


def exposure_seconds(z, t_years, exposure):
    """The time the rock term uses at each node. With exposure=None it is the
    constant t_years (floored at 1e-3 yr, as the model always has); otherwise
    exposure(z), floored at one hour.

    The original logarithmic rock term, r_inf = r + 2 sqrt(alpha t), only makes
    sense once 2 sqrt(alpha t) is well beyond the hole radius; at alpha ~1e-6
    m^2/s it is about 12 cm after an hour, comparable to a 10 cm hole, so
    shorter times were floored. The cylindrical response is valid at all
    times; the same floor is kept for both so that changing the response
    changes nothing else."""
    if exposure is None:
        return np.full_like(np.asarray(z, float), max(t_years, 1e-3) * SECONDS_PER_YEAR)
    return np.maximum(exposure(z), T_EXPOSURE_FLOOR)


# Annulus heat transfer. 'v1.6.0' is Dittus-Boelter on the plastic viscosity,
# with a laminar floor Nu = 4.36 below Re 2300, on both walls.
# 'herschel-bulkley' is the development candidate of entry 6 and
# 'herschel-bulkley-erge' that of entry 7 (annulus_films, _ANNULUS_SETTINGS).
ANNULUS_MODELS = ('v1.6.0', 'herschel-bulkley', 'herschel-bulkley-erge')
# Herschel-Bulkley candidates: transition band (fluids.BANDS) and the
# viscosity of the turbulent film coefficient ('wall' or 'plastic').
_ANNULUS_SETTINGS = {'herschel-bulkley': ('founargiotakis', 'wall'),
                     'herschel-bulkley-erge': ('erge', 'plastic')}

# Fully developed laminar flow in a concentric annulus, one wall at constant
# heat flux and the other insulated: Nusselt numbers on the hydraulic
# diameter at the heated inner wall (Nu_ii) and heated outer wall (Nu_oo)
# against r* = r_inner / r_outer. Lundberg, Reynolds and Kays (1963), NASA
# TN D-1972, table II.D.2.
_LAMINAR_R = np.array([0.05, 0.06, 0.08, 0.10, 0.20, 0.25, 0.30, 0.40, 0.50,
                       0.60, 0.70, 0.80, 0.90, 1.0])
_LAMINAR_NU_II = np.array([17.8113, 15.9335, 13.4681, 11.9058, 8.49892, 7.75348, 7.24116,
                           6.58331, 6.18102, 5.91176, 5.72215, 5.58, 5.47, 5.38461])
_LAMINAR_NU_OO = np.array([4.79198, 4.80322, 4.82070, 4.83421, 4.88259, 4.90475, 4.92801,
                           4.97918, 5.03655, 5.09922, 5.16653, 5.24, 5.31, 5.38461])


def gnielinski_annulus(Re, Pr, a, wall):
    """Turbulent Nusselt number on the hydraulic diameter for a concentric
    annulus of diameter ratio a = d_inner / d_outer, at the heated inner or
    outer wall (Gnielinski 2009, Heat Transfer Engineering 30(6), 431-436,
    eqs. 22-24):

        Re* = Re [(1 + a^2) ln a + (1 - a^2)] / [(1 - a)^2 ln a]
        f   = (1.8 log10 Re* - 1.5)^-2
        k1  = 1.07 + 900/Re - 0.63/(1 + 10 Pr)
        Nu  = (f/8) Re Pr / [k1 + 12.7 (f/8)^0.5 (Pr^(2/3) - 1)] F
        F   = 0.75 a^-0.17 (inner wall), 0.9 - 0.15 a^0.6 (outer wall)

    Gnielinski states it for Re > 1e4; his tube correlation of the same form
    holds from Re 4000 (Gnielinski 2013, Int. J. Heat Mass Transfer 63,
    134-140). The entrance factor (1 + (d_h/L)^(2/3)) is 1 for a well's
    length, and the wall-property ratio (Pr/Pr_w)^0.11 is not applied."""
    Re, Pr, a = (np.asarray(x, float) for x in (Re, Pr, a))
    re_star = Re * ((1 + a ** 2) * np.log(a) + (1 - a ** 2)) / ((1 - a) ** 2 * np.log(a))
    f = (1.8 * np.log10(re_star) - 1.5) ** -2.0
    k1 = 1.07 + 900.0 / Re - 0.63 / (1.0 + 10.0 * Pr)
    nu = f / 8.0 * Re * Pr / (k1 + 12.7 * np.sqrt(f / 8.0) * (Pr ** (2.0 / 3.0) - 1.0))
    if wall == 'inner':
        return nu * 0.75 * a ** -0.17
    if wall == 'outer':
        return nu * (0.9 - 0.15 * a ** 0.6)
    raise ValueError('wall must be inner or outer')


def annulus_films(m_dot, g, T_u, P, fluid=None, band='founargiotakis', viscosity='wall',
                  rotation=None, rpm=0.0):
    """Annulus film coefficients [W/m^2/K] at the drill-string wall and the
    hole wall, for annulus_models 'herschel-bulkley' (development entry 6:
    band 'founargiotakis', viscosity 'wall') and 'herschel-bulkley-erge'
    (entry 7: band 'erge', viscosity 'plastic').

    - Flow regime: the Herschel-Bulkley slot model of Founargiotakis et al.
      (2008) (fluids.hb_annulus), which the annulus pressure loss then uses
      too, with the mud's rheology (fluids.HerschelBulkley) at the local
      temperature; a fluid without one is Newtonian (tau_0 = 0, K = mu,
      n = 1). Its generalised Reynolds number sets the position in the
      transition band (fluids.transition_band at the local diameter ratio).
    - Turbulent: Gnielinski's annulus correlation (gnielinski_annulus) with
      Re and Pr on viscosity 'wall', the wall viscosity mu_w = tau_w /
      gamma_w of the slot model, or 'plastic', the plastic viscosity. The
      second follows the turbulent heat-transfer correlation for
      particulate suspensions (0.42 <= n <= 0.89) in Chhabra and Richardson
      (2008, eq. 6.55), on the Bingham plastic viscosity; for purely
      viscous fluids they give Yoo's on the Metzner-Reed viscosity. For a
      Newtonian fluid both are mu.
    - Laminar: the fully developed values of Lundberg, Reynolds and Kays
      (1963) for a heated inner and a heated outer wall at the local r*;
      Soares et al. (2003) found the inner-wall value insensitive to
      Herschel-Bulkley rheology.
    - In the band: linear in the generalised Re from the laminar value at
      Re1 to the turbulent one at Re2, the weights the friction factor uses,
      as Gnielinski (2013) interpolates between Re 2300 and 4000 in tubes.
      The turbulent value is taken at the local state, with its Reynolds
      number floored at 2300.
    """
    from borethm import fluids
    rho, cp, mu, k = fluid_props(T_u, P, fluid)
    area, dh = g["A_ann"], g["Dh_ann"]
    a = np.clip(g["r_out"] / g["r_wall"], _LAMINAR_R[0], 0.999)
    v = m_dot / (rho * area)
    rheology = getattr(fluid, 'rheology', None)
    if rheology is None:
        tau0, K, n = 0.0, mu, 1.0
    else:
        tau0, K, n = rheology.at(T_u, mu, fluid)
    state = fluids.hb_annulus(rho, tau0, K, n, v, dh, band=band, kappa=g["r_out"] / g["r_wall"])
    if viscosity not in ('wall', 'plastic'):
        raise ValueError('viscosity must be wall or plastic')
    blend, mu_w = state['blend'], (state['mu_w'] if viscosity == 'wall' else mu)
    re_w = np.maximum(rho * v * dh / mu_w, 2300.0)
    pr_w = cp * mu_w / k
    nusselt = {}
    for wall, table in (('inner', _LAMINAR_NU_II), ('outer', _LAMINAR_NU_OO)):
        nusselt[wall] = (np.interp(a, _LAMINAR_R, table), gnielinski_annulus(re_w, pr_w, a, wall))
    if rotation is not None and rpm:
        # Development entry 17: a rotating string (annulus_rotation.apply).
        from borethm import annulus_rotation as _rotation
        nusselt = _rotation.apply(rotation, rpm, nusselt, dict(
            rho=rho, cp=cp, k=k, mu_p=mu, mu_slot=state['mu_w'], v=v, dh=dh, a=a,
            r_string=g['r_out'], r_hole=g['r_wall'], blend=blend, tau0=tau0, K=K, n=n,
            band=band, kappa=g['r_out'] / g['r_wall'], viscosity=viscosity))
    out = []
    for wall in ('inner', 'outer'):
        laminar, turbulent = nusselt[wall]
        out.append(((1.0 - blend) * laminar + blend * turbulent) * k / dh)
    return out[0], out[1]


def conductances(z, T_d, T_u, m_dot, t_years, k_rock, geometry, exposure=None,
                 fluid=None, rhocp_rock=C.RHO_ROCK * C.CP_ROCK, geom_z=None,
                 film_mult=1.0, P_surface=P_SURF, rock_response='logarithmic',
                 annulus_model='v1.6.0', rotation=None, rpm=0.0):
    """Vectorized per-length UAi (centre<->annulus), UAo (rock<->annulus).
    geom_z, if given, is where the string and hole are looked up (a point inside
    the same piece), so that nodes on a piece boundary take that piece's geometry.
    rock_response is 'logarithmic' (the original quasi-steady term) or
    'cylinder' (the exact wall-temperature step response; see rock_response).
    annulus_model is one of ANNULUS_MODELS; the Herschel-Bulkley ones give the
    string wall and the hole wall their own film coefficients (annulus_films)."""
    g = geometry.at(z if geom_z is None else geom_z)
    g["tvd"] = geometry.survey.tvd(z)
    P = P_of_z(g["tvd"], P_surface)
    h_d = h_dittus(m_dot, g["A_bore"], g["Dh_bore"], T_d, P, fluid=fluid)
    if annulus_model in _ANNULUS_SETTINGS:
        band, viscosity = _ANNULUS_SETTINGS[annulus_model]
        h_string, h_hole = annulus_films(m_dot, g, T_u, P, fluid, band, viscosity, rotation, rpm)
        h_string, h_hole = film_mult * h_string, film_mult * h_hole
    elif annulus_model == 'v1.6.0':
        if rotation is not None:
            raise ValueError('annulus_rotation needs a Herschel-Bulkley annulus_model')
        h_string = h_hole = film_mult * h_dittus(m_dot, g["A_ann"], g["Dh_ann"], T_u, P, fluid=fluid)
    else:
        raise ValueError(f'annulus_model must be one of {ANNULUS_MODELS}')

    R_in = 1.0 / (h_d * 2 * np.pi * g["r_bore"])
    R_ao = 1.0 / (h_string * 2 * np.pi * g["r_out"])
    f = g["f_joint"]
    UAi = (1 - f) / (R_in + g["R_body"] + R_ao) + f / (R_in + g["R_joint"] + R_ao)

    alpha = k_rock / rhocp_rock
    t = exposure_seconds(z, t_years, exposure)
    r_inf = g["r_rock"] + 2.0 * np.sqrt(alpha * t)
    R_aw = 1.0 / (h_hole * 2 * np.pi * g["r_wall"])
    if rock_response == 'logarithmic':
        R_rock = np.log(r_inf / g["r_rock"]) / (2 * np.pi * k_rock)
    else:
        R_rock = _rock.resistance(t, alpha, g["r_rock"], k_rock, rock_response)
    UAo = 1.0 / (R_aw + g["R_hole"] + R_rock)
    return UAi, UAo, P



def _source_integral(source, L):
    """Integral over the well of a heat source per unit length [W]. A source
    with a knots attribute is linear between its knots, so including them
    makes the trapezoidal sum exact."""
    knots = np.asarray(getattr(source, 'knots', ()), float)
    z = np.unique(np.r_[np.linspace(0, L, 4001), knots[(knots > 0) & (knots < L)]])
    return float(np.trapezoid(np.asarray(source(z), float), z))

def energy_closure(res, m_dot, t_years, k_rock, geometry, exposure, fluid, rhocp_rock, film_mult,
                   P_surface, rock_response, annulus_model, Trock, Q_face, friction_heat, annulus_heat_W,
                   rotation=None, rpm=0.0):
    """Energy balance of a solved circulation [W].

    The heat the fluid gains, integrated along the string and up the annulus
    with c_p at the local temperature and pressure, is set against its
    sources: heat from the rock, integrated over the hole from the same
    conductances the solve uses; friction heat in the string and annulus and
    at the bit nozzles, as applied by the solve and recorded in
    res['energy_check']; the bit-face heat Q_face; and any annulus heat
    source. The closure scale is the absolute difference over the larger of
    the absolute gain and the sum of the absolute sources. A solution of the
    equations closes to the collocation accuracy; a solution reported
    converged that does not close is not accepted (ENERGY_CLOSURE_TOL).

    Not evaluated, and passed, where the solve's friction heat has no
    recorded terms: the legacy friction of hydraulics_model 'v1.5.0'.
    """
    if friction_heat:
        check = res.get('energy_check') or {}
        if 'applied_bore_W' not in check:
            return dict(evaluated=False, passed=True, status='no recorded friction terms',
                        tolerance=ENERGY_CLOSURE_TOL)
        friction = float(check['applied_bore_W']) + float(check['applied_annulus_W'])
        nozzle = float(check['nozzle_W'])
    else:
        friction = nozzle = 0.0
    L = geometry.md_bit
    n = max(int(np.ceil(L / ENERGY_CLOSURE_DZ)), 2)
    x, w = np.polynomial.legendre.leggauss(4)
    edges = np.linspace(0.0, L, n + 1)
    half = np.diff(edges) / 2
    z = ((edges[:-1] + edges[1:])[:, None] / 2 + half[:, None] * x).ravel()
    w = (half[:, None] * w).ravel()
    Td, Tu = res['sol'].sol(z)
    dTd, dTu = res['sol'].sol(z, 1)
    P = P_of_z(geometry.survey.tvd(z), P_surface)
    gain = float(np.sum(m_dot * (_cp(Td, P, fluid) * dTd - _cp(Tu, P, fluid) * dTu) * w))
    P_L = float(P_of_z(geometry.survey.tvd(L), P_surface))
    cp_L = float(_cp(np.array([res['Td'][-1]]), np.array([P_L]), fluid)[0])
    gain += m_dot * cp_L * float(res['Tu'][-1] - res['Td'][-1])
    _, UAo, _ = conductances(z, Td, Tu, m_dot, t_years, k_rock, geometry, exposure, fluid, rhocp_rock,
                             None, film_mult, P_surface, rock_response, annulus_model, rotation, rpm)
    rock = float(np.sum(UAo * (np.asarray(Trock(z), float) - Tu) * w))
    extra = 0.0 if annulus_heat_W is None else float(annulus_heat_W)
    closure = gain - (rock + friction + nozzle + Q_face + extra)
    scale = max(abs(gain), abs(rock) + abs(friction) + abs(nozzle) + abs(Q_face) + abs(extra), 1.0)
    fraction = abs(closure) / scale
    passed = bool(np.isfinite(fraction) and fraction <= ENERGY_CLOSURE_TOL)
    return dict(evaluated=True, passed=passed, gain_W=gain, rock_W=rock, friction_W=friction,
                nozzle_W=nozzle, face_W=float(Q_face), annulus_heat_W=extra, closure_W=closure,
                closure_scale_fraction=fraction, tolerance=ENERGY_CLOSURE_TOL,
                status='closes' if passed else 'energy balance does not close')


def solve(m_dot=2.0, T_inj=40.0, G=C.GEOTHERM_GRADIENT, T_surf=C.SURFACE_TEMP,
          target_rock_T=C.TARGET_ROCK_TEMP, Q_face=28000.0, t_years=1.0,
          pipe=None, k_rock=C.K_ROCK, n_nodes=160, verbose=True,
          geotherm=None, target_depth=None, geometry=None, exposure=None,
          fluid=None, rhocp_rock=C.RHO_ROCK * C.CP_ROCK, friction_heat=False,
          tfa=BIT_TFA_DEFAULT, film_mult=1.0, breaks=(), init=None, P_surface=P_SURF,
          hydraulics_model='v1.6.0', surface=None, transitions='abrupt',
          rock_response=None, annulus_heat=None, annulus_model=None,
          friction=None, roughness=None, physics=None, annulus_rotation=None, rotary_rpm=0.0):
    # physics: 'v1.8.0' (the default, also selected by None) or 'v1.7.0', the
    # defaults of annulus_model, friction, roughness, ordinary joints and tools
    # (physics.PRESETS). An explicit keyword overrides its row of the preset.
    # P_surface: pressure at the wellhead. Atmospheric by default; a closed,
    # pressurized loop (P_OP) keeps a return above 100 C liquid.
    # init: a previous solve() result whose profiles seed this one (continuation).
    # breaks: extra measured depths at which to split the solve, where a
    # coefficient jumps for a reason other than geometry (exposure_breaks).
    # film_mult: multiplier on the annulus film coefficient (a calibration knob).
    # annulus_rotation: None (the default) or a development candidate of entry 17
    # (annulus_rotation.CANDIDATES) for a rotating string; rotary_rpm is the
    # string's rotary speed. Zero rpm leaves the films unchanged.
    # rock_response: 'cylinder' (exact step response, the default with v1.6.0)
    # or 'logarithmic' (the original term, always used by v1.5.0).
    # annulus_heat: optional callable MD[m] -> W/m released into the annulus
    # fluid, such as rotary friction (rotary_heat). Not accepted by v1.5.0.
    # annulus_model: annulus heat transfer and annulus flow, one of
    # ANNULUS_MODELS: 'v1.6.0' (Dittus-Boelter; Bingham pressure loss with the
    # apparent-viscosity criterion) or 'herschel-bulkley' (entry 6: the
    # Founargiotakis slot model for the annulus pressure loss and flow regime,
    # with the fluid's Herschel-Bulkley rheology; Gnielinski's annulus
    # correlation on the wall viscosity and laminar annulus values, blended
    # over the same band) or 'herschel-bulkley-erge' (entry 7: the same with
    # the transition band of Erge et al. 2015 and Gnielinski on the plastic
    # viscosity).
    # v1.5.0 accepts only 'v1.6.0', which reproduces its calculation.
    # friction: Blasius (default) or Colebrook for pipe passages and the
    # original Bingham annulus. roughness is absolute roughness [m], accepted
    # only with Colebrook. The Herschel-Bulkley annulus is unchanged. Pressure
    # budgets inherit both settings from this result. Legacy heat stays Blasius.
    # friction_heat: add the heat dissipated by friction in the bore and annulus,
    # and across the bit nozzles (total flow area tfa), to the fluid. Off by
    # default, which is how the model was first calibrated.
    # fluid: constant fluid properties (see fluid_props); default IAPWS-95 water.
    # rhocp_rock: rock volumetric heat capacity [J/m^3/K], for its diffusivity.
    # exposure: optional callable MD[m]->seconds the wall has been exposed to
    # circulation (exposure_from_rop, exposure_from_history); else t_years everywhere.
    # geotherm: optional callable TVD[m]->T_rock[degC] (e.g. a layered site profile).
    # The well is either a full WellGeometry, or one pipe type in a vertical open
    # hole of the original radius, whose length is target_depth if a geotherm is
    # given, else the depth where T_surf + G z reaches target_rock_T.
    if geometry is None:
        if pipe is None:
            raise ValueError("name a pipe type, or give a WellGeometry")
        L = target_depth if geotherm is not None else (target_rock_T - T_surf) / G
        geometry = WellGeometry.single(L, pipe)
    elif pipe is not None:
        raise ValueError("give a pipe type or a WellGeometry, not both")
    L = geometry.md_bit
    from borethm import hydraulic_losses as hl
    if hydraulics_model not in ('v1.5.0','v1.6.0'):
        raise ValueError('hydraulics_model must be v1.5.0 or v1.6.0')
    settings = _physics.resolve(physics, annulus_model, friction, roughness, hydraulics_model)
    physics, annulus_model, friction, roughness = (settings[k] for k in ('physics', 'annulus_model', 'friction', 'roughness'))
    if settings['rheology_from_pv_yp'] and annulus_model in _ANNULUS_SETTINGS:
        fluid = fm.with_default_rheology(fluid)
    if rock_response is None:
        rock_response = 'logarithmic' if hydraulics_model == 'v1.5.0' else 'cylinder'
    if rock_response not in _rock.RESPONSES:
        raise ValueError(f'rock_response must be one of {_rock.RESPONSES}')
    if hydraulics_model == 'v1.5.0' and rock_response != 'logarithmic':
        raise ValueError('hydraulics_model v1.5.0 reproduces the original logarithmic rock response')
    if hydraulics_model == 'v1.5.0' and annulus_heat is not None:
        raise ValueError('hydraulics_model v1.5.0 accepts no annulus heat source')
    if annulus_model not in ANNULUS_MODELS:
        raise ValueError(f'annulus_model must be one of {ANNULUS_MODELS}')
    if hydraulics_model == 'v1.5.0' and annulus_model != 'v1.6.0':
        raise ValueError('hydraulics_model v1.5.0 accepts only annulus_model v1.6.0')
    if annulus_rotation is not None:
        from borethm import annulus_rotation as _rotation
        _rotation.check(annulus_rotation, rotary_rpm)
        if annulus_model not in _ANNULUS_SETTINGS:
            raise ValueError('annulus_rotation needs a Herschel-Bulkley annulus_model')
    regime = 'herschel-bulkley' if annulus_model in _ANNULUS_SETTINGS else 'apparent-viscosity'
    band = _ANNULUS_SETTINGS.get(annulus_model, ('founargiotakis',))[0]
    fm.check_friction(friction,roughness)
    if hydraulics_model=='v1.5.0':
        if friction != 'blasius' or roughness != 0:
            raise ValueError('hydraulics_model v1.5.0 heat accepts only blasius with zero roughness')
        hl.check_legacy(geometry,surface,transitions)
        loss_model=None
    else:
        loss_model=hl.LossModel(geometry,friction=friction,transitions=transitions,regime=regime,band=band,roughness=roughness,physics=physics)
    T_tvd = geotherm if geotherm is not None else (lambda d: T_surf + G * d)
    Trock = lambda zz: T_tvd(geometry.survey.tvd(zz))
    z = np.linspace(0, L, n_nodes)
    P_L = float(P_of_z(geometry.survey.tvd(L), P_surface))

    def derivs(zz, Td, Tu, geom_z=None):
        UAi, UAo, P = conductances(zz, Td, Tu, m_dot, t_years, k_rock, geometry, exposure,
                                   fluid, rhocp_rock, geom_z, film_mult, P_surface,
                                   rock_response, annulus_model, annulus_rotation, rotary_rpm)
        cpd = _cp(Td, P, fluid)
        cpu = _cp(Tu, P, fluid)
        dTd = UAi * (Tu - Td) / (m_dot * cpd)
        dTu = (-UAo * (Trock(zz) - Tu) + UAi * (Tu - Td)) / (m_dot * cpu)
        if friction_heat and loss_model is None:
            g = geometry.at(zz if geom_z is None else geom_z)
            dTd = dTd + _friction_gradient(m_dot, Td, P, g["A_bore"], g["Dh_bore"], fluid) / cpd
            dTu = dTu - _friction_gradient(m_dot, Tu, P, g["A_ann"], g["Dh_ann"], fluid) / cpu
        return dTd, dTu

    def dT_face(Td_L):
        cp_L = float((wt.cp if fluid is None else
                      lambda T, P: fluid_props(T, P, fluid)[1])(np.array([Td_L]), np.array([P_L]))[0])
        dT = Q_face / (m_dot * cp_L)
        if friction_heat:
            property_P=P_L if loss_model is None else max(P_L,P_LIQUID)
            rho_L = float(np.ravel(fluid_props(np.array([Td_L]), np.array([property_P]), fluid)[0])[0])
            dT += nozzle_dp(m_dot, rho_L, tfa) / (rho_L * cp_L)
        return dT

    # Where the string or hole changes, the coefficients would jump, which the
    # collocation solve can't resolve. Across each change they are ramped
    # linearly over BLEND metres instead: within half of it either side, the
    # derivatives are blended between the geometry above and below.
    top, bottom = _pieces(geometry, breaks)
    changes = top[1:]
    # New serial assemblies can contain several components inside one ramp.
    # Sequential two-sided assignments are discontinuous where those ramps
    # overlap. Blend the same per-piece equations with occupancy weights there.
    overlapping = len(changes)>1 and np.any(np.diff(changes)<BLEND)
    blend_top, blend_bottom = ((top, bottom) if loss_model is None else
                               (loss_model.top, loss_model.bottom))

    def odes(zz, y):
        dTd, dTu = derivs(zz, y[0], y[1])
        for b in (() if overlapping else changes):
            m = np.abs(zz - b) < 0.5 * BLEND
            if m.any():
                zm = zz[m]
                aL = derivs(zm, y[0][m], y[1][m], np.full_like(zm, b - BLEND))
                aR = derivs(zm, y[0][m], y[1][m], np.full_like(zm, b + BLEND))
                w = (zm - b) / BLEND + 0.5
                dTd[m] = (1 - w) * aL[0] + w * aR[0]
                dTu[m] = (1 - w) * aL[1] + w * aR[1]
        if overlapping:
            width=min(BLEND,L)
            near=np.zeros(zz.shape,bool)
            for boundary in blend_top[1:]:
                near |= np.abs(zz-boundary)<width/2
            dTd[near]=0.;dTu[near]=0.
            for lower,upper in zip(blend_top,blend_bottom):
                weight=np.zeros_like(zz)
                for left,right in ((lower,upper),(-upper,-lower),(2*L-upper,2*L-lower)):
                    weight+=np.maximum(0.,np.minimum(zz+width/2,right)-np.maximum(zz-width/2,left))/width
                mask=near & (weight>0)
                if np.any(mask):
                    values=derivs(zz[mask],y[0][mask],y[1][mask],np.full(mask.sum(),(lower+upper)/2))
                    dTd[mask]+=weight[mask]*values[0]
                    dTu[mask]+=weight[mask]*values[1]
        if friction_heat and loss_model is not None:
            # Hydraulic sources have their own conservative piece weights.
            # Do not apply the thermal geometry blend a second time.
            hd,hu=hl.heat_gradients(loss_model,zz,y[0],y[1],m_dot,fluid,P_surface)
            dTd+=hd
            dTu+=hu
        if annulus_heat is not None:
            P = P_of_z(geometry.survey.tvd(zz), P_surface)
            dTu -= np.asarray(annulus_heat(zz), float) / (m_dot * _cp(y[1], P, fluid))
        return np.vstack([dTd, dTu])

    def bc(ya, yb):
        return np.array([ya[0] - T_inj, yb[1] - yb[0] - dT_face(yb[0])])

    if len(changes):
        z = np.unique(np.concatenate([z, changes - 0.5 * BLEND, changes + 0.5 * BLEND]))
        # Short end components can put ramp endpoints outside the well.
        # Keep both boundary conditions at the specified physical ends.
        z = z[(z >= 0.) & (z <= L)]
    y0 = np.vstack([np.interp(z, [0, L], [T_inj, T_inj + 30]),
                    np.interp(z, [0, L], [T_inj + 30, target_rock_T * 0.7])]) \
        if init is None else np.vstack([np.interp(z, init["z"], init["Td"]),
                                        np.interp(z, init["z"], init["Tu"])])
    # Retain the original profile and default boundary-condition tolerances.
    # Power-balance diagnostics do not define solver convergence.
    sol = solve_bvp(odes, bc, z, y0, max_nodes=20000, tol=1e-4)
    sol_at = sol.sol

    zz = np.linspace(0, L, 400)
    Td, Tu = sol_at(zz)
    # Heat delivered to the surface plant. The loop is PRESSURIZED, so the hot
    # return stays liquid (evaluating cp at 1 atm would wrongly treat >100 C
    # return as steam, cp~2000, halving the result). Use the loop operating
    # pressure P_OP and the mean temperature of the product stream.
    T_prod = np.array([0.5 * (Tu[0] + Td[0])])
    cp_prod = float(wt.cp(T_prod, np.array([P_OP]))[0]) if fluid is None else \
        float(np.ravel(fluid_props(T_prod, np.array([P_OP]), fluid)[1])[0])
    Q_product = m_dot * cp_prod * (Tu[0] - Td[0])

    Trock_arr = np.array([Trock(zi) for zi in zz]) if geotherm is not None else Trock(zz)
    res = dict(sol=sol, z=zz, Td=Td, Tu=Tu, Trock=Trock_arr, L=L, geometry=geometry,
               T_bottom_delivered=Td[-1], T_return_surface=Tu[0],
               Q_product=Q_product, m_dot=m_dot,
               # a solution outside the water table's range (above 480 C) is spurious
               success=bool(sol.success and max(Td.max(), Tu.max()) < 480.0),
               P_bottom=P_L,hydraulics_model=hydraulics_model,rock_response=rock_response,
               annulus_model=annulus_model,friction=friction,roughness=roughness,
               annulus_heat_W=(None if annulus_heat is None else _source_integral(annulus_heat, L)),
               surface=surface,transitions=transitions,physics=physics,physics_settings=settings,
               tool_warnings=[] if loss_model is None else [f for f in loss_model.tool_flags if f.startswith('tool_default_')])
    if annulus_rotation is not None:
        res.update(annulus_rotation=annulus_rotation, rotary_rpm=float(rotary_rpm))
    if loss_model is not None:
        if friction_heat:
            try:
                res['energy_check']=hl.energy_check(loss_model,res,fluid,Q_face,tfa,P_surface)
            except Exception as error:
                res['energy_check']=dict(enabled=True,passed=False,flagged=True,
                    status='diagnostic unavailable',error=f'{type(error).__name__}: {error}')
        else:
            res['energy_check']=dict(enabled=False,status='friction heating disabled')
    if res['success']:
        res['energy_closure'] = energy_closure(res, m_dot, t_years, k_rock, geometry, exposure, fluid,
                                               rhocp_rock, film_mult, P_surface, rock_response, annulus_model,
                                               Trock, Q_face, friction_heat, res['annulus_heat_W'],
                                               annulus_rotation, rotary_rpm)
        res['success'] = res['energy_closure']['passed']
    else:
        res['energy_closure'] = dict(evaluated=False, passed=False, status='not converged',
                                     tolerance=ENERGY_CLOSURE_TOL)
    if verbose:
        _print(res, T_inj, Q_face, t_years if exposure is None else "by depth")
    return res


def colebrook_smooth(Re, n_iter=30):
    """Darcy friction factor for a smooth pipe (Colebrook at zero roughness)."""
    Re = np.asarray(Re, float)
    f = 0.316 * Re ** -0.25
    for _ in range(n_iter):
        f = (-2.0 * np.log10(2.51 / (Re * np.sqrt(f)))) ** -2
    return f


def friction_factor(Re, model="blasius", relative_roughness=0.):
    """Darcy factor: 64/Re below 2300, else Blasius or Colebrook.

    relative_roughness is epsilon/D and is used only by Colebrook.
    """
    Re = np.asarray(Re, float)
    turb = fm.colebrook(np.maximum(Re, 2300.0), relative_roughness) if model == "colebrook" \
        else 0.316 * np.maximum(Re, 1.0) ** -0.25
    return np.where(Re < 2300.0, 64.0 / np.maximum(Re, 1e-12), turb)


def nozzle_dp(m_dot, rho, tfa=BIT_TFA_DEFAULT, cd=NOZZLE_CD):
    """Pressure drop across the bit nozzles [Pa]."""
    Q = m_dot / rho
    return rho * Q ** 2 / (2 * cd ** 2 * tfa ** 2)


def _friction_gradient(m_dot, T, P, area, Dh, fluid=None):
    """Friction pressure gradient divided by density, |dp/dz| / rho [J/kg/m]:
    the heat dissipated per unit mass of fluid per metre. The circulating
    fluid is liquid, so its properties are taken at no less than P_LIQUID:
    otherwise a solver iterate above 100 C near the surface picks up steam's
    density and viscosity, and the friction heat runs away."""
    rho, _, mu, _ = fluid_props(np.clip(T, 1, 480), np.maximum(P, P_LIQUID), fluid)
    v = m_dot / (rho * area)
    f = friction_factor(rho * v * Dh / mu)
    return f * v ** 2 / (2 * Dh)


def _pieces(geometry, breaks=()):
    """Measured-depth pieces of constant geometry: cut at segment ends and
    hole intervals, and at any extra breaks."""
    L = geometry.md_bit
    cuts = np.unique(np.concatenate([[0.0, L], geometry._seg_ends,
                                     [h.md_top for h in geometry.hole],
                                     np.asarray(breaks, float)]))
    cuts = cuts[(cuts >= 0) & (cuts <= L)]
    cuts = cuts[np.concatenate([[True], np.diff(cuts) > 1e-6])]
    return cuts[:-1], cuts[1:]


def _hydraulics_v150(m_dot, geometry, result=None, T_avg=80.0, tfa=BIT_TFA_DEFAULT,
               friction="blasius", bit=True, fluid=None, P_surface=P_SURF):
    """Pressure losses along the string and annulus, bit nozzle loss,
    standpipe pressure and annular velocity.

    With a circulating_temperatures result, water properties use each piece's
    bore or annulus temperature and the approximate absolute pressure
    P_surface + 10,000 Pa/m times true vertical depth. The standpipe pressure
    includes the buoyancy of the hot annulus against the cold bore. Without
    one, properties are at T_avg and mid-depth pressure throughout.

      SPP = dP_string + dP_bit + dP_annulus + integral (rho_ann - rho_bore) g dTVD

    The first two arguments, m_dot [kg/s] and geometry [WellGeometry],
    are required. result is a circulating_temperatures result; T_avg is
    degrees C, tfa is m2 and P_surface is Pa absolute, default 100,000 Pa.
    bit enables nozzle loss;
    friction selects the friction law. fluid=None uses water; otherwise
    use a constant property dictionary or an object providing props.
    Return a dictionary with dp_string, dp_annulus, dp_bit, dp_buoyancy and
    spp [Pa as pressure differences]. The per-piece dp_bore and dp_ann
    entries are also pressure differences [Pa]. Other outputs include
    annular velocities [m/s], hydraulic pump power [W], and flow diagnostics.
    """
    top, bot = _pieces(geometry)
    mid = 0.5 * (top + bot)
    g = geometry.at(mid)
    dtvd = geometry.survey.tvd(bot) - geometry.survey.tvd(top)
    if result is None:
        P = P_of_z(geometry.survey.tvd(geometry.md_bit / 2), P_surface)
        rho, _, mu, _ = (float(np.ravel(x)[0]) for x in
                         fluid_props(np.array([T_avg]), np.array([P]), fluid))
        rho_b = rho_a = np.full_like(mid, rho)
        mu_b = mu_a = np.full_like(mid, mu)
        rho_bit = rho
    else:
        P = P_of_z(g["tvd"], P_surface)
        T_b = np.interp(mid, result["z"], result["Td"])
        T_a = np.interp(mid, result["z"], result["Tu"])
        rho_b, _, mu_b, _ = fluid_props(T_b, P, fluid)
        rho_a, _, mu_a, _ = fluid_props(T_a, P, fluid)
        rho_bit = float(rho_b[-1])

    tau_y = getattr(fluid, "yield_point", 0.0)

    def loss(rho, mu, area, Dh, annulus):
        v = m_dot / (rho * area)
        if tau_y > 0.0:     # a Bingham plastic (fluids.Mud)
            from borethm import fluids
            return fluids.bingham_gradient(rho, mu, tau_y, v, Dh, annulus)[0] * (bot - top), v
        f = friction_factor(rho * v * Dh / mu, friction)
        return f * ((bot - top) / Dh) * 0.5 * rho * v ** 2, v

    dp_bore, _ = loss(rho_b, mu_b, g["A_bore"], g["Dh_bore"], False)
    dp_ann, v_ann = loss(rho_a, mu_a, g["A_ann"], g["Dh_ann"], True)
    dp_bit = nozzle_dp(m_dot, rho_bit, tfa) if bit else 0.0
    dp_buoy = float(np.sum((rho_a - rho_b) * G_GRAV * dtvd))
    spp = float(dp_bore.sum() + dp_ann.sum()) + dp_bit + dp_buoy
    return dict(
        pieces=[dict(md_top=a, md_bottom=b, dp_bore=x, dp_ann=y, v_ann=v)
                for a, b, x, y, v in zip(top, bot, dp_bore, dp_ann, v_ann)],
        dp_string=float(dp_bore.sum()), dp_annulus=float(dp_ann.sum()),
        dp_bit=dp_bit, dp_buoyancy=dp_buoy, spp=spp,
        over_pump_limit=spp > PUMP_LIMIT,
        v_ann_min=float(v_ann.min()), cleans_hole=float(v_ann.min()) >= HOLE_CLEANING_V,
        pump_power=spp * m_dot / float(np.mean(rho_b)))


def hydraulics(m_dot, geometry, result=None, T_avg=80.0, tfa=BIT_TFA_DEFAULT,
               friction=None, bit=True, fluid=None, P_surface=P_SURF,
               hydraulics_model=None, surface=None, transitions=None, annulus_model=None, roughness=None,
               physics=None):
    """Pressure budget [Pa] with named pressure/heat loss terms.

    Existing arguments retain their order and units. New calls use
    v1.6.0; a supplied circulation result supplies its mode and surface
    and friction settings unless overridden. Use hydraulics_model='v1.5.0' for the
    exact legacy midpoint calculation, which rejects new loss inputs.
    surface is a SurfaceLoss or None; an explicit coefficient of zero
    disables an inherited surface allowance. transitions is abrupt or
    gradual (zero geometric-local loss). friction=None and roughness=None
    inherit the circulation result's values, or Blasius and zero when no result
    is supplied, under physics v1.7.0. Under the default physics v1.8.0 they
    are Colebrook and zero. A result's physics is inherited as well.
    Explicit values override inheritance; non-zero roughness
    requires Colebrook. An override gives a pressure diagnostic at the supplied
    temperature profile, which was solved with its recorded options. See
    [entry 10](https://github.com/ldocallaghan/BoreTHM/blob/main/validation/model-development/LOG.md#31-october-2026-entry-10-sourced-pressure-options)
    for the friction sources and equipment uncertainties.
    """
    from borethm import hydraulic_losses as hl
    mode=hydraulics_model or (result or {}).get('hydraulics_model','v1.6.0')
    settings=_physics.resolve(physics if physics is not None else (result or {}).get('physics'),
                              hydraulics_model=mode)
    physics=settings['physics']
    friction=friction if friction is not None else (result or {}).get('friction',settings['friction'])
    roughness=roughness if roughness is not None else (result or {}).get('roughness',settings['roughness'])
    fm.check_friction(friction,roughness)
    surface=surface if surface is not None else (result or {}).get('surface')
    transitions=transitions or (result or {}).get('transitions','abrupt')
    annulus_model=annulus_model or (result or {}).get('annulus_model',settings['annulus_model'])
    if annulus_model not in ANNULUS_MODELS:
        raise ValueError(f'annulus_model must be one of {ANNULUS_MODELS}')
    if mode=='v1.5.0':
        if roughness != 0:
            raise ValueError('hydraulics_model v1.5.0 accepts no roughness input')
        hl.check_legacy(geometry,surface,transitions)
        if annulus_model!='v1.6.0':
            raise ValueError('hydraulics_model v1.5.0 accepts only annulus_model v1.6.0')
        return _hydraulics_v150(m_dot,geometry,result,T_avg,tfa,friction,bit,fluid,P_surface)
    if mode!='v1.6.0':
        raise ValueError('hydraulics_model must be v1.5.0 or v1.6.0')
    regime='herschel-bulkley' if annulus_model in _ANNULUS_SETTINGS else 'apparent-viscosity'
    band=_ANNULUS_SETTINGS.get(annulus_model,('founargiotakis',))[0]
    if settings['rheology_from_pv_yp'] and annulus_model in _ANNULUS_SETTINGS:
        fluid=fm.with_default_rheology(fluid)
    return hl.hydraulics(m_dot,geometry,result,T_avg,tfa,friction,bit,fluid,P_surface,surface,transitions,
                         regime=regime,band=band,roughness=roughness,physics=physics)


def pump_power(m_dot, L=None, T_avg=80.0, geometry=None):
    """Friction power and pressure drop down the bore and up the annulus, at
    T_avg and mid-depth pressure, without the bit. geometry=None is the
    original coaxial layout over length L."""
    if geometry is None:
        geometry = WellGeometry.single(L, wg.LEGACY_VACUUM)  # only the radii matter
    h = hydraulics(m_dot, geometry, T_avg=T_avg, bit=False)
    dP = h["dp_string"] + h["dp_annulus"]
    P = P_of_z(geometry.survey.tvd(geometry.md_bit / 2))
    rho = float(wt.props(np.array([T_avg]), np.array([P]))[0][0])
    return dP * (m_dot / rho), dP


def _print(r, T_inj, Q_face, t_years):
    print("=" * 72)
    print("COUPLED 1-D COUNTERFLOW BOREHOLE  (Model 1, stage 2)")
    print("=" * 72)
    print(f"  Depth L                 : {r['L']/1000:.1f} km   (bottom rock {r['Trock'][-1]:.0f} C)")
    print(f"  Mass flow (per leg)     : {r['m_dot']:.2f} kg/s")
    pipes = ", ".join(dict.fromkeys(seg.pipe.name for seg in r["geometry"].string))
    print(f"  Injection temp          : {T_inj:.0f} C ; pipe: {pipes} ; t={t_years}{' yr' if isinstance(t_years, (int, float)) else ''}")
    print(f"  Face heat load Q_face   : {Q_face/1000:.1f} kW")
    print(f"  BVP converged           : {r['success']}  (P_bottom {r['P_bottom']/1e6:.0f} MPa)")
    print("-" * 72)
    pp, dP = pump_power(r['m_dot'], geometry=r['geometry'])
    ok = r['T_bottom_delivered'] < C.BHA_SURVIVAL_TEMP
    print(f"  >> Bit-delivered temp T_d(L) : {r['T_bottom_delivered']:6.1f} C   "
          f"(ceiling {C.BHA_SURVIVAL_TEMP:.0f} C)  {'OK' if ok else 'FAIL'}")
    print(f"  >> Return temp at surface    : {r['T_return_surface']:6.1f} C")
    print(f"  >> Thermal power exported    : {r['Q_product']/1e6:6.2f} MW_th")
    print(f"  >> Pump (friction) power     : {pp/1e3:6.1f} kW   (dP~{dP/1e6:.1f} MPa)")
    if pp > 0:
        print(f"  >> Thermal/pump ratio        : {r['Q_product']/max(pp,1):6.0f}x")
    print("=" * 72)


if __name__ == "__main__":
    import sys; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    solve(m_dot=2.0, T_inj=40.0, Q_face=28000.0, t_years=1.0, pipe=wg.LEGACY_VACUUM)
    print("\n### mass-flow sweep (legacy vacuum tubing, t=1yr) ###")
    print(f"{'m_dot':>7}{'T_bit[C]':>10}{'T_surf[C]':>11}{'Q_MWth':>9}{'pump_kW':>9}{'conv':>6}")
    for md in (0.5, 1.0, 2.0, 5.0, 10.0, 20.0):
        r = solve(m_dot=md, t_years=1.0, pipe=wg.LEGACY_VACUUM, verbose=False)
        pp, _ = pump_power(md, geometry=r["geometry"])
        print(f"{md:7.1f}{r['T_bottom_delivered']:10.1f}{r['T_return_surface']:11.1f}"
              f"{r['Q_product']/1e6:9.2f}{pp/1e3:9.1f}{str(r['success']):>6}")
    print("\n### pipe type (m_dot=2 kg/s) ###")
    print(f"{'pipe':>32}{'T_bit[C]':>10}{'Q_MWth':>9}")
    for p in wg.PIPE_TYPES.values():
        r = solve(m_dot=2.0, pipe=p, verbose=False)
        print(f"{p.name:>32}{r['T_bottom_delivered']:10.1f}{r['Q_product']/1e6:9.2f}")
    print("\n### operating-time sensitivity (rock cooldown, m_dot=2 kg/s) ###")
    print(f"{'years':>8}{'T_bit[C]':>10}{'Q_MWth':>9}")
    for ty in (0.1, 1.0, 5.0, 30.0):
        r = solve(m_dot=2.0, t_years=ty, pipe=wg.LEGACY_VACUUM, verbose=False)
        print(f"{ty:8.1f}{r['T_bottom_delivered']:10.1f}{r['Q_product']/1e6:9.2f}")
