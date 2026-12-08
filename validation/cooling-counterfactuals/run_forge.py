"""Run the cooling cases on the 78B-32 or 58-32 drilling windows.

usage: python run_forge.py WELL TREE OUTPUT [--cases A,B,...] [--workers N]

WELL is 78b-32 or 58-32. TREE is a checkout of the well's forecast commit
(78B-32: 13aa9b7, 58-32: a2cb31b) with BoreTHM 1.9.0 installed from the
release. The window's inputs and model call are those of the forecast
script at that commit; only the inlet temperature and the drill pipe change.
Reads no target, score or pressure file of 78B-32.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from importlib import import_module
from pathlib import Path
import sys

import numpy as np

import borethm
from borethm import model1_coupled as m1

import cases as k

MAX_WORKERS = 4
WELLS = {
    "78b-32": dict(module="validation.forge78b-32.thermal", samples="validation/forge78b-32/thermal/samples/windows.csv"),
    "58-32": dict(module="validation.forge58-32.thermal", samples="validation/forge58-32/thermal/samples/conditions.csv"),
}
WELL = PRED = COMMON = None


def initialize(well, tree):
    global WELL, PRED, COMMON
    sys.path.insert(0, str(tree))
    WELL = well
    PRED = import_module(f"{WELLS[well]['module']}.predict_thermal")
    COMMON = PRED.c
    PRED.initialize()


def drill_pipe_length(bha, md_bit):
    """Length (m) of drill pipe above the assembly, from the well's component list.

    Follows the forecast's geometry rule: components from the bit upward,
    the bit skipped, stopping at the first component without a length.
    """
    if WELL == "78b-32":
        rows = [(r["item"], r["length_ft"]) for r in COMMON.components(bha)]
        bits = ("BIT", "CORBT", "CORBIT")
    else:
        rows = [(name, length) for name, _, _, length, _ in COMMON.components(bha)]
        bits = ("BIT",)
    placed = 0.0
    for item, length in rows:
        if item in bits:
            continue
        if placed >= md_bit-1e-6 or not np.isfinite(length):
            break
        placed += min(md_bit-placed, length*COMMON.FT)
    return max(md_bit-placed, 0.0)


def setup(row, inlet_C):
    """The forecast's own setup with the inlet replaced: exposure, solver arguments, pipe name, sensor depths."""
    if WELL == "78b-32":
        exposure, kw, flags, pipe = PRED.setup(row | {"inlet_C": repr(inlet_C)})
        points = {n: z for n, z in PRED.positions(row).items() if n == "sensor" and np.isfinite(z)}
        return exposure, kw, flags, pipe, points
    fluid = PRED.fluid_for(row)
    exposure, kw, flags = PRED.setup(row["bha"], COMMON.number(row["bit_ft"]), COMMON.number(row["hole_ft"]),
                                     row["time"], COMMON.number(row["flow_primary_gpm"]), inlet_C,
                                     COMMON.number(row["tfa_in2"]), fluid)
    return exposure, kw, flags, COMMON.drill_pipe().name, {}


def run(task):
    row, names = task
    out = []
    recorded = COMMON.number(row["inlet_C"])
    for name in names:
        chill, thickness = k.CASES[name]
        inlet = k.chilled(recorded) if chill else recorded
        rec = dict(sample_id=row["sample_id"], time=row.get("centre") or row.get("time"), bha=row["bha"],
                   case=name, recorded_inlet_C=recorded, inlet_C=inlet, coating_mm=thickness or 0.0)
        try:
            exposure, kw, flags, pipe, points = setup(row, inlet)
            rec |= dict(drill_pipe=pipe, component_flags=";".join(flags), mass_flow_kg_s=kw["m_dot"])
            if thickness:
                length = drill_pipe_length(row["bha"], kw["geometry"].md_bit)
                kw["geometry"], rec["coated_m"] = k.coat_drill_pipe(kw["geometry"], pipe, length, thickness)
            else:
                rec["coated_m"] = 0.0
            breaks = m1.exposure_breaks(exposure, kw["geometry"].md_bit)
            result = m1.solve_seeded(exposure, breaks, **kw)
            rec["status"] = "converged" if result["success"] else "solver failed"
            if result["success"]:
                rec |= k.outputs(result, points)
        except (ValueError, KeyError, IndexError, RuntimeError, ArithmeticError) as error:
            rec["status"] = f"exception: {error}"
        out.append(rec)
    return out


def windows(well, tree):
    path = Path(tree)/WELLS[well]["samples"]
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    return [r for r in rows if r["input_status"] == "complete"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("well", choices=WELLS)
    parser.add_argument("tree", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cases", default=",".join(k.CASES))
    parser.add_argument("--workers", type=int, default=MAX_WORKERS)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.workers > MAX_WORKERS:
        raise SystemExit(f"at most {MAX_WORKERS} model processes")
    if "site-packages" not in borethm.__file__ or borethm.__version__ != "1.9.0":
        raise SystemExit(f"BoreTHM 1.9.0 must be installed from the release; found {borethm.__file__}")
    names = args.cases.split(",")
    unknown = set(names)-set(k.CASES)
    if unknown:
        raise SystemExit(f"unknown cases {sorted(unknown)}")
    todo = windows(args.well, args.tree.resolve())
    if args.limit:
        todo = todo[:args.limit]
    results = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=initialize,
                             initargs=(args.well, args.tree.resolve())) as pool:
        for i, rows in enumerate(pool.map(run, [(r, names) for r in todo], chunksize=1), 1):
            results += rows
            if i % 20 == 0:
                print(f"{i}/{len(todo)} windows", flush=True)
    fields = list(dict.fromkeys(f for r in results for f in r))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
