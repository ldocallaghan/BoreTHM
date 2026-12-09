"""
site_evaluation.py
=================
Site-evaluation tool: wires Models 1-5 into a single verdict for a candidate
site. Feed in a site's temperature profile, in-situ stress and rock properties;
get back drillability, tool survival, hole stability and energy, each with its
operating envelope.

Hole stability is judged on breakout width: an effective-stress Kirsch check
with the thermal stress of the cooled wall, run over every stress and strength
case the site's data support, with a mud window bounded by Shmin. Each site
also records what every input rests on (data_basis), which decides whether its
verdict is evidence-based or speculative.

The site defined here is the Upper Rhine Graben at Soultz-sous-Forets (France),
the best-characterised deep-geothermal site in Europe (GPK-1..4 wells to
~5 km). Temperature: ~90 C/km to 1.4 km, then near-isothermal convective
granite to 200 C at 5 km (Genter et al.; MDPI Geosciences 2020). Stress and
rock strength: Valley & Evans (2007); see data/sites/stress_sources.md.
"""
import os
import sys
from dataclasses import dataclass, field, replace, asdict
from borethm.programme import HydraulicProgramme
from borethm.operations import EMPTY, Operations, validate_operations
from borethm import physics as _physics
import numpy as np
from borethm import geo_constants as C
from borethm import model1_coupled as m1
from borethm import model2_spallation as m2
from borethm import model3_optimiser as m3
from borethm import model4_hole_stability as m4
from borethm import model5_convergence_confinement as m5
from borethm import pressure as pr
from borethm import fluids
from borethm import wall_thermal
from borethm import well_geometry as wg

YEAR = 3.156e7


# --------------------------------------------------------------- site profile
def urg_geotherm(z):
    """Layered Upper Rhine Graben geotherm [degC], vectorized. z in metres.
    0-1400 m: ~90 C/km (sediments); 1400-5000 m: convective granite -> 200 C at
    5 km; >5000 m: ~35 C/km conductive (regional high heat flow)."""
    z = np.asarray(z, dtype=float)
    return np.select(
        [z <= 1400, z <= 5000],
        [12.0 + 0.090 * z,
         138.0 + 0.0172 * (z - 1400.0)],
        default=200.0 + 0.035 * np.clip(z - 5000.0, 0, None))


def layered_geotherm(points, gradient_below):
    """A geotherm from measured (depth [m], temperature [C]) points, linear
    between them, and extended below the deepest at gradient_below [C/m]."""
    zs, Ts = (np.array(x, dtype=float) for x in zip(*sorted(points)))

    def geotherm(z):
        z = np.asarray(z, dtype=float)
        return np.where(z <= zs[-1], np.interp(z, zs, Ts), Ts[-1] + gradient_below * (z - zs[-1]))
    return geotherm


# ------------------------------------------------------------ stress profiles
@dataclass(frozen=True)
class StressProfile:
    """Linear in-situ stress with depth: S(z) = grad * z + intercept [Pa, z in m].

    Pore pressure is Pp_grad * (z - Pp_datum) below a static fluid level at
    Pp_datum [m], zero above it. z_data is the depth range [m] the magnitude data
    actually cover, or None when the profile rests on regime bounds alone.

    Inputs ending in _grad are Pa/m; stress intercepts are Pa gauge.
    The constructor orders Sv, Shmin, then SHmax gradients. Methods Sv(z),
    Shmin(z), SHmax(z) and Pp(z) return Pa gauge for depth z [m]. The gauge
    reference is the model's atmosphere, 0.1 MPa absolute. mu is dimensionless;
    regime is normal, strike-slip or reverse when specified.
    """
    label: str
    Sv_grad: float
    Shmin_grad: float
    SHmax_grad: float
    Sv_int: float = 0.0
    Shmin_int: float = 0.0
    SHmax_int: float = 0.0
    Pp_grad: float = C.HYDROSTATIC_GRAD
    Pp_datum: float = 0.0
    source: str = ""
    z_data: tuple = None
    # the friction coefficient the case was derived with, if it has its own;
    # its admissibility and cap are then checked at that value
    mu: float = None
    # the faulting regime the case's data imply, if stated: "normal",
    # "strike-slip" or "reverse"; validate_site checks the stresses keep its order
    regime: str = None

    @classmethod
    def from_ratios(cls, Sv_grad, K0_min, SHmax_over_Sv, label="v1.0 ratios",
                    Pp_grad=C.HYDROSTATIC_GRAD, **kw):
        """v1.0's constant ratios against a linear overburden (no intercepts)."""
        return cls(label=label, Sv_grad=Sv_grad, Shmin_grad=K0_min * Sv_grad,
                   SHmax_grad=SHmax_over_Sv * Sv_grad, Pp_grad=Pp_grad, **kw)

    def Sv(self, z):
        return self.Sv_grad * z + self.Sv_int

    def Shmin(self, z):
        return self.Shmin_grad * z + self.Shmin_int

    def SHmax(self, z):
        return self.SHmax_grad * z + self.SHmax_int

    def Pp(self, z):
        return self.Pp_grad * np.maximum(np.asarray(z, dtype=float) - self.Pp_datum, 0.0)

    def beyond_data(self, z):
        """Metres by which z lies below the deepest data; None with no data."""
        return None if self.z_data is None else max(z - self.z_data[1], 0.0)

    def cap_depth(self, mu):
        """Depth [m] below which SHmax exceeds the frictional limit at mu, or None.

        Below the static fluid level every term is linear in z, so the crossing
        of SHmax - Pp = R (Shmin - Pp) is solved in closed form.
        """
        R = m5.frictional_cap(mu)
        a = self.SHmax_grad - self.Pp_grad - R * (self.Shmin_grad - self.Pp_grad)
        b = (self.SHmax_int - R * self.Shmin_int
             - (R - 1) * self.Pp_grad * self.Pp_datum)
        a_tol = m5.CAP_RTOL * (abs(self.SHmax_grad) + R * abs(self.Shmin_grad))
        if abs(a) <= a_tol:              # parallel to the cap: on it, or over it everywhere
            return 0.0 if b > 1.0 else None
        if a < 0:
            return None                  # moves away from the cap with depth
        return float(max(-b / a, self.Pp_datum))


def transitional_bounds(Sv_grad, source, Sv_int=0.0, Pp_grad=C.HYDROSTATIC_GRAD,
                        mu=C.FRICTION_MU, fractions=(0.0, 0.25, 0.5, 0.75, 1.0)):
    """Profiles for a normal/strike-slip transition regime (SHmax ~ Sv), for a
    site where the faulting regime is known but no magnitudes are measured.

    SHmax = Sv; Shmin runs from the frictional floor Pp + (Sv - Pp)/R(mu), at
    fraction 0, to Sv at fraction 1. Hydrostatic Pp from surface keeps every
    profile linear. The floor case is the most anisotropic one the regime allows.
    """
    R = m5.frictional_cap(mu)
    floor_g = Pp_grad + (Sv_grad - Pp_grad) / R
    floor_i = Sv_int / R
    return tuple(
        StressProfile(label=f"Shmin {f:.0%} of floor-to-Sv", Sv_grad=Sv_grad,
                      Sv_int=Sv_int, SHmax_grad=Sv_grad, SHmax_int=Sv_int,
                      Shmin_grad=floor_g + f * (Sv_grad - floor_g),
                      Shmin_int=floor_i + f * (Sv_int - floor_i),
                      Pp_grad=Pp_grad, source=source, z_data=None)
        for f in fractions)


@dataclass
class SiteProfile:
    """Site inputs for evaluate, with temperature and stress profiles.

    geotherm maps depth [m] to rock temperature [degrees C]; target_depth is
    m and target_T is degrees C. Sv is vertical stress; Shmin and SHmax are
    minimum and maximum horizontal stress. Stress and fluid pressure
    gradients are Pa/m and use the gauge convention of StressProfile;
    K0_min and SHmax_over_Sv are dimensionless ratios.
    k_rock is W/(m K); E_rock and UCS are Pa; T_inj is degrees C. UCS is the
    uniaxial compressive strength supplied at 25 degrees C.
    stress_cases contains StressProfile objects; strength_cases contains
    (label, UCS [Pa]) pairs. data_basis maps input names to (basis, source).
    validate_site documents accepted ranges and provenance labels.

    geotherm_v11 and target_depth_v11 optionally replace geotherm and
    target_depth in current evaluations; their names are compatibility
    fields. temperature_data_to is the deepest measured temperature depth
    [m], or None. mu is a dimensionless friction coefficient. coupled
    enables the site's stiffness in the coupled thermal-stress calculation.
    Construct a profile, then call validate_site.

    programme optionally supplies a HydraulicProgramme. None selects the
    documented reference programme during circulation. A custom string
    keeps its supplied pipes and does not receive reference tool curves.

    operations optionally supplies an Operations: the pipe, flow, limits,
    timings, rate of penetration and fluids that evaluate otherwise chooses
    by its own rules. None keeps those rules.

    The target() method returns the effective depth [m]; temperature()
    returns the effective geotherm callable. Passing v10=True selects the
    original profile for historical evaluation modes.
    """
    name: str
    geotherm: callable          # z[m] -> T_rock[degC]
    target_depth: float         # m
    target_T: float             # degC (consistency check vs geotherm)
    Sv_grad: float              # Pa/m, vertical (overburden) stress gradient
    K0_min: float               # Shmin / Sv  (low => extensional, favourable)
    SHmax_over_Sv: float        # SHmax / Sv
    rho_fluid_grad: float       # Pa/m, in-hole fluid pressure gradient
    k_rock: float; E_rock: float; UCS: float
    T_inj: float = 40.0
    # The stress cases the site's data support: one for a fully measured
    # profile, several where a magnitude is a range or the stresses rest on
    # regime bounds. Empty means v1.0's ratios, via from_ratios.
    stress_cases: tuple = ()
    stress_basis: str = "v1.0 ratios"     # "measured", "measured range" or "regime bounds"
    # Rock-strength cases, (label, UCS at 25 C [Pa]), each run against every
    # stress case: a calibrated range, or a measured lab range. Empty means
    # the single value UCS.
    strength_cases: tuple = ()
    # Data basis: data_basis maps each input -- "stress",
    # "strength", "pore pressure", "temperature", "well check" -- to
    # (basis, source), basis one of BASES. geotherm_v11 / target_depth_v11
    # replace the v1.0 temperature profile where measurements contradict it
    # (the v1.0 adapter keeps the old ones); temperature_data_to is the
    # deepest measured temperature [m], None if there is none.
    data_basis: dict = field(default_factory=dict)
    geotherm_v11: callable = None
    target_depth_v11: float = None
    temperature_data_to: float = None
    # friction coefficient for frictional admissibility and the cap: the
    # United Downs value unless the site's stresses were derived with another
    mu: float = C.FRICTION_MU
    # coupled: the evaluation's own coupling (evaluate's circulation="v1.3.3"):
    # the site's E_rock in the thermal stress, Model 3 on the site's
    # circulation, the rate of penetration and exposure iterated together
    coupled: bool = False
    programme: HydraulicProgramme | None = None
    operations: Operations | None = None

    def __post_init__(self):
        if not self.strength_cases:
            self.strength_cases = (("site UCS", self.UCS),)
        if not self.stress_cases:
            self.stress_cases = (StressProfile.from_ratios(
                self.Sv_grad, self.K0_min, self.SHmax_over_Sv,
                Pp_grad=self.rho_fluid_grad, source="v1.0 site ratios"),)

    @property
    def anisotropy(self):
        return self.SHmax_over_Sv / self.K0_min   # SHmax / Shmin

    def temperature(self, v10=False):
        """The temperature profile a run uses: v1.0's under the adapter."""
        return self.geotherm if v10 or self.geotherm_v11 is None else self.geotherm_v11

    def target(self, v10=False):
        return (self.target_depth if v10 or self.target_depth_v11 is None
                else self.target_depth_v11)

    @property
    def tier(self):
        """"evidence-based" only if stress magnitudes and rock strength are
        both measured or calibrated at the site and the stability model has
        been checked against a real well there; otherwise "speculative"."""
        b = {k: v[0] for k, v in self.data_basis.items()}
        ok = (b.get("stress") in ("measured", "measured range")
              and b.get("strength") in ("calibrated", "measured (lab)", "log-derived")
              and b.get("well check") in ("calibrated", "checked"))
        return "evidence-based" if ok else "speculative"

    def missing(self):
        """Inputs that keep a site speculative, as (input, basis)."""
        need = {"stress": ("measured", "measured range"),
                "strength": ("calibrated", "measured (lab)", "log-derived"),
                "well check": ("calibrated", "checked")}
        return [(k, self.data_basis.get(k, ("none", ""))[0]) for k, good in need.items()
                if self.data_basis.get(k, ("none", ""))[0] not in good]


# Data-basis labels, strongest first
BASES = ("calibrated", "measured", "measured range", "measured (lab)", "log-derived",
         "checked", "regime bounds", "extrapolated", "regional", "assumed",
         "not reproduced", "unsourced", "none")


# Plausible ranges of the inputs, in SI units: a value outside one is most
# often a unit slip (kPa for Pa, km for m), so validate_site rejects it
INPUT_RANGES = dict(
    target_depth=(500.0, 20000.0, "m"), target_T=(50.0, 600.0, "C"),
    k_rock=(0.5, 7.0, "W/m/K"), E_rock=(5e9, 150e9, "Pa"), UCS=(10e6, 500e6, "Pa"),
    T_inj=(0.0, 100.0, "C"), mu=(0.2, 1.5, "-"), rho_fluid_grad=(8e3, 20e3, "Pa/m"),
    Sv_grad=(15e3, 35e3, "Pa/m"))
REGIME_ORDER = {"normal": ("Sv", "SHmax", "Shmin"), "strike-slip": ("SHmax", "Sv", "Shmin"),
                "reverse": ("SHmax", "Shmin", "Sv")}


def validate_site(site):
    """Check a SiteProfile before evaluation; return a list of warning strings.

    Invalid values raise ValueError. Scalar ranges are inclusive:

    | Field | Accepted range | Unit |
    |---|---|---|
    | effective target depth | 500 to 20,000 | m |
    | target_T | 50 to 600 | degrees C |
    | k_rock | 0.5 to 7 | W/(m K) |
    | E_rock | 5e9 to 150e9 | Pa |
    | UCS and every strength-case UCS | 10e6 to 500e6 | Pa |
    | T_inj | 0 to 100 | degrees C |
    | mu | 0.2 to 1.5 | dimensionless |
    | rho_fluid_grad | 8,000 to 20,000 | Pa/m |
    | Sv_grad | 15,000 to 35,000 | Pa/m |

    The geotherm must be finite, rise through the sampled open hole and
    reach target_T within 5 degrees C at the effective target depth. A
    non-rising interval above the casing shoe produces a warning. Stress
    profiles are sampled from the target to the shoe at 500 m intervals,
    including the shoe: stresses must be finite and positive, SHmax must
    be at least Shmin, and pore pressure must be below Shmin. If a regime
    is supplied, its order must be normal (Sv >= SHmax >= Shmin),
    strike-slip (SHmax >= Sv >= Shmin), or reverse (SHmax >= Shmin >= Sv).

    Each data_basis value is a (basis, source) pair. Accepted basis labels
    are: calibrated, measured, measured range, measured (lab), log-derived,
    checked, regime bounds, extrapolated, regional, assumed, not reproduced,
    unsourced, none. Unrecognised labels raise ValueError. Missing sources
    or missing required provenance entries produce warnings; these checks
    do not verify the cited measurement or publication.

    These checks catch unit slips and implausible inputs. Acceptance does
    not establish that every fluid state remains inside the water-property
    table's temperature and absolute-pressure limits.

    A site's operations are checked by validate_operations after the site's
    own inputs. Its errors raise ValueError and its warnings follow the
    site's, each as text that starts with operations.<field>:.
    """
    errs, warns = [], []
    if site.programme is not None and not isinstance(site.programme,HydraulicProgramme):
        raise ValueError('programme must be HydraulicProgramme or None')
    if site.operations is not None and not isinstance(site.operations, Operations):
        raise ValueError('operations must be Operations or None')
    for k, (lo, hi, unit) in INPUT_RANGES.items():
        v = site.target() if k == 'target_depth' else getattr(site, k)
        if not lo <= v <= hi:
            errs.append(f"{k} = {v:g} {unit} is outside {lo:g} to {hi:g} {unit}")
    if errs:
        raise ValueError(f'{site.name}: ' + '; '.join(errs))
    for lab, ucs in site.strength_cases:
        lo, hi, unit = INPUT_RANGES["UCS"]
        if not lo <= ucs <= hi:
            errs.append(f"strength case {lab!r}: UCS {ucs:g} {unit} is outside {lo:g} to {hi:g} {unit}")
    z = site.target()
    shoe = min(wg.WU_SHOES[-1], 0.5 * z)       # as site_well sets it
    zz = np.unique(np.append(np.arange(0.0, z, 100.0), z))
    T = np.array([float(site.temperature()(x)) for x in zz])
    if not np.all(np.isfinite(T)):
        raise ValueError(f'{site.name}: temperature profile must be finite')
    falls = zz[1:][np.diff(T) <= 0]
    if np.any(falls >= shoe):
        errs.append(f"temperature does not rise with depth at {falls[falls >= shoe][0]:.0f} m "
                    "in the open hole")
    elif len(falls):
        warns.append(f"temperature falls with depth above the casing shoe, at {falls[0]:.0f} m")
    if abs(T[-1] - site.target_T) > 5.0:
        errs.append(f"the geotherm gives {T[-1]:.0f} C at the target depth {z:.0f} m, "
                    f"against target_T {site.target_T:.0f} C")
    for p in site.stress_cases:
        for d in np.append(np.arange(z, shoe, -500.0), shoe):
            S = dict(Sv=p.Sv(d), Shmin=p.Shmin(d), SHmax=p.SHmax(d))
            Pp = float(p.Pp(d))
            where = f"stress case {p.label!r} at {d:.0f} m"
            if not all(np.isfinite(value) for value in (*S.values(), Pp)):
                errs.append(f'{where}: stress and pore-pressure values must be finite'); break
            if min(S.values()) <= 0:
                errs.append(f"{where}: a stress is not positive"); break
            if S["SHmax"] < S["Shmin"]:
                errs.append(f"{where}: SHmax {S['SHmax'] / 1e6:.1f} MPa is below Shmin "
                            f"{S['Shmin'] / 1e6:.1f} MPa"); break
            if Pp >= S["Shmin"]:
                errs.append(f"{where}: pore pressure {Pp / 1e6:.1f} MPa is not below Shmin "
                            f"{S['Shmin'] / 1e6:.1f} MPa"); break
            if p.regime is not None:
                if p.regime not in REGIME_ORDER:
                    errs.append(f"stress case {p.label!r}: regime {p.regime!r} is not one of "
                                + ", ".join(REGIME_ORDER)); break
                a, b, c = (S[k] for k in REGIME_ORDER[p.regime])
                if not a >= b >= c:
                    errs.append(f"{where}: the stresses are not in the {p.regime} order "
                                + " >= ".join(REGIME_ORDER[p.regime])); break
        if not p.source:
            warns.append(f"stress case {p.label!r} has no source")
    for k, v in site.data_basis.items():
        basis, src = v
        if basis not in BASES:
            errs.append(f"data basis {k!r}: {basis!r} is not one of " + ", ".join(BASES))
        if not src:
            warns.append(f"data basis {k!r} has no source")
    for k in ("stress", "strength", "pore pressure", "temperature", "well check"):
        if k not in site.data_basis:
            warns.append(f"no data basis for {k}: the site is speculative")
    for k in ("conductivity", "stiffness"):
        if k not in site.data_basis:
            warns.append(f"no source stated for the rock's {k}")
    if errs:
        raise ValueError(f"{site.name}: " + "; ".join(errs))
    if site.operations is not None:
        records = validate_operations(site.operations)
        text = lambda r: f"operations.{r['field']}: {r['message']}"
        errors = [text(r) for r in records if r['level'] == 'error']
        if errors:
            raise ValueError(f'{site.name}: ' + '; '.join(errors))
        warns += [text(r) for r in records if r['level'] == 'warning']
    return warns


SOULTZ = SiteProfile(
    name="Upper Rhine Graben / Soultz-sous-Forets (France)",
    geotherm=urg_geotherm,
    target_depth=10700.0,       # ~400 C per layered geotherm
    target_T=400.0,
    Sv_grad=2650.0 * 9.81,      # URG granite ~2650 kg/m3 -> 26.0 kPa/m
    K0_min=0.54,                # Shmin/Sv ~0.54 (graben extension) -- measured
    SHmax_over_Sv=1.0,          # SHmax ~ Sv (strike-slip/normal transition)
    rho_fluid_grad=C.HYDROSTATIC_GRAD,
    k_rock=2.9,                 # URG biotite granite ~2.5-3.2 W/m/K
    E_rock=55e9,                # granite ~50-60 GPa
    UCS=170e6,                  # v1.0: "crystalline basement ~150-200 MPa", unsourced
    # Valley & Evans (2007), Stanford Geothermal Workshop SGP-TR-183, valid
    # 1.5-5.0 km: Sv = -1.30 + 25.50z, Shmin = -1.78 + 14.06z,
    # -1.17 + 22.95z <= SHmax < -1.37 + 26.78z  [MPa, z in km], i.e.
    # 0.90 Sv <= SHmax <= 1.05 Sv. Near-hydrostatic pore pressure.
    stress_cases=tuple(
        StressProfile(label=lab, Sv_grad=25.50e3, Sv_int=-1.30e6,
                      Shmin_grad=14.06e3, Shmin_int=-1.78e6,
                      SHmax_grad=g * 1e3, SHmax_int=i * 1e6,
                      source="Valley & Evans (2007)", z_data=(1500.0, 5000.0))
        for lab, g, i in (("SHmax lower bound (0.90 Sv)", 22.95, -1.17),
                          ("SHmax mid-range", 24.865, -1.27),
                          ("SHmax upper bound (1.05 Sv)", 26.78, -1.37))),
    stress_basis="measured range",
    # Lab UCS of ten samples of unaltered Soultz granite, 100-130 MPa
    # (Valley & Evans 2007), in place of the unsourced 170 MPa above
    strength_cases=(("lab UCS 100", 100e6), ("lab UCS 115", 115e6), ("lab UCS 130", 130e6)),
    temperature_data_to=5000.0,
    data_basis={
        "stress": ("measured range", "Valley & Evans (2007), 1.5-5.0 km"),
        "strength": ("measured (lab)", "Valley & Evans (2007): 10 samples, 100-130 MPa; "
                     "not calibrated in situ"),
        "pore pressure": ("measured", "near-hydrostatic (Valley & Evans 2007)"),
        "temperature": ("extrapolated", "200 C at 5 km measured (GPK wells); 35 C/km "
                        "assumed below"),
        "well check": ("checked", "GPK3/GPK4 breakout onset and occurrence "
                       "(crosscheck_soultz.py)"),
    },
)


def thermal_hoop_stress(T_rock, T_wall, site=None):
    """Thermal hoop stress [Pa] at a wall cooled from T_rock to T_wall.

    dsigma_T = -E alpha / (1 - nu) * (T_rock - T_wall): the fully constrained
    thermoelastic stress Model 2 applies at the cutting face, with E and alpha
    from Model 2 at the rock temperature, as Model 2 evaluates them. Negative
    (less compressive) when the wall is cooled. For a coupled site, E is the
    site's own E_rock scaled by Model 2's temperature factor.

    Both temperature arguments are degrees C, in the order rock then wall.
    Returns the hoop-stress change in Pa; site optionally supplies rock stiffness.
    """
    E, al = m2.E_of_T(T_rock), m2.alpha_of_T(T_rock)
    if site is not None and site.coupled:
        E *= site.E_rock / C.E_ROCK
    return -E * al / (1.0 - C.NU_ROCK) * (T_rock - T_wall)


