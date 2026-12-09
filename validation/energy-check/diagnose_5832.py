"""Diagnostics D1 to D7 of declaration.md on the flagged 58-32 windows.

usage: diagnose_5832.py ARCHIVE SCRATCH

ARCHIVE is GDR 1006's 1006.zip, read in place; its SHA-256 is checked against
the 58-32 thermal protocol. The Pason files for 1 to 8 August 2017 are read
from Pason_Logs.zip by heading. Their heading is split over 36 cells; the
script joins it and requires the 18 names in NAMES. Flow Out is not read.
Temperatures are read as Fahrenheit, as in the forecast, and kept between 0
and 120 C. The 10-second means go to SCRATCH/58-32-pason-10s-aug1-8.csv,
outside the repository.

Writes, under forge58-32/:

  surface_10min.csv     10-minute means of the channels, all rows and pumping
                        rows (Flow In above 300 US gal/min)
  window_diagnostics.csv every declared window from 1 to 8 August, and the
                        flagged window of 15 August, with the declared terms
                        and D1, D3, D4 and D7
  same_day.csv          D2: flagged and unflagged medians by assembly and day
  hour_of_day.csv       D5: median inlet, return and difference by hour
  pit_events.csv        D4: changes of Pit Total above 10 bbl within 30 min
"""
import argparse
from datetime import datetime
import hashlib
import io
import math
from pathlib import Path
import sys
import zipfile
import csv

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import energy_rule as rule  # noqa: E402

SHA256 = "43615d79d000104ae698de23dd5aee6a981bcaa9b9a72548690556eef5fb6caa"
DAYS = [f"Pason_Logs/8-0{d}-17.csv" for d in range(1, 9)]
NAMES = ["Date", "Time", "Depth", "Block Ht", "Bit Depth", "ROP (1 ft)", "ROP (1 min)", "Hookload", "Pump Press",
         "Surface Torq", "Rotary Speed", "Pump 1 SPM", "Pump 2 SPM", "Pit Total", "Flow In", "Flow Out",
         "Temp In", "Temp Out"]
KEEP = {"Depth": "hole_ft", "Bit Depth": "bit_ft", "Pump Press": "spp_psi", "Surface Torq": "surface_torq",
        "Rotary Speed": "rotary_speed", "Pit Total": "pit_total", "Flow In": "flow_in_gpm",
        "Temp In": "inlet_C", "Temp Out": "return_C"}
HOURS = np.timedelta64(3, "h")
PUMPING = 300.
# Drilled diameters for the lag volume (bottom ft, diameter in) and the pipe.
HOLE = ((338., 17.5), (2172., 12.25), (math.inf, 8.75))
BORE_IN, PIPE_OD_IN = 3.340, 4.000


def heading(cells):
    words = [c.strip() for c in cells if c.strip()]
    joined, i = [], 0
    for name in NAMES:
        n = len(name.split())
        if " ".join(words[i:i+n]) != name:
            raise SystemExit(f"unexpected heading at {name!r}")
        joined.append(name)
        i += n
    return joined


def read_pason(archive):
    out = {k: [] for k in ("time", *KEEP.values())}
    with zipfile.ZipFile(archive) as top, zipfile.ZipFile(top.open("Pason_Logs.zip")) as z:
        for name in DAYS:
            names = None
            for row in csv.reader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig", newline="")):
                if names is None:
                    if row and row[0].strip() == "Date":
                        names = heading(row)
                        index = {KEEP[n]: names.index(n) for n in KEEP}
                    continue
                if len(row) > 18 and not any(s.strip() for s in row[18:]):
                    row = row[:18]
                if len(row) != 18:
                    continue
                try:
                    stamp = datetime.strptime(row[0].strip()+" "+row[1].strip(), "%m/%d/%Y %H:%M:%S")
                except ValueError:
                    continue
                out["time"].append(np.datetime64(stamp, "s"))
                for key, i in index.items():
                    try:
                        value = float(row[i])
                    except ValueError:
                        value = math.nan
                    if key in ("inlet_C", "return_C"):
                        value = (value-32)/1.8
                        value = value if 0 < value <= 120 else math.nan
                    out[key].append(value)
    return {k: np.array(v) for k, v in out.items()}


def bins(data, seconds):
    t = data["time"].astype("datetime64[s]").astype(np.int64)//seconds*seconds
    keys, inverse = np.unique(t, return_inverse=True)
    out = {"time": keys.astype("datetime64[s]")}
    for key in KEEP.values():
        v = data[key]
        ok = np.isfinite(v)
        total = np.bincount(inverse, np.where(ok, v, 0.), len(keys))
        count = np.bincount(inverse, ok.astype(float), len(keys))
        with np.errstate(invalid="ignore", divide="ignore"):
            out[key] = total/count
    return out


