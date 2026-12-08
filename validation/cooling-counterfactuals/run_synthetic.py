"""Run the cooling cases on the declared range of synthetic horizontal wells.

usage: python run_synthetic.py OUTPUT [--workers N] [--limit N]

Each well is vertical to a kick-off point, builds to 90 degrees at a
constant rate, reaching its true vertical depth at 90 degrees, and
continues horizontally for its lateral length. The string, casing scenario, bit nozzles and rock
properties are the package defaults of the reference hydraulic programme.
Every value is declared in declaration.md.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from itertools import product
from pathlib import Path

import numpy as np

import borethm
from borethm import fluids, geo_constants as C, model1_coupled as m1, site_evaluation as se
from borethm import well_geometry as wg
from borethm.programme import HydraulicProgramme

import cases as k

MAX_WORKERS = 4
FORMATION_TD_C = 196.0                 # NOV: undisturbed formation near 196 C
SURFACE_C = C.SURFACE_TEMP             # 15 C, the package's surface temperature
INLET_A_C = 61.7                       # NOV: mean mud temperature into the chiller
TVD_M = (3500.0, 4500.0, 5500.0)
LATERAL_M = (2000.0, 4000.0, 8000.0)
FLOW_M3_MIN = (1.5, 2.0, 2.5)
ROP_M_H = (C.ROP*3600.0, 20.0)         # the package's 2 m/h, and a declared 20 m/h
BUILD_DEG_PER_30M = 3.0                # declared assumption
MUD_KG_M3 = 1200.0                     # declared assumption, 10.0 lb/gal
FLUIDS = {"water-based mud": lambda: fluids.Mud(MUD_KG_M3)}


def survey(tvd):
    """Vertical to the kick-off point, then a constant-rate build to 90 degrees; returns the survey and landing depth."""
    radius = 30.0/np.radians(BUILD_DEG_PER_30M)
    kop = tvd-radius
    theta = np.radians(np.arange(0.0, 90.5, 0.5))
    md = np.r_[0.0, kop+radius*theta]
    depth = np.r_[0.0, kop+radius*np.sin(theta)]
    return wg.Survey(md, depth), kop+radius*np.pi/2


def well(tvd, lateral, pipe):
    srv, landing = survey(tvd)
    md_td = landing+lateral
    srv = wg.Survey(np.r_[srv.md, md_td], np.r_[srv.tvd_at, tvd])
    shoes = tuple(min(s, f*tvd) for s, f in zip(wg.WU_SHOES, (0.05, 0.25, 0.5)))
    programme = HydraulicProgramme.reference_programme()
    return programme.geometry(md_td, pipe, srv, shoes=shoes), programme, md_td


def geotherm(tvd):
    return lambda z: SURFACE_C+(FORMATION_TD_C-SURFACE_C)*np.minimum(np.asarray(z, float), tvd)/tvd


def exposure(md_td, rop_m_h):
    """Drilled from surface at a constant rate with continuous circulation, read at total depth."""
    md = np.linspace(0.0, md_td, 2001)
    time_s = md/(rop_m_h/3600.0)
    return m1.smooth_exposure(m1.exposure_from_history(time_s, md, time_s[-1]), md_td)


def run(combo):
    tvd, lateral, flow, rop, fluid_name = combo
    base = dict(tvd_m=tvd, lateral_m=lateral, flow_m3_min=flow, rop_m_h=rop, fluid=fluid_name)
    fluid = FLUIDS[fluid_name]()
    out = []
    for name, (chill, thickness) in k.CASES.items():
        inlet = k.chilled(INLET_A_C) if chill else INLET_A_C
        pipe = k.coated(wg.CONVENTIONAL, thickness) if thickness else wg.CONVENTIONAL
        rec = base | dict(case=name, inlet_C=inlet, coating_mm=thickness or 0.0, pipe=pipe.name)
        try:
            geometry, programme, md_td = well(tvd, lateral, pipe)
            rho = float(m1.fluid_props(np.array([inlet]), np.array([m1.P_SURF]), fluid)[0][0])
            ex = exposure(md_td, rop)
            kw = dict(m_dot=rho*flow/60.0, T_inj=inlet, geotherm=geotherm(tvd), geometry=geometry,
                      target_rock_T=FORMATION_TD_C, Q_face=se.Q_FACE_SITE, friction_heat=True, fluid=fluid,
                      verbose=False, hydraulics_model=programme.hydraulics_model, surface=programme.surface,
                      transitions=programme.transitions, physics=programme.physics,
                      annulus_model=programme.annulus_model, friction=programme.friction,
                      roughness=programme.roughness)
            coated_m = sum(s.length for s in geometry.string if s.pipe.name == pipe.name) if thickness else 0.0
            rec |= dict(md_td_m=md_td, mass_flow_kg_s=kw["m_dot"], coated_m=coated_m)
            result = m1.solve_seeded(ex, m1.exposure_breaks(ex, md_td), **kw)
            rec["status"] = "converged" if result["success"] else "solver failed"
            if result["success"]:
                rec |= k.outputs(result)
        except (ValueError, KeyError, IndexError, RuntimeError, ArithmeticError) as error:
            rec["status"] = f"exception: {error}"
        out.append(rec)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=MAX_WORKERS)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.workers > MAX_WORKERS:
        raise SystemExit(f"at most {MAX_WORKERS} model processes")
    if "site-packages" not in borethm.__file__ or borethm.__version__ != "1.9.0":
        raise SystemExit(f"BoreTHM 1.9.0 must be installed from the release; found {borethm.__file__}")
    combos = list(product(TVD_M, LATERAL_M, FLOW_M3_MIN, ROP_M_H, FLUIDS))
    if args.limit:
        combos = combos[:args.limit]
    results = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, rows in enumerate(pool.map(run, combos, chunksize=1), 1):
            results += rows
            print(f"{i}/{len(combos)} wells", flush=True)
    fields = list(dict.fromkeys(f for r in results for f in r))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