def stability_inputs(site, z, T_rock, v10=False, mu=None, UCS=None,
                     T_wall=None, thermal=True, W_max=C.BREAKOUT_W_MAX_DEG, ecd_SG=0.0,
                     Pw_add=0.0, Pw=None, P_surface=0.0):
    """Stress state, frictional admissibility, breakout and mud window for
    every stress and strength case at depth z.

    v10=True reproduces v1.0: the site ratios and the total-stress breakout
    check, nothing else. Otherwise each of the site's stress cases is
    evaluated with its own pore pressure, the breakout check is in effective
    stress, and SHmax is capped at the frictional limit below the depth the
    case's data cover. The reference case -- the one a site's table row
    reports -- is the one with the worst verdict, then the narrowest mud
    window (closest to NO-GO), then the widest breakout at hydrostatic mud.
    Under v10 it is the one needing the most mud to suppress breakout outright.

    Strength: UCS if given, else each of the site's strength cases, run
    against every stress case; the v1.0 adapter uses the global C.UCS.

    T_wall is the wall temperature for strength and, with thermal=True, for the
    thermal hoop stress; evaluate() passes Model 1's circulating bottom-hole
    temperature. None means v1.0's min(T_rock, 200 C). The v1.0 adapter
    ignores both. Needs no Model 1-4 calls.
    """
    if mu is None:
        mu = site.mu
    # Pw: the pressure on the wall with the base fluid in the hole, from the
    # pressure budget (pressure.bottomhole_pressure); by default the column of
    # constant gradient site.rho_fluid_grad. Pw_add: pressure added to it on
    # both bounds (circulating friction while drilling, when the breakout bound
    # is checked circulating too). P_surface: the wellhead pressure, which the
    # equivalent densities leave out.
    if Pw is None:
        Pw = pr.bottomhole_pressure("connection", z, grad=site.rho_fluid_grad)["P_static"]
    P_mud = Pw + Pw_add
    if T_wall is None:
        T_wall = min(T_rock, T_WALL_CAP)
    dsigma_T = thermal_hoop_stress(T_rock, T_wall, site) if thermal and not v10 else 0.0
    if v10:
        Sv, Shmin, SHmax, _ = stresses_v10(site, z)
        profiles = [(site.stress_cases[0], Sv, Shmin, SHmax, C.HYDROSTATIC_GRAD * z)]
    else:
        profiles = [(p, p.Sv(z), p.Shmin(z), p.SHmax(z), float(p.Pp(z)))
                    for p in site.stress_cases]
    strengths = ([("", UCS)] if v10 or UCS is not None else
                 list(site.strength_cases))
    cases = []
    for (p, Sv, Shmin, SHmax, Pp), (s_label, UCS) in (
            (pr, st) for pr in profiles for st in strengths):
        window = None
        beyond = None if v10 else p.beyond_data(z)
        mu_c = p.mu if p.mu is not None and not v10 else mu
        SHmax_lim = m5.SHmax_frictional_limit(Shmin, Pp, mu_c)
        cap_binds = bool(beyond is not None and beyond > 0
                         and SHmax > SHmax_lim * (1 + m5.CAP_RTOL))
        if cap_binds:
            SHmax = SHmax_lim
        if not v10:
            window = mud_window(Shmin, SHmax, Pp, z, P_mud, T_rock, T_wall=T_wall,
                                UCS=UCS, dsigma_T=dsigma_T, W_max=W_max, ecd_SG=ecd_SG,
                                P_surface=P_surface)
        cases.append(dict(window=window, T_wall=T_wall, dsigma_T=dsigma_T,
            UCS=C.UCS if UCS is None else UCS, strength_label=s_label,
            label=p.label + (f", {s_label}" if len(strengths) > 1 else ""),
            profile=p, Sv=Sv, Shmin=Shmin, SHmax=SHmax, Pp=Pp,
            beyond_data=beyond, cap_binds=cap_binds, cap_depth=p.cap_depth(mu_c),
            admissible=m5.stress_admissible(Sv, Shmin, SHmax, Pp, mu_c),
            breakout=(breakout_v10(Shmin, SHmax, P_mud, T_rock, UCS=UCS) if v10 else
                      breakout_eff(Shmin, SHmax, P_mud, Pp, T_rock, T_wall=T_wall,
                                   UCS=UCS, dsigma_T=dsigma_T))))
    if v10:
        ref = max(cases, key=lambda c: c["breakout"]["P_need"])
    else:   # worst verdict, then narrowest window, then widest breakout at hydro
        ref = max(cases, key=lambda c: (VERDICT_ORDER.index(c["window"]["verdict"]),
                                        c["window"]["Pw_lo"] - c["window"]["Pw_hi"],
                                        c["window"]["width_hydro"]))
    return ref, cases


def stresses_v10(site, z):
    """v1.0 stress state at depth z [m]: (Sv, Shmin, SHmax, P_fluid) in Pa.

    Constant ratios against a linear overburden gradient, so SHmax/Shmin is the
    same at every depth. v1.1 replaces these with measured, depth-dependent
    profiles (StressProfile).
    """
    Sv = site.Sv_grad * z
    return Sv, site.K0_min * Sv, site.SHmax_over_Sv * Sv, site.rho_fluid_grad * z


# ------------------------------------------------- v1.0 breakout arithmetic
# Wall temperature cap [degC]: the v1.0 checks assume the circulating fluid
# holds the wall at or below this, so strength is evaluated at the lower of the
# rock temperature and this cap.
T_WALL_CAP = 200.0


def breakout_v10(Shmin, SHmax, P_fluid, T_rock, T_wall=None, UCS=None):
    """v1.0 anisotropic breakout check at the Shmin azimuth of a vertical hole.

    Kirsch hoop stress sigma_theta = 3*SHmax - Shmin - P_i, failed against a
    Mohr-Coulomb limit KMC*P_i + sigma_cm(T). NOTE (and the reason v1.1 exists):
    pore pressure never enters -- the in-hole fluid pressure P_i is used both as
    the hoop-relieving term and as the confining term on the strength side.

    Returns the dict v1.0 reports as out["breakout"]. Extracted verbatim from
    evaluate() so the v1.0 numbers can be regression-tested without building the
    water table or running Models 1-4. UCS=None is v1.0's global C.UCS.
    """
    if T_wall is None:
        T_wall = min(T_rock, T_WALL_CAP)
    sth = 3 * SHmax - Shmin - P_fluid
    mc_cold = m5.KMC * P_fluid + m5.sigma_cm(T_wall, UCS)
    mc_hot = m5.KMC * P_fluid + m5.sigma_cm(T_rock, UCS)
    # mud weight needed to suppress breakout even when cold
    P_need = (3 * SHmax - Shmin - m5.sigma_cm(T_wall, UCS)) / (1 + m5.KMC)
    # If the mud weight needed to stop breakout exceeds Shmin, you would
    # hydraulically fracture the formation (lose returns) -> NOT mud-controllable.
    return dict(sigma_theta=sth, mc_hot=mc_hot, mc_cold=mc_cold,
                P_need=P_need, over_hydro=P_need / P_fluid,
                overbalance_MPa=(P_need - P_fluid) / 1e6,
                breaks=sth > mc_cold, frac_limited=P_need > Shmin)


def breakout_eff(Shmin, SHmax, Pw, Pp, T_rock, T_wall=None, UCS=None, dsigma_T=0.0):
    """Effective-stress breakout check at the Shmin azimuth.

    Checks whether total hoop stress minus pore pressure exceeds the
    Mohr-Coulomb strength at T_wall, including fluid support Pw - Pp.
    The criterion is sigma_theta - Pp > strength + K (Pw - Pp), where
    strength is the temperature-adjusted UCS and
    K = (1 + sin(phi))/(1 - sin(phi)) with phi = 35 degrees.
    No additional filter-cake support is assumed.

    Arguments start with Shmin then SHmax. Shmin, SHmax, Pw and Pp are Pa
    gauge, relative to the model's 0.1 MPa absolute atmosphere. UCS and
    dsigma_T are Pa, with no atmospheric offset; T_rock and T_wall are
    degrees C. Returns a dictionary:
    sigma_theta, mc_hot, mc_cold and P_need [Pa], overbalance_MPa [MPa],
    dimensionless over_hydro, and breaks and frac_limited flags. sigma_theta
    is total hoop stress; mc_hot and mc_cold are total-stress limits at the
    rock and wall temperatures, each including pore pressure. These total
    stresses retain the inputs' gauge reference. P_need is the gauge
    pressure required to prevent failure at this azimuth. overbalance_MPa
    is the pressure difference P_need - Pw in MPa; frac_limited
    compares it with Shmin. UCS=None uses the reference strength of 200e6 Pa at 25 degrees C;
    T_wall=None uses min(T_rock, 200 degrees C).
    """
    if T_wall is None:
        T_wall = min(T_rock, T_WALL_CAP)
    K = m5.KMC
    sth = float(m5.hoop_stress(90.0, SHmax, Shmin, Pw, dsigma_T))
    mc_cold = Pp + m5.sigma_cm(T_wall, UCS) + K * (Pw - Pp)
    mc_hot = Pp + m5.sigma_cm(T_rock, UCS) + K * (Pw - Pp)
    # the Pw at which sigma_theta - Pp equals the cold limit
    P_need = (3 * SHmax - Shmin + dsigma_T - m5.sigma_cm(T_wall, UCS)
              + (K - 1) * Pp) / (1 + K)
    return dict(sigma_theta=sth, mc_hot=mc_hot, mc_cold=mc_cold,
                P_need=P_need, over_hydro=P_need / Pw,
                overbalance_MPa=(P_need - Pw) / 1e6,
                breaks=bool(sth > mc_cold), frac_limited=bool(P_need > Shmin))


VERDICT_ORDER = ("GO", "CONDITIONAL", "NO-GO")


def describe_width(width_deg):
    """A breakout width for printing. 180 deg means the wall fails all the way
    round (with equal horizontal stresses, all or nothing), which is general
    yielding of the wall rather than a wide breakout."""
    return "wall yields all round" if width_deg >= 180.0 else f"{width_deg:.0f} deg breakout"


def mud_window(Shmin, SHmax, Pp, z, Pw_hydro, T_rock, T_wall=None, UCS=None,
               dsigma_T=0.0, W_max=C.BREAKOUT_W_MAX_DEG, margin_SG=C.MUD_MARGIN_SG,
               T0=C.WALL_T0, ecd_SG=0.0, P_surface=0.0):
    """Local mud window and verdict for the supplied wall state.

    This helper is stateless. Supply T_wall and dsigma_T for the state being
    checked; it does not advance time or calculate wall reheating. The
    programme evaluator evaluate includes separate wall histories and
    checks connections and trips as well as drilling.

    The lower bound is the static pressure needed to keep a breakout lobe
    at or below W_max, and cannot be below pore pressure. The upper bound
    is Shmin - (margin_SG + ecd_SG) * 1000 * g * z, in Pa.
    ecd_SG represents annular friction as an SG equivalent; set it to zero
    for a static upper-bound check. GO means the hydrostatic pressure
    passes the width and upper-bound checks; CONDITIONAL means another
    pressure in the local window passes; NO-GO means the bounds cross.

    Tensile-fracture initiation is reported separately and does not set
    these window bounds. The diagnostic uses effective
    3 Shmin - SHmax - Pw - Pp + dsigma_T < -T0. Initiation alone is not a
    prediction that the complete well cannot be drilled.

    Arguments start with Shmin then SHmax. Shmin, SHmax, Pp and Pw_hydro
    are Pa gauge, relative to the model's 0.1 MPa absolute atmosphere.
    P_surface is wellhead pressure [Pa gauge], default zero. UCS, dsigma_T
    and T0 are Pa, with no atmospheric offset; z is true vertical depth [m].
    T_rock and T_wall
    are degrees C. W_max is degrees; margin_SG and ecd_SG are SG
    equivalents. T_wall=None uses min(T_rock, 200 degrees C). UCS=None uses the reference
    strength of 200e6 Pa at 25 degrees C.

    Returns SG_lo, SG_hi and SG_hydro as (P - P_surface)/(1000 g z), where
    P_surface is gauge wellhead pressure. Pw_lo, Pw_hi and Pw_mud are Pa gauge;
    widths are degrees. Includes verdict and tensile diagnostics. An infeasible
    Pw_mud is None. These local SG-equivalent bounds differ from the
    whole-programme surface-density bounds returned by evaluate.
    """
    if T_wall is None:
        T_wall = min(T_rock, T_WALL_CAP)
    sg = C.MUD_SG_GRAD * z                       # Pa per unit SG at this depth
    width = lambda Pw: m5.breakout_width(SHmax, Shmin, Pw, Pp, T_wall, UCS, dsigma_T)
    Pw_lo = max(m5.mud_for_width(SHmax, Shmin, Pp, T_wall, W_max, UCS, dsigma_T), Pp)
    Pw_hi = Shmin - margin_SG * sg - ecd_SG * sg
    w_hydro = width(Pw_hydro)
    if w_hydro <= W_max and Pw_hydro <= Pw_hi:
        verdict, Pw_mud = "GO", Pw_hydro
    elif Pw_lo <= Pw_hi:
        verdict, Pw_mud = "CONDITIONAL", Pw_lo
    else:
        verdict, Pw_mud = "NO-GO", None
    # tensile initiation once Pw exceeds this
    Pw_tensile = 3 * Shmin - SHmax + dsigma_T - Pp + T0
    return dict(
        verdict=verdict, W_max=W_max, T_wall=T_wall,
        Pw_hydro=Pw_hydro, Pw_lo=Pw_lo, Pw_hi=Pw_hi, open=bool(Pw_lo <= Pw_hi),
        SG_hydro=(Pw_hydro - P_surface) / sg, SG_lo=(Pw_lo - P_surface) / sg,
        SG_hi=(Pw_hi - P_surface) / sg, ecd_SG=ecd_SG,
        SG_hi_static=(Shmin - margin_SG * sg - P_surface) / sg,
        width_hydro=w_hydro, width_hi=width(Pw_hi),
        Pw_mud=Pw_mud,
        overbalance_MPa=None if Pw_mud is None else (Pw_mud - Pw_hydro) / 1e6,
        overbalance_SG=None if Pw_mud is None else (Pw_mud - Pw_hydro) / sg,
        Pw_tensile=Pw_tensile,
        tensile_at_hydro=bool(Pw_hydro > Pw_tensile),
        tensile_at_mud=None if Pw_mud is None else bool(Pw_mud > Pw_tensile))


def worst_verdict(verdicts):
    return max(verdicts, key=VERDICT_ORDER.index)


# ------------------------------------------------------------- the evaluation
# ------------------------------------------------------------ circulation
# The site well: Wu et al. (2025)'s deep-well design (well_geometry.wu2025_well)
# to the target, with the casing shoes moved up for shallow targets. The pipe
# is the best-insulated one that is commercially available, trying the
# commercial types from best insulated to worst. The dual-wall pipe's figures
# come from a modelling study and no such drill pipe is on sale
# (data/materials.md), so it is a sensitivity, as is vacuum-insulated tubing,
# which is not a drill pipe.
SITE_PIPES = (wg.TK_DRAKON, wg.INTERNALLY_COATED, wg.EXTERNALLY_COATED, wg.CONVENTIONAL)
COMMERCIAL_PIPES = SITE_PIPES
SITE_FLOWS = (5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100)   # kg/s
# The highest flow FORGE 16B was drilled at (rig_hydraulics.csv).
FORGE_MAX_FLOW_GPM = 700.0
# What the rig's pumps can deliver at a standpipe pressure: three triplex mud
# pumps (FORGE 16B's rig had at least three, from its daily reports and Pason
# channels), each rated as NOV's 2,200 hp 14-P-220: 1,980 hydraulic hp at 105
# strokes/min, up to 1,215 gal/min on 9-inch liners and 7,475 psi on 5.5-inch
# liners (NOV technical marketing sheet; data/materials.md).
RIG_PUMPS = 3
PUMP_HYD_HP = 1980.0
PUMP_MAX_GPM = 1215.0
PUMP_MAX_PSI = 7475.0


def _operations(site):
    """The site's Operations; an empty one, which keeps every rule, if none."""
    return getattr(site, "operations", None) or EMPTY


def _timings(site):
    """FORGE 16B's timings with the site's stated connection and staging times."""
    from borethm import drilling_cycle as dc
    return _operations(site).timings(dc.forge_timings())


def _tool_limit(site):
    """The tool temperature limit [C]: stated, or C.BHA_SURVIVAL_TEMP."""
    limit = _operations(site).tool_limit_C
    return C.BHA_SURVIVAL_TEMP if limit is None else limit


def _trip_hours(site, md, t):
    """The time [h] the bottom of a hole at md is static for a trip: stated,
    or drilling_cycle.trip_hours with any stated scale."""
    from borethm import drilling_cycle as dc
    ops = _operations(site)
    if ops.trip_hours is not None:
        return ops.trip_hours
    if ops.trip_scale is not None:
        return dc.trip_hours(md, t, ops.trip_scale)
    return dc.trip_hours(md, t)


def _stated_limits(site, hyd):
    """A stated pump limit or hole-cleaning velocity, applied to a run's
    hydraulic flags; without either, the flags are Model 1's."""
    ops = _operations(site)
    if ops.pump_pressure_limit_Pa is not None:
        hyd["over_pump_limit"] = bool(hyd["spp"] > ops.pump_pressure_limit_Pa)
    if ops.min_annular_velocity_m_s is not None:
        hyd["cleans_hole"] = bool(hyd["v_ann_min"] >= ops.min_annular_velocity_m_s)


def rig_capacity_gpm(spp_Pa, pumps=RIG_PUMPS):
    """Flow [gal/min] the rig's pumps deliver at a standpipe pressure, choosing
    liners to suit; 0 above the pumps' pressure rating."""
    psi = spp_Pa / 6894.757
    if psi > PUMP_MAX_PSI:
        return 0.0
    return pumps * min(PUMP_HYD_HP * 1714.0 / max(psi, 1.0), PUMP_MAX_GPM)
GPM = 6.30902e-5   # m^3/s
US_GALLON_L = 3.785411784   # L per US gallon, exact
Q_FACE_SITE = 30000.0
FILM_MULT_FORGE = 0.75   # fitted on FORGE 16B; retired sensitivity, never primary


def site_well(z, pipe, programme=None):
    """The WellGeometry evaluate builds for a site with target depth z [m]
    and a PipeType: the Wu et al. (2025) well, or with a HydraulicProgramme
    the programme's geometry. The conductor, surface and intermediate shoes
    are at 100, 1,000 and 4,000 m, or at 5, 25 and 50 % of z where that is
    shallower."""
    shoes = tuple(min(s, f * z) for s, f in zip(wg.WU_SHOES, (0.05, 0.25, 0.5)))
    return wg.wu2025_well(z, pipe, shoes=shoes) if programme is None else programme.geometry(z,pipe,shoes=shoes)


def circulate(site, z, geotherm, pipe, m_dot, exposure=None, film_mult=1.0,
              P_surface=m1.P_SURF, fluid=None, retry=True, programme=None):
    """Model 1 on the site well, with friction heating. Solved first with the
    rock exposed for a year (the earlier setting, kept as `old`), then, if an
    exposure function is given, with that, seeded from the first.

    P_surface: the absolute pressure at the wellhead. The annulus is open while
    drilling, so atmospheric; if the return would boil there, the run is
    repeated with the backpressure that keeps it liquid, recorded as
    r["backpressure"] (gauge). v1.3.2 held the loop at m1.P_OP throughout.
    fluid: the drilling fluid (fluids.Mud), water if None. retry: if the
    solve with the exposure fails, repeat it from several seeds
    (model1_coupled.solve_seeded); a search over flows passes False, since a
    flow too low to keep the fluid within the water table fails at every
    seed, and the retries are most of the cost."""
    from borethm.programme import HydraulicProgramme
    programme=programme or site.programme or HydraulicProgramme.reference_programme()
    g = site_well(z, pipe,programme)

    def solve(P_s):
        kw = dict(m_dot=m_dot, T_inj=site.T_inj, k_rock=site.k_rock, geotherm=geotherm,
                  geometry=g, target_rock_T=float(geotherm(z)), Q_face=Q_FACE_SITE,
                  friction_heat=True, film_mult=film_mult, P_surface=P_s, verbose=False,
                  fluid=fluid,hydraulics_model=programme.hydraulics_model,
                  surface=programme.surface,transitions=programme.transitions,
                  physics=programme.physics,annulus_model=programme.annulus_model,
                  friction=programme.friction,roughness=programme.roughness)
        if programme.annulus_rotation is not None:
            kw.update(annulus_rotation=programme.annulus_rotation,rotary_rpm=programme.rotary_rpm)
        old = m1.solve(**kw, t_years=1.0)
        if exposure is None:
            r = old
        else:
            r = m1.solve(**kw, exposure=exposure, init=old)
            if not r["success"] and retry:
                r = m1.solve_seeded(exposure, **kw)
        r["old"] = old
        r["P_surface"], r["fluid"] = P_s, fluid
        old["P_surface"], old["fluid"] = P_s, fluid
        return r

    r = solve(P_surface)
    T_return = float(r['T_return_surface'])
    if not np.isfinite(T_return) or (P_surface == m1.P_SURF and T_return + 273.15 > 647.096):
        r['success'] = False
        r['failure'] = 'surface return is outside the saturation-pressure domain'
        bp = 0.
    else:
        bp = pr.backpressure(T_return) if P_surface == m1.P_SURF else 0.0
    if bp > 0.0:
        r = solve(m1.P_SURF + bp)
    r["backpressure"] = r["old"]["backpressure"] = bp
    r["hyd"] = m1.hydraulics(m_dot, g, result=r, P_surface=r["P_surface"], fluid=fluid)
    _stated_limits(site, r["hyd"])
    return r


def mass_flow(flow, fluid=None):
    """The mass flow [kg/s] for a flow from SITE_FLOWS. Water's flows are
    in kg/s, as before; a mud's are the same volumes at surface (L/s), so
    the pumps' output and the annular velocity stay with the flow (D4)."""
    return flow if fluid is None else flow * fluid.rho_surface / 1000.0


def ecd_sg(run, z):
    """Annular friction loss of a circulating run as an equivalent density [SG]."""
    return run["hyd"]["dp_annulus"] / (C.MUD_SG_GRAD * z)


def flow_gpm(run):
    """Volumetric flow [gal/min] at the inlet."""
    rho_in = float(m1.fluid_props(np.array([run["Td"][0]]), np.array([run["P_surface"]]),
                                  run.get("fluid"))[0][0])
    return run["m_dot"] / rho_in / GPM


def water_column(site, run, z, budget=True):
    """The static pressure [Pa] at z with water in the hole at a circulating
    run's annulus temperatures, and the wellhead pressure (gauge); with
    budget=False, the constant-gradient column of v1.3.2 and none."""
    if not budget:
        return pr.bottomhole_pressure("connection", z, grad=site.rho_fluid_grad)["P_static"], 0.0
    bp = run.get("backpressure", 0.0)
    b = pr.bottomhole_pressure("connection", z, pr.circulating_temperatures(run), P_surface=bp)
    return b["P_static"], bp


def flow_for_go(site, z, geotherm, pipe, exposure, start, thermal=True, budget=False,
                fluid=None):
    """The lowest flow, from `start` up, at which the verdict is GO within the
    pump limit and with the bit below its survival limit; None if there is
    none up to SITE_FLOWS[-1]."""
    T_rock = float(geotherm(z))
    for md in (f for f in SITE_FLOWS if f >= start):
        r = circulate(site, z, geotherm, pipe, mass_flow(md, fluid), exposure,
                      P_surface=_wellhead(budget), fluid=fluid, retry=not budget)
        if r["hyd"]["over_pump_limit"]:
            return None
        if budget and not r["success"]:
            continue
        if r["T_bottom_delivered"] >= C.BHA_SURVIVAL_TEMP:
            continue
        Pw, bp = water_column(site, r, z, budget)
        ref, cases = stability_inputs(site, z, T_rock, T_wall=float(r["T_bottom_delivered"]),
                                      thermal=thermal, ecd_SG=ecd_sg(r, z), Pw=Pw, P_surface=bp)
        if (ref["window"]["verdict"] == "GO"
                and all(c["admissible"]["admissible"] for c in cases)):
            gpm = flow_gpm(r)
            cap = rig_capacity_gpm(float(r["hyd"]["spp"]))
            return dict(m_dot=md, flow=md, bhct=float(r["T_bottom_delivered"]),
                        spp=float(r["hyd"]["spp"]), ecd_SG=ecd_sg(r, z), gpm=gpm,
                        above_forge=gpm > FORGE_MAX_FLOW_GPM, rig_capacity_gpm=cap,
                        within_rig=gpm <= cap)
    return None


