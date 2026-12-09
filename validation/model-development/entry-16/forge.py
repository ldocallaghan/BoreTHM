"""Step 5 of entry 16: case A of the FORGE windows with a capture of the annulus blend.

usage: python forge.py WELL OUTPUT.csv [--tree TREE] [--workers N] [--limit N]

WELL is 78b-32, 58-32, 56-32, 16a, 16b-s1 or 16b-s2. For 78b-32 and 58-32,
TREE is a checkout of the forecast commit (13aa9b7 and a2cb31b), whose window
inputs and model call are used as `cooling-counterfactuals/run_forge.py` uses
them. 56-32 uses `forge56-32/predict_thermal.py` under physics v1.8.0. 16A and
16B use the per-sample set-up of `scoreboard/scoreboard.py` in mode `current`,
16B with the original mud (S1) or the revised mud (S2).

Each window is solved once with its recorded inlet. The blend is evaluated on
a 1 m grid from the solved annulus temperatures (films.regime). Reads no
target, score or pressure file of 78B-32.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from importlib import import_module
import json
from pathlib import Path
import sys

import numpy as np

import films as f
import wells as w

m1 = w.m1
ROOT = w.ROOT
WELL = ADAPTER = None
SCORED = {
    "78b-32": [("validation/forge78b-32/scores/part-a-windows.csv", "sample_id"),
               ("validation/forge78b-32/scores/part-b-return-windows.csv", "sample_id")],
    "58-32": [("validation/forge58-32/scores/windows.csv", "sample_id")],
    "56-32": [("validation/forge56-32/scores/windows.csv", "sample_id")],
}
ASSEMBLIES_56_32 = {"6", "7", "8", "9", "10", "11"}


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def scored_ids(well):
    ids = set()
    for path, key in SCORED[well]:
        ids |= {r[key] for r in read(ROOT/path) if r["status"] == "scored"}
    return ids


class Forecast:
    """78B-32 and 58-32: the forecast commit's own set-up, through run_forge.py."""

    def __init__(self, well, tree):
        self.rf = import_module("run_forge")
        self.rf.initialize(well, tree)
        self.well = well

    @staticmethod
    def windows(well, tree):
        rf = import_module("run_forge")
        ids = scored_ids(well)
        return [r for r in rf.windows(well, tree) if r["sample_id"] in ids]

    def problem(self, row):
        inlet = self.rf.COMMON.number(row["inlet_C"])
        exposure, kw, flags, pipe, points = self.rf.setup(row, inlet)
        return exposure, m1.exposure_breaks(exposure, kw["geometry"].md_bit), kw, points


class Well5632:
    def __init__(self, well, tree):
        sys.path.insert(0, str(ROOT))
        self.pred = import_module("validation.forge56-32.predict_thermal")
        self.pred.initialize()

    @staticmethod
    def windows(well, tree):
        ids = scored_ids(well)
        return [r for r in read(ROOT/"validation/forge56-32/predictions-v1.8.0/conditions.csv")
                if r["sample_id"] in ids and r["bha"] in ASSEMBLIES_56_32]

    def problem(self, row):
        exposure, kw, _ = self.pred.circulation(row, row["kind"] != "drilling")
        kw = kw | dict(Q_face=0., physics="v1.8.0")
        return exposure, m1.exposure_breaks(exposure, kw["geometry"].md_bit), kw, {}


