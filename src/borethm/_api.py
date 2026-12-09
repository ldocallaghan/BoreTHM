"""Public call defaults for circulating temperatures."""
from borethm import geo_constants as C
from borethm import model1_coupled as _model
from borethm import wall_thermal as _wall


def circulating_temperatures(m_dot=2.0, T_inj=40.0, G=C.GEOTHERM_GRADIENT,
                            T_surf=C.SURFACE_TEMP, target_rock_T=C.TARGET_ROCK_TEMP,
                            Q_face=28000.0, t_years=1.0, pipe=None, k_rock=C.K_ROCK,
                            n_nodes=160, verbose=False, geotherm=None,
                            target_depth=None, geometry=None, exposure=None, fluid=None,
                            rhocp_rock=C.RHO_ROCK * C.CP_ROCK, friction_heat=False,
                            tfa=_model.BIT_TFA_DEFAULT, film_mult=1.0, breaks=(),
                            init=None, P_surface=_model.P_SURF,
                            hydraulics_model='v1.6.0', surface=None, transitions='abrupt',
                            rock_response=None, annulus_heat=None, annulus_model=None,
                            friction=None, roughness=None, physics=None, annulus_rotation=None,
                            rotary_rpm=0.0):
    """Compute circulating bore and annulus temperatures along a well.

    Supply either a PipeType or a WellGeometry. Mass flow m_dot is kg/s;
    T_inj, T_surf and target_rock_T are degrees C; G is K/m; Q_face is W.
    Rock conductivity k_rock is W/(m K), rhocp_rock is J/(m3 K), and
    t_years is years. A geotherm maps true vertical depth in m to degrees C;
    exposure maps measured depth in m to seconds and overrides t_years.
    The circulation rock term floors exposure at 3,600 s, or t_years at
    0.001 years (about 8.8 hours) when exposure=None. These floors apply
    only to circulation. rock_response='cylinder' uses the exact
    constant-wall-temperature step response of a cylindrical hole, and
    'logarithmic' the original quasi-steady term ln(1 + 2 sqrt(alpha t)/r).
    None selects cylinder with v1.6.0 and logarithmic with v1.5.0, which
    accepts only the logarithmic term. annulus_heat is an optional callable
    returning heat [W/m] released into the annulus fluid at measured depth
    [m], for example rotary friction from rotary_heat.partition; v1.5.0
    rejects it. Heat released at the bit is part of Q_face.
    physics selects the default physics: 'v1.8.0', which None also selects, or
    'v1.7.0', which restores the previous defaults. An explicit annulus_model,
    friction or roughness overrides that row of the preset. Under v1.8.0
    annulus_model is 'herschel-bulkley-erge', friction is Colebrook with zero
    roughness, ordinary drill-pipe joints are tapered at 11.5 degrees, tools
    named on the string carry their allowances, and a mud reporting only PV and
    YP takes fluids.no_yield_rheology. Under v1.7.0 annulus_model is 'v1.6.0',
    friction is Blasius, joints are abrupt and named tools carry no default
    loss. The result records physics and physics_settings, and tool_warnings
    lists any named tool whose class has no published figure.
    annulus_model 'v1.6.0' is the earlier annulus heat transfer and the
    apparent-viscosity criterion for laminar flow of a Bingham mud.
    'herschel-bulkley' is a development candidate: the Founargiotakis slot
    model of a Herschel-Bulkley mud (fluid.rheology, a
    fluids.HerschelBulkley) for the annulus pressure loss and flow regime,
    and Gnielinski's annulus correlation on the wall viscosity and laminar
    annulus values for each wall, blended over the same transition band.
    'herschel-bulkley-erge' is the same with the transition band of Erge et
    al. (2015) and Gnielinski on the plastic viscosity. v1.5.0 accepts only
    'v1.6.0'.
    annulus_rotation names a development candidate (entry 17) for the effect
    of a rotating drill string on the annulus film coefficients, one of
    annulus_rotation.CANDIDATES, and rotary_rpm is the string's rotary speed
    in rpm. It needs a Herschel-Bulkley annulus_model. None, the default,
    leaves the films as they are, and so does a rotary speed of zero. The
    candidates are untested for drilling muds and are not recommended; see
    validation/model-development/entry-17/README.md.
    The separate radial wall-temperature solver uses its supplied state
    durations, with fluid-temperature and film-coefficient boundaries from
    circulation. The exposure floors set no breakout formation delay.
    With a geotherm and a pipe, target_depth must give the measured depth
    in m. Geometry supplies the depth when given. P_surface is absolute
    pressure [Pa], default 100,000 Pa. Property pressures follow the
    approximate hydrostatic profile P_surface + 10,000 Pa/m times true
    vertical depth. tfa is the bit nozzle flow area in m2. Friction heating
    is optional; film_mult
    scales the annulus film coefficient. breaks are measured depths in m;
    init is a previous circulation result used to seed the solver.

    hydraulics_model selects v1.6.0's shared Bingham/Newtonian pressure
    and dissipation kernel, or the exact v1.5.0 legacy calculation.
    surface is a SurfaceLoss, included in standpipe pressure with no
    downhole heat. transitions is abrupt or the zero-local-loss gradual
    idealisation. New geometry fields supply connection and tool losses.
    energy_check reports assigned and applied heat in W when enabled.
    energy_closure records the energy balance of a converged solution:
    the heat the fluid gains against the heat from the rock, friction,
    the bit nozzles and the bit face. A solution whose balance differs by
    more than ENERGY_CLOSURE_TOL, 1e-3 of the balance, is unsuccessful.
    friction selects Blasius or Colebrook for internal passages and
    for the original Bingham annulus. roughness is absolute wall roughness [m],
    zero by default, and requires friction='colebrook' when non-zero. The
    Herschel-Bulkley annulus retains its own friction relation. The Bingham
    transition and laminar equations are unchanged; applying Colebrook to its
    turbulent branch uses plastic viscosity as a Newtonian approximation.
    The same local loss determines dissipation into the fluid at that depth.
    The circulation result records both options. The legacy circulation mode
    accepts only Blasius and zero roughness.
    Residuals above 1 W or 0.1% of power, whichever is larger, are flagged.
    The diagnostic does not change solver success; an unavailable diagnostic is
    returned with its error and a flag.

    fluid=None uses water. A constant fluid dictionary supplies rho [kg/m3],
    cp [J/(kg K)], mu [Pa s] and k [W/(m K)]; a fluid object may provide props.
    Return a dictionary with z [measured depth, m], Td, Tu and Trock [degrees C],
    Q_product [W], m_dot [kg/s], P_bottom [Pa absolute from that approximate
    hydrostatic profile], geometry and success, plus
    the underlying solution. Check success before using a profile.
    verbose=False suppresses the solver's printed report by default.
    """
    return _model.solve(**locals())


def named_pipes():
    """The model's pipe types by name, as {name: PipeType}: the names a site
    file's [programme] segments and [operations] pipes accept."""
    from borethm.programme import NAMED_PIPES
    return dict(NAMED_PIPES)


def data_bases():
    """The data-basis labels a site's data_basis and an Operations sources
    entry accept, in the order the model lists them."""
    from borethm.site_evaluation import BASES
    return BASES



class WallGrid(_wall.Grid):
    """The radial grid of the wall model (wall_temperatures): a the hole
    radius [m], r_max the outer radius [m] (wall_grid_radius gives the
    usual one), and n the number of nodes, spaced logarithmically from the
    wall. build returns the node radii, face radii and the volume per unit
    length of each control volume."""