def _wellhead(budget):
    """Model 1's wellhead pressure: atmospheric with the pressure budget,
    v1.3.2's loop operating pressure without."""
    return m1.P_SURF if budget else m1.P_OP


def choose_circulation(site, z, geotherm, exposure=None, pipes=SITE_PIPES, film_mult=1.0,
                       P_surface=m1.P_OP, fluid=None, retry=True):
    """The flow for the wall temperature: the larger of the lowest flow that
    keeps the bit below its survival limit and the lowest that meets the
    hole-cleaning annular velocity, with the standpipe pressure within the pump
    limit; and the best-insulated pipe for which such a flow exists.

    If no pipe meets all three, the conflict is reported and the verdict uses
    the lowest survivable flow within the pump limit, as before; if nothing
    survives, the best pipe's highest flow within the limit.

    retry=False: a flow whose solve fails is passed over (recorded in
    "failed"), and only the run chosen is solved again with retries if it
    failed; v1.3.2 retried every flow.

    The site's Operations may state the pipes tried, the flows searched and
    the tool limit, or one flow, which _fixed_circulation solves alone."""
    ops = _operations(site)
    if pipes is SITE_PIPES and ops.pipes is not None:
        pipes = ops.pipes
    if site.programme is not None and site.programme.segments:
        pipes=(site.programme.segments[0].pipe,)
    grid = ops.flow_grid
    pairs = ([(md, mass_flow(md, fluid)) for md in SITE_FLOWS] if grid is None
             else _stated_flows(*grid, fluid))
    flows, rates = [md for md, _ in pairs], dict(pairs)
    limit = _tool_limit(site)
    if ops.fixed_flow is not None:
        (md, rate), = _stated_flows(ops.fixed_flow[0], (ops.fixed_flow[1],), fluid)
        return _fixed_circulation(site, z, geotherm, exposure, pipes, film_mult, P_surface, fluid,
                                  retry, md, rate, limit, ops.fixed_flow)
    tried = []

    def solved(r, pipe, md):
        if retry or r["success"]:
            return r
        return circulate(site, z, geotherm, pipe, rates[md], exposure, film_mult,
                         P_surface, fluid)

    for pipe in pipes:
        t = dict(pipe=pipe, survival_flow=None, cleaning_flow=None, runs={}, failed=[])
        for md in flows:
            r = circulate(site, z, geotherm, pipe, rates[md], exposure, film_mult,
                          P_surface, fluid, retry)
            if r.get('failure') == 'surface return is outside the saturation-pressure domain':
                t['failed'].append(md)
                continue
            if r["hyd"]["over_pump_limit"]:
                t["pump_limited_at"] = md
                break
            if not r["success"] and not retry:
                t["failed"].append(md)
                continue
            t["runs"][md] = r
            if t["survival_flow"] is None and r["T_bottom_delivered"] < limit:
                t["survival_flow"] = md
            if t["cleaning_flow"] is None and r["hyd"]["cleans_hole"]:
                t["cleaning_flow"] = md
            if t["survival_flow"] is not None and t["cleaning_flow"] is not None:
                return dict(pipe=pipe, m_dot=md, run=solved(r, pipe, md), conflict=None,
                            tried=tried + [t])
        tried.append(t)
    for t in tried:
        if t["survival_flow"] is not None:
            md = t["survival_flow"]
            why = ("no flow within the pump limit both keeps the bit below "
                   f"{limit:.0f} C and cleans the hole")
            return dict(pipe=t["pipe"], m_dot=md, run=solved(t["runs"][md], t["pipe"], md),
                        conflict=why, tried=tried)
    t = next((t for t in tried if t["runs"]), tried[0])
    md = max(t["runs"]) if t["runs"] else flows[0]
    r = t["runs"].get(md) or circulate(site, z, geotherm, t["pipe"], rates[md],
                                       exposure, film_mult, P_surface, fluid)
    r = solved(r, t["pipe"], md)
    return dict(pipe=t["pipe"], m_dot=md, run=r, tried=tried,
                conflict=f"no pipe keeps the bit below {limit:.0f} C "
                         "within the pump limit")


def _stated_flows(name, values, fluid):
    """Stated flows as (evaluator flow number, mass flow [kg/s]) pairs.

    The evaluator's flow number is kg/s with water and L/s at surface with a
    weighted fluid (mass_flow). A flow stated in that unit is used
    unchanged; the other unit is converted at the fluid's surface density
    at 20 C."""
    water = fluid is None
    rho = fluids.water().rho_surface if water else fluid.rho_surface
    pairs = []
    for value in values:
        if name.startswith('mass'):
            pairs.append((value, value) if water else (value * 1000.0 / rho, value))
        else:
            pairs.append((value * rho / 1000.0,) * 2 if water else (value, mass_flow(value, fluid)))
    return pairs


def _fixed_circulation(site, z, geotherm, exposure, pipes, film_mult, P_surface, fluid, retry,
                       md, rate, limit, stated):
    """choose_circulation at one stated flow: md is the evaluator's flow
    number and rate the mass flow [kg/s]. Each pipe is solved at md
    only; the pipe is the first that keeps the bit below the tool limit,
    cleans the hole and stays within the pump limit, then the first that
    keeps the bit below the limit within the pump limit, then the first
    that keeps it below the limit, then the first. The flow is not changed:
    the conflict names each check the flow fails."""
    tried = []
    for pipe in pipes:
        r = circulate(site, z, geotherm, pipe, rate, exposure, film_mult,
                      P_surface, fluid, retry)
        t = dict(pipe=pipe, survival_flow=None, cleaning_flow=None, runs={md: r}, failed=[])
        if not r["success"]:
            t["failed"].append(md)
        else:
            if r["hyd"]["over_pump_limit"]:
                t["pump_limited_at"] = md
            if r["T_bottom_delivered"] < limit:
                t["survival_flow"] = md
            if r["hyd"]["cleans_hole"]:
                t["cleaning_flow"] = md
        tried.append(t)
        if (t["survival_flow"] is not None and t["cleaning_flow"] is not None
                and "pump_limited_at" not in t):
            break
    within = [t for t in tried if "pump_limited_at" not in t]
    chosen = (next((t for t in within if t["survival_flow"] is not None
                    and t["cleaning_flow"] is not None), None)
              or next((t for t in within if t["survival_flow"] is not None), None)
              or next((t for t in tried if t["survival_flow"] is not None), None)
              or tried[0])
    r = chosen["runs"][md]
    if not r["success"] and not retry:
        r = circulate(site, z, geotherm, chosen["pipe"], rate, exposure,
                      film_mult, P_surface, fluid)
    failed = []
    if not r["success"]:
        failed.append("the circulation did not converge")
    if not r["T_bottom_delivered"] < limit:
        failed.append(f"the bit reaches {float(r['T_bottom_delivered']):.0f} C, "
                      f"at or above the {limit:.0f} C tool limit")
    if not r["hyd"]["cleans_hole"]:
        failed.append("the annular velocity is below the hole-cleaning velocity")
    if r["hyd"]["over_pump_limit"]:
        failed.append("the standpipe pressure exceeds the pump limit")
    from borethm.operations import UNITS
    conflict = (f"at the stated flow of {stated[1]:g} {UNITS[stated[0]]}, " + "; ".join(failed)
                if failed else None)
    return dict(pipe=chosen["pipe"], m_dot=md, run=r, conflict=conflict, tried=tried)


def _hydraulics_model(site):
    """The circulation calculation a site's programme selects; v1.6.0 without one."""
    return site.programme.hydraulics_model if site.programme is not None else 'v1.6.0'


def evaluate(site: SiteProfile, v10=False, thermal=True, circulation="v1.3.4", coupled=None, programme=None,
             hydraulics_model=None, surface=None, physics=None, operations=None):
    """Evaluate a SiteProfile through circulation, connections and trips.

    Site inputs use m, Pa, degrees C and SI thermal properties. Validate the
    profile first with validate_site. Stresses and the wall-pressure budget
    use Pa gauge, relative to a 0.1 MPa absolute atmosphere. Circulation
    property pressures are absolute, and hydraulic losses are pressure
    differences. The default circulation='v1.3.4' uses
    the whole-hole programme calculation. This calculation-mode identifier
    is independent of the package version. v10 selects the original model;
    thermal enables wall cooling and coupled overrides the site's coupling.
    Earlier circulation modes remain available for reproducing old releases.

    Coupling uses the site's stiffness in thermal stress, evaluates the
    drilling-rate model with the site's circulation, and iterates rate of
    penetration and exposure together. For modes other than v10:

    | Site flag | coupled argument | Effective flag |
    |---|---|---|
    | False | None | On for v1.3.3 and v1.3.4; off for earlier modes |
    | True | None | On |
    | Either | True | On |
    | Either | False | Off |

    v10 retains the site's flag for None or True; explicit False switches
    it off. The input profile itself is unchanged.

    Return a dictionary containing the site and target depth z [m], rock
    temperature T_rock [degrees C], the circulation and operating programme,
    cycle cases, mud windows, tool gates and status. Whole-programme windows
    use surface fluid density [kg/m3 at 20 degrees C]; cycle SG values are
    equivalent static densities. Use result_dict for a serialisable record.
    This evaluation can require substantial computation.

    programme overrides the site's HydraulicProgramme. hydraulics_model
    optionally selects v1.6.0 or exact v1.5.0 legacy hydraulics. With
    neither given, v10 and the earlier circulation modes use v1.5.0, which
    also keeps the original logarithmic rock term, so they reproduce the
    releases they belong to; circulation='v1.3.4' uses v1.6.0. surface
    optionally overrides its SurfaceLoss. An explicit zero coefficient
    disables an allowance. Unspecified settings use the effective
    programme. The input SiteProfile is unchanged.

    physics is 'v1.8.0' or 'v1.7.0', which restores the previous defaults. None
    uses the programme's physics, and then the package default, v1.8.0. The
    v1.5.0 legacy calculation always uses v1.7.0. The result records physics.

    operations is an Operations, which states choices the evaluator
    otherwise makes by its own rules. None uses the site's operations, and
    then those rules; Operations() keeps every rule. Operations apply to
    circulation='v1.3.4': any stated value with another mode, or pipes with
    a programme that gives custom segments, raises ValueError. The result
    adds the effective operations and the checks against each limit, which
    result_dict reports.
    """
    from borethm.programme import HydraulicProgramme
    if programme is not None:
        if not isinstance(programme,HydraulicProgramme):
            raise TypeError('programme must be HydraulicProgramme or None')
    if operations is not None and not isinstance(operations, Operations):
        raise TypeError('operations must be Operations or None')
    stated = (operations if operations is not None else _operations(site)).stated()
    if stated and (v10 or circulation != 'v1.3.4'):
        raise ValueError("operations apply to circulation='v1.3.4' only")
    effective=programme or site.programme
    if effective is None and hydraulics_model is None and (v10 or circulation != 'v1.3.4'):
        hydraulics_model='v1.5.0'
    if effective is None:
        effective=HydraulicProgramme.reference_programme(hydraulics_model or 'v1.6.0')
    elif hydraulics_model is not None:
        effective=replace(effective,hydraulics_model=hydraulics_model)
    if surface is not None:
        effective=replace(effective,surface=surface)
    settings=_physics.resolve(physics if physics is not None else effective.physics,
                              effective.annulus_model,effective.friction,effective.roughness,effective.hydraulics_model)
    if physics is not None and effective.physics is not None:
        effective=replace(effective,physics=physics)
    if 'pipes' in stated and effective.segments:
        raise ValueError('operations.pipes cannot be combined with a programme that gives custom segments')
    site=replace(site,programme=effective)
    if operations is not None:
        site=replace(site,operations=operations)
    with _physics.using(settings['physics']):
        out=_evaluate(site,v10,thermal,circulation,coupled)
    out['physics']=settings
    return out


def _evaluate(site,v10,thermal,circulation,coupled):
    input_warnings = validate_site(site)
    # coupled: on by default with the pressure budget; on with "v1.3" alone
    # shows what the coupling moves in the v1.3.2 table
    if not v10 and (coupled is True or coupled is None and circulation in ('v1.3.3', 'v1.3.4')):
        site = replace(site, coupled=True)
    elif coupled is False:
        site = replace(site, coupled=False)
    z = site.target(v10)
    geotherm = site.temperature(v10)
    T_rock = float(geotherm(z))

    if circulation in ("v1.3", "v1.3.3", 'v1.3.4') and not v10:
        out = _evaluate_v13(site, thermal, budget=circulation != 'v1.3',
                            corrected=circulation == 'v1.3.4')
        out['input_warnings'] = input_warnings
        return out
    if circulation == "v1.2" and not v10:
        out = _evaluate_v12(site, thermal)
        out['input_warnings'] = input_warnings
        return out

    # --- (1) SURVIVAL & ENERGY: Model 1 with the real LAYERED geotherm ---
    # scan flow for the minimum that keeps the bit < survival ceiling
    surv = None
    for md in (2, 4, 7, 10, 14, 20):
        r = m1.solve(m_dot=md, T_inj=site.T_inj, pipe=wg.LEGACY_VACUUM, k_rock=site.k_rock,
                     geotherm=geotherm, target_depth=z, Q_face=30000.0,
                     verbose=False, hydraulics_model=_hydraulics_model(site))
        if r["T_bottom_delivered"] < C.BHA_SURVIVAL_TEMP:
            surv = (md, r); break
    if surv is None:
        surv = (20, r)
    m_min, m1_run = surv

    # wall temperature: the circulating bottom-hole temperature at the
    # minimum survivable flow, for strength and thermal stress alike; v1.0's
    # 200 C cap under the adapter
    T_wall = None if v10 else float(m1_run["T_bottom_delivered"])
    out = _stability(site, z, T_rock, T_wall, v10, thermal)
    out["m_min"], out["m1"] = m_min, m1_run
    K0, G_deep = out["K0"], out["G_deep"]

    # --- (2/3) DRILLABILITY: regime + quench ROP gain (spallation uses K0=Shmin)
    drill = m3.evaluate(G_deep, K0, out["m_min"], pipe=wg.LEGACY_VACUUM,
                        target_rock_T=T_rock, quench=True, hydraulics_model=_hydraulics_model(site))
    drill_nq = m3.evaluate(G_deep, K0, out["m_min"], pipe=wg.LEGACY_VACUUM,
                           target_rock_T=T_rock, quench=False, hydraulics_model=_hydraulics_model(site))
    out["drill"] = drill
    out["rop_gain"] = drill["ROP"] / drill_nq["ROP"] if drill_nq["ROP"] > 0 else np.nan

    # production-flow energy (the survival run uses min flow, which minimises MW)
    rp = m1.solve(m_dot=10.0, T_inj=site.T_inj, pipe=wg.LEGACY_VACUUM, k_rock=site.k_rock,
                  geotherm=geotherm, target_depth=z, Q_face=30000.0, verbose=False,
                  hydraulics_model=_hydraulics_model(site))
    out["MW_prod"] = rp["Q_product"] / 1e6
    out["Tret_prod"] = rp["T_return_surface"]
    out["circulation"] = "v1.1"
    out['input_warnings'] = input_warnings
    return out


def _stability(site, z, T_rock, T_wall, v10=False, thermal=True, ecd_SG=0.0, Pw=None,
               P_surface=0.0):
    """Stability (Models 4 and 5) for a wall temperature, with the three
    sensitivities; ecd_SG is the circulating friction on the fracture bound,
    Pw the static pressure of the base fluid (stability_inputs)."""
    if Pw is None:
        Pw = water_column(site, None, z, budget=False)[0]
    kw = dict(ecd_SG=ecd_SG, Pw=Pw, P_surface=P_surface)
    ref, cases = stability_inputs(site, z, T_rock, v10=v10, T_wall=T_wall,
                                  thermal=thermal, **kw)
    # sensitivities, each a full re-run of the stability check (no Model 1).
    # "No wall cooling" puts the wall at rock temperature: no thermal hoop
    # stress and no strength gain from cooling, i.e. an uncooled hole.
    w63 = f"W_max {C.BREAKOUT_W_MAX_SITE_DEG:.0f}"
    sens = {} if v10 else {
        "no wall cooling": stability_inputs(site, z, T_rock, T_wall=T_rock,
                                            thermal=False, **kw),
        w63: stability_inputs(site, z, T_rock, T_wall=T_wall, thermal=thermal,
                              W_max=C.BREAKOUT_W_MAX_SITE_DEG, **kw),
        f"no wall cooling, {w63}": stability_inputs(
            site, z, T_rock, T_wall=T_rock, thermal=False,
            W_max=C.BREAKOUT_W_MAX_SITE_DEG, **kw)}
    UCS = ref["UCS"]
    Sv, Shmin, SHmax = ref["Sv"], ref["Shmin"], ref["SHmax"]
    P_fluid = Pw
    # Shmin/Sv at the target from the reference case; v1.0 used the site ratio
    K0 = site.K0_min if v10 else Shmin / Sv
    # effective gradient that reproduces the real target depth in scalar-G models
    G_deep = (T_rock - C.SURFACE_TEMP) / z
    out = dict(site=site, z=z, T_rock=T_rock, Sv=Sv, Shmin=Shmin, SHmax=SHmax,
               P_fluid=P_fluid, UCS=UCS, v10=v10,
               K0=K0, anisotropy=SHmax / Shmin, Pp=ref["Pp"],
               stress=ref, stress_cases=cases, thermal=thermal and not v10,
               T_wall=ref["T_wall"], dsigma_T=ref["dsigma_T"],
               sensitivity={k: dict(stress=r, stress_cases=c) for k, (r, c) in sens.items()},
               no_thermal=None if v10 else dict(stress=sens["no wall cooling"][0],
                                                stress_cases=sens["no wall cooling"][1]),
               G_deep=G_deep)

    # --- (4) CREEP closure: hot vs cooled wall ---
    # cooled wall at the same temperature as the stability checks; 200 C
    # under the v1.0 adapter
    out["creep_hot"] = m4.closure_rate(z, T_rock, ref["T_wall"], 7*86400, cooled=False) * YEAR * 100
    out["creep_cold"] = m4.closure_rate(z, T_rock, ref["T_wall"], 7*86400, cooled=True) * YEAR * 100

    # --- (5) STABILITY: isotropic GRC (uses Shmin as p0) + anisotropic breakout ---
    u_hot, rp_hot, pcr_h, reg_h = m5.grc(P_fluid, Shmin, T_rock, UCS=UCS)
    u_cold, rp_cold, pcr_c, reg_c = m5.grc(P_fluid, Shmin, ref["T_wall"], UCS=UCS)
    out["grc"] = dict(u_hot=u_hot, u_cold=u_cold, rp_hot=rp_hot, rp_cold=rp_cold,
                      reg_h=reg_h, reg_c=reg_c)
    out["breakout"] = ref["breakout"]
    return out


def _evaluate_v12(site, thermal=True, budget=False, fluid=None, rop=None, light=False):
    """The v1.2 evaluation; budget=True takes the pressures from the budget
    (evaluate's circulation="v1.3.3"). fluid: the drilling fluid (water if
    None). rop: Model 3's rate of penetration [m/s], if already known, for
    the wall's exposure. light: the circulation and stability only, without
    the flow for GO and the circulation sensitivities (for the fluid
    iteration)."""
    z = site.target()
    geotherm = site.temperature()
    T_rock = float(geotherm(z))
    # Shmin/Sv for Model 3 doesn't depend on the wall temperature
    pre = stability_inputs(site, z, T_rock, T_wall=T_rock, thermal=False)[0]
    K0 = pre["Shmin"] / pre["Sv"]
    G_deep = (T_rock - C.SURFACE_TEMP) / z

    # pass 1, rock exposed for a year: pipe and flow, then Model 3's rate of
    # penetration for them; pass 2, the wall's exposure from that rate
    P_wh = _wellhead(budget)
    face = lambda r, quench=True: m3.evaluate_at(float(r["T_bottom_delivered"]), z, T_rock, K0,
                                                 quench=quench)
    rop_passes = []
    fixed_rop = _operations(site).rop_m_h
    if fixed_rop is not None:
        rop = fixed_rop / 3600.0
    if rop is None:
        first = choose_circulation(site, z, geotherm, P_surface=P_wh, fluid=fluid,
                                   retry=not budget)
        rop = (face(first["run"]) if site.coupled else
               m3.evaluate(G_deep, K0, first["m_dot"], pipe=first["pipe"],
                           target_rock_T=T_rock, quench=True, hydraulics_model=_hydraulics_model(site)))["ROP"]
        if site.coupled:
            # the rate of penetration and the exposure it sets, to a fixed point
            for _ in range(ROP_MAX_PASSES):
                exposure = m1.exposure_from_rop(z, rop * 3600.0, 0.0)
                circ = choose_circulation(site, z, geotherm, exposure, P_surface=P_wh,
                                          fluid=fluid, retry=not budget)
                new = face(circ["run"])["ROP"]
                rop_passes.append(dict(rop_m_h=rop * 3600, next_m_h=new * 3600))
                if abs(new - rop) <= ROP_TOL * rop:
                    break
                rop = new
    exposure = m1.exposure_from_rop(z, rop * 3600.0, 0.0)
    if not rop_passes:
        circ = choose_circulation(site, z, geotherm, exposure, P_surface=P_wh, fluid=fluid,
                                  retry=not budget)
    run = circ["run"]
    T_wall = float(run["T_bottom_delivered"])
    ecd = ecd_sg(run, z)
    column = lambda r: dict(zip(("Pw", "P_surface"), water_column(site, r, z, budget)))

    out = _stability(site, z, T_rock, T_wall, thermal=thermal, ecd_SG=ecd, **column(run))
    out["m_min"], out["m1"] = circ["m_dot"], run
    out["circulation"] = "v1.2"
    out["budget"] = budget
    out["fluid"] = fluid
    out["circ"] = dict(pipe=circ["pipe"], m_dot=circ["m_dot"], conflict=circ["conflict"],
                       mass_flow=float(run["m_dot"]),
                       mud_too_hot=bool(fluid is not None and fluid.yield_point > 0
                                        and T_wall > fluids.MUD_T_LIMIT),
                       T_return=float(run["T_return_surface"]),
                       backpressure=float(run.get("backpressure", 0.0)),
                       rop=rop, hyd=run["hyd"], bhct=T_wall, ecd_SG=ecd,
                       gpm=flow_gpm(run), above_forge=flow_gpm(run) > FORGE_MAX_FLOW_GPM,
                       bhct_one_year=float(run["old"]["T_bottom_delivered"]),
                       tried=[dict(pipe=t["pipe"].name, survival_flow=t["survival_flow"],
                                   cleaning_flow=t["cleaning_flow"],
                                   pump_limited_at=t.get("pump_limited_at"),
                                   failed=t.get("failed", []))
                              for t in circ["tried"]])

    if site.coupled:
        # Model 3 on the site's own circulation: the coolant at the face is
        # the fluid delivered to the bit
        drill, drill_nq = face(run), face(run, quench=False)
    else:
        drill = m3.evaluate(G_deep, K0, circ["m_dot"], pipe=circ["pipe"],
                            target_rock_T=T_rock, quench=True, hydraulics_model=_hydraulics_model(site))
        drill_nq = m3.evaluate(G_deep, K0, circ["m_dot"], pipe=circ["pipe"],
                               target_rock_T=T_rock, quench=False, hydraulics_model=_hydraulics_model(site))
    out["rop_passes"] = rop_passes
    out["drill"] = drill
    out["rop_gain"] = drill["ROP"] / drill_nq["ROP"] if drill_nq["ROP"] > 0 else np.nan
    if fixed_rop is not None:
        # the stated rate replaces Model 3's; Model 3's is kept beside it
        out["drill"] = dict(drill, ROP=rop, model_ROP=drill["ROP"])
    # heat returned while drilling, early life, single loop
    out["MW_prod"] = run["Q_product"] / 1e6
    out["Tret_prod"] = run["T_return_surface"]
    if light:
        return out

    # the lowest flow at which the same pipe gives GO, within the pump limit
    out["circ"]["go"] = flow_for_go(site, z, geotherm, circ["pipe"], exposure,
                                    circ["m_dot"], thermal, budget, fluid)

    # circulation sensitivities, each with its own wall temperature and
    # circulating friction
    film = circulate(site, z, geotherm, circ["pipe"], mass_flow(circ["m_dot"], fluid), exposure,
                     FILM_MULT_FORGE, P_wh, fluid)
    alt = {
        "rock exposed 1 yr": (run["old"]["T_bottom_delivered"], ecd, run["old"]),
        f"film x{FILM_MULT_FORGE}": (film["T_bottom_delivered"], ecd_sg(film, z), film),
        "static fracture bound": (T_wall, 0.0, run),
    }
    fixed_string=site.programme is not None and bool(site.programme.segments)
    dual = circ if fixed_string else choose_circulation(site, z, geotherm, exposure, pipes=(wg.DUAL_WALL,), P_surface=P_wh,
                              fluid=fluid, retry=not budget)
    out["circ"]["dual_wall"] = dict(pipe=dual["pipe"].name, m_dot=dual["m_dot"],
                                    conflict=dual["conflict"],
                                    bhct=float(dual["run"]["T_bottom_delivered"]),
                                    spp=float(dual["run"]["hyd"]["spp"]),available=not fixed_string)
    if not fixed_string:
        alt["dual-wall pipe (not manufactured)"] = (dual["run"]["T_bottom_delivered"],
                                                ecd_sg(dual["run"], z), dual["run"])
    vit = circ if fixed_string else choose_circulation(site, z, geotherm, exposure, pipes=(wg.VACUUM_INSULATED,),
                             P_surface=P_wh, fluid=fluid, retry=not budget)
    out["circ"]["vacuum"] = dict(m_dot=vit["m_dot"], conflict=vit["conflict"],
                                 bhct=float(vit["run"]["T_bottom_delivered"]),available=not fixed_string)
    if not fixed_string:
        alt["vacuum-insulated pipe"] = (vit["run"]["T_bottom_delivered"], ecd_sg(vit["run"], z),
                                    vit["run"])
    out["circ_sensitivity"] = {}
    for k, (Tw, e, rr) in alt.items():
        r, c = stability_inputs(site, z, T_rock, T_wall=float(Tw), thermal=thermal, ecd_SG=e,
                                **column(rr))
        out["circ_sensitivity"][k] = dict(stress=r, stress_cases=c, T_wall=float(Tw), ecd_SG=e)
    return out


