"""Rotary speed of each test window of entry 17, from committed rig records.

| Well | Record | Window |
|---|---|---|
| 78B-32 | `rpm` of `forge78b-32/thermal/inputs/rig_inputs_10s.csv.gz` | `window_start` to `window_end` |
| 58-32 | `rpm` of `forge58-32/rig_inputs_10s.csv.gz` | `sample_start` to `sample_end` |
| 56-32 | `rpm` of `forge56-32/rig_inputs_10s.csv.gz` | `sample_start` to `sample_end` |
| 16A | `rpm` of `forge16a/mud_log_by_depth.csv` | mean over the 30 ft above the bit |
| 16B | `rotary_rpm` and `motor_rpm` of `forge16b/pason_selected_1min.csv` | 15 minutes either side of the window centre |

Only the time column and the speed columns of each record are kept.
"""
import csv
from datetime import datetime, timedelta
import gzip
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
V = ROOT/"validation"
HALF_WINDOW = timedelta(minutes=15)
MUD_LOG_SPAN_FT = 30.0
ROTATING_RPM = 20.0


def number(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v if math.isfinite(v) else math.nan


def when(text):
    return datetime.fromisoformat(str(text).replace("T", " ")[:19])


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def series(path, time_column, value_column):
    opener = gzip.open if str(path).endswith(".gz") else open
    times, values = [], []
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        i, j = header.index(time_column), header.index(value_column)
        for row in reader:
            v = number(row[j])
            if math.isfinite(v):
                times.append(np.datetime64(when(row[i]), "s"))
                values.append(v)
    t = np.array(times, dtype="datetime64[s]")
    order = np.argsort(t)
    return t[order], np.array(values)[order]


def mean_between(t, v, start, end):
    a, b = np.searchsorted(t, np.datetime64(start, "s")), np.searchsorted(t, np.datetime64(end, "s"), "right")
    return float(np.mean(v[a:b])) if b > a else math.nan


def speeds():
    """{(set, sample_id): (rotary rpm, motor rpm or nan)} for every test window."""
    out = {}
    t, v = series(V/"forge78b-32/thermal/inputs/rig_inputs_10s.csv.gz", "time", "rpm")
    for r in read(V/"forge78b-32/thermal/samples/windows.csv"):
        out["78b-32", r["sample_id"]] = (mean_between(t, v, when(r["window_start"]), when(r["window_end"])), math.nan)
    t, v = series(V/"forge58-32/rig_inputs_10s.csv.gz", "time", "rpm")
    for r in read(V/"forge58-32/thermal/samples/conditions.csv"):
        out["58-32", r["sample_id"]] = (mean_between(t, v, when(r["sample_start"]), when(r["sample_end"])), math.nan)
    t, v = series(V/"forge56-32/rig_inputs_10s.csv.gz", "time", "rpm")
    for r in read(V/"forge56-32/predictions-v1.8.0/conditions.csv"):
        if r["sample_start"] and r["sample_end"]:
            out["56-32", r["sample_id"]] = (mean_between(t, v, when(r["sample_start"]), when(r["sample_end"])), math.nan)
    plan = json.loads((V/"forge16b/s2/plan.json").read_text(encoding="utf-8"))
    log = [(number(r["md_ft"]), number(r["rpm"])) for r in read(V/"forge16a/mud_log_by_depth.csv")]
    md = np.array([a for a, b in log if math.isfinite(a) and math.isfinite(b)])
    rpm = np.array([b for a, b in log if math.isfinite(a) and math.isfinite(b)])
    tr, vr = series(V/"forge16b/pason_selected_1min.csv", "time", "rotary_rpm")
    tm, vm = series(V/"forge16b/pason_selected_1min.csv", "time", "motor_rpm")
    for s in plan["samples"]:
        if s["well"] == "16A":
            sel = (md > float(s["bit_ft"])-MUD_LOG_SPAN_FT) & (md <= float(s["bit_ft"]))
            out["16a", s["id"]] = (float(np.mean(rpm[sel])) if sel.any() else math.nan, math.nan)
        else:
            centre = when(s["time"])
            value = (mean_between(tr, vr, centre-HALF_WINDOW, centre+HALF_WINDOW),
                     mean_between(tm, vm, centre-HALF_WINDOW, centre+HALF_WINDOW))
            out["16b-s1", s["id"]] = out["16b-s2", s["id"]] = value
    return out
