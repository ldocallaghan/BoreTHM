"""Cases of the cooling counterfactuals: a chilled inlet and a coated drill pipe.

The coating's conductivity is that of the package's `TK_DRAKON` pipe type,
0.162 W/(m K), from NOV Tuboscope's TK-Drakon flyer (2024). Its thickness is
0.635 mm, with the flyer's range of 0.508 to 0.762 mm as a sensitivity. The
chiller drop of 29.5 K is NOV's reported mean across a two-stage mud chiller
in South Texas (Geothermal Rising blog, 18 March 2026). The 20 C floor is a
declared assumption.
"""
from dataclasses import replace

from borethm import well_geometry as wg

CHILL_DROP_K = 29.5
CHILL_FLOOR_C = 20.0
COATING_K = wg.TK_DRAKON.layers[0].k                     # W/(m K)
COATING_MM = round((wg.TK_DRAKON.layers[0].r_out-wg.TK_DRAKON.layers[0].r_in)*1e3, 3)
THIN_MM, THICK_MM = (round(t*1e3, 3) for t in wg.TK_DRAKON_THICKNESS)

# name: (chilled inlet, coating thickness in mm or None)
CASES = {
    "A": (False, None),
    "B": (True, None),
    "C": (False, COATING_MM),
    "D": (True, COATING_MM),
    "D_thin": (True, THIN_MM),
    "D_thick": (True, THICK_MM),
}


def chilled(inlet_C):
    """The recorded inlet less the chiller drop, not below the floor.

    An inlet already below the floor is left as recorded.
    """
    return max(inlet_C-CHILL_DROP_K, min(inlet_C, CHILL_FLOOR_C))


def coated(pipe, thickness_mm):
    """The pipe with a TK-Drakon layer inside its bore; the steel wall is unchanged.

    The bore shrinks by twice the thickness, as the package's `TK_DRAKON`
    places its coating inside the steel bore. A hydraulic joint is kept.
    """
    t = thickness_mm*1e-3
    if not 0 < t < pipe.r_bore:
        raise ValueError(f"coating thickness {thickness_mm} mm does not fit the bore of {pipe.name}")
    layer = wg.Layer(pipe.r_bore-t, pipe.r_bore, COATING_K)
    note = f"coating {thickness_mm:.3f} mm at {COATING_K} W/m/K, NOV Tuboscope TK-Drakon flyer (2024)"
    return replace(pipe, name=f"{pipe.name}, TK-Drakon {thickness_mm:.3f} mm", layers=(layer, *pipe.layers),
                   source=f"{pipe.source}; {note}" if pipe.source else note)


def coat_drill_pipe(geometry, pipe_name, drill_pipe_m, thickness_mm):
    """Coat the top string segment, which must be the drill pipe above the assembly.

    pipe_name and drill_pipe_m come from the well's own component list, and
    the run stops with an error if the top segment differs from them. The
    walls of heavy-weight pipe, collars and other assembly components are as
    declared, as are those of components given the drill-pipe envelope for
    want of a recorded bore.
    Returns the new geometry and the coated length in metres.
    """
    if drill_pipe_m <= 1e-6:
        return geometry, 0.0
    top = geometry.string[0]
    if top.pipe.name != pipe_name or abs(top.length-drill_pipe_m) > 1e-6:
        raise ValueError(f"top segment {top.pipe.name!r}, {top.length:.3f} m, differs from the drill pipe "
                         f"{pipe_name!r}, {drill_pipe_m:.3f} m")
    string = (replace(top, pipe=coated(top.pipe, thickness_mm)), *geometry.string[1:])
    return wg.WellGeometry(string, geometry.hole, geometry.survey), top.length


def outputs(result, points=None):
    """Return, bit and bottom-hole circulating temperatures, and the fluid in the string at named depths."""
    import numpy as np
    out = dict(return_C=float(result["T_return_surface"]), bit_C=float(result["T_bottom_delivered"]),
               bhct_C=float(result["Tu"][-1]))
    for name, z in (points or {}).items():
        out[f"{name}_C"] = float(np.interp(z, result["z"], result["Td"]))
    return out
