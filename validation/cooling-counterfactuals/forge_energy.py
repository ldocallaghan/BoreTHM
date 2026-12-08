"""Energy balance of the FORGE case runs, for the closure tolerance.

usage: python forge_energy.py WELL TREE OUTPUT [--cases A,D] [--workers N] [--limit N]

Solves each window exactly as run_forge.py does and writes the energy terms
of energy.py and the solver's status fields. No pressure is calculated. The
temperatures equal those of run_forge.py for the same case.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path

from borethm import model1_coupled as m1

import cases as k
import energy
import run_forge as rf


def run(task):
    row, names = task
    out = []
    recorded = rf.COMMON.number(row["inlet_C"])
    for name in names:
        chill, thickness = k.CASES[name]
        inlet = k.chilled(recorded) if chill else recorded
        rec = dict(sample_id=row["sample_id"], bha=row["bha"], case=name)
        try:
            exposure, kw, flags, pipe, points = rf.setup(row, inlet)
            if thickness:
                length = rf.drill_pipe_length(row["bha"], kw["geometry"].md_bit)
                kw["geometry"], _ = k.coat_drill_pipe(kw["geometry"], pipe, length, thickness)
            result = m1.solve_seeded(exposure, m1.exposure_breaks(exposure, kw["geometry"].md_bit), **kw)
            rec |= k.outputs(result, points) | energy.balance(result, kw, exposure)
        except (ValueError, KeyError, IndexError, RuntimeError, ArithmeticError) as error:
            rec["status"] = f"exception: {error}"
        out.append(rec)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("well", choices=rf.WELLS)
    parser.add_argument("tree", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cases", default="A")
    parser.add_argument("--workers", type=int, default=rf.MAX_WORKERS)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.workers > rf.MAX_WORKERS:
        raise SystemExit(f"at most {rf.MAX_WORKERS} model processes")
    names = args.cases.split(",")
    todo = rf.windows(args.well, args.tree.resolve())
    if args.limit:
        todo = todo[:args.limit]
    results = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=rf.initialize,
                             initargs=(args.well, args.tree.resolve())) as pool:
        for rows in pool.map(run, [(r, names) for r in todo], chunksize=1):
            results += rows
    fields = list(dict.fromkeys(f for r in results for f in r))
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
