"""Build the committed tables from the raw case runs.

usage: python build_tables.py RUNS

RUNS is the directory of the files written by run_forge.py (78b-32-*.csv, 58-32-*.csv)
and run_synthetic.py (synthetic.csv). Writes, under this directory:
<well>/cases.csv, <well>/by-assembly.csv, error.csv, reproduction.csv and
synthetic/cases.csv. Reads the declared predictions and scores from the
repository; of 78B-32 it reads the return, EYE and part A score files and the
thermal samples.
"""
import csv
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
WELLS = ("78b-32", "58-32")
CASE_ORDER = ("A", "B", "C", "D", "D_thin", "D_thick")
POSITIONS = ("return", "bit", "bhct", "sensor")
TOL_K = 5.0
NOV_B_C, NOV_D_C = 186.0, 159.0


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(dict.fromkeys(f for r in rows for f in r))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return np.nan


def fmt(value, places=4):
    if isinstance(value, str):
        return value
    return "" if value is None or not np.isfinite(value) else f"{value:.{places}f}"


def raw(runs, well):
    rows = [r for p in sorted(runs.glob(f"{well}-*.csv")) if not p.stem.endswith("trial") for r in read(p)]
    by_key = {}
    for r in rows:
        by_key[(r["sample_id"], r["case"])] = r
    return by_key


def flags_78b():
    samples = {r["sample_id"]: r for r in read(ROOT/"validation/forge78b-32/thermal/samples/windows.csv")}
    scores = ROOT/"validation/forge78b-32/scores"
    scored = {name: {r["sample_id"] for r in read(scores/f"part-b-{name}-windows.csv") if r["status"] == "scored"}
              for name in ("return", "eye")}
    out = {}
    for sid, s in samples.items():
        out[sid] = dict(part_a=s["part_a"], part_b_eye=s["part_b_eye"], part_b_return=s["part_b_return"],
                        scored_return=str(sid in scored["return"]), scored_eye=str(sid in scored["eye"]))
    return out


def declared(well):
    path = ROOT/f"validation/forge{well}/predictions-v1.9.0/predictions.csv"
    rows = {r["sample_id"]: r for r in read(path)}
    prefix = "v1.9.0" if well == "78b-32" else "primary_v1.9.0"
    keys = ("return", "bit", "sensor") if well == "78b-32" else ("return", "bit")
    return {sid: {k: num(r.get(f"{prefix}_{k}_C")) for k in keys} for sid, r in rows.items()
            if r.get(f"{prefix}_status") == "converged"}


def cases_table(well, runs):
    data = raw(runs, well)
    flags = flags_78b() if well == "78b-32" else {}
    declared_ids = declared(well)
    if well == "58-32":
        scored = {r["sample_id"] for r in read(ROOT/"validation/forge58-32/scores/windows.csv") if r["status"] == "scored"}
        flags = {sid: dict(scored_return=str(sid in scored)) for sid in declared_ids}
        bha1 = {r["sample_id"] for r in read(ROOT/"validation/forge58-32/predictions-v1.9.0/predictions.csv")
                if r.get("components_as_drill_pipe") == "no component table"}
    ids = sorted(declared_ids)
    positions = POSITIONS if well == "78b-32" else POSITIONS[:3]
    out = []
    for sid in ids:
        base = data.get((sid, "A"), {})
        for case in CASE_ORDER:
            r = data.get((sid, case))
            if r is None:
                continue
            row = dict(sample_id=sid, time=r["time"], bha=r["bha"], case=case, **flags.get(sid, {}))
            if well == "58-32":
                row["no_component_table"] = str(sid in bha1)
            row |= dict(recorded_inlet_C=fmt(num(r["recorded_inlet_C"])), inlet_C=fmt(num(r["inlet_C"])),
                        drill_pipe=r.get("drill_pipe", ""), coating_mm=r["coating_mm"], coated_m=fmt(num(r.get("coated_m")), 2),
                        mass_flow_kg_s=fmt(num(r.get("mass_flow_kg_s"))), status=r["status"])
            for p in positions:
                row[f"{p}_C"] = fmt(num(r.get(f"{p}_C")))
            for p in positions:
                row[f"change_{p}_K"] = fmt(num(r.get(f"{p}_C"))-num(base.get(f"{p}_C")))
            out.append(row)
    write(HERE/well/"cases.csv", out)
    return out


def stats(values):
    v = np.array([x for x in values if np.isfinite(x)])
    if not len(v):
        return dict(n=0, median="", min="", max="")
    return dict(n=len(v), median=fmt(float(np.median(v)), 2), min=fmt(float(v.min()), 2), max=fmt(float(v.max()), 2))


def by_assembly(well, rows):
    positions = POSITIONS if well == "78b-32" else POSITIONS[:3]
    out = []
    groups = sorted({r["bha"] for r in rows}, key=lambda b: int(b))
    for case in CASE_ORDER[1:]:
        for bha in ["all", *groups]:
            sub = [r for r in rows if r["case"] == case and (bha == "all" or r["bha"] == bha)]
            if not sub:
                continue
            rec = dict(case=case, bha=bha, windows=len(sub), converged=sum(r["status"] == "converged" for r in sub))
            for p in positions:
                s = stats([num(r[f"change_{p}_K"]) for r in sub])
                rec |= {f"{p}_median_K": s["median"], f"{p}_min_K": s["min"], f"{p}_max_K": s["max"]}
            out.append(rec)
    write(HERE/well/"by-assembly.csv", out)
    return out