# ------------------------------------------------------- the drilling cycle
SAFE_PAUSE_MAX_H = 168.0     # a week; a longer safe pause is reported as "> 7 d"


def _bottom_conditions(run, z):
    """Annulus temperature [C], film coefficient, hole radius and string OD at
    measured depth z, and the bottoms-up time [h], from a circulating run."""
    g = run["geometry"]
    zz = min(z, g.md_bit - 0.5)
    ga = g.at(np.array([zz]))
    Tu = float(np.interp(zz, run["z"], run["Tu"]))
    h = float(m1.h_dittus(run["m_dot"], ga["A_ann"], ga["Dh_ann"], np.array([Tu]),
                          m1.P_of_z(ga["tvd"]), fluid=run.get("fluid"))[0])
    top, bot = m1._pieces(g)
    A = g.at(0.5 * (top + bot))["A_ann"]
    rho = float(m1.fluid_props(np.array([run["Td"][0]]), np.array([run["P_surface"]]),
                               run.get("fluid"))[0][0])
    bu_h = float(np.sum(A * (bot - top))) * rho / run["m_dot"] / 3600.0
    return dict(Tu=Tu, h=h, r_wall=float(ga["r_wall"][0]), r_string=float(ga["r_out"][0]),
                bu_h=bu_h)


def _static_node(T_rock, z_tvd, r_wall, r_string, fluid=None):
    """Heat capacity [J/m/K] and laminar film of the fluid in a static hole,
    around the string (r_string > 0) or filling it."""
    P, T = m1.P_of_z(np.array([z_tvd])), np.array([T_rock])
    rho, cp, mu, k = (float(np.ravel(x)[0]) for x in m1.fluid_props(T, P, fluid))
    area = np.pi * (r_wall ** 2 - r_string ** 2)
    Dh = 2 * (r_wall - r_string)
    return rho * cp * area, wall_thermal.NU_LAMINAR * k / Dh


TRIP_COLUMN_DZ = 250.0      # m, the most between depths at which the trip column is solved


def trip_temperatures(site, out, run, trip_h, node=True):
    """The fluid column's temperature at the end of a trip: (TVD, T). Down the
    open hole, the static fluid at depths no more than TRIP_COLUMN_DZ apart
    from the bottom to the casing shoe, each circulated against since the bit
    passed it (at the rate of penetration, with the bottoms-up) and then left
    static, without the string, through the trip; without the fluid node, the
    fluid takes the wall's temperature. Above the shoe, Model 1's annulus
    temperatures at the start of the trip. Cached on the run."""
    trip_fluid = out.get('trip_fluid', run.get('fluid')) if out.get('apply_trip_fluid') else run.get('fluid')
    signature = None if trip_fluid is None else (trip_fluid.rho_surface, trip_fluid.mu_ratio,
                                                trip_fluid.yield_point, trip_fluid.conserve_mass)
    key = (round(trip_h, 6), node, signature) if out.get('apply_trip_fluid') else (round(trip_h, 6), node)
    cache = run.setdefault("trip_columns", {})
    if key in cache:
        return cache[key]
    from borethm import drilling_cycle as dc
    t = dc.forge_timings()
    z_bit = out["z"]
    geotherm = site.temperature()
    g = run["geometry"]
    shoe = max(h.md_top for h in g.hole)
    rop = out["drill"]["ROP"] * 3600.0
    depths = np.linspace(shoe, z_bit, int(np.ceil((z_bit - shoe) / TRIP_COLUMN_DZ)) + 1)
    T_end = []
    for d in depths:
        T_r = float(geotherm(d))
        bc = _bottom_conditions(run, d)
        cap, hs = _static_node(T_r, d, bc["r_wall"], 0.0, trip_fluid)
        hist = [wall_thermal.State("circulating", ((z_bit - d) / rop + bc["bu_h"]) * 3600,
                                   T_fluid=bc["Tu"], h=bc["h"]),
                wall_thermal.State("static", trip_h * 3600, h=hs, C=cap if node else 0.0)]
        res = wall_thermal.run(hist, T_r, bc["r_wall"], site.k_rock, C.RHO_ROCK * C.CP_ROCK,
                               n=120, growth=1.2)
        _, T_wall, T_node = res.ends[-1]
        T_end.append(T_node if node else T_wall)
    tvd_c, T_c = pr.circulating_temperatures(run)
    above = tvd_c < g.survey.tvd(shoe)
    out_ = (np.concatenate([tvd_c[above], g.survey.tvd(depths)]),
            np.concatenate([T_c[above], T_end]))
    cache[key] = out_
    return out_


def pause_temperatures(site, out, run, node=True):
    """The fluid column's temperature through a pause from the end of
    drilling, with the string in the hole: (TVD, times [h], T [times x TVD]).
    As trip_temperatures, the static fluid at depths down the open hole,
    each circulated against since the bit passed it, then left static for up
    to SAFE_PAUSE_MAX_H; above the shoe, Model 1's annulus temperatures.
    Cached on the run."""
    cache = run.setdefault("pause_columns", {})
    if node in cache:
        return cache[node]
    z_bit = out["z"]
    geotherm = site.temperature()
    g = run["geometry"]
    shoe = max(h.md_top for h in g.hole)
    rop = out["drill"]["ROP"] * 3600.0
    depths = np.linspace(shoe, z_bit, int(np.ceil((z_bit - shoe) / TRIP_COLUMN_DZ)) + 1)
    hours = np.concatenate([[0.0], np.geomspace(0.01, SAFE_PAUSE_MAX_H, 60)])
    T = np.empty((len(hours), len(depths)))
    for j, d in enumerate(depths):
        T_r = float(geotherm(d))
        bc = _bottom_conditions(run, d)
        cap, hs = _static_node(T_r, d, bc["r_wall"], bc["r_string"], run.get("fluid"))
        t_c = max((z_bit - d) / rop, 1e-3) * 3600
        hist = [wall_thermal.State("circulating", t_c, T_fluid=bc["Tu"], h=bc["h"]),
                wall_thermal.State("static", SAFE_PAUSE_MAX_H * 3600, h=hs,
                                   C=cap if node else 0.0, T_node0=bc["Tu"])]
        res = wall_thermal.run(hist, T_r, bc["r_wall"], site.k_rock, C.RHO_ROCK * C.CP_ROCK,
                               n=120, growth=1.2)
        after = res.t > t_c
        series = res.T_node if node else res.T_wall
        start = bc["Tu"] if node else float(np.interp(t_c, res.t, res.T_wall))
        T[:, j] = np.interp(t_c + hours * 3600, np.concatenate([[t_c], res.t[after]]),
                            np.concatenate([[start], series[after]]))
    tvd_c, T_c = pr.circulating_temperatures(run)
    above = tvd_c < g.survey.tvd(shoe)
    tvd = np.concatenate([tvd_c[above], g.survey.tvd(depths)])
    T_all = np.hstack([np.tile(T_c[above], (len(hours), 1)), T])
    cache[node] = (tvd, hours, T_all)
    return cache[node]


def _ref_depth(site, z, T_rock, Pw, thermal=True):
    """The deepest reach of the uncooled breakout across the site's stress and
    strength cases [m beyond the wall]: the depth whose temperature the wall
    check uses (model5.breakout_with_skin)."""
    thermo = -thermal_hoop_stress(T_rock, T_rock - 1.0, site) if thermal else 0.0
    d = 0.0
    for p in site.stress_cases:
        for _, ucs in site.strength_cases:
            d = max(d, m5.uncooled_depth(p.SHmax(z), p.Shmin(z), Pw, float(p.Pp(z)), 0.11,
                                         T_rock, ucs, thermo))
    return d


def site_cycle(site, out, connection="p90", trip_scale=1.0, run=None, label="base", node=True,
               form_h=0.0, fresh="p10", verdict_only=False, thermal=None):
    """Verdicts through the drilling cycle for the wall element one stand above
    the end of a bit run at the target: drilling (circulating pressure, the
    wall as the bit passes it), the connection (static, the wall at the end of
    the 90th percentile connection) and the trip (static, the wall at the end
    of the trip), with the safe pause and the trip fluid weight.

    Drilling is judged when the bit exposes the rock. Elastic failure is
    immediate, and the rock at the depth the breakout reaches has not yet been
    cooled then, so the fluid must hold the wall at formation temperature.
    form_h: a time [h] the breakout is assumed to take to form, during which
    circulation cools that rock (the sensitivity; no data support one).

    The connection is also checked on the rock the bit has just drilled: it
    is circulated against only from the last new hole until the pumps stop
    (fresh: FORGE's 10th percentile, "p10", or its median), then sits through
    the connection at static pressure. The drilling fluid must hold the wall
    in every state and stay below the fracture limit while circulating.

    The pressures come from the budget (pressure.py) when out["budget"]: the
    water column at the annulus temperatures while drilling and through a
    connection, the column at the end of the trip (trip_temperatures), and
    the surge and swab allowance on both bounds through the trip. A trip fluid
    heavier than water is weighted at surface and expands with the column as
    it heats, so it must reach the lower bound at the end of the trip and stay
    below the upper at its start. Without the budget, v1.3.2's column of
    constant gradient in every state.

    verdict_only: return the site verdict and the deciding case's drilling
    fluid without the safe pause and the full-field check (for searches).
    thermal: the thermal hoop stress on or off, the evaluation's by default."""
    from borethm import drilling_cycle as dc
    thermal = out.get("thermal", True) if thermal is None else thermal
    t = _timings(site)
    z = out["z"]
    T_rock = out["T_rock"]
    run = run or out["m1"]
    corrected = out.get('apply_trip_fluid', False)
    trip_fluid = out.get('trip_fluid', run.get('fluid')) if corrected else run.get('fluid')
    make_fluid = out.get('_make_fluid', fluids.Mud)
    bc = _bottom_conditions(run, z)
    a = bc["r_wall"]
    rop = out["drill"]["ROP"] * 3600.0
    ops = _operations(site)
    if ops.trip_scale is not None:
        trip_scale = trip_scale * ops.trip_scale
    hist = dc.element_history(z, rop, bc["bu_h"], t, connection, trip_scale)
    if ops.trip_hours is not None:
        hist[-1] = dc.Step("static", ops.trip_hours * trip_scale, "trip")
    budget = out.get("budget", False)
    sg = C.MUD_SG_GRAD * z
    temps_c = pr.circulating_temperatures(run)
    if budget:
        bp = run.get("backpressure", 0.0)
        temps_t = trip_temperatures(site, out, run, hist[-1].hours, node)
        actual_drill = run.get('fluid') if corrected else None
        actual_trip = trip_fluid if corrected else None
        p_c = pr.bottomhole_pressure("connection", z, temps_c, fluid=actual_drill, P_surface=bp)
        p_d = pr.bottomhole_pressure("drilling", z, temps_c, fluid=actual_drill, run=run, P_surface=bp)
        p_t = pr.bottomhole_pressure("trip", z, temps_t, fluid=actual_trip, P_surface=bp,
                                     allowance_SG=pr.TRIP_ALLOWANCE_SG)
    else:
        bp = 0.0
        p_c = pr.bottomhole_pressure("connection", z, grad=site.rho_fluid_grad)
        p_d = pr.bottomhole_pressure("drilling", z, grad=site.rho_fluid_grad, run=run)
        p_t = p_c
    allow = p_t["allowance"] / sg
    Pw = p_c["P_static"]
    reference_water = pr.bottomhole_pressure('connection', z, temps_c, P_surface=bp) if corrected and budget else p_c
    d_ref = _ref_depth(site, z, T_rock, reference_water['P_static'], thermal)
    states = []
    for st in hist:
        if st.kind == "circulating":
            states.append(wall_thermal.State("circulating", st.hours * 3600, T_fluid=bc["Tu"], h=bc["h"]))
        else:
            r_str = bc["r_string"] if st.label == "connection" else 0.0
            state_fluid = trip_fluid if corrected and st.label == 'trip' else run.get('fluid')
            cap, hs = _static_node(T_rock, z, a, r_str, state_fluid)
            states.append(wall_thermal.State("static", st.hours * 3600, h=hs, C=cap if node else 0.0))
    total = sum(st.hours for st in hist) * 3600 + SAFE_PAUSE_MAX_H * 3600
    r_max = wall_thermal.r_max_for(a, site.k_rock / (C.RHO_ROCK * C.CP_ROCK), total)
    res = wall_thermal.run(states, T_rock, a, site.k_rock, C.RHO_ROCK * C.CP_ROCK, n=150,
                           r_max=r_max, growth=1.2)
    T_ref = lambda field: float(np.interp(a + d_ref, res.r, field))
    T_conn, T_trip, T_end = T_ref(res.fields[1]), T_ref(res.fields[4]), T_ref(res.fields[3])
    # the connection on freshly drilled rock at the bottom of the hole
    fresh_min = t.fresh_circ_p10_min if fresh == "p10" else t.fresh_circ_median_min
    conn_h = (t.connection_median_min if connection == "median" else t.connection_p90_min) / 60.0
    cap_f, hs_f = _static_node(T_rock, z, a, bc["r_string"], run.get("fluid"))
    st_f = [wall_thermal.State("circulating", fresh_min * 60, T_fluid=bc["Tu"], h=bc["h"]),
            wall_thermal.State("static", conn_h * 3600, h=hs_f, C=cap_f if node else 0.0,
                               T_node0=bc["Tu"])]
    # with time allowed for breakouts to form, the fresh rock is judged when
    # they would form, circulated against again after the connection
    rest = form_h * 3600 - (fresh_min * 60 + conn_h * 3600)
    if rest > 0:
        st_f.append(wall_thermal.State("circulating", rest, T_fluid=bc["Tu"], h=bc["h"]))
    r_f = wall_thermal.run(st_f, T_rock, a, site.k_rock, C.RHO_ROCK * C.CP_ROCK, n=150, r_max=r_max,
                           growth=1.2)
    T_fresh = T_ref(r_f.fields[-1])
    if form_h > 0:
        r0 = wall_thermal.run([wall_thermal.State("circulating", form_h * 3600, T_fluid=bc["Tu"], h=bc["h"])],
                              T_rock, a, site.k_rock, C.RHO_ROCK * C.CP_ROCK, n=150, r_max=r_max,
                              growth=1.2)
        T_drill = T_ref(r0.fields[-1])
    else:
        T_drill = T_rock
    ecd = p_d["friction"] / sg
    ref_d, cases_d = stability_inputs(site, z, T_rock, T_wall=T_drill, Pw=p_d["P_lo"], thermal=thermal,
                                      P_surface=bp)
    ref_c, cases_c = stability_inputs(site, z, T_rock, T_wall=T_conn, Pw=Pw, P_surface=bp,
                                      thermal=thermal)
    # through the trip, swab on the lower bound and surge on the upper
    ref_t, cases_t = stability_inputs(site, z, T_rock, T_wall=T_trip, Pw=p_t["P_lo"], thermal=thermal,
                                      ecd_SG=allow, P_surface=bp)
    ref_f, cases_f = stability_inputs(site, z, T_rock, T_wall=T_fresh, Pw=Pw, P_surface=bp,
                                      thermal=thermal)
    states_out = {"drilling": (ref_d, T_drill), "connection": (ref_c, T_conn),
                  "connection, fresh rock": (ref_f, T_fresh), "trip": (ref_t, T_trip)}

    # Each stress and strength case is followed through the cycle on its own:
    # its drilling fluid weight (the lightest static weight that holds the wall
    # while circulating, less the friction it was checked with, and through a
    # connection, never below water), its trip fluid weight and its verdict.
    # The site takes the worst case, with the range across cases; the weights
    # and safe pause reported are the deciding case's (the worst verdict, then
    # the heaviest trip fluid).
    water = reference_water['SG']
    water_t = (pr.bottomhole_pressure('trip', z, temps_t, P_surface=bp)['SG']
               if corrected and budget else p_t['SG'])
    need = (lambda w: w['SG_lo']) if corrected else (lambda w: w['SG_lo'] if w['verdict'] != 'GO' else 0.)

    def trip_start(SG_end):
        """The trip fluid's equivalent density at the start of the trip, for
        the equivalent density SG_end at its end, and its surface density."""
        if not budget:
            return SG_end, None
        rho_s = pr.surface_density_for(SG_end, z, temps_t, make_fluid, bp)
        mud = None if rho_s is None else make_fluid(rho_s)
        SG0 = (np.interp(z, temps_c[0], pr.column(*temps_c, mud, bp)) - bp) / sg
        return float(SG0), rho_s

    per_case = []
    for cd, cc, cf, ct in zip(cases_d, cases_c, cases_f, cases_t):
        drill = max(water, need(cd["window"]) - ecd, need(cc["window"]), need(cf["window"]))
        # the drilling fluid, set by whichever state needs most, must not
        # fracture the rock while circulating
        drill_hi = cd["window"]["SG_hi"] - ecd
        v_d = cd["window"]["verdict"] if drill <= drill_hi + 1e-9 else "NO-GO"
        # a connection that sets a fluid heavier than water makes drilling
        # conditional on that fluid, whatever the circulating window alone says
        if v_d == "GO" and drill > water + 1e-9:
            v_d = "CONDITIONAL"
        # the trip fluid, at the end of the trip with the swab allowance, must
        # not fracture the rock at the start, with the surge allowance
        trip_SG = max(water_t, need(ct["window"]) + allow)
        trip_SG0, trip_rho = trip_start(trip_SG)
        v_t = ct["window"]["verdict"]
        if budget and trip_SG0 > ct["window"]["SG_hi"] + 1e-9:
            v_t = "NO-GO"
        vs = [v_d, cc["window"]["verdict"], cf["window"]["verdict"], v_t]
        v = "GO" if all(x == "GO" for x in vs) else ("CONDITIONAL" if all(x != "NO-GO" for x in vs)
                                                       else "NO-GO")
        per_case.append(dict(label=ct["label"], profile=ct["profile"], UCS=ct["UCS"], verdict=v,
                             states=dict(zip(("drilling", "connection", "connection, fresh rock",
                                              "trip"), vs)),
                             drill_SG=drill, drill_SG_hi=drill_hi,
                             trip_SG=trip_SG, trip_SG_start=trip_SG0, trip_rho_surface=trip_rho,
                             trip_SG_hi=ct["window"]["SG_hi"]))
    gov = max(per_case, key=lambda c: (VERDICT_ORDER.index(c["verdict"]), c["trip_SG"]))
    if verdict_only:
        return dict(site_verdict=worst_verdict([c["verdict"] for c in per_case]),
                    drill_SG=gov["drill_SG"], drill_SG_hi=gov["drill_SG_hi"],
                    deciding_case=gov["label"])
    w_drill_SG = gov["drill_SG"]
    Pw_drill = w_drill_SG * sg + bp
    thermo = -thermal_hoop_stress(T_rock, T_rock - 1.0, site) if thermal else 0.0
    p_g, ucs_g = gov["profile"], gov["UCS"]

    def width_ok(T_r, Pw_drill=Pw_drill):
        w = m5.breakout_width(p_g.SHmax(z), p_g.Shmin(z), Pw_drill, float(p_g.Pp(z)), T_r, ucs_g,
                              thermo * (T_r - T_rock))
        return w <= C.BREAKOUT_W_MAX_DEG + 1e-6

    field_drill = res.fields[3]
    C_s, h_s = _static_node(T_rock, z, a, bc["r_string"], run.get("fluid"))
    C_s = C_s if node else 0.0

    def after_pause(hours):
        rr = wall_thermal.run([wall_thermal.State("static", hours * 3600, h=h_s, C=C_s, T_node0=bc["Tu"])],
                              T_rock, a, site.k_rock, C.RHO_ROCK * C.CP_ROCK, n=150, r_max=r_max,
                              T0=field_drill, growth=1.2)
        return T_ref(rr.fields[-1])

    pause_P = {}

    def pause_pressure(SG, hours):
        """The static pressure [Pa] at the bottom a given time into a pause,
        for the fluid at static weight SG at the end of drilling. With the
        budget, the fluid at that weight in the circulating column heats with
        the column, and the pressure falls; without it, constant."""
        if not budget:
            return SG * sg + bp
        key = round(SG, 6)
        if key not in pause_P:
            tvd_p, hrs, T_p = pause_temperatures(site, out, run, node)
            rho = pr.surface_density_for(SG, z, temps_c, make_fluid, bp)
            mud = None if rho is None else make_fluid(rho)
            pause_P[key] = (hrs, np.array([np.interp(z, tvd_p, pr.column(tvd_p, T_p[i], mud, bp))
                                           for i in range(len(hrs))]))
        hrs, P = pause_P[key]
        return float(np.interp(hours, hrs, P))

    def safe_pause_at(SG):
        """The longest pause [h] from the end of drilling for which the
        deciding case's width stays within W_max for a fluid of static weight
        SG at the end of drilling (0 if it fails at once, inf beyond a week)."""
        ok = lambda h: width_ok(after_pause(h), pause_pressure(SG, h))
        if not width_ok(T_ref(field_drill), pause_pressure(SG, 0.0)):
            return 0.0
        if ok(SAFE_PAUSE_MAX_H):
            return float("inf")
        lo, hi = 0.0, SAFE_PAUSE_MAX_H
        for _ in range(18):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if ok(mid) else (lo, mid)
        return 0.5 * (lo + hi)

    # The heuristic (the wall check at the temperature of the rock at the
    # uncooled breakout's depth) against the full stress field in the first
    # minutes after exposure, when the contracting skin pushes hoop stress into
    # the rock behind it: the failed depth at the Shmin azimuth, at the
    # drilling fluid with the circulating friction, for the deciding case.
    Pw_circ = Pw_drill + p_d["friction"]
    skin = []
    for minutes in (0.0, 1.0, 2.0, 5.0, 10.0):
        if minutes == 0.0:
            field = np.full_like(res.r, T_rock)
        else:
            rr = wall_thermal.run([wall_thermal.State("circulating", minutes * 60, T_fluid=bc["Tu"],
                                                      h=bc["h"])], T_rock, a, site.k_rock,
                                  C.RHO_ROCK * C.CP_ROCK, n=150, r_max=r_max, growth=1.2)
            field = rr.fields[-1]
        b = m5.breakout_behind_wall(p_g.SHmax(z), p_g.Shmin(z), Pw_circ, float(p_g.Pp(z)), a, res.r,
                                    field, T_rock, ucs_g, thermo, d_theta=1.0)
        skin.append(dict(minutes=minutes, depth=b["depth"], width_wall=b["width_wall"],
                         T_ref=T_ref(field)))
    depth_unc = m5.uncooled_depth(p_g.SHmax(z), p_g.Shmin(z), Pw_circ, float(p_g.Pp(z)), a, T_rock,
                                  ucs_g, thermo)

    safe = safe_pause_at(w_drill_SG)
    trip_h = hist[-1].hours
    order = [c["verdict"] for c in per_case]
    site_v = worst_verdict(order)
    if len(set(order)) > 1:
        site_v += f" [{min(order, key=VERDICT_ORDER.index)}..{worst_verdict(order)}]"
    verdicts = {k: worst_verdict([c["states"][k] for c in per_case])
                for k in ("drilling", "connection", "connection, fresh rock", "trip")}
    # the surface density of each fluid, and the bottomhole pressure the trip
    # fluid loses as the column heats through the trip
    drill_rho = pr.surface_density_for(w_drill_SG, z, temps_c, make_fluid, bp) if budget else None
    budget_out = dict(water_SG=water, water_SG_trip=water_t, allowance_SG=allow, backpressure=bp,
                      drill_rho_surface=drill_rho, trip_rho_surface=gov["trip_rho_surface"],
                      trip_SG_start=gov["trip_SG_start"],
                      trip_dP_heating=(gov["trip_SG_start"] - gov["trip_SG"]) * sg,
                      water_dP_heating=(water - water_t) * sg,
                      pressures=dict(drilling=p_d, connection=p_c, trip=p_t),
                      temperatures=dict(circulating=temps_c, trip=temps_t if budget else None))
    return dict(label=label, z=z, T_rock=T_rock, rop_m_h=rop, bottoms_up_h=bc["bu_h"],
                budget=budget_out,
                T_fluid=bc["Tu"], h=bc["h"], depth_ref=d_ref, ecd_SG=ecd,
                T_ref={**{k: v[1] for k, v in states_out.items()}, "end of drilling": T_end},
                states={k: v[0] for k, v in states_out.items()},
                cases={"drilling": cases_d, "connection": cases_c, "trip": cases_t},
                per_case=per_case, deciding_case=gov["label"],
                verdicts=verdicts,
                drill_SG=w_drill_SG, safe_pause_h=safe, trip_h=trip_h,
                trip_SG=gov["trip_SG"], trip_SG_hi=gov["trip_SG_hi"], drill_SG_hi=gov["drill_SG_hi"],
                fresh_circ_min=fresh_min,
                trip_window_open=bool(max(gov["trip_SG"], gov["trip_SG_start"])
                                      <= gov["trip_SG_hi"]),
                site_verdict=site_v, history=hist, skin=skin, skin_depth_uncooled=depth_unc, result=res, r_ref=a + d_ref, a=a,
                safe_pause_at=safe_pause_at, after_pause=after_pause, width_ok=width_ok,
                pause_pressure=pause_pressure)


