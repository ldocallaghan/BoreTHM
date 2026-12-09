"""Development entry 17: the effect of a rotating drill string on the annulus film coefficients.

`model1_coupled.annulus_films` gives each wall of the annulus a laminar and a
turbulent Nusselt number on the hydraulic diameter, and blends them with the
weight of the flow regime. With `annulus_rotation` set to one of CANDIDATES
and a rotary speed above zero, `apply` changes the Nusselt numbers of the
inner wall, the drill string, by a candidate's rule for a rotating inner
cylinder. The outer wall is unchanged. With None, or zero rpm, the films are
unchanged. Neither candidate is a default.

Both candidates come from Tachibana, F. and Fukui, S. (1964), Convective
heat transfer of the rotational and axial flow between two concentric
cylinders, Bull. JSME 7(26), 385-391, measured with a heated rotating inner
cylinder and an axial flow of air over Taylor numbers 71 to 3,415 and axial
Reynolds numbers 380 to 4,200. Their groups are taken here with the
slot model's wall viscosity of the axial flow (`fluids.hb_annulus`, mu_w):

    v_r = Omega R_i                     inner-wall speed
    delta = R_o - R_i                   gap; the hydraulic diameter is 2 delta
    nu = mu_w / rho
    Ta = (v_r delta / nu) (delta / R_i)^(1/2)    (nomenclature and Fig. 10)
    Pr = c_p mu_w / k

'tf-additive' (eqs. 10, 11 and 14): the heat from the rotating cylinder is
the sum of an axial part and a rotational part with U delta / lambda =
0.046 (Ta^2 Pr)^(1/3). On the hydraulic diameter the rotational part is
Nu_rot = 2 x 0.046 (Ta^2 Pr)^(1/3). It is added to the laminar inner-wall
Nusselt number. It is zero below Ta = 41, the critical value they give for
the onset of Taylor vortices (p. 391), and Ta is held at 3,415, the largest
value of their combined measurements, above it.

'tf-effective-velocity' (eq. 15): the axial velocity is replaced by the
effective velocity v_e = (v_a^2 + v_r^2/4)^(1/2), which they attribute to
Gazley (1958), in the regime and in the turbulent Nusselt number of the
inner wall. Eq. 15 holds while R_ee < 1.1 R_ea, so v_e is held at 1.1 v_a.

The conditions of the drilling annulus lie outside their measurements in
Prandtl number (theirs about 0.7 for the combined data) and fluid (a
shear-thinning mud); see `validation/model-development/entry-17/protocol.md`.

The candidates are untested for drilling muds and neither is recommended.
Entry 17 found that its declared laminar windows are laminar only with mud
inputs that a later review of the records rejected, and that none of its
downhole development windows with the reviewed muds is laminar; see
`validation/model-development/entry-17/README.md`.
"""
import numpy as np

CANDIDATES = ('tf-additive', 'tf-effective-velocity')
TF_TAYLOR_CRITICAL = 41.0     # p. 391
TF_TAYLOR_MAX = 3415.0        # sec. 4.3 and conclusion
TF_ROTATION_C = 0.046         # eq. 11
TF_EFFECTIVE_LIMIT = 1.1      # eq. 15 holds for R_ee < 1.1 R_ea


def check(name, rpm):
    """Raise ValueError unless name is a candidate and rpm a finite, non-negative rotary speed."""
    if name not in CANDIDATES:
        raise ValueError(f'annulus_rotation must be None or one of {CANDIDATES}')
    if isinstance(rpm, bool) or not isinstance(rpm, (int, float)) or not np.isfinite(rpm) or rpm < 0:
        raise ValueError('rotary_rpm must be a finite, non-negative number')


def wall_speed(rpm, r_string):
    return 2.0 * np.pi * rpm / 60.0 * np.asarray(r_string, float)


def taylor(rpm, r_string, r_hole, rho, mu_w):
    """Tachibana and Fukui's Taylor number (v_r delta / nu) (delta / R_i)^(1/2)."""
    r_string, r_hole = np.asarray(r_string, float), np.asarray(r_hole, float)
    delta = r_hole - r_string
    return wall_speed(rpm, r_string) * delta * rho / mu_w * np.sqrt(delta / r_string)


def rotational_nusselt(rpm, r_string, r_hole, rho, cp, k, mu_w):
    """Nu_rot on the hydraulic diameter 2 delta, from eq. 11, with the range rules of the module."""
    ta = taylor(rpm, r_string, r_hole, rho, mu_w)
    pr = cp * mu_w / k
    held = np.minimum(ta, TF_TAYLOR_MAX)
    return np.where(ta > TF_TAYLOR_CRITICAL, 2.0 * TF_ROTATION_C * np.cbrt(held ** 2 * pr), 0.0)


def effective_velocity(rpm, r_string, v):
    v = np.asarray(v, float)
    v_e = np.sqrt(v ** 2 + wall_speed(rpm, r_string) ** 2 / 4.0)
    return np.minimum(v_e, TF_EFFECTIVE_LIMIT * v)


def apply(name, rpm, nusselt, state):
    """Nusselt numbers {'inner': (laminar, turbulent), 'outer': (...)} with the candidate's rotation.

    state holds the local values of annulus_films: rho, cp, k, mu_p (plastic
    viscosity), mu_slot (slot-model wall viscosity), v (mean axial velocity),
    dh (hydraulic diameter), a (diameter ratio of the films), r_string and
    r_hole (radii), blend, the rheology tau0, K and n, band, kappa and the
    viscosity setting of the turbulent film.
    """
    check(name, rpm)
    s = state
    laminar, turbulent = nusselt['inner']
    if name == 'tf-additive':
        added = rotational_nusselt(rpm, s['r_string'], s['r_hole'], s['rho'], s['cp'], s['k'], s['mu_slot'])
        return dict(inner=(laminar + added, turbulent), outer=nusselt['outer'])
    from borethm import fluids
    from borethm.model1_coupled import gnielinski_annulus
    v_e = effective_velocity(rpm, s['r_string'], s['v'])
    regime = fluids.hb_annulus(s['rho'], s['tau0'], s['K'], s['n'], v_e, s['dh'], band=s['band'], kappa=s['kappa'])
    mu_f = regime['mu_w'] if s['viscosity'] == 'wall' else s['mu_p']
    re_e = np.maximum(s['rho'] * v_e * s['dh'] / mu_f, 2300.0)
    turbulent_e = gnielinski_annulus(re_e, s['cp'] * mu_f / s['k'], s['a'], 'inner')
    inner = (1.0 - regime['blend']) * laminar + regime['blend'] * turbulent_e
    return dict(inner=(inner, inner), outer=nusselt['outer'])