def corr(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 4 or np.std(a[ok]) == 0 or np.std(b[ok]) == 0:
        return math.nan
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def volume_m3(depth_ft):
    """String bore plus annulus volume to the bit, from the drilled diameters."""
    total, top = 0., 0.
    for bottom, d in HOLE:
        length = (min(bottom, depth_ft)-top)*rule.FT
        if length > 0:
            total += math.pi/4*(((d*rule.INCH)**2-(PIPE_OD_IN*rule.INCH)**2)+(BORE_IN*rule.INCH)**2)*length
        top = bottom
    return total


def window_rows(ten_s, ten_min, declared):
    out = []
    pumping_10min = ten_min["flow_in_gpm"] > PUMPING
    for w in declared:
        row = dict(w)
        t = np.datetime64(w["time"].replace(" ", "T"))
        if not (ten_s["time"][0] <= t <= ten_s["time"][-1]):
            out.append(row | dict(surface_record="outside 1 to 8 August"))
            continue
        near = (ten_min["time"] >= t-HOURS) & (ten_min["time"] < t+HOURS) & pumping_10min
        inlet, ret, pit = ten_min["inlet_C"][near], ten_min["return_C"][near], ten_min["pit_total"][near]
        row.update(surface_record="Pason 1 to 8 August", d3_bins_10min=int(near.sum()),
                   d3_return_minus_inlet_K_median=float(np.nanmedian(ret-inlet)) if near.any() else "",
                   d3_inlet_return_corr=corr(inlet, ret), d4_inlet_pit_corr=corr(inlet, pit),
                   d3_inlet_range_K=float(np.nanmax(inlet)-np.nanmin(inlet)) if near.any() else "",
                   d3_return_range_K=float(np.nanmax(ret)-np.nanmin(ret)) if near.any() else "")
        inside = ((ten_s["time"] >= t-np.timedelta64(15, "m")) & (ten_s["time"] < t+np.timedelta64(15, "m")) &
                  (ten_s["flow_in_gpm"] > PUMPING) & (np.abs(ten_s["bit_ft"]-ten_s["hole_ft"]) <= 5))
        row.update(window_bins_10s=int(inside.sum()),
                   window_rise_K=float(np.nanmean(ten_s["return_C"][inside]-ten_s["inlet_C"][inside])) if inside.any() else "",
                   rotary_speed_median=float(np.nanmedian(ten_s["rotary_speed"][inside])) if inside.any() else "",
                   surface_torq_median=float(np.nanmedian(ten_s["surface_torq"][inside])) if inside.any() else "")
        q = float(w["flow_gpm"])*rule.GPM
        tau = volume_m3(float(w["bit_ft"]))/q
        row["d7_tau_min"] = tau/60
        seconds = ten_s["time"].astype(np.int64)
        for label, factor in (("", 1.), ("_0p5", 0.5), ("_1p5", 1.5)):
            earlier = np.interp(seconds[inside]-factor*tau, seconds, ten_s["inlet_C"], left=np.nan, right=np.nan)
            lagged = float(np.nanmean(ten_s["return_C"][inside]-earlier)) if inside.any() else math.nan
            row[f"d7_lagged_rise{label}_K"] = lagged
            row[f"d7_lagged_offset{label}_K"] = lagged-float(w["allowed_rise_K"])
        out.append(row)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path)
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    with args.archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise SystemExit("1006.zip does not match the 58-32 thermal protocol")
    raw = read_pason(args.archive)
    ten_s, ten_min = bins(raw, 10), bins(raw, 600)
    args.scratch.mkdir(parents=True, exist_ok=True)
    rule.write(args.scratch/"58-32-pason-10s-aug1-8.csv",
               [dict(time=str(t), **{k: ten_s[k][i] for k in KEEP.values()}) for i, t in enumerate(ten_s["time"])])
    pumping = bins({k: (np.where(raw["flow_in_gpm"] > PUMPING, v, np.nan) if k != "time" else v)
                    for k, v in raw.items()}, 600)
    out = HERE/"forge58-32"
    rule.write(out/"surface_10min.csv",
               [dict(time=str(t), **{k: ten_min[k][i] for k in KEEP.values()},
                     **{"pumping_"+k: pumping[k][i] for k in KEEP.values() if k != "flow_in_gpm"})
                for i, t in enumerate(ten_min["time"])])
    # Declared terms: the primary-flow rows, with the secondary class beside them.
    declared = {}
    for r in rule.read(out/"declared_classes.csv"):
        key = r["sample_id"]
        if r["flow"] == "primary":
            declared[key] = dict(sample_id=key, time=r["time"], date=r["time"][:10], bha=r["bha"], bit_ft=r["bit_ft"],
                                 flow_gpm=r["flow_gpm"], inlet_C=r["inlet_C"], return_C=r["return_C"],
                                 rise_K=r["rise_K"], allowed_rise_K=r["allowed_rise_K"],
                                 primary_class=r["energy_class"], primary_ratio_to_limit=r["ratio_to_limit"],
                                 excess_W=float(r["measured_Q_W"])-float(r["limit_W"]), offset_K=r["offset_K"],
                                 rotary_to_limit_W=r["rotary_to_limit_W"], measured_Q_W=r["measured_Q_W"],
                                 rock_bound_W=r["rock_bound_W"], hydraulic_W=r["hydraulic_W"])
        else:
            declared[key] |= dict(secondary_class=r["energy_class"], secondary_ratio_to_limit=r["ratio_to_limit"],
                                  secondary_offset_K=r["offset_K"])
    for r in declared.values():
        r["flagged"] = ("primary" if r["primary_class"] == "energy-inconsistent" else
                        "secondary only" if r.get("secondary_class") == "energy-inconsistent" else "")
        q, rock, hyd = float(r["measured_Q_W"]), float(r["rock_bound_W"]), float(r["hydraulic_W"])
        r["d6_flow_factor_to_limit"] = rule.MARGIN*rock/(q-rule.MARGIN*hyd) if q > rule.MARGIN*hyd else ""
    flagged = [r for r in declared.values() if r["flagged"]]
    chosen = [r for r in declared.values() if r["date"] <= "2017-08-08" or r["flagged"]]
    rows = window_rows(ten_s, ten_min, chosen)
    rule.write(out/"window_diagnostics.csv", rows)
    # D2: same assembly, same days.
    days = sorted({(r["bha"], r["date"]) for r in declared.values() if r["flagged"]})
    same = []
    for bha, date in days:
        for label, keep in (("flagged", lambda r: r["flagged"] != ""), ("unflagged", lambda r: r["flagged"] == "")):
            sel = [r for r in declared.values() if r["bha"] == bha and r["date"] == date and keep(r)]
            same.append(dict(bha=bha, date=date, group=label, windows=len(sel),
                             **{k+"_median": float(np.median([float(r[k]) for r in sel])) if sel else ""
                                for k in ("inlet_C", "return_C", "rise_K", "flow_gpm", "bit_ft", "allowed_rise_K",
                                          "offset_K")}))
    rule.write(out/"same_day.csv", same)
    # D5: hour of day, pumping 10-second bins.
    hour = (ten_s["time"].astype("datetime64[h]").astype(np.int64) % 24)
    pump = ten_s["flow_in_gpm"] > PUMPING
    rule.write(out/"hour_of_day.csv",
               [dict(hour=h, bins_10s=int((pump & (hour == h)).sum()),
                     inlet_C_median=float(np.nanmedian(ten_s["inlet_C"][pump & (hour == h)])),
                     return_C_median=float(np.nanmedian(ten_s["return_C"][pump & (hour == h)])),
                     return_minus_inlet_K_median=float(np.nanmedian((ten_s["return_C"]-ten_s["inlet_C"])[pump & (hour == h)])),
                     flagged_windows=sum(r["flagged"] != "" and int(r["time"][11:13]) == h for r in chosen))
                for h in range(24)])
    # D4: Pit Total changes above 10 bbl within 30 minutes (three 10-minute steps).
    events = []
    pit, inlet = ten_min["pit_total"], ten_min["inlet_C"]
    for i in range(len(pit)-3):
        change = pit[i+3]-pit[i]
        if np.isfinite(change) and abs(change) > 10:
            events.append(dict(start=str(ten_min["time"][i]), end=str(ten_min["time"][i+3]), pit_change_bbl=change,
                               inlet_change_K=inlet[i+3]-inlet[i], return_change_K=ten_min["return_C"][i+3]-ten_min["return_C"][i],
                               flow_in_gpm_mean=float(np.nanmean(ten_min["flow_in_gpm"][i:i+4]))))
    rule.write(out/"pit_events.csv", events)
    print("windows", len(rows), "flagged", len(flagged), "pit events", len(events), "10-s bins", len(ten_s["time"]))


if __name__ == "__main__":
    main()