# ------------------------------------------------------- common windows
WINDOW_DZ = 100.0                 # m between the depths checked down the hole
RHO_GRID = np.arange(1000.0, 2601.0, 50.0)   # kg/m3, surface densities tabulated
# What sets a window bound at a depth (mud_window): the lower bound is the
# pressure that keeps the breakout within its width limit, or the pore
# pressure where that is higher; the upper bound is Shmin less the margin.
LOWER_MECHANISMS = ("breakout width", "pore pressure")
UPPER_MECHANISM = "Shmin less margin"
COMMON_STATES = (("drilling_fluid", ("drilling", "connection", "fresh rock")),
                 ("trip_fluid", ("trip",)))


def _lower_mechanism(case):
    """What sets a case's lower bound: pore pressure where mud_window's lower
    bound equals it, otherwise the breakout width."""
    w = case["window"]
    return LOWER_MECHANISMS[1] if w["Pw_lo"] <= case["Pp"] else LOWER_MECHANISMS[0]


def _window_profile(rows, labels):
    """The bounds common_windows found at each depth, from its rows
    {(state, case, md): dict(lo, lo_by, hi, hi_by)}: for each state and
    case, and for the drilling and trip fluids across their states and
    cases, the lower and upper surface densities [kg/m3 at 20 C] at every
    depth, deepest first, with the mechanism that sets each. None where a
    state sets no bound at a depth."""
    depths = sorted({md for _, _, md in rows}, reverse=True)
    states = {}
    for st in ("drilling", "connection", "fresh rock", "trip"):
        cases = {}
        for lab in labels:
            if any((st, lab, md) in rows for md in depths):
                cells = [rows.get((st, lab, md), {}) for md in depths]
                cases[lab] = {"lo_kg_m3": [c.get("lo") for c in cells],
                              "lo_mechanism": [c.get("lo_by") for c in cells],
                              "hi_kg_m3": [c.get("hi") for c in cells],
                              "hi_mechanism": [c.get("hi_by") for c in cells]}
        states[st] = cases
    profile = dict(depths_m=depths, states=states)
    for name, sts in COMMON_STATES:
        lo, lo_by, hi, hi_by, width = [], [], [], [], []
        for md in depths:
            cells = [(rows[(st, lab, md)], st, lab) for st in sts for lab in labels
                     if (st, lab, md) in rows]
            low = [(c["lo"], st, lab, c["lo_by"]) for c, st, lab in cells if c["lo"] is not None]
            high = [(c["hi"], st, lab, c["hi_by"]) for c, st, lab in cells if c["hi"] is not None]
            b_lo = max(low, key=lambda x: x[0]) if low else None
            b_hi = min(high, key=lambda x: x[0]) if high else None
            lo.append(None if b_lo is None else b_lo[0])
            hi.append(None if b_hi is None else b_hi[0])
            lo_by.append(None if b_lo is None else dict(state=b_lo[1], case=b_lo[2], mechanism=b_lo[3]))
            hi_by.append(None if b_hi is None else dict(state=b_hi[1], case=b_hi[2], mechanism=b_hi[3]))
            width.append(None if b_lo is None or b_hi is None else b_hi[0] - b_lo[0])
        profile[name] = {"lo_kg_m3": lo, "lo_by": lo_by, "hi_kg_m3": hi, "hi_by": hi_by,
                         "width_kg_m3": width}
    return profile


def common_windows(site, out, cycle=None, run=None, node=True, extra_depths=(), refine=True,
                   record=None):
    """The fluid that suits every scenario in every state, down the hole.

    For each stress and strength case (scenario) and each state, the window
    is the range of the fluid's density at surface (20 C) that holds the
    wall and stays below the fracture limit; a fluid's equivalent density
    varies with depth as its column's temperature does, so the bounds are
    surface densities. The states:

      drilling        the lower bound at the bottom, the wall at formation
                      temperature at circulating pressure; the upper bound,
                      at circulating pressure (the static column plus the
                      annular friction above the depth), at every depth;
      connection      at the bottom, at static pressure (site_cycle);
      fresh rock      the connection on rock just drilled, at every depth,
                      after FORGE's 10th-percentile circulation and its
                      90th-percentile connection; the column has the
                      circulating temperatures of the run at the target, an
                      approximation for a hole that was shallower then;
      trip            at every depth: the element there circulated since the
                      bit passed it, with the last connection it saw (earlier
                      ones, each followed by hours of circulation, leave no
                      trace at the wall), the bottoms-up and the trip; the
                      lower bound on the column at the end of the trip with
                      the swab allowance, the upper on the column at its
                      start with the surge allowance.

    Depths: every WINDOW_DZ from one stand above the bit to the casing shoe,
    and the shoe. Each bound's binding depth is reported. The intersection
    across scenarios is the prescription: the drilling fluid (drilling,
    connection and fresh rock) and the trip fluid. If it is empty, the
    deciding pair of scenarios is named. The site verdict is unchanged; this
    is a separate output.

    record: a dictionary to fill with the bounds at each depth, with the
    mechanism that sets each (_window_profile); it does not change the
    windows."""
    from borethm import drilling_cycle as dc
    t = _timings(site)
    cycle = cycle or out["cycle"]
    run = run or out["m1"]
    g = run["geometry"]
    z, geotherm = out["z"], site.temperature()
    thermal = out.get("thermal", True)
    fluid_w = fluids.water()
    make_fluid = out.get('_make_fluid', fluids.Mud)
    bp = run.get("backpressure", 0.0)
    temps_c = pr.circulating_temperatures(run)
    trip_h = cycle["trip_h"]
    temps_t = trip_temperatures(site, out, run, trip_h, node)
    allow = pr.TRIP_ALLOWANCE_SG
    rhocp_rock = C.RHO_ROCK * C.CP_ROCK
    rop = out["drill"]["ROP"] * 3600.0
    stand = t.stand_ft * dc.FT
    shoe = max(h.md_top for h in g.hole)
    complete = out.get('coverage_corrected', False)
    form_h = out.get('form_h', 0.0)
    if complete:
        depths = np.unique(np.r_[np.arange(z, shoe, -WINDOW_DZ), z, shoe, max(shoe, z - stand), extra_depths])[::-1]
        depths = depths[(depths >= shoe) & (depths <= z)]
    else:
        depths = np.unique(np.concatenate([np.arange(z - stand, shoe, -WINDOW_DZ), [shoe]]))[::-1]
    # the fresh-rock connection is also checked at the target, on the rock
    # the bit has just drilled; the trip starts one stand up, as site_cycle's
    all_depths = depths if complete else np.concatenate([[z - 0.5], depths])

    # each column's pressure at every depth for a range of surface densities
    def table(temps):
        tvd, T = temps
        rows = [pr.column(tvd, T, fluid_w, bp)] + [pr.column(tvd, T, make_fluid(r), bp)
                                                   for r in RHO_GRID[1:]]
        return np.array(rows), tvd
    P_c, tvd_c = table(temps_c)
    P_t, tvd_t = table(temps_t)
    rho_grid = np.concatenate([[fluid_w.rho_surface], RHO_GRID[1:]])

    def rho_for(P_target, d, which):
        """The surface density whose static column reaches P_target at depth
        d; below water's density by proportion if water already exceeds it
        (no fluid fits), inf past the table."""
        P, tvd = (P_c, tvd_c) if which == "c" else (P_t, tvd_t)
        col = np.array([np.interp(g.survey.tvd(d), tvd, row) for row in P])
        if P_target <= col[0]:
            return float(rho_grid[0] * (P_target - bp) / (col[0] - bp))
        if P_target > col[-1]:
            return float("inf")
        return float(np.interp(P_target, col, rho_grid))

    bounds = {}      # (state, case label) -> dict(lo, lo_md, hi, hi_md)
    rows = {}        # (state, case label, md) -> the bounds at that depth, for record

    def update(state, label, lo=None, hi=None, md=None, case=None):
        b = bounds.setdefault((state, label), dict(lo=rho_grid[0], lo_md=None,
                                                   hi=float("inf"), hi_md=None))
        if lo is not None and lo > b["lo"]:
            b.update(lo=lo, lo_md=md)
        if hi is not None and hi < b["hi"]:
            b.update(hi=hi, hi_md=md)
        if record is not None:
            row = rows.setdefault((state, label, float(md)), dict(lo=None, lo_by=None, hi=None,
                                                                   hi_by=None))
            if lo is not None and (row["lo"] is None or lo > row["lo"]):
                row.update(lo=float(lo), lo_by=_lower_mechanism(case))
            if hi is not None and (row["hi"] is None or hi < row["hi"]):
                row.update(hi=float(hi), hi_by=UPPER_MECHANISM)

    # at the bottom: drilling (circulating) and the connection (static)
    fric_z = pr.annulus_friction(run, z)
    for c in cycle["cases"]["drilling"]:
        update("drilling", c["label"], lo=rho_for(c["window"]["Pw_lo"] - fric_z, z, "c"), md=z,
               case=c)
    for c in cycle["cases"]["connection"]:
        update("connection", c["label"], lo=rho_for(c["window"]["Pw_lo"], z, "c"),
               hi=rho_for(c["window"]["Pw_hi"], z, "c"), md=z, case=c)

    fresh_s = t.fresh_circ_p10_min * 60
    conn_s = t.connection_p90_min * 60
    stand_h = stand / rop
    for d in all_depths:
        T_r = float(geotherm(d))
        bc = _bottom_conditions(run, d)
        a = bc["r_wall"]
        sg_d = C.MUD_SG_GRAD * d
        Pw_c = float(np.interp(g.survey.tvd(d), tvd_c, P_c[0]))
        Pw_t = float(np.interp(g.survey.tvd(d), tvd_t, P_t[0]))
        d_ref = _ref_depth(site, d, T_r, Pw_c, thermal)
        r_max = wall_thermal.r_max_for(a, site.k_rock / rhocp_rock, (z - d) / rop * 3600 + 30 * 86400)
        cap_s, hs_s = _static_node(T_r, d, a, bc["r_string"], run.get("fluid"))
        trip_material = out.get('trip_fluid', run.get('fluid')) if out.get('apply_trip_fluid') else run.get('fluid')
        cap_o, hs_o = _static_node(T_r, d, a, 0.0, trip_material)
        # fresh rock at this depth, when the bit was here
        fresh_history = [wall_thermal.State("circulating", fresh_s, T_fluid=bc["Tu"], h=bc["h"]),
                         wall_thermal.State("static", conn_s, h=hs_s, C=cap_s if node else 0.0,
                                            T_node0=bc["Tu"])]
        if form_h * 3600. > fresh_s + conn_s:
            fresh_history.append(wall_thermal.State('circulating', form_h * 3600. - fresh_s - conn_s,
                                                     T_fluid=bc['Tu'], h=bc['h']))
        r_f = wall_thermal.run(fresh_history,
                               T_r, a, site.k_rock, rhocp_rock, n=120, r_max=r_max, growth=1.2)
        T_f = float(np.interp(a + d_ref, r_f.r, r_f.fields[-1]))
        # the trip, with this element's history since the bit passed it
        circ_h = max((z - d) / rop - stand_h / 2, 1e-3)
        hist = [wall_thermal.State("circulating", circ_h * 3600, T_fluid=bc["Tu"], h=bc["h"]),
                wall_thermal.State("static", conn_s, h=hs_s, C=cap_s if node else 0.0),
                wall_thermal.State("circulating", (stand_h / 2 + bc["bu_h"]) * 3600,
                                   T_fluid=bc["Tu"], h=bc["h"]),
                wall_thermal.State("static", trip_h * 3600, h=hs_o, C=cap_o if node else 0.0)]
        if complete and (z - d) / rop < stand_h / 2:
            # Young rock in the final half stand did not exist at the earlier
            # connection. Its circulation age ends at the actual target.
            hist = [wall_thermal.State('circulating', ((z - d) / rop + bc['bu_h']) * 3600.,
                                       T_fluid=bc['Tu'], h=bc['h']),
                    wall_thermal.State('static', trip_h * 3600., h=hs_o, C=cap_o if node else 0.)]
        r_t = wall_thermal.run(hist, T_r, a, site.k_rock, rhocp_rock, n=120, r_max=r_max, growth=1.2)
        T_t = float(np.interp(a + d_ref, r_t.r, r_t.fields[-1]))
        _, cases_f = stability_inputs(site, d, T_r, T_wall=T_f, Pw=Pw_c, P_surface=bp,
                                      thermal=thermal)
        _, cases_t = stability_inputs(site, d, T_r, T_wall=T_t, Pw=Pw_t - allow * sg_d,
                                      ecd_SG=allow, P_surface=bp, thermal=thermal)
        fric = pr.annulus_friction(run, d)
        if complete:
            exposure_T = T_r
            if form_h > 0.:
                exposure = wall_thermal.run([wall_thermal.State('circulating', form_h * 3600.,
                                                                  T_fluid=bc['Tu'], h=bc['h'])],
                    T_r, a, site.k_rock, rhocp_rock, n=120, r_max=r_max, growth=1.2)
                exposure_T = float(np.interp(a + d_ref, exposure.r, exposure.fields[-1]))
            _, exposure_cases = stability_inputs(site, d, T_r, T_wall=exposure_T, Pw=Pw_c + fric,
                                                 P_surface=bp, thermal=thermal)
            for c in exposure_cases:
                w = c['window']
                update('drilling', c['label'], lo=rho_for(w['Pw_lo'] - fric, d, 'c'),
                       hi=rho_for(w['Pw_hi'] - fric, d, 'c'), md=d, case=c)
        for cf, ct in zip(cases_f, cases_t):
            wf, wt_ = cf["window"], ct["window"]
            update("fresh rock", cf["label"], lo=rho_for(wf["Pw_lo"], d, "c"), md=d, case=cf)
            if complete:
                update('fresh rock', cf['label'], hi=rho_for(wf['Pw_hi'], d, 'c'), md=d, case=cf)
                update('connection', cf['label'], lo=rho_for(wf['Pw_lo'], d, 'c'),
                       hi=rho_for(wf['Pw_hi'], d, 'c'), md=d, case=cf)
            # the drilling fluid at circulating pressure below the fracture limit
            update("drilling", cf["label"], hi=rho_for(wf["Pw_hi"] - fric, d, "c"), md=d, case=cf)
            if complete or d <= z - stand + 1e-6:
                update("trip", ct["label"], lo=rho_for(wt_["Pw_lo"] + allow * sg_d, d, "t"),
                       hi=rho_for(wt_["Pw_hi"], d, "c"), md=d, case=ct)

    labels = [c["label"] for c in cycle["cases"]["drilling"]]
    states = ("drilling", "connection", "fresh rock", "trip")
    per_state = {st: {lab: bounds[(st, lab)] for lab in labels if (st, lab) in bounds} for st in states}

    def intersect(sts):
        lo = max(((bounds[(st, lab)]["lo"], st, lab, bounds[(st, lab)]["lo_md"])
                  for st in sts for lab in labels if (st, lab) in bounds), key=lambda x: x[0])
        hi = min(((bounds[(st, lab)]["hi"], st, lab, bounds[(st, lab)]["hi_md"])
                  for st in sts for lab in labels if (st, lab) in bounds), key=lambda x: x[0])
        res = dict(lo=lo[0], lo_by=dict(state=lo[1], case=lo[2], md=lo[3]),
                   hi=hi[0], hi_by=dict(state=hi[1], case=hi[2], md=hi[3]), open=lo[0] <= hi[0])
        res["fluid"] = lo[0] if res["open"] else None
        if not res["open"]:
            # the scenario that sets the lower bound, if it has no window of
            # its own, decides alone; otherwise with the one that sets the upper
            own_hi = min(bounds[(st, lo[2])]["hi"] for st in sts if (st, lo[2]) in bounds)
            if own_hi < lo[0]:
                res["deciding_pair"] = (lo[2], lo[2])
                res["note"] = "none: no fluid suits the scenario " + lo[2]
            else:
                res["deciding_pair"] = (lo[2], hi[2])
                res["note"] = "none: the scenarios need different fluids"
        return res

    result = dict(depths=depths, states=per_state,
                drilling_fluid=intersect(("drilling", "connection", "fresh rock")),
                trip_fluid=intersect(("trip",)))
    if record is not None:
        record.clear()
        record.update(_window_profile(rows, labels))
    if complete and refine:
        previous, refined, records = result, result, []
        accumulated = list(extra_depths)
        for spacing in (WINDOW_DZ / 2., WINDOW_DZ / 4.):
            for name in ('drilling_fluid', 'trip_fluid'):
                for side in ('lo_by', 'hi_by'):
                    binding = previous[name][side]['md']
                    if binding is not None:
                        accumulated.extend(np.arange(max(shoe, binding - WINDOW_DZ),
                                                     min(z, binding + WINDOW_DZ) + 0.5 * spacing, spacing))
            refined = common_windows(site, out, cycle, run, node, extra_depths=accumulated, refine=False,
                                     record=record)
            changes = {}
            for name in ('drilling_fluid', 'trip_fluid'):
                changes[name] = {side: abs(refined[name][side] - previous[name][side]) / 1000.
                                 if np.isfinite(refined[name][side]) and np.isfinite(previous[name][side])
                                 else (0. if refined[name][side] == previous[name][side] else float('inf'))
                                 for side in ('lo', 'hi')}
                changes[name]['binding_depth_change_m'] = max(
                    abs((refined[name][side]['md'] or 0.) - (previous[name][side]['md'] or 0.))
                    for side in ('lo_by', 'hi_by'))
            records.append(dict(spacing_m=spacing, changes=changes))
            previous = refined
        refined['refinement'] = dict(levels=records, tolerance_SG=FLUID_TOL_SG,
            converged=all(record['changes'][name][side] <= FLUID_TOL_SG
                          for record in records for name in ('drilling_fluid', 'trip_fluid') for side in ('lo', 'hi')))
        return refined
    return result


# ------------------------------------------------------- tools and coating
COATING_RATINGS = {wg.TK_DRAKON.name: 204.0}   # C, NOV's rating "provided that circulation
                                               # is maintained" (data/materials.md)
CONNECTION_PRECIRC_MIN = (1.0, 2.0, 5.0, 10.0, 20.0)   # circulation before a connection, tried
CONNECTION_OFF_MIN = (1.0, 0.5)                         # pumps-off times tried after the median
STAGE_DURATION_FACTORS = (1.0, 2.0, 4.0)


def _films(run, md, T_flow, T_out):
    """Model 1's circulating films [W/m2/K] in the bore and the annulus at
    measured depth md."""
    g = run["geometry"]
    ga = g.at(np.array([min(md, g.md_bit - 0.5)]))
    P = m1.P_of_z(ga["tvd"])
    f = run.get("fluid")
    h_in = float(m1.h_dittus(run["m_dot"], ga["A_bore"], ga["Dh_bore"], np.array([T_flow]), P,
                             fluid=f)[0])
    h_out = float(m1.h_dittus(run["m_dot"], ga["A_ann"], ga["Dh_ann"], np.array([T_out]), P,
                              fluid=f)[0])
    return h_in, h_out, ga


def _trip_circulation(site, out, run):
    """D3: uniform trip material, at the programme's existing flow and pipe."""
    if not out.get('apply_trip_fluid'):
        return run
    trip_fluid = out.get('trip_fluid', run.get('fluid'))
    if trip_fluid is run.get('fluid'):
        return run
    def signature(fluid):
        return None if fluid is None else (fluid.rho_surface, fluid.mu_ratio, fluid.yield_point, fluid.conserve_mass)
    if signature(trip_fluid) == signature(run.get('fluid')):
        return run
    if '_trip_circulation' not in out:
        exposure = m1.exposure_from_rop(out['z'], out['circ']['rop'] * 3600.)
        out['_trip_circulation'] = circulate(site, out['z'], site.temperature(), out['circ']['pipe'],
                                            mass_flow(out['circ']['m_dot'], trip_fluid), exposure,
                                            P_surface=run['P_surface'], fluid=trip_fluid)
    return out['_trip_circulation']


