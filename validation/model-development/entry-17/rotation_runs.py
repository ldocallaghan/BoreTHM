"""Entry 17: the declared test windows with the rotation option off and with each candidate.

usage: python rotation_runs.py SET OUTPUT.csv [--tree TREE] [--workers N] [--limit N]

SET is 16a, 16b-s1, 16b-s2, 58-32, 56-32 or 78b-32. Each window takes the
inputs and model call of its well's declared set-up through entry 16's
adapters (`entry-16/forge.py`); only `annulus_rotation` and `rotary_rpm`
are added. TREE is the forecast commit's checkout for 78b-32 (13aa9b7) and
58-32 (a2cb31b). Reads no target, score or pressure file of 78B-32.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/"validation/model-development/entry-16"))

import forge as f16  # noqa: E402  entry 16's per-well set-up
import films  # noqa: E402

from borethm import annulus_rotation, model1_coupled as m1  # noqa: E402

import speeds  # noqa: E402

FT = 0.3048
POSITIONS_FT = (0, 22, 84, 111)
CONFIGS = ("off",)+tuple(annulus_rotation.CANDIDATES)
ADAPTERS = {"16a": "16a", "16b-s1": "16b-s1", "16b-s2": "16b-s2", "58-32": "58-32", "56-32": "56-32",
            "78b-32": "78b-32"}
SET = ADAPTER = SPEEDS = None


def windows(name, tree):
    if name == "16a":
        return [w for w in f16.Scoreboard.windows("16a", tree) if w.get("source") == "Sanvean on-bottom"]
    if name.startswith("16b"):
        return f16.Scoreboard.windows(name, tree)
    if name == "78b-32":
        ids = {r["sample_id"] for r in f16.read(ROOT/"validation/forge78b-32/scores/part-a-windows.csv")
               if r["status"] == "scored"}
        rf = f16.import_module("run_forge")
        return [r for r in rf.windows("78b-32", tree) if r["sample_id"] in ids]
    return f16.ADAPTERS[name].windows(name, tree)


def initialize(name, tree):
    global SET, ADAPTER, SPEEDS
    SET = name
    ADAPTER = f16.ADAPTERS[name](name, tree)
    SPEEDS = speeds.speeds()


def outputs(result, kw, points):
    out = dict(return_C=float(result["T_return_surface"]))
    L = kw["geometry"].md_bit
    for ft in POSITIONS_FT:
        z = max(L-ft*FT, 0.0)
        out[f"bore_{ft}ft_C"] = float(result["sol"].sol(z)[0])
    for name, z in (points or {}).items():
        out[f"{name}_C"] = float(np.interp(z, result["z"], result["Td"]))
    return out


def run(row):
    sid = row["sample_id"]
    rpm, motor = SPEEDS.get((SET, sid), (math.nan, math.nan))
    base = dict(set=SET, sample_id=sid, bha=row.get("bha", ""), rotary_rpm=rpm, motor_rpm=motor)
    rows = []
    try:
        exposure, breaks, kw, points = ADAPTER.problem(row)
    except (ValueError, KeyError, IndexError, RuntimeError, ArithmeticError) as error:
        return [base | dict(config="off", status=f"exception: {error}")]
    for config in CONFIGS:
        rec = base | dict(config=config)
        options = dict(kw)
        if config != "off":
            if not (math.isfinite(rpm) and rpm > 0):
                rec["status"] = "no rotation"
                rows.append(rec)
                continue
            options |= dict(annulus_rotation=config, rotary_rpm=float(rpm))
        try:
            result = m1.solve_seeded(exposure, breaks, **options)
        except (ValueError, KeyError, IndexError, RuntimeError, ArithmeticError, np.linalg.LinAlgError) as error:
            rec["status"] = f"exception: {error}"
            rows.append(rec)
            continue
        rec["status"] = "converged" if result["success"] else "solver failed"
        if result["success"]:
            rec |= outputs(result, kw, points)
            if config == "off":
                z = films.grid(kw["geometry"].md_bit, 1.0)
                tu = result["sol"].sol(z)[1]
                fluid = films.fluids.with_default_rheology(films.solve_fluid(result, kw.get("fluid")))
                st = films.regime(z, tu, kw["m_dot"], kw["geometry"], fluid, kw.get("P_surface", m1.P_SURF))
                rec |= films.shares(dict(blend=st["blend"]))
                rec["md_bit_m"] = float(kw["geometry"].md_bit)
                rec["mass_flow_kg_s"] = float(kw["m_dot"])
        rows.append(rec)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("set", choices=ADAPTERS)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tree", type=Path, default=ROOT)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.workers > 4:
        raise SystemExit("at most 4 model processes")
    tree = args.tree.resolve()
    todo = windows(args.set, tree)
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} windows, configurations {CONFIGS}", flush=True)
    out = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=initialize, initargs=(args.set, tree)) as pool:
        for i, rows in enumerate(pool.map(run, todo, chunksize=1), 1):
            out += rows
            if i % 50 == 0:
                print(f"{i}/{len(todo)}", flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(dict.fromkeys(k for r in out for k in r)), lineterminator="\n")
        writer.writeheader()
        for r in out:
            writer.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