def error_table(tables):
    """Median change on the scored windows beside the declared RMSE and bias of v1.9.0 on the same windows."""
    specs = [
        ("78b-32", "return", "validation/forge78b-32/scores/part-b-return-windows.csv", "pred_v1.9.0",
         ("return", "scored at this position"), ("bit", "nearest scored position, inferred"), ("bhct", "nearest scored position, inferred")),
        ("78b-32", "MWD Temp sensor (part A)", "validation/forge78b-32/scores/part-a-windows.csv", "pred_v1.9.0",
         ("sensor", "scored at this position"), ("bit", "nearest scored position, inferred"), ("bhct", "nearest scored position, inferred")),
        ("78b-32", "EYE sensor", "validation/forge78b-32/scores/part-b-eye-windows.csv", "pred_v1.9.0",
         ("sensor", "scored at this position"), ("bit", "nearest scored position, inferred"), ("bhct", "nearest scored position, inferred")),
        ("58-32", "return", "validation/forge58-32/scores/windows.csv", "primary_v1.9.0",
         ("return", "scored at this position"), ("bit", "nearest scored position, inferred"), ("bhct", "nearest scored position, inferred")),
    ]
    out = []
    for well, target, path, column, *positions in specs:
        scored = [r for r in read(ROOT/path) if r["status"] == "scored"]
        rows = tables[well]
        for bha in ["all", *sorted({r["bha"] for r in scored}, key=int)]:
            sub = [r for r in scored if bha == "all" or r["bha"] == bha]
            ids = {r["sample_id"] for r in sub}
            err = np.array([num(r[column])-num(r["measured_C"]) for r in sub])
            err = err[np.isfinite(err)]
            rmse, bias = float(np.sqrt(np.mean(err**2))), float(np.mean(err))
            for case in CASE_ORDER[1:]:
                for p, basis in positions:
                    s = stats([num(r[f"change_{p}_K"]) for r in rows if r["case"] == case and r["sample_id"] in ids])
                    smaller = "" if s["n"] == 0 else str(abs(num(s["median"])) < rmse)
                    out.append(dict(well=well, scored_target=target, bha=bha, scored_windows=len(err),
                                    rmse_K=fmt(rmse, 2), bias_K=fmt(bias, 2), case=case, position=p,
                                    error_position=basis, windows=s["n"], median_change_K=s["median"],
                                    min_change_K=s["min"], max_change_K=s["max"],
                                    abs_median_below_rmse=smaller))
    write(HERE/"error.csv", out)


def reproduction(runs, wells):
    """Case A against the declared values, from the unrounded runs."""
    out = []
    for well in wells:
        ref = declared(well)
        rows = [r for (sid, case), r in raw(runs, well).items() if case == "A"]
        for key in next(iter(ref.values())):
            diffs, unmatched = [], 0
            for r in rows:
                ours, theirs = num(r.get(f"{key}_C")), ref.get(r["sample_id"], {}).get(key, np.nan)
                if np.isfinite(ours) != np.isfinite(theirs):
                    unmatched += 1
                elif np.isfinite(ours):
                    diffs.append(abs(ours-theirs))
            out.append(dict(well=well, quantity=key, case_a_windows=len(rows), declared_windows=len(ref),
                            values_compared=len(diffs), present_in_one_only=unmatched,
                            max_abs_difference_K=f"{max(diffs):.3g}"))
    write(HERE/"reproduction.csv", out)
    return out


def synthetic(runs):
    rows = read(runs/"synthetic.csv")
    key = lambda r: (r["tvd_m"], r["lateral_m"], r["flow_m3_min"], r["rop_m_h"], r["fluid"])
    base = {key(r): r for r in rows if r["case"] == "A"}
    out = []
    for r in rows:
        a = base.get(key(r), {})
        rec = dict(tvd_km=fmt(num(r["tvd_m"])/1e3, 1), lateral_km=fmt(num(r["lateral_m"])/1e3, 1),
                   flow_m3_min=r["flow_m3_min"], rop_m_h=fmt(num(r["rop_m_h"]), 1), fluid=r["fluid"], case=r["case"],
                   inlet_C=fmt(num(r["inlet_C"]), 1), coating_mm=r["coating_mm"], md_td_m=fmt(num(r.get("md_td_m")), 1),
                   coated_m=fmt(num(r.get("coated_m")), 1), mass_flow_kg_s=fmt(num(r.get("mass_flow_kg_s"))),
                   status=r["status"])
        for p in POSITIONS[:3]:
            rec[f"{p}_C"] = fmt(num(r.get(f"{p}_C")), 2)
        for p in POSITIONS[:3]:
            rec[f"change_{p}_K"] = fmt(num(r.get(f"{p}_C"))-num(a.get(f"{p}_C")), 2)
        bhct = num(r.get("bhct_C"))
        target = NOV_B_C if r["case"] == "B" else NOV_D_C if r["case"] == "D" else np.nan
        rec["within_5K_of_nov"] = "" if not np.isfinite(target) else str(bool(abs(bhct-target) <= TOL_K))
        out.append(rec)
    write(HERE/"synthetic"/"cases.csv", out)
    return out


def main():
    runs = Path(sys.argv[1])
    tables = {}
    for well in WELLS:
        if any(runs.glob(f"{well}-*.csv")):
            tables[well] = cases_table(well, runs)
            by_assembly(well, tables[well])
    for row in reproduction(runs, tables):
        print(row)
    if all(w in tables for w in WELLS) and any(r["case"] != "A" for r in tables["58-32"]):
        error_table(tables)
    if (runs/"synthetic.csv").exists():
        synthetic(runs)


if __name__ == "__main__":
    main()