def tool_gates(site, out, run=None, node=True, trip_h=None):
    """The tool (the BHA's internal fluid) and the coating through the
    cycle, with the schedule search (tool_thermal.py).

    Tool: while drilling, the fluid delivered to the bit; through the
    connection on fresh rock (FORGE's 10th-percentile circulation, then the
    90th-percentile connection), the BHA in the static fluid node; on the way
    back in, the BHA run at FORGE's speed through the column at the end of
    the trip, with FORGE's staging and without. Above C.BHA_SURVIVAL_TEMP in
    any state, the practice fails, and the schedule is searched: circulation
    before the connection, then shorter pumps-off times; staging more often,
    then for longer. If no schedule short of continuous circulation keeps
    the tool below the limit, or the tool is too hot while drilling, the
    tool fails (NO-GO).

    Coating: the deepest coated pipe's steel-side temperature, while
    circulating from the circulating solution, through a connection from the
    static column, and on the way back in, against the coating's rating.
    Above it, the status is INDETERMINATE: the coating's qualification is not
    known.

    Two limits of the search and the coating check. A schedule counts as
    found if it falls short of continuous circulation, however much of the
    run in it spends circulating; the share is reported, and the reader
    judges whether it is practical. Staging cools the fluid in the string
    but not the column: the circulation from each stage also flushes the
    annulus above the bit, where the coated pipe is, so the coating's time
    above its rating on the way in is overstated. The BHA always runs into
    fluid not yet circulated, so its peak is not affected."""
    from borethm import drilling_cycle as dc
    from borethm import tool_thermal as tt
    t = _timings(site)
    ops = _operations(site)
    run = run or out["m1"]
    z, T_rock = out["z"], out["T_rock"]
    g = run["geometry"]
    fluid = run.get("fluid")
    limit = _tool_limit(site)
    bc = _bottom_conditions(run, z)
    a = bc["r_wall"]
    Td = float(run["T_bottom_delivered"])
    h_bore, h_ann, ga = _films(run, z, Td, bc["Tu"])
    rho, cp, mu, k = (float(np.ravel(x)[0]) for x in
                      m1.fluid_props(np.array([Td]), m1.P_of_z(ga["tvd"]), fluid))
    bha = tt.Lump.of_pipe(float(ga["r_bore"][0]), float(ga["r_out"][0]), rho * cp)
    _, hs_out = _static_node(T_rock, z, a, bc["r_string"], fluid)
    hs_in = wall_thermal.NU_LAMINAR * k / bha.D_in
    rhocp_rock = C.RHO_ROCK * C.CP_ROCK
    r_max = wall_thermal.r_max_for(a, site.k_rock / rhocp_rock, 7 * 86400)

    # --- the connection on freshly drilled rock
    def connection(pre_min, off_min):
        cap, _ = _static_node(T_rock, z, a, bc["r_string"], fluid)
        states = [wall_thermal.State("circulating", pre_min * 60, T_fluid=bc["Tu"], h=bc["h"]),
                  wall_thermal.State("static", off_min * 60, h=hs_out, C=cap if node else 0.0,
                                     T_node0=bc["Tu"])]
        res = wall_thermal.run(states, T_rock, a, site.k_rock, rhocp_rock, n=150, r_max=r_max,
                               growth=1.2)
        t0 = pre_min * 60
        after = res.t > t0
        series = res.T_node if node else res.T_wall
        tt_s = np.concatenate([[t0], res.t[after]])
        TT = np.concatenate([[bc["Tu"]], series[after]])
        T_out = lambda s: float(np.interp(t0 + s, tt_s, TT))
        T_s0 = tt.steady_steel(Td, bc["Tu"], h_bore, h_ann, bha)
        hist = tt.run(bha, [tt.Segment(pre_min * 60, bc["Tu"], h_ann, h_bore, T_flow=Td),
                            tt.Segment(off_min * 60, T_out, hs_out, hs_in)], T_s0, Td, dt=5.0)
        return hist.peak()[0], float(TT.max())

    practice = (t.fresh_circ_p10_min, t.connection_p90_min)
    tries = [practice] + [(m, t.connection_p90_min) for m in CONNECTION_PRECIRC_MIN
                          if m > t.fresh_circ_p10_min]
    tries += [(CONNECTION_PRECIRC_MIN[-1], off) for off in
              (t.connection_median_min,) + CONNECTION_OFF_MIN]
    conn = dict(practice=dict(precirc_min=practice[0], off_min=practice[1]), schedule=None)
    # with the tool already above its limit while circulating, no schedule
    # helps; a stated connection practice is checked alone
    searching = Td < limit
    for pre, off in tries if searching and not ops.fixed_connection else tries[:1]:
        peak, node_max = connection(pre, off)
        if (pre, off) == practice:
            conn.update(peak=peak, node_max=node_max, ok=peak < limit)
        if peak < limit:
            conn["schedule"] = dict(precirc_min=pre, off_min=off, peak=peak)
            break

    # --- running back in through the column at the end of the trip
    trip_h = trip_h or _trip_hours(site, z, t)
    temps_t = trip_temperatures(site, out, run, trip_h, node)
    column = lambda md: float(np.interp(g.survey.tvd(md), *temps_t))
    speed = t.trip_in_ft_h * dc.FT / 3600.0
    shoe = max(h.md_top for h in g.hole)
    trip_run = _trip_circulation(site, out, run)
    trip_fluid = trip_run.get('fluid')
    rho_t, cp_t, _, k_t = (float(np.ravel(value)[0]) for value in
        m1.fluid_props(np.array([Td]), m1.P_of_z(ga['tvd']), trip_fluid))
    trip_bha = tt.Lump.of_pipe(float(ga['r_bore'][0]), float(ga['r_out'][0]), rho_t * cp_t)
    _, trip_hs_out = _static_node(T_rock, z, a, bc['r_string'], trip_fluid)
    trip_hs_in = wall_thermal.NU_LAMINAR * k_t / trip_bha.D_in

    def circulating(md):
        T_flow = float(np.interp(md, trip_run["z"], trip_run["Td"]))
        h_in, h_out, _ = _films(trip_run, md, T_flow, T_flow)
        return T_flow, h_in, h_out

    def stages_at(spacing):
        return list(np.arange(shoe + spacing, z, spacing))

    def run_in(spacing=None, factor=1.0):
        st = stages_at(spacing) if spacing else []
        hist, depth = tt.trip_in(trip_bha, column, z, speed, C.SURFACE_TEMP, trip_hs_out, trip_hs_in, st,
                                 factor * t.stage_minutes * 60, circulating)
        T, when = hist.peak()
        return T, float(depth[int(np.argmax(hist.T_f))])

    forge_spacing = (t.stage_spacing_ft * dc.FT if ops.stage_spacing_m is None
                     else ops.stage_spacing_m)
    stand = t.stand_ft * dc.FT
    unstaged, staged = run_in(), run_in(forge_spacing)
    trip = dict(unstaged=dict(peak=unstaged[0], md=unstaged[1]),
                staged=dict(peak=staged[0], md=staged[1], spacing_m=forge_spacing,
                            minutes=t.stage_minutes),
                ok=staged[0] < limit, schedule=None)
    if ops.fixed_staging and searching and staged[0] < limit:
        n = len(stages_at(forge_spacing))
        stage_h = n * t.stage_minutes / 60.0
        run_h = z / speed / 3600.0
        trip["schedule"] = dict(spacing_m=forge_spacing, minutes=t.stage_minutes, peak=staged[0],
                                md=staged[1], stages=n, staging_h=stage_h,
                                circulating_fraction=stage_h / (stage_h + run_h))
    for factor in STAGE_DURATION_FACTORS if searching and not ops.fixed_staging else ():
        spacing = forge_spacing
        while spacing >= stand - 1e-9:
            T, md = staged if (factor == 1.0 and spacing == forge_spacing) else run_in(spacing, factor)
            if T < limit:
                n = len(stages_at(spacing))
                stage_h = n * factor * t.stage_minutes / 60.0
                run_h = z / speed / 3600.0
                trip["schedule"] = dict(spacing_m=spacing, minutes=factor * t.stage_minutes,
                                        peak=T, md=md, stages=n, staging_h=stage_h,
                                        circulating_fraction=stage_h / (stage_h + run_h))
                break
            spacing /= 2.0
        if trip["schedule"]:
            break

    drilling = dict(T=Td, ok=Td < limit)
    if not drilling["ok"]:
        tool = f"FAIL: {Td:.0f} C at the bit while drilling"
    elif conn["schedule"] is None and ops.fixed_connection:
        tool = f"FAIL: {conn['peak']:.0f} C through the stated connection"
    elif conn["schedule"] is None:
        tool = "FAIL: the connection needs continuous circulation"
    elif trip["schedule"] is None and ops.fixed_staging:
        tool = f"FAIL: {staged[0]:.0f} C running in with the stated staging"
    elif trip["schedule"] is None:
        tool = "FAIL: running in needs continuous circulation"
    elif conn["ok"] and trip["ok"]:
        tool = "PASS"
    else:
        tool = "PASS with the schedule found"

    # --- the coating, on the deepest coated pipe
    pipe = g.string[0].pipe
    ratings = COATING_RATINGS if ops.coating_ratings_C is None else ops.coating_ratings_C
    rating = ratings.get(pipe.name)
    md_c = g.string[0].length
    zz = np.linspace(0.0, md_c - 0.5, 200)
    Td_c, Tu_c = np.interp(zz, run["z"], run["Td"]), np.interp(zz, run["z"], run["Tu"])
    gz = g.at(zz)
    Pz = m1.P_of_z(g.survey.tvd(zz))
    hd = m1.h_dittus(run["m_dot"], gz["A_bore"], gz["Dh_bore"], Td_c, Pz, fluid=fluid)
    ha = m1.h_dittus(run["m_dot"], gz["A_ann"], gz["Dh_ann"], Tu_c, Pz, fluid=fluid)
    R = [L.resistance() for L in pipe.layers]
    R_in = 1.0 / (hd * 2 * np.pi * pipe.r_bore)
    R_out = 1.0 / (ha * 2 * np.pi * pipe.r_out)
    # the coating's hot face: inside the steel for an internal coating, at
    # the outer face for an external one
    inner = pipe.layers[0].k < wg.K_STEEL
    R_to_hot = R_in + (R[0] if inner else sum(R))
    T_hot = Td_c + (Tu_c - Td_c) * R_to_hot / (R_in + sum(R) + R_out)
    circ_max = float(T_hot.max())
    # through a connection: the static column at the deepest coated pipe,
    # from the end of drilling (the pipe follows the fluid: an upper bound)
    tvd_p, hrs, T_p = pause_temperatures(site, out, run, node)
    T_conn_c = np.array([np.interp(g.survey.tvd(md_c), tvd_p, T_p[i]) for i in range(len(hrs))])
    # under the schedule the tool needs, or FORGE's practice if none is found
    conn_h = (conn["schedule"] or conn["practice"])["off_min"] / 60.0
    hh = np.linspace(0.0, conn_h, 50)
    Tc = np.interp(hh, hrs, T_conn_c)
    conn_c = dict(max=float(Tc.max()),
                  minutes_above=None if rating is None else float(60 * conn_h * np.mean(Tc > rating)))
    # running in: the deepest coated pipe, the BHA and heavy-weight pipe below it
    offset = z - md_c
    dp = tt.Lump.of_pipe(pipe.r_bore, pipe.r_out, rho_t * cp_t)
    sch = trip["schedule"] or dict(spacing_m=forge_spacing, minutes=t.stage_minutes)
    hist_c, _ = tt.trip_in(dp, column, md_c, speed, C.SURFACE_TEMP, trip_hs_out,
                           wall_thermal.NU_LAMINAR * k_t / dp.D_in,
                           [d - offset for d in stages_at(sch["spacing_m"]) if d - offset > 0],
                           sch["minutes"] * 60, circulating)
    trip_c = dict(max=float(hist_c.T_s.max()),
                  minutes_above=None if rating is None else hist_c.time_above(rating, "T_s") / 60)
    coating = dict(pipe=pipe.name, rating=rating, circulating_max=circ_max,
                   connection=conn_c, trip_in=trip_c)
    if rating is None:
        coating["status"] = "no rating"
    else:
        over = circ_max > rating or conn_c["max"] > rating or trip_c["max"] > rating
        coating["status"] = "INDETERMINATE" if over else "within rating"
    return dict(limit=limit, drilling=drilling, connection=conn, trip_in=trip, tool=tool,
                coating=coating, trip_fluid_SG=None if trip_fluid is None else trip_fluid.sg,
                trip_circulation_success=bool(trip_run['success']))


def component_statuses(out):
    """The status of each part of an evaluation with the pressure budget:
    whether every Model 1 run and the fluid iteration converged, the tool,
    the coating, hole cleaning, the pumps against their limit and the rig,
    the frictional admissibility of each case, and stability in each state
    of the cycle."""
    circ, hyd, cycle = out["circ"], out["circ"]["hyd"], out["cycle"]
    passes = out.get("fluid_passes", [])
    solver_ok = bool(out["m1"]["success"]) and all(p["success"] for p in passes if "success" in p)
    trip_run = out.get('_trip_circulation') if out.get('apply_trip_fluid') else None
    if trip_run is not None:
        solver_ok = solver_ok and bool(trip_run['success'])
    tl = out["tools"]
    gpm = flow_gpm(out["m1"])
    cases = cycle["cases"]["drilling"]
    pumps = _operations(out["site"]).rig_pumps or RIG_PUMPS
    result = dict(
        solver=dict(ok=solver_ok and out.get("fluid_converged", True),
                    converged=out.get("fluid_converged", True), runs_ok=solver_ok,
                    fluid_passes=len(passes)),
        tool=dict(ok=not tl["tool"].startswith("FAIL"), detail=tl["tool"]),
        coating=dict(status=tl["coating"]["status"], pipe=tl["coating"]["pipe"]),
        hole_cleaning=dict(ok=bool(hyd["cleans_hole"]), v_ann_min=float(hyd["v_ann_min"]),
                           conflict=circ["conflict"]),
        pumps=dict(ok=not hyd["over_pump_limit"], spp=float(hyd["spp"]),
                   within_rig=gpm <= rig_capacity_gpm(float(hyd["spp"]), pumps), gpm=gpm),
        admissibility=dict(inadmissible=[c["label"] for c in cases
                                         if not c["admissible"]["admissible"]]),
        stability=dict(verdict=cycle["site_verdict"], states=dict(cycle["verdicts"])),
        prescription={k: dict(open=w["open"], fluid=w["fluid"], note=w.get("note"),
                              heavier_than_water=bool(w["open"] and w["fluid"] >
                                                      fluids.water().rho_surface + 1.0))
                      for k, w in out["windows"].items() if k in ("drilling_fluid", "trip_fluid")})
    if trip_run is not None:
        trip_gpm, trip_spp = flow_gpm(trip_run), float(trip_run['hyd']['spp'])
        result['pumps'].update(trip_spp=trip_spp, trip_gpm=trip_gpm,
            ok=result['pumps']['ok'] and not trip_run['hyd']['over_pump_limit'],
            within_rig=result['pumps']['within_rig'] and trip_gpm <= rig_capacity_gpm(trip_spp, pumps))
    if out.get('coverage_corrected'):
        bad = [name for name in ('drilling_fluid', 'trip_fluid') if not out['windows'][name]['open']]
        if bad:
            result['stability']['verdict'] = 'NO-GO'
            result['stability']['states'].update({name.replace('_fluid', '') + ' common window': 'NO-GO' for name in bad})
        result['window_refinement'] = out['windows'].get('refinement', {'converged': False})
    return result


def _stated_fluid_condition(name, rho, window):
    """The condition for a stated fluid heavier than water inside its common
    window: the window it is checked against, and why it is a condition."""
    text = f"the stated {name} of {rho / 1000:.3f} SG at surface"
    if window is None:
        return text
    upper = "no upper bound" if window["hi"] == float("inf") else f"{window['hi'] / 1000:.3f} SG"
    text += f", within its common window, {window['lo'] / 1000:.3f} SG to {upper}"
    if window["lo"] <= fluids.water().rho_surface + 1.0:
        return text + "; the window admits water, so the condition is the stated fluid heavier than water"
    return text + "; the window needs a fluid heavier than water"


def site_status(components, windows=None, tools=None, operations=None):
    """The top-level label and its reasons, from component_statuses:

      INDETERMINATE   a prerequisite failed or is unknown: a solver did not
                      converge (whatever else the evaluation says), or the
                      coating is above its rating while all else holds;
      NO-GO           with the failing parts: stability in some state, the
                      tool, or the pump limit;
      CONDITIONAL     with the conditions: the drilling and trip fluids the
                      common windows down the hole prescribe, where heavier
                      than water, or the note that no one fluid suits every
                      case (a statement about the scenarios, not a NO-GO);
                      the schedule the tool needs, the rig, hole cleaning;
      GO              none of these.

    operations: the evaluation's Operations. A stated drilling or trip
    fluid outside its common window (windows) is a NO-GO; inside it and
    heavier than water, the condition names the stated fluid, its window and
    whether the window admits water. A stated hole-cleaning velocity or
    pump count is named in its condition."""
    c = components
    ops = operations or EMPTY
    if not c["solver"]["ok"]:
        why = ("the fluid iteration did not converge" if not c["solver"]["converged"]
               else "a Model 1 run did not converge")
        return dict(label="INDETERMINATE", reasons=[why])
    if not c.get('window_refinement', {'converged': True})['converged']:
        return dict(label='INDETERMINATE', reasons=['the binding window did not settle within 0.002 SG'])
    fails = []
    st = c["stability"]
    if st["verdict"].split()[0] == "NO-GO":
        bad = [k for k, v in st["states"].items() if v == "NO-GO"]
        fails.append("the wall is not held: " + ", ".join(bad))
    if not c["tool"]["ok"]:
        fails.append("tool: " + c["tool"]["detail"][len("FAIL: "):])
    if not c["pumps"]["ok"]:
        fails.append("the standpipe pressure exceeds the pump limit")
    stated_fluids = (("drilling_fluid", "drilling fluid", ops.drilling_fluid_kg_m3),
                     ("trip_fluid", "trip fluid", ops.trip_fluid_kg_m3))
    for k, name, rho in stated_fluids:
        if rho is not None and windows is not None:
            rho, w = max(rho, fluids.water().rho_surface), windows[k]
            if not (w["open"] and w["lo"] <= rho <= w["hi"]):
                upper = ("no upper bound" if w["hi"] == float("inf") else
                         f"{w['hi'] / 1000:.3f} SG")
                fails.append(f"the stated {name}, {rho / 1000:.3f} SG at surface, is outside its "
                             f"common window, {w['lo'] / 1000:.3f} SG to {upper}")
    if fails:
        return dict(label="NO-GO", reasons=fails)
    if c["coating"]["status"] == "INDETERMINATE":
        return dict(label="INDETERMINATE",
                    reasons=[f"the {c['coating']['pipe']} coating is above its rating "
                             "and its qualification is not known"])
    conds = []
    pres = c.get("prescription")
    if pres is None:
        if st["verdict"].split()[0] == "CONDITIONAL":
            conds.append("a fluid heavier than water")
    else:
        for k, name in (("drilling_fluid", "drilling fluid"), ("trip_fluid", "trip fluid")):
            p = pres[k]
            rho = dict((key, value) for key, _, value in stated_fluids)[k]
            if rho is not None:
                if rho > fluids.water().rho_surface + 1.0:
                    conds.append(_stated_fluid_condition(name, rho, None if windows is None else windows[k]))
                continue
            if not p["open"]:
                conds.append(f"{name}: {p['note']}")
            elif p["heavier_than_water"]:
                conds.append(f"a {name} of {p['fluid'] / 1000:.3f} SG at surface")
        if st["verdict"].split()[0] == "CONDITIONAL" and not any("fluid" in x for x in conds):
            conds.append("a fluid heavier than water")
    if c["tool"]["detail"] != "PASS":
        conds.append("the circulation schedule the tool needs")
    if not c["pumps"]["within_rig"]:
        conds.append("more pump capacity than the reference rig" if ops.rig_pumps is None else
                     f"more pump capacity than the stated {ops.rig_pumps} pumps")
    if not c["hole_cleaning"]["ok"]:
        conds.append("hole cleaning below the FORGE annular velocity"
                     if ops.min_annular_velocity_m_s is None else
                     f"hole cleaning below the stated {ops.min_annular_velocity_m_s:g} m/s annular velocity")
    if c["admissibility"]["inadmissible"]:
        conds.append("excluding the frictionally inadmissible cases")
    return dict(label="CONDITIONAL" if conds else "GO", reasons=conds)


def _effective_operations(site, out):
    """Each operating choice as the evaluation used it, marked stated or
    default, with its unit, the rule a default follows and the rule's
    source (operation_defaults), and any stated basis and source. Flows are
    given in both units, at the drilling fluid's surface density."""
    from borethm import operations as ops_module
    ops = _operations(site)
    stated = ops.stated()
    defaults = ops_module.operation_defaults(site)
    t = _timings(site)
    tl, circ = out["tools"], out["circ"]
    water = fluids.water().rho_surface
    fluid, trip_fluid = out.get("fluid"), out.get("trip_fluid")
    rho = water if fluid is None else fluid.rho_surface
    staged = tl["trip_in"]["staged"]
    programme = site.programme
    pipes = ((programme.segments[0].pipe,) if programme is not None and programme.segments
             else ops.pipes or SITE_PIPES)
    mass = float(circ["mass_flow"])
    volume = float(circ["m_dot"]) if fluid is not None else mass * 1000.0 / water
    if ops.fixed_flow is not None:
        pairs = _stated_flows(ops.fixed_flow[0], (ops.fixed_flow[1],), fluid)
    elif ops.flow_grid is not None:
        pairs = _stated_flows(*ops.flow_grid, fluid)
    else:
        pairs = [(md, mass_flow(md, fluid)) for md in SITE_FLOWS]
    grid_mass = [m for _, m in pairs]
    grid_volume = [md if fluid is not None else m * 1000.0 / water for md, m in pairs]
    values = dict(
        pipes=[p.name for p in pipes],
        mass_flow_kg_s=mass,
        volume_flow_L_s=volume,
        mass_flows_kg_s=grid_mass,
        volume_flows_L_s=grid_volume,
        tool_limit_C=tl["limit"],
        coating_ratings_C=dict(COATING_RATINGS if ops.coating_ratings_C is None
                               else ops.coating_ratings_C),
        pump_pressure_limit_Pa=(m1.PUMP_LIMIT if ops.pump_pressure_limit_Pa is None
                                else ops.pump_pressure_limit_Pa),
        rig_pumps=RIG_PUMPS if ops.rig_pumps is None else ops.rig_pumps,
        min_annular_velocity_m_s=(m1.HOLE_CLEANING_V if ops.min_annular_velocity_m_s is None
                                  else ops.min_annular_velocity_m_s),
        precirculation_min=t.fresh_circ_p10_min,
        connection_median_min=t.connection_median_min,
        connection_p90_min=t.connection_p90_min,
        trip_hours=out["cycle"]["trip_h"],
        trip_scale=None if ops.trip_hours is not None else (ops.trip_scale or 1.0),
        stage_spacing_m=staged["spacing_m"],
        stage_minutes=staged["minutes"],
        rop_m_h=out["drill"]["ROP"] * 3600.0,
        drilling_fluid_kg_m3=rho,
        trip_fluid_kg_m3=water if trip_fluid is None else trip_fluid.rho_surface)
    record = {}
    for name, value in values.items():
        entry = dict(value=value, unit=ops_module.UNITS[name], stated=name in stated)
        if name not in stated:
            entry["rule"] = defaults[name]["rule"]
            entry["rule_source"] = defaults[name]["source"]
        if name in ops.sources:
            entry["basis"], entry["source"] = ops.sources[name]
        record[name] = entry
    return record