class Scoreboard:
    """16A and 16B: the per-sample set-up of scoreboard.circulation in mode 'current'."""
    PLAN = ROOT/"validation/forge16b/s2/plan.json"

    def __init__(self, well, tree):
        sys.path.insert(0, str(ROOT/"validation/scoreboard"))
        self.sb = import_module("scoreboard")
        self.plan = json.loads(self.PLAN.read_text(encoding="utf-8"))
        self.mud = {"16a": "blind_original", "16b-s1": "s1_original", "16b-s2": "s2_revised"}[well]
        sb = self.sb
        self.ta, self.ca, self.da, _ = sb.energy.clock_a(ROOT/"validation/forge16a")
        _, self.tb, self.cb, self.db = sb.whole.clock(ROOT/"validation/forge16b")

    @classmethod
    def windows(cls, well, tree):
        plan = json.loads(cls.PLAN.read_text(encoding="utf-8"))
        name = "16A" if well == "16a" else "16B"
        return [s | {"sample_id": s["id"], "bha": s["run"]} for s in plan["samples"] if s["well"] == name]

    def problem(self, sample):
        sb = self.sb
        g = sb.geometry(sample, self.plan, "current")
        form = sb.b.T_FORM if sample["well"] == "16B" else sb.a.formation("216", g.survey)[0]
        _, pv, yp = sb.energy.fluid_for(sample, self.mud)
        fluid = sb.Mud(sample["density_ppg"]*sb.whole.PPG, pv_ref=None if pv is None else pv*.001,
                       yield_point=yp*sb.whole.YP_PA, pv_ref_T=26.7)
        q = sample["flow_gpm"]*sb.whole.GPM
        rho = float(m1.fluid_props(np.array([sample["T_in_C"]]), np.array([m1.P_SURF]), fluid)[0][0])
        times, clock, depth = (self.tb, self.cb, self.db) if sample["well"] == "16B" else (self.ta, self.ca, self.da)
        exposure = m1.smooth_exposure(m1.exposure_from_history(
            clock, depth, float(np.interp(sample["time_s"], times, clock))), g.md_bit)
        kw = dict(m_dot=q*rho, T_inj=sample["T_in_C"], geotherm=form, geometry=g,
                  target_rock_T=float(form(g.survey.tvd(g.md_bit))), Q_face=sample["motor_heat_psi"]*sb.whole.PSI*q,
                  k_rock=sb.b.K_ROCK, rhocp_rock=sb.b.RHOCP_ROCK, friction_heat=True, tfa=sample["tfa_m2"],
                  film_mult=1., fluid=fluid, verbose=False, hydraulics_model="v1.6.0",
                  surface=sb.hl.SurfaceLoss.api_case(5))
        return exposure, m1.exposure_breaks(exposure, g.md_bit), kw, {}


ADAPTERS = {"78b-32": Forecast, "58-32": Forecast, "56-32": Well5632,
            "16a": Scoreboard, "16b-s1": Scoreboard, "16b-s2": Scoreboard}


def initialize(well, tree):
    global WELL, ADAPTER
    WELL = well
    ADAPTER = ADAPTERS[well](well, tree)


def run(row):
    out = dict(well=WELL, sample_id=row["sample_id"], bha=row.get("bha", ""))
    try:
        exposure, breaks, kw, points = ADAPTER.problem(row)
        result = m1.solve_seeded(exposure, breaks, **kw)
        out["status"] = "converged" if result["success"] else "solver failed"
        if not result["success"]:
            return out
        out |= w.k.outputs(result, points)
        z = f.grid(kw["geometry"].md_bit, 1.0)
        tu = result["sol"].sol(z)[1]
        fluid = f.fluids.with_default_rheology(f.solve_fluid(result, kw.get("fluid")))
        st = f.regime(z, tu, kw["m_dot"], kw["geometry"], fluid, kw.get("P_surface", m1.P_SURF))
        out |= f.shares(dict(blend=st["blend"]))
        out |= dict(annulus_model=result["annulus_model"], md_bit_m=float(kw["geometry"].md_bit),
                    re_generalised_at_bit=float(st["re"][-1]), re1_at_bit=float(st["re1"][-1]),
                    re2_at_bit=float(st["re2"][-1]), mass_flow_kg_s=float(kw["m_dot"]), inlet_C=float(kw["T_inj"]))
    except (ValueError, KeyError, IndexError, RuntimeError, ArithmeticError, np.linalg.LinAlgError) as error:
        out["status"] = f"exception: {error}"
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("well", choices=ADAPTERS)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tree", type=Path, default=ROOT)
    parser.add_argument("--workers", type=int, default=w.MAX_WORKERS)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if args.workers > w.MAX_WORKERS:
        raise SystemExit(f"at most {w.MAX_WORKERS} model processes")
    tree = args.tree.resolve()
    todo = ADAPTERS[args.well].windows(args.well, tree)
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} windows", flush=True)
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=initialize, initargs=(args.well, tree)) as pool:
        for i, out in enumerate(pool.map(run, todo, chunksize=1), 1):
            rows.append(out)
            if i % 50 == 0:
                print(f"{i}/{len(todo)}", flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
