"""The 56-32 energy rule and its bounds, for use on any well.

usage: energy_rule.py rebuild-5632 [--check-bound FORECAST_TREE]
       energy_rule.py rebuild-5832

The rule is the one of validation/forge56-32/diagnosis/README.md. A window is
energy-inconsistent when its measured heat gain Q exceeds MARGIN times the sum
of the rock bound R and the hydraulic heat H, where R is the larger of a model
bound and a conduction bound. The constants and the classification come from
the 56-32 diagnosis scripts, imported by path.

rebuild-5632 rebuilds ../forge56-32/diagnosis/classification.csv from the
committed energy_balance.csv through this module and compares the bytes. With
--check-bound it also recomputes conduction_bound_W for every 56-32 window on
the forecast's code (FORECAST_TREE is a checkout of ba56445 whose package is
installed in the running interpreter) and reports the largest relative
difference.

rebuild-5832 rebuilds the declared part D classes of 58-32 from the committed
columns of ../forge58-32/scores/windows.csv and prints the counts.
"""
import argparse
import csv
import functools
import importlib.util
import io
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DIAGNOSIS = REPO/"validation/forge56-32/diagnosis"


def load_path(name, path):
    """Import a module from a file path."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODEL_RUNS = load_path("diagnosis_model_runs", DIAGNOSIS/"model_runs.py")
SUMMARISE = load_path("diagnosis_summarise", DIAGNOSIS/"summarise.py")
MARGIN = SUMMARISE.MARGIN
K_ROCK_MAX = MODEL_RUNS.K_ROCK_MAX
RHOCP_ROCK_MAX = MODEL_RUNS.RHOCP_ROCK_MAX
EXPOSURE_S = MODEL_RUNS.EXPOSURE_S
FILM_MULT = MODEL_RUNS.FILM_MULT
FT, INCH, PSI, GPM = MODEL_RUNS.FT, MODEL_RUNS.INCH, MODEL_RUNS.PSI, MODEL_RUNS.GPM
LBF_FT = 1.3558179483314004   # N m per ft lbf
read, write = MODEL_RUNS.read, MODEL_RUNS.write


@functools.cache
def rock_response():
    """borethm.rock_response, or the same file from this checkout where the installed package predates it."""
    try:
        from borethm import rock_response as rr
    except ImportError:
        rr = load_path("rock_response_from_checkout", REPO/"src/borethm/rock_response.py")
    return rr


def conduction_bound(z, radius, exposure_s, formation_C, t_in, k=K_ROCK_MAX, rhocp=RHOCP_ROCK_MAX):
    """Radial conduction [W] from the formation into a wall at the inlet temperature.

    z, radius, exposure_s and formation_C are arrays over measured depth [m];
    exposure is clipped to between 1 s and EXPOSURE_S, as in the 56-32 bound.
    """
    t = np.clip(exposure_s, 1., EXPOSURE_S)
    resistance = rock_response().resistance(t, k/rhocp, radius, k, "cylinder")
    drive = np.maximum(formation_C-t_in, 0.)
    return float(np.trapezoid(drive/resistance, z))


def mean_cp(fluid_props, fluid, t_in, t_out, p_surface):
    """Mean heat capacity over nine temperatures from inlet to return at surface pressure."""
    temps = np.linspace(t_in, t_out, 9)
    return float(np.mean(fluid_props(temps, np.full(9, p_surface), fluid)[1]))


def classify(measured, rock_model, conduction, hydraulic, rotary=None):
    """The rule for one window. rock_model may be nan when its solve failed."""
    rock = conduction if not math.isfinite(rock_model) else max(rock_model, conduction)
    limit = rock+hydraulic
    out = dict(rock_bound_W=rock, limit_W=MARGIN*limit, ratio=measured/limit, ratio_to_limit=measured/(MARGIN*limit),
               energy_class="energy-inconsistent" if measured > MARGIN*limit else "energy-consistent",
               rotary_to_limit_W=measured/MARGIN-limit)
    if rotary is not None and math.isfinite(rotary):
        out.update(rotary_limit_W=MARGIN*(limit+rotary),
                   rotary_class="energy-inconsistent" if measured > MARGIN*(limit+rotary) else "energy-consistent")
    return out


def offset_K(measured, limit_with_margin, mass_flow, cp):
    """Change in the measured rise [K] that puts the window on the limit; positive is an excess."""
    return (measured-limit_with_margin)/(mass_flow*cp)


def rotary_power(rpm, torque_N_m):
    return 2*np.pi*np.asarray(rpm, float)/60*np.asarray(torque_N_m, float)


# ---------- 56-32 ----------

def rebuild_5632_rows():
    """classification.csv rows from energy_balance.csv, with the class from classify()."""
    balance = read(DIAGNOSIS/"energy_balance.csv")
    scores = {r["sample_id"]: r for r in read(DIAGNOSIS.parent/"scores/windows.csv")}
    rows = []
    for r in balance:
        s = scores[r["sample_id"]]
        measured = float(r["measured_Q_W"])
        c = classify(measured, float(r["rock_model_W"]), float(r["conduction_bound_W"]), float(r["hydraulic_W"]))
        rows.append(dict(sample_id=r["sample_id"], time=r["time"], bha=r["bha"], bit_ft=r["bit_ft"],
                         inlet_C=r["inlet_C"], measured_return_C=r["measured_return_C"],
                         v180_return_C=s["v1.8.0"], v180_error_C=s["v1.8.0_minus_measured_C"],
                         measured_Q_W=measured, hydraulic_W=r["hydraulic_W"], rock_bound_W=c["rock_bound_W"],
                         ratio=c["ratio"], energy_class=c["energy_class"]))
    return rows


def csv_bytes(rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def check_5632_bound(tree):
    """Recompute conduction_bound_W for every 56-32 window through conduction_bound()."""
    MODEL_RUNS.initialize(str(tree))
    pt, state = MODEL_RUNS.STATE["pt"], MODEL_RUNS.STATE
    survey = pt.STATE[1]
    committed = {r["sample_id"]: float(r["conduction_bound_W"]) for r in read(DIAGNOSIS/"energy_balance.csv")}
    worst = 0.
    for window in MODEL_RUNS.windows(tree):
        sample = dict(window["conditions"])
        sample["motor_differential_psi"] = "0"
        _, kw, _ = pt.circulation(sample)
        depth = kw["geometry"].md_bit
        z = np.linspace(0., depth, 4001)
        radius = np.select([z <= b*FT for b, _ in MODEL_RUNS.HOLE_SECTIONS],
                           [d*INCH/2 for _, d in MODEL_RUNS.HOLE_SECTIONS])
        exposure = MODEL_RUNS.raw_exposure(window["time"], depth)(z)
        value = conduction_bound(z, radius, exposure, state["hottest"](survey.tvd(z)), float(window["inlet_C"]))
        old = committed[window["sample_id"]]
        worst = max(worst, abs(value-old)/abs(old))
    return len(committed), worst


# ---------- 58-32 ----------

def rebuild_5832_rows():
    """The declared part D classes, rebuilt from the committed heat columns."""
    rows = []
    for r in read(REPO/"validation/forge58-32/scores/windows.csv"):
        row = dict(sample_id=r["sample_id"], time=r["time"], bha=r["bha"], bit_ft=r["bit_ft"])
        for flow in ("primary", "secondary"):
            q, rock, hyd = (r[f"{flow}_{k}"] for k in ("measured_heat_W", "rock_bound_W", "hydraulic_power_W"))
            if not (q and rock and hyd):
                row[f"{flow}_class"] = ""
                continue
            limit = MARGIN*(float(rock)+float(hyd))
            row[f"{flow}_limit_W"] = limit
            row[f"{flow}_ratio_to_limit"] = float(q)/limit
            row[f"{flow}_class"] = "inconsistent" if float(q) > limit else "consistent"
            row[f"{flow}_declared_class"] = r[f"{flow}_energy_class"]
            row[f"{flow}_declared_limit_W"] = float(r[f"{flow}_energy_limit_W"])
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("rebuild-5632", "rebuild-5832"))
    parser.add_argument("--check-bound", type=Path, metavar="FORECAST_TREE")
    args = parser.parse_args()
    if args.action == "rebuild-5632":
        same = csv_bytes(rebuild_5632_rows()) == (DIAGNOSIS/"classification.csv").read_bytes()
        print("classification.csv identical:", same)
        if args.check_bound:
            n, worst = check_5632_bound(args.check_bound)
            print(f"conduction_bound_W: {n} windows, largest relative difference {worst:.3e}")
            same = same and worst <= 1e-9
        sys.exit(0 if same else 1)
    rows = rebuild_5832_rows()
    for flow in ("primary", "secondary"):
        counts = {k: sum(r[f"{flow}_class"] == k for r in rows) for k in ("consistent", "inconsistent", "")}
        agree = all(r[f"{flow}_class"] == r.get(f"{flow}_declared_class", "") for r in rows)
        limit = max((abs(r[f"{flow}_limit_W"]/r[f"{flow}_declared_limit_W"]-1) for r in rows if r[f"{flow}_class"]),
                    default=0.)
        print(flow, counts, "matches declared:", agree, f"limit relative difference {limit:.1e}")
    only = sum(r["secondary_class"] == "inconsistent" and r["primary_class"] != "inconsistent" for r in rows)
    print("inconsistent on the secondary flow only:", only)


if __name__ == "__main__":
    main()
