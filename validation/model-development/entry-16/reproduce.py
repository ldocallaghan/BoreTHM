"""Reproduce cases A and B of the ten wells and compare them with the cooling counterfactuals' cases.csv.

usage: python reproduce.py OUTPUT.csv [--workers N]

Every BHCT, return and bit temperature must agree with cases.csv within 0.01 K.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path

import wells as w

TOLERANCE_K = 0.01


def run(task):
    well, case = task
    result, _, _ = w.solve(well, case)
    out = dict(well=w.label(well), case=case, converged=bool(result["success"]))
    if result["success"]:
        out |= w.k.outputs(result)
    return well, case, out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=w.MAX_WORKERS)
    args = parser.parse_args()
    if args.workers > w.MAX_WORKERS:
        raise SystemExit(f"at most {w.MAX_WORKERS} model processes")
    reference = w.recorded()
    tasks = [(well, case) for well in w.ten() for case in ("A", "B")]
    rows, worst = [], 0.0
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for well, case, out in pool.map(run, tasks, chunksize=1):
            ref = reference[well, case]
            for q in ("bhct_C", "return_C", "bit_C"):
                out[f"recorded_{q}"] = ref[q]
                out[f"difference_{q[:-2]}_K"] = round(out.get(q, float("nan"))-ref[q], 6)
                worst = max(worst, abs(out[f"difference_{q[:-2]}_K"]))
            out["within_tolerance"] = all(abs(out[f"difference_{q[:-2]}_K"]) <= TOLERANCE_K
                                          for q in ("bhct_C", "return_C", "bit_C"))
            rows.append(out)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"largest difference {worst:.6f} K; all within {TOLERANCE_K} K: {all(r['within_tolerance'] for r in rows)}")


if __name__ == "__main__":
    main()