def programme_checks(site, out, profile):
    """The result additions of circulation='v1.3.4': the effective
    operations; the window profile down the hole (profile, from
    common_windows) and the common windows' widths; and the pumps, the tool
    and the coating against their limits, with margins and pass flags.
    Margins are the limit less the value, so a positive margin passes.
    sets_status marks the entries that decide the tool or coating status:
    every entry except the unstaged run-in, which is reported for
    comparison. Pump flows are given in US gal/min and in L/s."""
    ops = _operations(site)
    limit_P = m1.PUMP_LIMIT if ops.pump_pressure_limit_Pa is None else ops.pump_pressure_limit_Pa
    pumps = RIG_PUMPS if ops.rig_pumps is None else ops.rig_pumps

    def pumping(run):
        spp, gpm = float(run["hyd"]["spp"]), flow_gpm(run)
        capacity = rig_capacity_gpm(spp, pumps)
        return dict(spp_Pa=spp, margin_Pa=limit_P - spp, ok=not bool(run["hyd"]["over_pump_limit"]),
                    flow_gpm=gpm, rig_capacity_gpm=capacity, within_rig=bool(gpm <= capacity),
                    flow_L_s=gpm * US_GALLON_L / 60.0, rig_capacity_L_s=capacity * US_GALLON_L / 60.0)

    trip_run = out.get('_trip_circulation') if out.get('apply_trip_fluid') else None
    pump_check = dict(limit_Pa=limit_P, pumps=pumps, drilling=pumping(out["m1"]),
                      trip=dict(pumping(trip_run if trip_run is not None else out["m1"]),
                                separate_circulation=trip_run is not None))

    tl = out["tools"]
    limit = tl["limit"]

    def tool(peak, sets_status=True):
        return dict(peak_C=float(peak), margin_C=limit - float(peak), ok=bool(peak < limit),
                    sets_status=sets_status)

    conn, trip = tl["connection"], tl["trip_in"]
    tool_check = dict(
        limit_C=limit,
        drilling=tool(tl["drilling"]["T"]),
        connection=dict(tool(conn["peak"]), precirc_min=conn["practice"]["precirc_min"],
                        off_min=conn["practice"]["off_min"]),
        run_in_staged=dict(tool(trip["staged"]["peak"]), spacing_m=trip["staged"]["spacing_m"],
                           minutes=trip["staged"]["minutes"]),
        # reported for comparison: the staged run-in and the schedule search set the status
        run_in_unstaged=tool(trip["unstaged"]["peak"], sets_status=False),
        connection_schedule=None if conn["schedule"] is None else dict(
            tool(conn["schedule"]["peak"]), precirc_min=conn["schedule"]["precirc_min"],
            off_min=conn["schedule"]["off_min"]),
        run_in_schedule=None if trip["schedule"] is None else dict(
            tool(trip["schedule"]["peak"]), spacing_m=trip["schedule"]["spacing_m"],
            minutes=trip["schedule"]["minutes"]))

    co = tl["coating"]
    rating = co["rating"]

    def coating(value):
        value = float(value)
        return dict(max_C=value, margin_C=None if rating is None else rating - value,
                    ok=None if rating is None else bool(value <= rating), sets_status=True)

    coating_check = dict(pipe=co["pipe"], rating_C=rating, circulating=coating(co["circulating_max"]),
                         connection=coating(co["connection"]["max"]),
                         run_in=coating(co["trip_in"]["max"]))
    width = {}
    for name, _ in COMMON_STATES:
        w = out["windows"][name]
        width[name] = dict(lo_kg_m3=w["lo"], hi_kg_m3=w["hi"], width_kg_m3=w["hi"] - w["lo"],
                           open=bool(w["open"]))
    return dict(operations=_effective_operations(site, out), window_profile=profile,
                window_width=width, pump_check=pump_check, tool_check=tool_check,
                coating_check=coating_check)


def trip_profile(site, out, heights=(0.0, 100.0, 250.0, 500.0, 1000.0, 2000.0, 3000.0, 4000.0,
                                      5000.0, 6000.0)):
    """The trip verdict up the open hole: wall elements at heights above the
    end of the bit run, up to the casing shoe, each circulated since the bit
    passed at the rate of penetration (connections ignored) and through the
    bottoms-up, then the trip. The trip takes the site's stated trip time or
    scale, as in the rest of the evaluation. With the budget, the pressure at
    each is the water column at the end of the trip, less the swab allowance."""
    from borethm import drilling_cycle as dc
    t = dc.forge_timings()
    run = out["m1"]
    z_bit = out["z"]
    trip = _trip_hours(site, z_bit, t)
    budget = out.get("budget", False)
    if budget:
        bp = run.get("backpressure", 0.0)
        temps_t = trip_temperatures(site, out, run, trip)
    geotherm = site.temperature()
    shoe = max(h.md_top for h in run["geometry"].hole)
    rop = out["drill"]["ROP"] * 3600.0
    rows = []
    for H in heights:
        z = z_bit - t.stand_ft * dc.FT - H
        if z <= shoe:
            break
        T_rock = float(geotherm(z))
        bc = _bottom_conditions(run, z)
        cap, hs = _static_node(T_rock, z, bc["r_wall"], 0.0, run.get("fluid"))
        states = [wall_thermal.State("circulating", ((H + t.stand_ft * dc.FT) / rop + bc["bu_h"]) * 3600,
                                     T_fluid=bc["Tu"], h=bc["h"]),
                  wall_thermal.State("static", trip * 3600, h=hs, C=cap)]
        res = wall_thermal.run(states, T_rock, bc["r_wall"], site.k_rock, C.RHO_ROCK * C.CP_ROCK,
                               n=120, growth=1.2)
        if budget:
            p = pr.bottomhole_pressure("trip", z, temps_t, P_surface=bp,
                                       allowance_SG=pr.TRIP_ALLOWANCE_SG)
            kw = dict(Pw=p["P_lo"], ecd_SG=p["allowance"] / (C.MUD_SG_GRAD * z), P_surface=bp)
        else:
            kw = dict(Pw=pr.bottomhole_pressure("trip", z, grad=site.rho_fluid_grad)["P_static"])
        thermal = out.get("thermal", True)
        d_ref = _ref_depth(site, z, T_rock, kw["Pw"], thermal)
        T_ref = float(np.interp(bc["r_wall"] + d_ref, res.r, res.fields[-1]))
        ref, cases = stability_inputs(site, z, T_rock, T_wall=T_ref, thermal=thermal, **kw)
        if budget:
            # the case that decides the cycle, as the cycle's trip fluid is
            # that case's; the water column at the end of the trip at least
            label = out.get("cycle", {}).get("deciding_case", ref["label"])
            c = next((c for c in cases if c["label"] == label), ref)
            w = c["window"]
            need = max(p["SG"], (0.0 if w["verdict"] == "GO" else w["SG_lo"]) + kw["ecd_SG"])
        else:
            w = ref["window"]
            need = w["SG_hydro"] if w["verdict"] == "GO" else w["SG_lo"]
        rows.append(dict(height=H, z=z, T_rock=T_rock, T_ref=T_ref, verdict=w["verdict"],
                         SG_lo=w["SG_lo"], SG_hi=w["SG_hi"], SG_needed=need))
    return rows


def scaled_site(site, f, SHmax_too=False):
    """The site with Shmin, and SHmax if SHmax_too, multiplied by f in every
    stress case."""
    cases = tuple(replace(p, Shmin_grad=p.Shmin_grad * f, Shmin_int=p.Shmin_int * f,
                          SHmax_grad=p.SHmax_grad * (f if SHmax_too else 1.0),
                          SHmax_int=p.SHmax_int * (f if SHmax_too else 1.0))
                  for p in site.stress_cases)
    return replace(site, stress_cases=cases)


def shmin_margin(site, out, SHmax_too=False, hi=0.2, step=0.005, tol=0.0005):
    """The fractional reduction in Shmin (with SHmax held, or scaled with it)
    that closes the window over the drilling cycle: the smallest reduction at
    which the site's verdict is NO-GO. None if it is NO-GO already, inf if no
    reduction up to hi closes it. Below the data the frictional cap on SHmax
    falls with Shmin and can pull SHmax down, so the verdict need not worsen
    steadily: the reductions are scanned upwards and the first closure
    refined."""
    v = lambda x: site_cycle(scaled_site(site, 1.0 - x, SHmax_too), out,
                             verdict_only=True)["site_verdict"] == "NO-GO"
    if v(0.0):
        return None
    lo = 0.0
    for k in range(1, int(round(hi / step)) + 1):
        x = k * step
        if v(x):
            hi_ = x
            while hi_ - lo > tol:
                mid = 0.5 * (lo + hi_)
                lo, hi_ = (lo, mid) if v(mid) else (mid, hi_)
            return hi_
        lo = x
    return float("inf")


def with_friction(site, mu):
    """The site with every stress case's frictional cap at mu."""
    return replace(site, mu=mu, stress_cases=tuple(replace(p, mu=None) for p in site.stress_cases))


def friction_needed(Sv, Shmin, SHmax, Pp):
    """The friction coefficient at which a stress state is at frictional
    equilibrium: the inverse of (S1 - Pp)/(S3 - Pp) = (sqrt(1 + mu^2) + mu)^2."""
    q = np.sqrt((max(Sv, SHmax) - Pp) / (min(Sv, Shmin) - Pp))
    return float((q * q - 1.0) / (2.0 * q))


def shmin_margins(site, out, mu_hi=1.0):
    """The fall in Shmin that closes the window over the cycle, with SHmax held
    and with it scaled, with the frictional cap at the site's friction
    coefficient and at mu_hi (the top of Byerlee's range), and the friction
    the deciding case's stresses need at the first closure with SHmax held."""
    z = out["z"]
    res = {}
    for tag, st in (("site", site), ("mu_hi", with_friction(site, mu_hi))):
        held = shmin_margin(st, out)
        mu_at = None
        if held not in (None, float("inf")):
            # the deciding case's stresses as the check uses them, after the cap
            s2 = scaled_site(st, 1.0 - held)
            label = site_cycle(s2, out, verdict_only=True)["deciding_case"]
            _, cases = stability_inputs(s2, z, out["T_rock"], T_wall=out["T_rock"])
            c = next(c for c in cases if c["label"] == label)
            mu_at = friction_needed(c["Sv"], c["Shmin"], c["SHmax"], c["Pp"])
        res[tag] = dict(SHmax_held=held, SHmax_scaled=shmin_margin(st, out, SHmax_too=True),
                        friction_needed=mu_at)
    res["mu_hi"]["mu"] = mu_hi
    return res


FLUID_TOL_SG = 0.002          # convergence of the drilling fluid's surface weight
FLUID_MAX_PASSES = 10
ROP_TOL = 0.02                # convergence of the rate of penetration (coupled sites)
ROP_MAX_PASSES = 10


def drilling_fluid(site, thermal=True, rheology=None, corrected=False):
    """The drilling fluid, iterated to consistency with the circulation it
    sets: from water, each pass runs the circulation, hydraulics and pressure
    budget with the fluid, takes the drilling fluid the cycle requires
    (site_cycle) and rebuilds the mud at that weight, until the surface
    weight changes by less than FLUID_TOL_SG. Water while water suffices.
    rheology: (plastic viscosity at fluids.PV_REF_T [Pa s], yield point [Pa])
    for the mud, its defaults if None. For a coupled site the rate of
    penetration is iterated in the same passes, from Model 3 on each pass's
    circulation, until it also changes by less than ROP_TOL.

    Returns the fluid (None for water), the passes, whether it converged,
    and Model 3's rate of penetration from the first pass."""
    pv, yp = rheology or (fluids.PV_REF, fluids.YP_REF)
    make_fluid = lambda rho: fluids.Mud(rho, pv, yp, conserve_mass=corrected)
    if corrected:
        fluid, trip_fluid, rop, passes, visited = None, None, None, [], []
        water_rho = fluids.water().rho_surface
        ops = _operations(site)
        stated_d, stated_t = ops.drilling_fluid_kg_m3, ops.trip_fluid_kg_m3
        if stated_d is not None:
            stated_d = max(water_rho, stated_d)
            fluid = None if stated_d <= water_rho + 1e-6 else make_fluid(stated_d)
            trip_fluid = fluid
        if stated_t is not None:
            stated_t = max(water_rho, stated_t)
            trip_fluid = None if stated_t <= water_rho + 1e-6 else make_fluid(stated_t)
        for _ in range(FLUID_MAX_PASSES):
            o = _evaluate_v12(site, thermal, True, fluid, rop=rop, light=True)
            o.update(_make_fluid=make_fluid, apply_trip_fluid=True, trip_fluid=trip_fluid,
                     coverage_corrected=True)
            rop_used = o['circ']['rop']
            next_rop = o['drill']['ROP'] if site.coupled else rop_used
            o['cycle'] = site_cycle(site, o)
            o['windows'] = common_windows(site, o)
            o['tools'] = tool_gates(site, o)
            rho_d = max(water_rho, o['windows']['drilling_fluid']['lo'])
            if stated_d is not None:
                rho_d = stated_d
            rho_t = max(rho_d, o['windows']['trip_fluid']['lo'])
            if stated_t is not None:
                rho_t = stated_t
            used_d = water_rho if fluid is None else fluid.rho_surface
            used_t = water_rho if trip_fluid is None else trip_fluid.rho_surface
            delta_d, delta_t = (rho_d - used_d) / 1000., (rho_t - used_t) / 1000.
            valid = bool(o['m1']['success'] and o.get('_trip_circulation', o['m1'])['success'])
            passes.append(dict(fluid_SG=None if fluid is None else fluid.sg,
                               need_SG=o['cycle']['drill_SG'], rho_surface=rho_d,
                               simulated_rho_surface=used_d, prescribed_rho_surface=rho_d,
                               density_residual_SG=delta_d, trip_simulated_rho_surface=used_t,
                               trip_prescribed_rho_surface=rho_t, trip_residual_SG=delta_t,
                               ecd_SG=ecd_sg(o['m1'], o['z']), success=valid,
                               rop_m_h=rop_used * 3600., rop_passes=len(o['rop_passes']),
                               tool=o['tools']['tool']))
            finite = bool(np.isfinite(rho_d) and np.isfinite(rho_t) and rho_t < fluids.BARITE_RHO)
            if not valid or not finite:
                passes[-1]['stop'] = 'failed solve' if not valid else 'unimplementable density'
                return fluid, passes, False, rop_used
            rop_ok = abs(next_rop - rop_used) <= ROP_TOL * rop_used
            if abs(delta_d) < FLUID_TOL_SG and abs(delta_t) < FLUID_TOL_SG and rop_ok:
                return fluid, passes, True, rop_used
            # A return to an earlier distinct pair is a cycle. A stationary
            # density with ROP still settling is allowed to take another pass.
            if (abs(delta_d) >= FLUID_TOL_SG or abs(delta_t) >= FLUID_TOL_SG) and any(
                    abs(rho_d - d) < FLUID_TOL_SG * 1000. and
                    abs(rho_t - t) < FLUID_TOL_SG * 1000. for d, t in visited):
                passes[-1]['stop'] = 'cycling'
                return fluid, passes, False, rop_used
            visited.append((used_d, used_t))
            if len(passes) < FLUID_MAX_PASSES:
                fluid = None if rho_d <= water_rho + 1e-6 else make_fluid(rho_d)
                trip_fluid = None if rho_t <= water_rho + 1e-6 else make_fluid(rho_t)
                rop = next_rop
        passes[-1]['stop'] = 'iteration limit'
        return fluid, passes, False, rop_used
    fluid, rop, passes = None, None, []
    for _ in range(FLUID_MAX_PASSES):
        o = _evaluate_v12(site, thermal, True, fluid, rop=rop, light=True)
        o['_make_fluid'] = make_fluid
        rop_used = o["circ"]["rop"]
        rop = o["drill"]["ROP"] if site.coupled else rop_used
        rop_ok = abs(rop - rop_used) <= ROP_TOL * rop_used
        need = site_cycle(site, o, verdict_only=True)["drill_SG"]
        temps = pr.circulating_temperatures(o["m1"])
        bp = o["m1"].get("backpressure", 0.0)
        rho = pr.surface_density_for(need, o["z"], temps, make_fluid, bp)
        passes.append(dict(fluid_SG=None if fluid is None else fluid.sg, need_SG=need,
                           rho_surface=rho, ecd_SG=ecd_sg(o["m1"], o["z"]),
                           success=bool(o["m1"]["success"]), rop_m_h=rop_used * 3600,
                           rop_passes=len(o["rop_passes"])))
        new = None if rho is None else make_fluid(rho)
        old_rho = fluids.water().rho_surface if fluid is None else fluid.rho_surface
        if abs((rho or old_rho) - old_rho) / 1000.0 < FLUID_TOL_SG and rop_ok:
            return fluid, passes, True, rop_used
        fluid = new
    return fluid, passes, False, rop


def _evaluate_v13(site, thermal=True, budget=False, corrected=False):
    """The v1.2 evaluation, with the verdict through the drilling cycle;
    budget=True takes the pressures from the budget."""
    if budget:
        fluid, passes, converged, rop = drilling_fluid(site, thermal, corrected=corrected)
        out = _evaluate_v12(site, thermal, budget, fluid, rop=rop, light=corrected)
        out["fluid_passes"], out["fluid_converged"] = passes, converged
        out['_make_fluid'] = lambda rho: fluids.Mud(rho, conserve_mass=corrected)
        if corrected:
            trip_rho = passes[-1]['trip_simulated_rho_surface']
            out['trip_fluid'] = None if trip_rho <= fluids.water().rho_surface + 1e-6 else out['_make_fluid'](trip_rho)
            out['apply_trip_fluid'] = True
            out['coverage_corrected'] = True
    else:
        fluid = None
        out = _evaluate_v12(site, thermal, budget)
    out["circulation"] = 'v1.3.4' if corrected else ("v1.3.3" if budget else "v1.3")
    P_wh = _wellhead(budget)
    out["cycle"] = site_cycle(site, out)
    if budget:
        profile = {} if corrected else None
        out["windows"] = common_windows(site, out, record=profile)
        out["tools"] = tool_gates(site, out)
        out["components"] = component_statuses(out)
        out["status"] = site_status(out["components"], windows=out["windows"],
                                    operations=_operations(site))
    if corrected:
        out['checks'] = programme_checks(site, out, profile)
        out['cycle_sensitivity'] = {}
        out['trip_profile'] = []
        return out
    z, geotherm = out["z"], site.temperature()
    rop = out["circ"]["rop"] * 3600.0
    exposure = m1.exposure_from_rop(z, rop, 0.0)
    sens = {
        "half trip time": site_cycle(site, out, trip_scale=0.5, label="half trip time"),
        "double trip time": site_cycle(site, out, trip_scale=2.0, label="double trip time"),
        "no fluid node": site_cycle(site, out, label="no fluid node", node=False),
        "breakouts form over 1 h": site_cycle(site, out, label="breakouts form over 1 h", form_h=1.0),
        "median circulation before a connection": site_cycle(
            site, out, label="median circulation before a connection", fresh="median"),
    }
    if budget and fluid is not None:
        # the mud's rheology is a single measured pair. The annulus is
        # turbulent at the site flows, where the loss follows the plastic
        # viscosity and not the yield point, so the sensitivity halves the
        # plastic viscosity (an assumption: no cited mud at these weights)
        f2, p2, conv2, _ = drilling_fluid(site, thermal,
                                          rheology=(0.5 * fluids.PV_REF, fluids.YP_REF))
        o2 = _evaluate_v12(site, thermal, True, f2, rop=out["circ"]["rop"], light=True)
        o2['_make_fluid'] = lambda rho: fluids.Mud(rho, 0.5 * fluids.PV_REF, fluids.YP_REF, conserve_mass=False)
        k = "mud plastic viscosity halved"
        sens[k] = site_cycle(site, o2, label=k)
        sens[k].update(fluid=f2, fluid_passes=p2, fluid_converged=conv2)
    dual = out["circ"]["dual_wall"]
    if dual.get('available',True):
        run_dual = circulate(site, z, geotherm, wg.DUAL_WALL, mass_flow(dual["m_dot"], fluid), exposure,
                         P_surface=P_wh, fluid=fluid)
        sens["dual-wall pipe"] = site_cycle(site, out, run=run_dual, label="dual-wall pipe")
    # the highest flow within the pump limit on the base pipe, and the flow
    # ceiling: the highest flow, from the one used upwards, at which the
    # verdict over the cycle holds
    # (none if the site is NO-GO at the flow used)
    best = None
    base_v = out["cycle"]["site_verdict"].split()[0]
    ceiling = dict(m_dot=out["circ"]["m_dot"], by="pump limit", run=out["m1"])
    holding = True
    if budget and base_v == "NO-GO":
        holding = False
        ceiling["by"] = "already NO-GO"
    for md in (f for f in SITE_FLOWS if f > out["circ"]["m_dot"]):
        r = circulate(site, z, geotherm, out["circ"]["pipe"], mass_flow(md, fluid), exposure,
                      P_surface=P_wh, fluid=fluid, retry=not budget)
        if r["hyd"]["over_pump_limit"]:
            break
        if budget and not r["success"]:
            continue
        best, best_md = r, md
        if holding:
            v = site_cycle(site, out, run=r, verdict_only=True)["site_verdict"]
            if VERDICT_ORDER.index(v) > VERDICT_ORDER.index(base_v):
                holding = False
                ceiling["by"] = "the window over the cycle"
            else:
                ceiling.update(m_dot=md, run=r)
    r_c = ceiling.pop("run")
    gpm_c = flow_gpm(r_c)
    ceiling.update(gpm=gpm_c, spp=float(r_c["hyd"]["spp"]),
                   within_rig=gpm_c <= rig_capacity_gpm(float(r_c["hyd"]["spp"])))
    if ceiling["by"] == "already NO-GO":
        ceiling.update(m_dot=None, gpm=None, spp=None, within_rig=None)
    out["flow_ceiling"] = ceiling
    out["shmin_margin"] = shmin_margins(site, out)
    if best is not None:
        k = f"highest flow, {best_md:.0f} {'kg/s' if fluid is None else 'L/s'}"
        sens[k] = site_cycle(site, out, run=best, label=k)
    out["cycle_sensitivity"] = sens
    out["trip_profile"] = trip_profile(site, out)
    return out


def _fmt_h(h):
    if h is None or h == float("inf"):
        return "> 7 d"
    return f"{h * 60:.0f} min" if h < 1 else f"{h:.1f} h"


def describe_bound(by):
    """Where a common window's bound binds: the state, case and depth, or,
    for a lower bound no case raises above water, that water suffices."""
    if by["md"] is None:
        return "water suffices in every case and state"
    return f"{by['state']}, {by['case']}, {by['md']:.0f} m"


def _sg(rho):
    return "water" if rho is None else ("none" if rho == float("inf") else f"{rho / 1000:.3f}")


_READING_LABELS = (
    ('calculation', 'Calculation'), ('scenarios_at_target', 'Scenarios at the target'),
    ('whole_programme', 'Whole programme'), ('equipment', 'Equipment'),
    ('controlling_constraint', 'Controlling constraint'))


def _reading_reason(reason):
    replacements = {
        'the wall is not held: ': 'Pressure checks fail for: ',
        'the binding window did not settle': 'The whole-hole pressure bounds did not settle',
        'tool: ': 'The tool check fails: ',
        'excluding the frictionally inadmissible cases': 'Stress cases outside the frictional limit are excluded',
        'the circulation schedule the tool needs': 'The tool requires the stated circulation schedule',
    }
    for prefix, text in replacements.items():
        if reason.startswith(prefix):
            reason = text + reason[len(prefix):]
            break
    return reason[:1].upper() + reason[1:].rstrip('.') + '.'


# The operations used in each kind of controlling check, by the
# start of the status reason (site_status) or a phrase in it.
_FLOWS = ('mass_flow_kg_s', 'volume_flow_L_s', 'mass_flows_kg_s', 'volume_flows_L_s')
_TOOL_INPUTS = ('tool_limit_C', *_FLOWS, 'pipes', 'precirculation_min', 'connection_median_min',
                'connection_p90_min', 'stage_spacing_m', 'stage_minutes', 'trip_hours', 'trip_scale',
                'rop_m_h')
