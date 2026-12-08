"""Post-hoc check, not in diagnosis.md: the runs with a BHCT above 196 C, solved without friction heat.

usage: python friction_off.py

Reads synthetic/above-formation.csv and solves each of its runs as declared
but with `friction_heat=False`, which removes the friction heat in the string,
annulus and bit nozzles from the solve. The bit-face heat stays. Writes
synthetic/friction-off.csv.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path

from borethm import model1_coupled as m1

import run_synthetic as s
import synthetic_energy as se

HERE = Path(__file__).resolve().parent


def run(row):
    combo = (float(row["tvd_km"])*1e3, float(row["lateral_km"])*1e3, float(row["flow_m3_min"]),
             float(row["rop_m_h"]), row["fluid"])
    ex, breaks, kw = se.problem(combo, row["case"])
    result = m1.solve_seeded(ex, breaks, **(kw | dict(friction_heat=False)))
    bhct = float(result["Tu"][-1])
    return {k: row[k] for k in ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "fluid", "case")} | dict(
        bhct_with_friction_C=row["bhct_C"], bhct_without_friction_C=f"{bhct:.2f}",
        success_without_friction=str(bool(result["success"])),
        excess_without_friction_K=f"{bhct-s.FORMATION_TD_C:.2f}")


def main():
    with open(HERE/"synthetic"/"above-formation.csv", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with ProcessPoolExecutor(max_workers=4) as pool:
        out = list(pool.map(run, rows, chunksize=1))
    with (HERE/"synthetic"/"friction-off.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(out[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)


if __name__ == "__main__":
    main()
