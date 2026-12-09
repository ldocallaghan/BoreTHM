"""Entry 17: reproduction check, errors by set, target, class and rotation, and the decision rule.

usage: python rotation_tables.py RUNS_DIRECTORY OUTPUT_DIRECTORY

RUNS_DIRECTORY holds the outputs of rotation_runs.py (16a.csv, 16b-s1.csv,
16b-s2.csv, 58-32.csv, 56-32.csv, 78b-32.csv). Writes:

- reproduction.csv: the run with the option off against the declared
  predictions (78B-32, 58-32, 56-32) and against entry 16's rerun (16A, 16B);
- windows.csv: one row per window, target and configuration;
- errors.csv: count, bias, RMSE and bootstrap intervals by set, target,
  group, class, rotation and configuration;
- decision.csv: the decision rule of protocol.md for each candidate.

Of 78B-32 it reads only the part A score file, the v1.9.0 predictions and
the thermal samples. Of the 16B Sanvean archive it reads only run 17.
"""
import argparse
import csv
from datetime import datetime, timedelta
import gzip
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V = ROOT/"validation"
E16 = V/"model-development/entry-16/forge-runs"
LAMINAR, TURBULENT = 0.2, 0.8
ROTATING_RPM = 20.0
MIN_COUNT = 5
RESAMPLES = 2000
SEED = 17
IMPROVE_K = 1.0
WORSE_K = 0.3
DECISION_EOW = {11, 12, 13, 15, 16, 17}
UNRESOLVED_EOW = {3, 4}
RUN17_SHIFT = timedelta(seconds=7)      # Pason minus Sanvean, clock-alignment.csv
HALF = timedelta(minutes=15)


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def number(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v if math.isfinite(v) else math.nan


def regime_class(median):
    if not math.isfinite(median):
        return ""
    return "laminar" if median < LAMINAR else ("turbulent" if median > TURBULENT else "transitional")


def run17_sanvean(samples):
    """Mean bit-sensor and Black Box temperatures over each run 17 window, on the Pason clock."""
    path = V/"forge16b/sanvean/bha-17-inputs.csv.gz"
    rows = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            rows.append((datetime.fromisoformat(r["time"])+RUN17_SHIFT, number(r["flow_gpm"]),
                         number(r["hole_depth_ft"]), number(r["bit_depth_ft"]),
                         number(r["sanvean_C"]), number(r["bb_mean_C"])))
    out = {}
    for s in samples:
        centre = datetime.fromisoformat(s["time"])
        sel = [r for r in rows if centre-HALF <= r[0] < centre+HALF and 300.0 < r[1] <= 2000.0
               and abs(r[2]-r[3]) <= 5.0]
        bit = [r[4] for r in sel if math.isfinite(r[4])]
        box = [r[5] for r in sel if math.isfinite(r[5])]
        out[s["id"]] = dict(bit=(float(np.mean(bit)) if bit else math.nan, len(bit)),
                            box=(float(np.mean(box)) if box else math.nan, len(box)))
    return out


def targets():
    """{(set, sample_id): [(target, group, measured, model column), ...]}."""
    out = {}
    plan = json.loads((V/"forge16b/s2/plan.json").read_text(encoding="utf-8"))["samples"]
    b17 = [s for s in plan if s["well"] == "16B" and str(s["run"]) == "17"]
    sv = run17_sanvean(b17)
    for s in plan:
        if s["well"] == "16A" and s.get("source") == "Sanvean on-bottom":
            out["16a", s["id"]] = [("bit box", "decision", number(s["measured_bit_box_C"]), "bore_0ft_C")]
        elif s["well"] == "16B":
            eow = int(s["eow_bha"])
            offset = s.get("sensor_offset_ft") or "84"
            group = "decision" if eow in DECISION_EOW else ("unresolved" if eow in UNRESOLVED_EOW else "supplementary")
            items = [("EYE", group, number(s["measured_MWD_C"]), f"bore_{int(float(offset))}ft_C")]
            if eow == 17:
                items += [("Sanvean bit", "decision", sv[s["id"]]["bit"][0], "bore_0ft_C"),
                          ("Sanvean Black Box", "decision", sv[s["id"]]["box"][0], "bore_111ft_C")]
            for name in ("16b-s1", "16b-s2"):
                out[name, s["id"]] = items
    for r in read(V/"forge58-32/scores/windows.csv"):
        if r["status"] == "scored":
            out["58-32", r["sample_id"]] = [("return", "decision", number(r["measured_C"]), "return_C")]
    for r in read(V/"forge56-32/scores/windows.csv"):
        if r["status"] == "scored" and r["bha"] in {"6", "7", "8", "9", "10", "11"}:
            out["56-32", r["sample_id"]] = [("return", "decision", number(r["measured_C"]), "return_C")]
    for r in read(V/"forge78b-32/scores/part-a-windows.csv"):
        if r["status"] == "scored":
            out["78b-32", r["sample_id"]] = [("MWD", "post-hoc", number(r["measured_C"]), "sensor_C")]
    return out


def reproduction(runs):
    declared = {}
    for r in read(V/"forge78b-32/predictions-v1.9.0/predictions.csv"):
        declared["78b-32", r["sample_id"]] = (number(r["v1.9.0_sensor_C"]), "sensor_C")
    for r in read(V/"forge58-32/predictions-v1.9.0/predictions.csv"):
        declared["58-32", r["sample_id"]] = (number(r["primary_v1.9.0_return_C"]), "return_C")
    for r in read(V/"forge56-32/predictions-v1.8.0/predictions.csv"):
        declared["56-32", r["sample_id"]] = (number(r["v1.8.0_return_C"]), "return_C")
    for name in ("16a", "16b-s1", "16b-s2"):
        for r in read(E16/f"{name}.csv"):
            declared[name, r["sample_id"]] = (number(r["return_C"]), "return_C")
    rows = []
    for (name, sid), rec in runs.items():
        off = rec.get("off")
        if off is None or (name, sid) not in declared:
            continue
        value, column = declared[name, sid]
        rows.append(dict(set=name, sample_id=sid, quantity=column, reference_C=value,
                         rerun_C=number(off.get(column)), difference_K=number(off.get(column))-value,
                         reference="entry 16 rerun" if name.startswith("16") else "declared prediction"))
    return rows


def stats(errors, windows, rng):
    """Count, bias, RMSE and bootstrap intervals of the RMSE; all pairs of one window are resampled together."""
    e = np.asarray(errors, float)
    ids = sorted(set(windows))
    out = dict(count=len(ids), pairs=len(e))
    if out["count"] < MIN_COUNT:
        return out
    out |= dict(bias_K=float(np.mean(e)), rmse_K=float(np.sqrt(np.mean(e**2))))
    position = {w: i for i, w in enumerate(ids)}
    where = np.array([position[w] for w in windows])
    squares = np.bincount(where, weights=e**2, minlength=len(ids))
    pairs = np.bincount(where, minlength=len(ids)).astype(float)
    pick = rng.integers(0, len(ids), (RESAMPLES, len(ids)))
    boot = np.sqrt(squares[pick].sum(axis=1)/pairs[pick].sum(axis=1))
    q = np.percentile(boot, [2.5, 16, 84, 97.5])
    out |= dict(rmse_68_low_K=q[1], rmse_68_high_K=q[2], rmse_95_low_K=q[0], rmse_95_high_K=q[3])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    runs, configs = {}, []
    for name in ("16a", "16b-s1", "16b-s2", "58-32", "56-32", "78b-32"):
        for r in read(args.runs/f"{name}.csv"):
            runs.setdefault((name, r["sample_id"]), {})[r["config"]] = r
            if r["config"] not in configs:
                configs.append(r["config"])
    tg = targets()
    windows = []
    for (name, sid), rec in runs.items():
        off = rec.get("off", {})
        cls = regime_class(number(off.get("median_blend")))
        rpm = number(off.get("rotary_rpm"))
        rotating = "" if not math.isfinite(rpm) else ("rotating" if rpm > ROTATING_RPM else "not rotating")
        for target, group, measured, column in tg.get((name, sid), []):
            for config in configs:
                row = rec.get(config)
                if row is None:
                    continue
                if row.get("status") == "no rotation":
                    row = off
                modelled = number(row.get(column))
                windows.append(dict(set=name, sample_id=sid, bha=off.get("bha", ""), target=target, group=group,
                                    regime_class=cls, rotating=rotating, rotary_rpm=rpm,
                                    motor_rpm=number(off.get("motor_rpm")), median_blend=number(off.get("median_blend")),
                                    config=config, measured_C=measured, modelled_C=modelled,
                                    error_K=modelled-measured))
    rng = np.random.default_rng(SEED)
    errors = []
    keys = sorted({(w["set"], w["target"], w["group"]) for w in windows})
    for name, target, group in keys:
        for cls in ("laminar", "transitional", "turbulent", "all"):
            for rot in ("rotating", "not rotating", "all"):
                for config in configs:
                    sel = [w for w in windows if (w["set"], w["target"], w["group"], w["config"]) == (name, target, group, config)
                           and (cls == "all" or w["regime_class"] == cls) and (rot == "all" or w["rotating"] == rot)
                           and math.isfinite(w["error_K"])]
                    rec = dict(set=name, target=target, group=group, regime_class=cls, rotation=rot, config=config)
                    rec |= stats([w["error_K"] for w in sel], [w["sample_id"] for w in sel], rng)
                    errors.append(rec)
    decision = []
    for config in configs:
        if config == "off":
            continue
        sets = {}
        for c in ("off", config):
            sel = [w for w in windows if w["config"] == c and w["group"] == "decision" and w["regime_class"] == "laminar"
                   and w["rotating"] == "rotating" and w["set"] in ("16a", "16b-s1") and math.isfinite(w["error_K"])]
            sets[c] = stats([w["error_K"] for w in sel], [w["sample_id"] for w in sel], np.random.default_rng(SEED))
        off, cand = sets["off"], sets[config]
        rec = dict(config=config, decision_windows=off.get("count"), decision_pairs=off.get("pairs"),
                   off_rmse_K=off.get("rmse_K"), candidate_rmse_K=cand.get("rmse_K"),
                   off_68=f"{off.get('rmse_68_low_K', math.nan):.3f} to {off.get('rmse_68_high_K', math.nan):.3f}",
                   candidate_68=f"{cand.get('rmse_68_low_K', math.nan):.3f} to {cand.get('rmse_68_high_K', math.nan):.3f}")
        if "rmse_K" in off and "rmse_K" in cand:
            rec["improvement_K"] = off["rmse_K"]-cand["rmse_K"]
            rec["intervals_separate"] = cand["rmse_68_high_K"] < off["rmse_68_low_K"]
        worse = []
        for e in errors:
            if e["config"] != config or e["group"] != "decision" or e["set"] == "78b-32" or "rmse_K" not in e:
                continue
            base = next(x for x in errors if x["config"] == "off" and
                        (x["set"], x["target"], x["group"], x["regime_class"], x["rotation"]) ==
                        (e["set"], e["target"], e["group"], e["regime_class"], e["rotation"]))
            if e["rmse_K"]-base["rmse_K"] > WORSE_K:
                worse.append(f"{e['set']} {e['target']} {e['regime_class']} {e['rotation']} "
                             f"+{e['rmse_K']-base['rmse_K']:.2f} K")
        rec["groups_worse_by_more_than_0_3_K"] = "; ".join(worse) if worse else "none"
        rec["improves"] = bool(rec.get("improvement_K", 0) >= IMPROVE_K and rec.get("intervals_separate") and not worse)
        decision.append(rec)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, rows in (("reproduction.csv", reproduction(runs)), ("windows.csv", windows), ("errors.csv", errors),
                       ("decision.csv", decision)):
        with (args.output/name).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
            writer.writeheader()
            for r in rows:
                writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