_FLUID_INPUTS = ('drilling_fluid_kg_m3', 'trip_fluid_kg_m3', 'rop_m_h', 'precirculation_min',
                 'connection_p90_min', 'trip_hours', 'trip_scale', *_FLOWS, 'pipes')
_CONSTRAINT_INPUTS = (
    ('tool: ', _TOOL_INPUTS),
    ('the circulation schedule the tool needs', _TOOL_INPUTS),
    ('the standpipe pressure exceeds', ('pump_pressure_limit_Pa', *_FLOWS, 'pipes',
                                        'drilling_fluid_kg_m3', 'trip_fluid_kg_m3')),
    ('more pump capacity', ('rig_pumps', *_FLOWS, 'pipes', 'drilling_fluid_kg_m3',
                            'trip_fluid_kg_m3')),
    ('hole cleaning below', ('min_annular_velocity_m_s', *_FLOWS, 'pipes')),
    ('coating is above its rating', ('coating_ratings_C', *_FLOWS, 'pipes', 'precirculation_min',
                                     'connection_p90_min', 'stage_spacing_m', 'stage_minutes',
                                     'trip_hours', 'trip_scale')),
    ('the wall is not held', _FLUID_INPUTS),
    ('fluid', _FLUID_INPUTS),
)


def _stated_inputs(o, reason):
    """A sentence naming the stated operations used in the check behind a
    status reason, or '' if none does."""
    from borethm.operations import describe
    ops = _operations(o['site']) if 'site' in o else EMPTY
    stated = ops.stated()
    if not stated:
        return ''
    names = next((names for phrase, names in _CONSTRAINT_INPUTS
                  if reason.startswith(phrase) or (phrase in reason and not phrase.endswith(': '))), ())
    named = [name for name in names if name in stated]
    if not named:
        return ''
    return (' Stated operations used in this check: '
            + '; '.join(describe(n, stated[n]) for n in named) + '.')


def reading(o):
    """Describe existing checks and constraints without running any model."""
    c, status = o['components'], o['status']
    reasons = status['reasons']
    constraint = _reading_reason(reasons[0]) if reasons else 'The status lists no additional constraint.'
    numerical_ok = c['solver']['ok'] and c.get('window_refinement', {'converged': True})['converged']
    if numerical_ok and reasons:
        constraint += _stated_inputs(o, reasons[0])
    if not numerical_ok:
        return dict(calculation='Not valid: ' + constraint,
                    scenarios_at_target='Not assessed because the calculation is not valid.',
                    whole_programme='Not assessed because the calculation is not valid.',
                    equipment='Not assessed because the calculation is not valid.',
                    controlling_constraint=constraint)

    cycle = o.get('cycle', {})
    cases = cycle.get('per_case', cycle.get('cases', []))
    if cases:
        counts = []
        for state in cases[0]['states']:
            passed = sum(case['states'].get(state) in ('GO', 'CONDITIONAL') for case in cases)
            counts.append(f'{state} {passed}/{len(cases)}')
        scenarios = 'Cases passing target stability, including stated fluid conditions: ' + '; '.join(counts) + '.'
    else:
        scenarios = 'Not assessed: per-case target stability is absent.'

    windows = o.get('windows', {})
    names = (('drilling_fluid', 'drilling fluid'), ('trip_fluid', 'trip fluid'))
    if all(key in windows for key, _ in names):
        both_open = all(windows[key]['open'] for key, _ in names)
        programme = ('One drilling fluid and one trip fluid satisfy the pressure limits at every evaluated depth, state and case.'
                     if both_open else 'No pair of drilling and trip fluids satisfies the pressure limits at every evaluated depth, state and case.')
        programme += ' Surface densities at 20 C: '
        details = []
        for key, name in names:
            w = windows[key]
            lower, upper = float(w['lo']) / 1000., float(w['hi']) / 1000.
            if w['open']:
                details.append(f'{name} {lower:.3f} to {upper:.3f} SG')
            else:
                details.append(f'{name} window closed, lower {lower:.3f} SG '
                               f'({describe_bound(w["lo_by"])}), upper {upper:.3f} SG '
                               f'({describe_bound(w["hi_by"])})')
        programme += '; '.join(details) + '.'
    else:
        programme = 'Not assessed: whole-hole fluid windows are absent.'
    if not c['pumps']['ok']:
        programme += ' The standpipe pressure exceeds the pump limit.'
    if not c['pumps']['within_rig']:
        stated_pumps = _operations(o['site']).rig_pumps if 'site' in o else None
        programme += (' The pumping duty exceeds the reference rig capacity.' if stated_pumps is None
                      else f' The pumping duty exceeds the capacity of the stated {stated_pumps} pumps.')
    if status['label'] == 'CONDITIONAL':
        programme += ' Conditions: ' + ' '.join(_reading_reason(reason) for reason in reasons)

    tools = o.get('tools', {})
    limit = tools.get('limit')
    check = 'temperature check' if limit is None else f'{limit:g} C temperature check'
    detail = c['tool']['detail'].removeprefix('FAIL: ')
    if c['tool']['ok']:
        equipment = f'The tool passes its {check}'
        equipment += ' with the stated circulation schedule.' if detail != 'PASS' else '.'
    else:
        equipment = f'The tool fails its {check}: {detail}.'
    coating = tools.get('coating', {})
    rating = coating.get('rating')
    if rating is None:
        equipment += ' No coating rating is stated; coating qualification is not assessed.'
    else:
        peak = max(coating['circulating_max'], coating['connection']['max'], coating['trip_in']['max'])
        pipe = c['coating']['pipe'].removesuffix(' coated')
        equipment += f' The {pipe} coating reaches {peak:.1f} C against its stated {rating:g} C rating'
        equipment += ('; qualification is unresolved.' if c['coating']['status'] == 'INDETERMINATE'
                      else ' (within rating).')
    return dict(calculation='Valid: the reported numerical checks converged.',
                scenarios_at_target=scenarios, whole_programme=programme,
                equipment=equipment, controlling_constraint=constraint)


def report(o):
    """The evaluation, printed from the result."""
    s = o["site"]
    print("=" * 80)
    print(f"SITE EVALUATION:  {s.name}   [{s.tier}]")
    print("=" * 80)
    if 'components' in o and 'status' in o:
        summary = reading(o)
        for key, label in _READING_LABELS:
            print(f'  {label}: {summary[key]}')
    print(f"  Target: {o['T_rock']:.0f} C rock at {o['z'] / 1000:.1f} km; "
          f"evaluation {o.get('circulation', 'v1.1')}")
    for k, (basis, src) in s.data_basis.items():
        print(f"    {k:<14}{basis:<16}{src}")
    print(f"  Stresses at the target (deciding case of the circulating check): Sv {o['Sv'] / 1e6:.0f}, "
          f"SHmax {o['SHmax'] / 1e6:.0f}, Shmin {o['Shmin'] / 1e6:.0f}, Pp {o['Pp'] / 1e6:.0f} MPa")
    if "circ" in o:
        c = o["circ"]
        unit = "kg/s" if o.get("fluid") is None else "L/s"
        f = o.get("fluid")
        fluid = ("water" if f is None else
                 f"barite mud {f.sg:.3f} SG at surface, yield point "
                 f"{f.yield_point / fluids.LBF_100FT2:.0f} lbf/100 ft2")
        print("-" * 80)
        print("  Operating programme")
        print(f"    pipe {c['pipe'].name}; flow {c['m_dot']:.0f} {unit} ({c.get('mass_flow', c['m_dot']):.1f} kg/s); "
              f"fluid {fluid}")
        if "fluid_passes" in o:
            n = len(o["fluid_passes"])
            print(f"    fluid iteration: {n} pass{'' if n == 1 else 'es'}, "
                  f"{'converged' if o['fluid_converged'] else 'NOT converged'}")
        print(f"    bit {c['bhct']:.1f} C; return {c.get('T_return', o['m1']['T_return_surface']):.0f} C; "
              f"standpipe {c['hyd']['spp'] / 1e6:.1f} MPa; ECD {c['ecd_SG']:.3f} SG; "
              f"rate of penetration {o['drill']['ROP'] * 3600:.2f} m/h")
    if "cycle" in o:
        cy = o["cycle"]
        print("-" * 80)
        print(f"  Over the cycle: {cy['site_verdict']}; deciding case {cy['deciding_case']}")
        print("    " + ", ".join(f"{k} {v}" for k, v in cy["verdicts"].items()))
        print(f"    drilling fluid {cy['drill_SG']:.3f} SG (limit {cy['drill_SG_hi']:.3f}); "
              f"trip fluid {cy['trip_SG']:.3f} SG (limit {cy['trip_SG_hi']:.3f}); "
              f"safe pause {_fmt_h(cy['safe_pause_h'])}; trip {cy['trip_h']:.0f} h")
    if "windows" in o:
        print("-" * 80)
        print("  Common windows (density at surface, every case and state, down to the shoe)")
        for k in ("drilling_fluid", "trip_fluid"):
            w = o["windows"][k]
            head = _sg(w["fluid"]) if w["open"] else w["note"]
            print(f"    {k.replace('_', ' '):<15}{head}")
            for b in ("lo", "hi"):
                by = w[b + "_by"]
                print(f"    {'':<15}{'lower' if b == 'lo' else 'upper'} {_sg(w[b])}: "
                      f"{describe_bound(by)}")
    if "tools" in o:
        tl = o["tools"]
        co = tl["coating"]
        print("-" * 80)
        print(f"  Tool: {tl['tool']} (bit {tl['drilling']['T']:.0f} C, connection "
              f"{tl['connection']['peak']:.0f} C, running in {tl['trip_in']['staged']['peak']:.0f} C)")
        sc = tl["trip_in"]["schedule"]
        if sc and not tl["trip_in"]["ok"]:
            print(f"    running in: staging every {sc['spacing_m']:.0f} m for {sc['minutes']:.0f} min "
                  f"({100 * sc['circulating_fraction']:.0f}% of the run in circulating)")
        sc = tl["connection"]["schedule"]
        if sc and not tl["connection"]["ok"]:
            print(f"    connection: {sc['precirc_min']:.1f} min of circulation before it, "
                  f"pumps off {sc['off_min']:.1f} min")
        print(f"  Coating: {co['pipe']}, {co['status']} (peak {max(co['circulating_max'], co['connection']['max'], co['trip_in']['max']):.0f} C)")
    if "flow_ceiling" in o:
        fc, sm = o["flow_ceiling"], o["shmin_margin"]
        pct = lambda x: ("already NO-GO" if x is None else
                         "none within 20%" if x == float("inf") else f"{100 * x:.1f}%")
        unit = "kg/s" if o.get("fluid") is None else "L/s"
        print("-" * 80)
        print("  Margins: flow " + (f"{o['circ']['m_dot']:.0f} to {fc['m_dot']:.0f} {unit}, ceiling set by "
                                    f"{fc['by']}" if fc["m_dot"] is not None else
                                    f"{o['circ']['m_dot']:.0f} {unit}; no ceiling, already NO-GO"))
        for tag in ("site", "mu_hi"):
            d = sm[tag]
            mu = s.mu if tag == "site" else d["mu"]
            print(f"    Shmin fall at friction {mu:.2f}: SHmax held {pct(d['SHmax_held'])}, "
                  f"scaled {pct(d['SHmax_scaled'])}")
    print("-" * 80)
    print(f"  Creep closure, a screening estimate with generic properties: "
          f"{o['creep_hot']:.1e} %/yr hot, {o['creep_cold']:.1e} %/yr at {o['T_wall']:.0f} C")
    print("=" * 80)
    for line in verdict_lines(o):
        print("  " + line)
    print("=" * 80)


def verdict_lines(o):
    """The status and the constraints that bind it, from the result."""
    if "status" not in o:
        w = o["stress"]["window"]
        return [f"verdict while circulating: {w['verdict']}"] if w else []
    st = o["status"]
    lines = [f"STATUS: {st['label']}"] + [f"  - {r}" for r in st["reasons"]]
    cy, w = o["cycle"], o["windows"]
    for st_name, v in cy["verdicts"].items():
        if v == "NO-GO":
            lines.append(f"  {st_name}: no fluid holds the wall below the fracture limit "
                         f"in the deciding case")
    for k in ("drilling_fluid", "trip_fluid"):
        x = w[k]
        if x["open"]:
            lines.append(f"  {k.replace('_', ' ')}: {_sg(x['fluid'])} SG at surface; lower bound "
                         f"{describe_bound(x['lo_by'])}; upper bound {describe_bound(x['hi_by'])}")
        else:
            lines.append(f"  {k.replace('_', ' ')}: {x['note']}")
    return lines


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        x = float(x)
        return "inf" if x == float("inf") else ("-inf" if x == float("-inf") else x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.ndarray):
        return _jsonable(x.tolist())
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if x is None or isinstance(x, (str, int, bool)):
        return x
    return str(x)


def versions():
    """The code and the environment that produced a result."""
    import importlib.metadata as md
    import platform
    import subprocess
    from borethm._paths import repository_root
    root = repository_root()

    def git(*args):
        if root is None:
            return ''
        try:
            result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
        except OSError:
            return ''
        return result.stdout.strip() if result.returncode == 0 else ''
    pkgs = {}
    for p in ("borethm", "numpy", "scipy", "iapws", "matplotlib"):
        try:
            pkgs[p] = md.version(p)
        except md.PackageNotFoundError:
            pkgs[p] = None
    return dict(commit=git("rev-parse", "HEAD") or None, dirty=bool(git("status", "--porcelain", "--untracked-files=no")),
                python=platform.python_version(), packages=pkgs)


def _site_file_record(site_file):
    """Capture the input path and bytes before a potentially long evaluation."""
    import hashlib
    from pathlib import Path
    if isinstance(site_file, dict):
        return dict(path=os.fspath(site_file['path']), sha256=site_file['sha256'])
    return dict(path=os.fspath(site_file), sha256=hashlib.sha256(Path(site_file).read_bytes()).hexdigest())


def _configuration_record(configuration, physics):
    """The programme as a record. Under physics v1.7.0 it omits the fields
    added for v1.8.0, which then have no effect, so that record is unchanged."""
    record = asdict(configuration)
    if record.get('annulus_rotation') is None:
        # the entry 17 option, when off, leaves the record as it was
        record.pop('annulus_rotation', None)
        record.pop('rotary_rpm', None)
    if physics == 'v1.7.0':
        for name in ('physics', 'annulus_model', 'friction', 'roughness', 'joint_transition', 'taper_angle_deg', 'bha_tools'):
            record.pop(name, None)
        for segment in record.get('segments', ()):
            segment.pop('tools', None)
            if segment.get('tool_loss'):
                segment['tool_loss'].pop('exponent', None)
                segment['tool_loss'].pop('differential', None)
            joint = segment['pipe'].get('hydraulic_joint')
            if joint:
                joint.pop('kind', None)
    return record


def result_dict(o, *, site_file=None):
    """Convert an evaluate result into a JSON-compatible dictionary.

    Inputs and outputs retain the evaluation's units: depth [m], temperature
    [degrees C], pressure [Pa], flow [kg/s or L/s as labelled], and surface
    density [kg/m3 at 20 degrees C]. SG-equivalent values remain labelled SG.
    Stresses, pore pressures and wall-pressure quantities are gauge.
    programme.backpressure_Pa is gauge; programme.spp_Pa is a pressure
    difference. The gauge reference is 0.1 MPa absolute.
    Includes input sources and runtime versions; does not run calculations.
    Results with components and status also include a reading of the
    existing checks and controlling constraint. Results of
    circulation='v1.3.4' also include operations (the effective operations,
    each stated or default), window_profile and window_width (the common
    windows at each depth, with the mechanism that sets each bound, and
    their widths), and pump_check, tool_check and coating_check (each limit
    used, the margin to it and a pass flag), described in
    docs/guides/interpreting-results.md.
    site_file optionally gives the TOML path, recorded as supplied with its
    current SHA-256. A previously captured {path, sha256} record may be
    supplied to preserve the identity of the file loaded before evaluation.
    """
    s = o["site"]
    d = dict(
        site=dict(name=s.name, tier=s.tier, target_depth_m=s.target(),
                  legacy_target_depth_m=s.target_depth, target_T_C=s.target_T,
                  k_rock=s.k_rock, E_rock_Pa=s.E_rock, T_inj_C=s.T_inj, mu=s.mu,
                  data_basis={k: dict(basis=b, source=src) for k, (b, src) in s.data_basis.items()},
                  missing=s.missing(),
                  stress_cases=[dict(label=p.label, source=p.source, z_data_m=p.z_data,
                                     Sv=(p.Sv_grad, p.Sv_int), Shmin=(p.Shmin_grad, p.Shmin_int),
                                     SHmax=(p.SHmax_grad, p.SHmax_int), Pp=(p.Pp_grad, p.Pp_datum),
                                     mu=p.mu) for p in s.stress_cases],
                  strength_cases=[dict(label=lab, UCS_Pa=ucs) for lab, ucs in s.strength_cases]),
        evaluation=o.get("circulation"), z_m=o["z"], T_rock_C=o["T_rock"])
    if "circ" in o:
        c, f = o["circ"], o.get("fluid")
        d["programme"] = dict(
            pipe=c["pipe"].name, flow=c["m_dot"], flow_unit="kg/s" if f is None else "L/s",
            mass_flow_kg_s=c.get("mass_flow", c["m_dot"]),
            fluid=None if f is None else dict(rho_surface=f.rho_surface, sg=f.sg,
                                              yield_point_Pa=f.yield_point, pv_ratio_to_water=f.mu_ratio),
            fluid_passes=o.get("fluid_passes"), fluid_converged=o.get("fluid_converged"),
            rop_m_h=o["drill"]["ROP"] * 3600, rop_passes=o.get("rop_passes"),
            bit_C=c["bhct"], return_C=c.get("T_return"), backpressure_Pa=c.get("backpressure"),
            spp_Pa=c["hyd"]["spp"], ecd_SG=c["ecd_SG"], v_ann_min=c["hyd"]["v_ann_min"],
            conflict=c["conflict"])
        if 'terms' in c['hyd']:
            configuration=s.programme or HydraulicProgramme.reference_programme()
            d['programme'].update(hydraulic_configuration=_configuration_record(configuration, o.get('physics', {}).get('physics', 'v1.7.0')),
                hydraulic_terms_Pa=c['hyd']['terms'],surface_loss_Pa=c['hyd']['dp_surface'],
                hydraulic_flags=c['hyd']['flags'],hydraulic_sources=c['hyd']['sources'],
                energy_check=o.get('m1',{}).get('energy_check'))
        if o.get('apply_trip_fluid'):
            trip = o.get('trip_fluid')
            water_rho = fluids.water().rho_surface
            prescribed = o['windows']['drilling_fluid']['lo']
            d['programme'].update(drilling_simulated_rho_surface=water_rho if f is None else f.rho_surface,
                                  drilling_prescribed_rho_surface=prescribed,
                                  trip_simulated_rho_surface=water_rho if trip is None else trip.rho_surface,
                                  trip_prescribed_rho_surface=max(prescribed, o['windows']['trip_fluid']['lo']),
                                  trip_fluid_treatment='uniform column from the start of the trip',
                                  barite_mass_fraction=0. if f is None else f.x,
                                  trip_barite_mass_fraction=0. if trip is None else trip.x)
    if "cycle" in o:
        cy = o["cycle"]
        d["cycle"] = dict(
            site_verdict=cy["site_verdict"], deciding_case=cy["deciding_case"], verdicts=cy["verdicts"],
            drill_SG=cy["drill_SG"], drill_SG_hi=cy["drill_SG_hi"], trip_SG=cy["trip_SG"],
            trip_SG_hi=cy["trip_SG_hi"], safe_pause_h=cy["safe_pause_h"], trip_h=cy["trip_h"],
            T_ref=cy["T_ref"], budget={k: v for k, v in cy.get("budget", {}).items()
                                       if k not in ("pressures", "temperatures")},
            cases=[{k: v for k, v in c.items() if k != "profile"} for c in cy["per_case"]])
        d["sensitivities"] = {k: dict(site_verdict=v["site_verdict"], drill_SG=v["drill_SG"],
                                      safe_pause_h=v["safe_pause_h"], trip_SG=v["trip_SG"])
                              for k, v in o.get("cycle_sensitivity", {}).items()}
        d["trip_profile"] = o.get("trip_profile")
    for k in ("windows", "tools", "status", "components", "flow_ceiling", "shmin_margin"):
        if k in o:
            d[k] = o[k]
    if 'components' in o and 'status' in o:
        d['reading'] = reading(o)
    for k, v in o.get('checks', {}).items():
        d[k] = v
    if 'physics' in o:
        d['physics'] = o['physics']
    d["versions"] = versions()
    d['input_warnings'] = o.get('input_warnings', [])
    if site_file is not None:
        d['site_file'] = _site_file_record(site_file)
    return _jsonable(d)


def export_result(o, path, *, site_file=None):
    """Write result_dict(o) as JSON to an explicit path.

    o is an evaluate result. Values retain their labelled SI units and
    temperatures in degrees C. Returns None; creates or overwrites the file.
    site_file accepts the optional TOML path or captured provenance record
    described in result_dict.
    """
    import json
    with open(path, "w") as fh:
        json.dump(result_dict(o, site_file=site_file), fh, indent=1)


def named_sites():
    """Return a dictionary mapping short site keys to SiteProfile objects.

    The keys are soultz, larderello, united-downs, pannonian and newberry.
    Profile depths are m, temperatures degrees C and stresses Pa.
    """
    from borethm import comparative_sites as cs
    keys = ("soultz", "larderello", "united-downs", "pannonian", "newberry")
    return dict(zip(keys, cs.SITES))


def find_site(name):
    """Find one built-in SiteProfile by key or unambiguous name substring.

    name is case-insensitive; spaces match hyphens. Returns a SiteProfile
    with depth [m], temperature [degrees C] and stress [Pa] inputs.
    Raises ValueError for an unknown or ambiguous name.
    """
    sites = named_sites()
    key = name.lower().replace(" ", "-")
    hits = [k for k in sites if key in k or key in sites[k].name.lower()]
    if len(hits) != 1:
        raise ValueError(f"--site {name!r}: choose one of " + ", ".join(sites))
    return sites[hits[0]]


def main(argv=None):
    import argparse
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Evaluate one site through the drilling cycle.")
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--site", help="one of: " + ", ".join(
        ("soultz", "larderello", "united-downs", "pannonian", "newberry")))
    source.add_argument('--site-file', help='read site inputs from a TOML file')
    ap.add_argument('--check', action='store_true', help='validate inputs without evaluating')
    ap.add_argument("--json", help="also write the result to this JSON file")
    ap.add_argument('--circulation', choices=('v1.3.3', 'v1.3.4'), default='v1.3.4')
    ap.add_argument('--physics', choices=tuple(_physics.PRESETS), default=None,
                    help='default physics: v1.8.0 (package default) or v1.7.0 (the previous defaults)')
    a = ap.parse_args(argv)
    site_file = None
    try:
        if a.site_file is None:
            site = find_site(a.site)
        else:
            from pathlib import Path
            from borethm.site_files import load_site
            if Path(a.site_file).suffix.lower() == '.py':
                raise ValueError(f'{a.site_file}: site files are TOML; for Python use '
                                 'https://github.com/ldocallaghan/BoreTHM/blob/main/docs/guides/new-site.md#python-route')
            site = load_site(a.site_file)
            site_file = _site_file_record(a.site_file)
    except (ValueError, OSError) as error:
        raise SystemExit(' '.join(str(error).splitlines())) from None
    try:
        for warning in validate_site(site):
            print('warning:', warning)
        if a.check:
            print(f'{site.name}: inputs valid; {site.tier}')
            return
        o = evaluate(site, circulation=a.circulation, physics=a.physics)
    except ValueError as error:
        ap.error(str(error))
    report(o)
    if a.json:
        export_result(o, a.json, site_file=site_file)
        print(f"result written to {a.json}")


if __name__ == "__main__":
    main()
