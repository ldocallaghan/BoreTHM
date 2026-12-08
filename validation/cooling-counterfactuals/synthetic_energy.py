"""Energy balance, pump pressure and repeated solves of every synthetic run (diagnosis.md).

usage: python synthetic_energy.py RUNS [--workers N] [--limit N]

For each well and case, the run is solved as run_synthetic.py solves it, then
again from each declared starting guess: the solver's default guess, the
solution of each uniform-exposure seed in `model1_coupled.SEED_YEARS`, and
the solution of every other case of the same well. Writes RUNS/energy-raw.csv
(one row per run, from the run as declared) and RUNS/solutions-raw.csv (one
row per run and starting guess).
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
from borethm import model1_coupled as m1, site_evaluation as se
from borethm import well_geometry as wg

import cases as k
import energy
import run_synthetic as s

MAX_WORKERS = 4
ERRORS = (ValueError, KeyError, IndexError, RuntimeError, ArithmeticError, np.linalg.LinAlgError)


def problem(combo, name):
    """The exposure, breaks and solver arguments of one run, as run_synthetic.run builds them."""
    tvd, lateral, flow, rop, fluid_name = combo
    chill, thickness = k.CASES[name]
    fluid = s.FLUIDS[fluid_name]()
    inlet = k.chilled(s.INLET_A_C) if chill else s.INLET_A_C
    pipe = k.coated(wg.CONVENTIONAL, thickness) if thickness else wg.CONVENTIONAL
    geometry, programme, md_td = s.well(tvd, lateral, pipe)
    rho = float(m1.fluid_props(np.array([inlet]), np.array([m1.P_SURF]), fluid)[0][0])
    ex = s.exposure(md_td, rop)
    kw = dict(m_dot=rho*flow/60.0, T_inj=inlet, geotherm=s.geotherm(tvd), geometry=geometry,
              target_rock_T=s.FORMATION_TD_C, Q_face=se.Q_FACE_SITE, friction_heat=True, fluid=fluid,
              verbose=False, hydraulics_model=programme.hydraulics_model, surface=programme.surface,
              transitions=programme.transitions, physics=programme.physics,
              annulus_model=programme.annulus_model, friction=programme.friction,
              roughness=programme.roughness)
    return ex, m1.exposure_breaks(ex, md_td), kw


def summary(result, kw, ex):
    out = k.outputs(result) | dict(converged=bool(result["success"]))
    try:
        out |= energy.balance(result, kw, ex)
    except ERRORS as error:
        out["balance_error"] = str(error)
    return out


def run(combo):
    base = dict(zip(("tvd_m", "lateral_m", "flow_m3_min", "rop_m_h", "fluid"), combo))
    declared, problems, rows, sols = {}, {}, [], []
    for name in k.CASES:
        ex, breaks, kw = problem(combo, name)
        problems[name] = (ex, breaks, kw)
        rec = base | dict(case=name, inlet_C=kw["T_inj"], mass_flow_kg_s=kw["m_dot"])
        try:
            result = m1.solve_seeded(ex, breaks, **kw)
            declared[name] = result
            rec |= summary(result, kw, ex)
            rec |= energy.pump(result, kw)
        except ERRORS as error:
            rec["status"] = f"exception: {error}"
        rows.append(rec)
    for name, (ex, breaks, kw) in problems.items():
        starts = [("default guess", None)]
        for t in m1.SEED_YEARS:
            starts.append((f"uniform seed {t:.6g} years", ("seed", t)))
        starts += [(f"case {other}", declared.get(other)) for other in k.CASES if other != name]
        for label, init in starts:
            rec = base | dict(case=name, start=label)
            try:
                if isinstance(init, tuple):
                    seed = m1.solve(**kw, t_years=init[1])
                    if not seed["success"]:
                        rec["status"] = "seed did not converge"
                        sols.append(rec)
                        continue
                    init = seed
                elif label.startswith("case") and init is None:
                    rec["status"] = "no declared solution to start from"
                    sols.append(rec)
                    continue
                result = m1.solve(**kw, exposure=ex, breaks=breaks, init=init)
                rec |= dict(status="converged" if result["success"] else "not converged") | summary(result, kw, ex)
            except ERRORS as error:
                rec["status"] = f"exception: {error}"
            sols.append(rec)
    return rows, sols


def write(path, rows):
    fields = list(dict.fromkeys(f for r in rows for f in r))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path)
    parser.add_argument("--workers", type=int, default=MAX_WORKERS)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.workers > MAX_WORKERS:
        raise SystemExit(f"at most {MAX_WORKERS} model processes")
    if "site-packages" not in borethm.__file__ or borethm.__version__ != "1.9.0":
        raise SystemExit(f"BoreTHM 1.9.0 must be installed from the release; found {borethm.__file__}")
    combos = list(product(s.TVD_M, s.LATERAL_M, s.FLOW_M3_MIN, s.ROP_M_H, s.FLUIDS))
    if args.limit:
        combos = combos[:args.limit]
    rows, sols = [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, (r, so) in enumerate(pool.map(run, combos, chunksize=1), 1):
            rows += r
            sols += so
            print(f"{i}/{len(combos)} wells", flush=True)
    write(args.runs/"energy-raw.csv", rows)
    write(args.runs/"solutions-raw.csv", sols)


if __name__ == "__main__":
    main()
