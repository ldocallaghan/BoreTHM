"""The ten synthetic wells of the cooling counterfactuals with the largest chiller drops, and their solves.

The wells are the rows of `validation/cooling-counterfactuals/synthetic/chiller-drops.csv`.
Each run is built as `validation/cooling-counterfactuals/run_synthetic.py` builds it,
with the inlet of case A (61.7 C) or case B (32.2 C) and no coating.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import csv
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
COOLING = ROOT/"validation/cooling-counterfactuals"
sys.path.insert(0, str(COOLING))

from borethm import fluids, model1_coupled as m1, site_evaluation as se  # noqa: E402
from borethm import well_geometry as wg  # noqa: E402

import cases as k  # noqa: E402
import run_synthetic as s  # noqa: E402

DROPS = COOLING/"synthetic/chiller-drops.csv"
CASES_CSV = COOLING/"synthetic/cases.csv"
KEY = ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h")
MAX_WORKERS = 4


def ten():
    """The ten wells as (tvd m, lateral m, flow m3/min, rop m/h), in the order of chiller-drops.csv."""
    with DROPS.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    return [(float(r["tvd_km"])*1e3, float(r["lateral_km"])*1e3, float(r["flow_m3_min"]), float(r["rop_m_h"]))
            for r in rows]


def label(well):
    tvd, lateral, flow, rop = well
    return f"{tvd/1e3:g} km TVD, {lateral/1e3:g} km lateral, {flow:g} m3/min, {rop:g} m/h"


def problem(well, case, fluid=None, annulus_model=None):
    """Exposure, breaks and solver arguments of one run.

    case is 'A' (recorded inlet) or 'B' (chilled). fluid replaces the default
    `fluids.Mud(1200)`, and annulus_model the programme's annulus model.
    """
    tvd, lateral, flow, rop = well
    chill = k.CASES[case][0]
    if k.CASES[case][1] is not None:
        raise ValueError("only the uncoated cases A and B are used")
    fluid = fluid if fluid is not None else s.FLUIDS["water-based mud"]()
    inlet = k.chilled(s.INLET_A_C) if chill else s.INLET_A_C
    geometry, programme, md_td = s.well(tvd, lateral, wg.CONVENTIONAL)
    rho = float(m1.fluid_props(np.array([inlet]), np.array([m1.P_SURF]), fluid)[0][0])
    ex = s.exposure(md_td, rop)
    kw = dict(m_dot=rho*flow/60.0, T_inj=inlet, geotherm=s.geotherm(tvd), geometry=geometry,
              target_rock_T=s.FORMATION_TD_C, Q_face=se.Q_FACE_SITE, friction_heat=True, fluid=fluid,
              verbose=False, hydraulics_model=programme.hydraulics_model, surface=programme.surface,
              transitions=programme.transitions, physics=programme.physics,
              annulus_model=annulus_model or programme.annulus_model, friction=programme.friction,
              roughness=programme.roughness)
    return ex, m1.exposure_breaks(ex, md_td), kw


def solve(well, case, **options):
    ex, breaks, kw = problem(well, case, **options)
    return m1.solve_seeded(ex, breaks, **kw), kw, ex


def recorded():
    """BHCT, return and bit temperatures of cases A and B from cases.csv, keyed by (well, case)."""
    wells = set(ten())
    out = {}
    with CASES_CSV.open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            well = (float(r["tvd_km"])*1e3, float(r["lateral_km"])*1e3, float(r["flow_m3_min"]), float(r["rop_m_h"]))
            if well in wells and r["case"] in ("A", "B") and r["fluid"] == "water-based mud":
                out[well, r["case"]] = {q: float(r[q]) for q in ("bhct_C", "return_C", "bit_C")}
    return out
