"""Step 2 of entry 16: profiles of cases A and B of the ten wells, and the diagnostic runs of case B.

usage: python mechanism.py OUTPUT_DIRECTORY [--workers N]

Writes mechanism-profiles.csv.gz (10 m grid and the bit), mechanism-totals.csv
(one row per well and case) and attribution.csv (one row per well). The
diagnostic runs 1 to 4 give case B case A's blend, inner-wall film, outer-wall
film or bore film at each depth (films.patched). They are diagnostics and are
offered as no model.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import gzip
from pathlib import Path

import numpy as np

import films as f
import wells as w

from energy import balance, pump  # noqa: E402  (cooling-counterfactuals/energy.py, on the path set by wells)

RUNS = {1: "blend", 2: "inner", 3: "outer", 4: "bore"}
PROFILE_STEP_M = 10.0
CAPTURE_STEP_M = 1.0
CAPTURED = {"blend": "blend", "inner": "h_inner_W_m2K", "outer": "h_outer_W_m2K", "bore": "h_bore_W_m2K"}


def totals(result, kw, ex):
    z = f.grid(kw["geometry"].md_bit, CAPTURE_STEP_M)
    prof = f.profile(result, kw, ex, z)
    out = f.shares(prof)
    out["piece_laminar_share"] = pump(result, kw)["annulus_laminar_fraction"]
    out["bore_laminar_share"] = float(np.mean(prof["re_bore"] < 2300.0))
    e = balance(result, kw, ex)
    out |= {key: e[key] for key in ("exchange_W", "rock_W", "gain_W", "friction_string_W", "friction_annulus_W",
                                    "nozzle_W", "face_W", "closure_scale_fraction")}
    return out, prof


def run(well):
    rows, profiles = [], []
    solved = {}
    for case in ("A", "B"):
        result, kw, ex = w.solve(well, case)
        if not result["success"]:
            raise RuntimeError(f"{w.label(well)} case {case} did not converge")
        solved[case] = (result, kw, ex)
        tot, prof = totals(result, kw, ex)
        out = w.k.outputs(result)
        rows.append(dict(well=w.label(well), case=case, inlet_C=kw["T_inj"]) | out | tot)
        step = int(round(PROFILE_STEP_M/CAPTURE_STEP_M))
        keep = np.r_[np.arange(0, len(prof["md_m"]), step), len(prof["md_m"])-1]
        keep = np.unique(keep)
        for i in keep:
            profiles.append(dict(well=w.label(well), case=case) | {key: float(v[i]) for key, v in prof.items()})
        solved[case] += (prof,)
    a, b = rows
    drop = a["bhct_C"]-b["bhct_C"]
    att = dict(well=w.label(well), bhct_A_C=a["bhct_C"], bhct_B_C=b["bhct_C"], drop_K=drop,
               laminar_share_A=a["laminar_share"], laminar_share_B=b["laminar_share"])
    prof_a = solved["A"][3]
    for number, kind in RUNS.items():
        ex, breaks, kw = w.problem(well, "B")
        with f.patched(kind, prof_a["md_m"], prof_a[CAPTURED[kind]]):
            result = w.m1.solve_seeded(ex, breaks, **kw)
        ok = bool(result["success"])
        bhct = float(result["Tu"][-1]) if ok else float("nan")
        att[f"run{number}_{kind}_converged"] = ok
        att[f"run{number}_{kind}_bhct_C"] = bhct
        att[f"run{number}_{kind}_share_removed"] = (bhct-b["bhct_C"])/drop if ok else float("nan")
    return rows, profiles, att


def write(path, rows):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=w.MAX_WORKERS)
    args = parser.parse_args()
    if args.workers > w.MAX_WORKERS:
        raise SystemExit(f"at most {w.MAX_WORKERS} model processes")
    totals_rows, profile_rows, attribution = [], [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for rows, profiles, att in pool.map(run, w.ten(), chunksize=1):
            totals_rows += rows
            profile_rows += profiles
            attribution.append(att)
            print(att["well"], f"drop {att['drop_K']:.2f} K", flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    write(args.output/"mechanism-totals.csv", totals_rows)
    write(args.output/"mechanism-profiles.csv.gz", profile_rows)
    write(args.output/"attribution.csv", attribution)


if __name__ == "__main__":
    main()
