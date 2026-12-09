"""Step 5 of entry 16: regime classes, rotation and errors of the FORGE windows.

usage: python forge_classes.py RUNS_DIRECTORY OUTPUT_DIRECTORY

RUNS_DIRECTORY holds the outputs of forge.py (78b-32.csv, 58-32.csv,
56-32.csv, 16a.csv, 16b-s1.csv, 16b-s2.csv). Writes forge-windows.csv (one
row per window and target), forge-classes.csv (count, bias and RMSE by well,
target, class and rotation), forge-differences.csv (laminar minus turbulent
bias) and forge-reproduction.csv (the rerun against the declared
predictions). Of 78B-32 it reads only the part A and return score files,
the v1.9.0 predictions and the thermal inputs and samples.
"""
import argparse
import csv
from datetime import datetime, timedelta
import gzip
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
V = ROOT/"validation"
LAMINAR, TURBULENT = 0.2, 0.8
ROTATING_RPM = 20.0
MIN_COUNT = 5
HALF_WINDOW = timedelta(minutes=15)
MUD_LOG_SPAN_FT = 30.0


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def number(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v if math.isfinite(v) else math.nan


def when(text):
    return datetime.fromisoformat(str(text).replace("T", " ")[:19])


def series(path, time_column, value_column):
    """Times and values of two named columns of a rig record; no other column is kept."""
    opener = gzip.open if str(path).endswith(".gz") else open
    times, values = [], []
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        i, j = header.index(time_column), header.index(value_column)
        for row in reader:
            v = number(row[j])
            if math.isfinite(v):
                times.append(when(row[i]))
                values.append(v)
    order = np.argsort(np.array(times, dtype="datetime64[s]"))
    return np.array(times, dtype="datetime64[s]")[order], np.array(values)[order]


def mean_between(t, v, start, end):
    a, b = np.searchsorted(t, np.datetime64(start, "s")), np.searchsorted(t, np.datetime64(end, "s"), "right")
    return float(np.mean(v[a:b])) if b > a else math.nan


def regime_class(median_blend):
    if not math.isfinite(median_blend):
        return ""
    return "laminar" if median_blend < LAMINAR else ("turbulent" if median_blend > TURBULENT else "transitional")


def targets():
    """(well, sample_id, target) -> (modelled, measured, window bounds)."""
    out = {}
    for name, target in (("part-a-windows.csv", "MWD"), ("part-b-return-windows.csv", "return")):
        for r in read(V/"forge78b-32/scores"/name):
            if r["status"] == "scored":
                out["78b-32", r["sample_id"], target] = (number(r["pred_v1.9.0"]), number(r["measured_C"]))
    for r in read(V/"forge58-32/scores/windows.csv"):
        if r["status"] == "scored":
            out["58-32", r["sample_id"], "return"] = (number(r["primary_v1.9.0"]), number(r["measured_C"]))
    for r in read(V/"forge56-32/scores/windows.csv"):
        if r["status"] == "scored" and r["bha"] in {"6", "7", "8", "9", "10", "11"}:
            out["56-32", r["sample_id"], "return"] = (number(r["v1.8.0"]), number(r["measured_C"]))
    return out


def declared():
    """Declared return (and 78B-32 sensor) predictions for the reproduction check."""
    out = {}
    for r in read(V/"forge78b-32/predictions-v1.9.0/predictions.csv"):
        out["78b-32", r["sample_id"]] = dict(return_C=number(r["v1.9.0_return_C"]), sensor_C=number(r["v1.9.0_sensor_C"]))
    for r in read(V/"forge58-32/predictions-v1.9.0/predictions.csv"):
        out["58-32", r["sample_id"]] = dict(return_C=number(r["primary_v1.9.0_return_C"]))
    for r in read(V/"forge56-32/predictions-v1.8.0/predictions.csv"):
        out["56-32", r["sample_id"]] = dict(return_C=number(r["v1.8.0_return_C"]))
    return out


def rotation():
    """Mean surface rotary speed of every window, rpm."""
    out = {}
    t, v = series(V/"forge78b-32/thermal/inputs/rig_inputs_10s.csv.gz", "time", "rpm")
    for r in read(V/"forge78b-32/thermal/samples/windows.csv"):
        out["78b-32", r["sample_id"]] = mean_between(t, v, when(r["window_start"]), when(r["window_end"]))
    t, v = series(V/"forge58-32/rig_inputs_10s.csv.gz", "time", "rpm")
    for r in read(V/"forge58-32/thermal/samples/conditions.csv"):
        out["58-32", r["sample_id"]] = mean_between(t, v, when(r["sample_start"]), when(r["sample_end"]))
    t, v = series(V/"forge56-32/rig_inputs_10s.csv.gz", "time", "rpm")
    for r in read(V/"forge56-32/predictions-v1.8.0/conditions.csv"):
        if r["sample_start"] and r["sample_end"]:
            out["56-32", r["sample_id"]] = mean_between(t, v, when(r["sample_start"]), when(r["sample_end"]))
    plan = json.loads((V/"forge16b/s2/plan.json").read_text(encoding="utf-8"))
    # 16A has rotary speed only by depth: the mud log's mean over the 30 ft above the bit.
    log = [(number(r["md_ft"]), number(r["rpm"])) for r in read(V/"forge16a/mud_log_by_depth.csv")]
    md = np.array([a for a, b in log if math.isfinite(a) and math.isfinite(b)])
    rpm = np.array([b for a, b in log if math.isfinite(a) and math.isfinite(b)])
    t, v = series(V/"forge16b/pason_selected_1min.csv", "time", "rotary_rpm")
    for s in plan["samples"]:
        if s["well"] == "16A":
            sel = (md > float(s["bit_ft"])-MUD_LOG_SPAN_FT) & (md <= float(s["bit_ft"]))
            value = float(np.mean(rpm[sel])) if sel.any() else math.nan
            for well in ("16a",):
                out[well, s["id"]] = value
        else:
            centre = when(s["time"])
            value = mean_between(t, v, centre-HALF_WINDOW, centre+HALF_WINDOW)
            for well in ("16b-s1", "16b-s2"):
                out[well, s["id"]] = value
    return out


def stats(errors):
    e = np.asarray(errors, float)
    if len(e) < MIN_COUNT:
        return dict(count=len(e))
    return dict(count=len(e), bias_K=float(np.mean(e)), rmse_K=float(np.sqrt(np.mean(e**2))),
                sd_K=float(np.std(e, ddof=1)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    tgt, dec, rot = targets(), declared(), rotation()
    plan = {s["id"]: s for s in json.loads((V/"forge16b/s2/plan.json").read_text(encoding="utf-8"))["samples"]}
    windows, reproduction = [], []
    for well in ("78b-32", "58-32", "56-32", "16a", "16b-s1", "16b-s2"):
        for r in read(args.runs/f"{well}.csv"):
            base = dict(well=well, sample_id=r["sample_id"], bha=r["bha"], status=r["status"],
                        median_blend=number(r.get("median_blend")), laminar_share=number(r.get("laminar_share")),
                        blend_at_bit=number(r.get("blend_at_bit")), rerun_return_C=number(r.get("return_C")),
                        md_bit_m=number(r.get("md_bit_m")), mass_flow_kg_s=number(r.get("mass_flow_kg_s")))
            base["regime_class"] = regime_class(base["median_blend"])
            base["rpm"] = rot.get((well, r["sample_id"]), math.nan)
            base["rotating"] = "" if not math.isfinite(base["rpm"]) else ("rotating" if base["rpm"] > ROTATING_RPM
                                                                          else "not rotating")
            if (well, r["sample_id"]) in dec:
                d = dec[well, r["sample_id"]]
                rec = dict(well=well, sample_id=r["sample_id"], declared_return_C=d["return_C"],
                           rerun_return_C=base["rerun_return_C"])
                rec["difference_K"] = rec["rerun_return_C"]-rec["declared_return_C"]
                if "sensor_C" in d:
                    rec["declared_sensor_C"] = d["sensor_C"]
                    rec["rerun_sensor_C"] = number(r.get("sensor_C"))
                    rec["sensor_difference_K"] = rec["rerun_sensor_C"]-rec["declared_sensor_C"]
                reproduction.append(rec)
            if well in ("16a", "16b-s1", "16b-s2"):
                measured = number(plan[r["sample_id"]]["measured_return_C"])
                windows.append(base | dict(target="return", modelled_C=base["rerun_return_C"], measured_C=measured,
                                           error_source="rerun"))
            else:
                for target in ("MWD", "return"):
                    if (well, r["sample_id"], target) in tgt:
                        modelled, measured = tgt[well, r["sample_id"], target]
                        windows.append(base | dict(target=target, modelled_C=modelled, measured_C=measured,
                                                   error_source="declared"))
    for row in windows:
        row["error_K"] = row["modelled_C"]-row["measured_C"]
    classes, differences = [], []
    groups = sorted({(r["well"], r["target"]) for r in windows})
    for well, target in groups:
        rows = [r for r in windows if r["well"] == well and r["target"] == target and math.isfinite(r["error_K"])
                and r["regime_class"]]
        for cls in ("laminar", "transitional", "turbulent", "all"):
            sel = [r for r in rows if cls == "all" or r["regime_class"] == cls]
            for rot_name in ("all", "rotating", "not rotating"):
                sub = [r for r in sel if rot_name == "all" or r["rotating"] == rot_name]
                classes.append(dict(well=well, target=target, regime_class=cls, rotation=rot_name,
                                    **stats([r["error_K"] for r in sub]),
                                    median_md_bit_m=float(np.median([r["md_bit_m"] for r in sub])) if sub else math.nan,
                                    median_mass_flow_kg_s=float(np.median([r["mass_flow_kg_s"] for r in sub]))
                                    if sub else math.nan))
        lam = stats([r["error_K"] for r in rows if r["regime_class"] == "laminar"])
        tur = stats([r["error_K"] for r in rows if r["regime_class"] == "turbulent"])
        rec = dict(well=well, target=target, laminar_count=lam["count"], turbulent_count=tur["count"])
        if "bias_K" in lam and "bias_K" in tur:
            diff = lam["bias_K"]-tur["bias_K"]
            half = 1.96*math.sqrt(lam["sd_K"]**2/lam["count"]+tur["sd_K"]**2/tur["count"])
            rec |= dict(laminar_minus_turbulent_bias_K=diff, interval_low_K=diff-half, interval_high_K=diff+half,
                        interval_excludes_zero=(diff-half > 0) or (diff+half < 0))
        differences.append(rec)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, rows in (("forge-windows.csv", windows), ("forge-classes.csv", classes),
                       ("forge-differences.csv", differences), ("forge-reproduction.csv", reproduction)):
        with (args.output/name).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
            writer.writeheader()
            for r in rows:
                writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
