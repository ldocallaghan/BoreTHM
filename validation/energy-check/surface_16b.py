"""16B surface channels for the energy check, read from the Pason 10-second record.

usage: surface_16b.py ARCHIVE SCRATCH

ARCHIVE is GDR 1516's 1516.zip, read in place. The script reads
16B_Pason.zip/10 Second Data.csv by heading and keeps only the columns named
in COLUMNS; no EYE or MWD column is read. It writes the selected columns for
every row to SCRATCH/16b-selected-10s.csv, outside the repository, and
forge16b/rotary.csv here.

rotary.csv gives, for each of the 109 windows of ../forge16b/candidate_samples.csv,
the rotary power 2 pi (N/60) T averaged over the rows in the window's
source-row range that meet the drilling rule of the S0 protocol without its
EYE rule (flow above 300 and at most 2,000 US gal/min, bit within 5 ft of hole
depth, rate of penetration above 1 ft/h, hole depth inside the run's interval
less 5 ft at each end, and time inside the half-open window). N is
`Top Drive Rotary (RPM)` and T is `Top Drive Torque (kft_lb)`. The means of
flow, standpipe pressure, inlet and return over the same rows are given beside
the candidate table's values as a check of the row selection.
"""
import argparse
import csv
import hashlib
import io
from pathlib import Path
import sys
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import energy_rule as rule  # noqa: E402

SHA256 = "d73fc6432a4cfddb7d071263b7652784075d52be94dbe25b5821d4e759810294"
COLUMNS = {"Hole Depth (feet)": "hole_depth_ft", "Bit Depth (feet)": "bit_depth_ft",
           "Total Pump Output (gal_per_min)": "flow_gpm", "Rate Of Penetration (ft_per_hr)": "rop_ft_h",
           "Standpipe Pressure (psi)": "spp_psi", "TEMP IN MANIFOLD (DEGREES)": "temp_in_F",
           "TEMP OUT FLOW (DEGREES)": "temp_out_F", "Top Drive Torque (kft_lb)": "torque_kft_lb",
           "Top Drive Rotary (RPM)": "top_drive_rpm", "Rotary RPM (RPM)": "rotary_rpm",
           "Total Mud Volume (barrels)": "total_mud_bbl"}


def select(archive, scratch):
    out = scratch/"16b-selected-10s.csv"
    with zipfile.ZipFile(archive) as outer, zipfile.ZipFile(outer.open("16B_Pason.zip")) as inner, \
            inner.open("10 Second Data.csv") as src, out.open("w", newline="", encoding="utf-8") as dst:
        reader = csv.reader(io.TextIOWrapper(src, encoding="utf-8-sig", newline=""))
        header = next(reader)
        index = [header.index(k) for k in COLUMNS]
        date, clock = header.index("YYYY/MM/DD"), header.index("HH:MM:SS")
        writer = csv.writer(dst, lineterminator="\n")
        writer.writerow(["source_row", "time", *COLUMNS.values()])
        for n, row in enumerate(reader, 2):
            writer.writerow([n, row[date].replace("/", "-")+" "+row[clock],
                             *["" if row[i] in ("-999.25", "") else row[i] for i in index]])
    return out


def load(selected):
    rows = rule.read(selected)
    data = {"source_row": np.array([int(r["source_row"]) for r in rows]),
            "time": np.array([np.datetime64(r["time"].replace(" ", "T")) for r in rows])}
    for key in COLUMNS.values():
        data[key] = np.array([float(r[key]) if r[key] else np.nan for r in rows])
    return data


def windows(data):
    runs = {r["eow_bha"]: r for r in rule.read(rule.REPO/"validation/forge16b/run_definitions.csv")}
    out = []
    with np.errstate(invalid="ignore"):
        drilling = ((data["flow_gpm"] > 300) & (data["flow_gpm"] <= 2000) &
                    (np.abs(data["bit_depth_ft"]-data["hole_depth_ft"]) <= 5) & (data["rop_ft_h"] > 1))
    for w in rule.read(rule.REPO/"validation/forge16b/candidate_samples.csv"):
        run = runs[w["eow_bha"]]
        centre = np.datetime64(w["time"].replace(" ", "T"))
        lo, hi = int(w["source_row_first"]), int(w["source_row_last"])
        with np.errstate(invalid="ignore"):
            keep = (drilling & (data["source_row"] >= lo) & (data["source_row"] <= hi) &
                    (data["time"] >= centre-np.timedelta64(15, "m")) & (data["time"] < centre+np.timedelta64(15, "m")) &
                    (data["hole_depth_ft"] > float(run["depth_in_ft"])+5) &
                    (data["hole_depth_ft"] < float(run["depth_out_ft"])-5))
        torque = data["torque_kft_lb"][keep]*1000*rule.LBF_FT
        rpm = data["top_drive_rpm"][keep]
        both = np.isfinite(torque) & np.isfinite(rpm)
        power = rule.rotary_power(rpm[both], torque[both])
        row = dict(sample_id=w["sample_id"], eow_bha=w["eow_bha"], time=w["time"], drilling_rows=int(keep.sum()),
                   rotary_rows=int(both.sum()),
                   top_drive_rpm_mean=float(np.mean(rpm[both])) if both.any() else "",
                   torque_kft_lb_mean=float(np.mean(data["torque_kft_lb"][keep][both])) if both.any() else "",
                   rotary_rpm_mean=float(np.nanmean(data["rotary_rpm"][keep])) if np.isfinite(data["rotary_rpm"][keep]).any() else "",
                   rotary_W=float(np.mean(power)) if both.any() else "")
        for key in ("flow_gpm", "spp_psi", "temp_in_F", "temp_out_F"):
            mean = float(np.nanmean(data[key][keep]))
            row[f"{key}_rows_mean"] = mean
            row[f"{key}_minus_candidate"] = mean-float(w[key])
        out.append(row)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path)
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    with args.archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise SystemExit("1516.zip does not match the hash in model-development/entry-9/inputs/manifest.json")
    args.scratch.mkdir(parents=True, exist_ok=True)
    selected = args.scratch/"16b-selected-10s.csv"
    if not selected.exists():
        select(args.archive, args.scratch)
    rows = windows(load(selected))
    (HERE/"forge16b").mkdir(exist_ok=True)
    rule.write(HERE/"forge16b/rotary.csv", rows)
    print("rotary.csv", len(rows), "windows;", sum(r["rotary_rows"] > 0 for r in rows), "with rotary rows")


if __name__ == "__main__":
    main()
