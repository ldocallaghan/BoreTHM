"""Step 3 of entry 16: the chiller drop of the ten wells with one setting changed at a time.

usage: python sensitivity.py OUTPUT.csv [--workers N]

The settings are those of protocol.md. "YP constant" recomputes n and K at
each local temperature from PV(T) and the reference YP; it replaces the mud's
rheology in this script. It is a diagnostic and is offered as no model.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path

import numpy as np

from borethm import fluids

import films as f
import wells as w

MUD_KG_M3 = 1200.0
INLET_DROP_K = 29.5
LARGE_K = 1.5*INLET_DROP_K


class ConstantYP(fluids.HerschelBulkley):
    """Diagnostic power law with no yield stress whose YP does not change with temperature.

    At each temperature R600 = 2 PV(T) + YP and R300 = PV(T) + YP, with PV(T)
    the mud's plastic viscosity there, as `fluids.no_yield_rheology` does at
    the reference state.
    """

    def __init__(self, yp_lbf_100ft2):
        super().__init__(0.0, 1.0, 1.0)
        self.yp = float(yp_lbf_100ft2)

    def at(self, T_C, mu, mud):
        T_C, mu = np.broadcast_arrays(np.asarray(T_C, float), np.asarray(mu, float))
        pv = mu*1e3
        r600, r300 = 2.0*pv+self.yp, pv+self.yp
        n = np.log(r600/r300)/np.log(fluids.RATE_600/fluids.RATE_300)
        K = r300*fluids.DIAL_PA/fluids.RATE_300**n
        return np.zeros(T_C.shape), K, n


def mud(pv_mPa_s=27.0, yp=28.0, constant_yp=False):
    fluid = fluids.Mud(MUD_KG_M3, pv_ref=pv_mPa_s*1e-3, yield_point=yp*fluids.LBF_100FT2)
    if constant_yp:
        fluid.rheology = ConstantYP(yp)
    return fluid


SETTINGS = {
    "default": dict(),
    "annulus herschel-bulkley": dict(annulus_model="herschel-bulkley"),
    "annulus v1.6.0": dict(annulus_model="v1.6.0"),
    "PV 15": dict(fluid=dict(pv_mPa_s=15.0)),
    "PV 40": dict(fluid=dict(pv_mPa_s=40.0)),
    "YP 10": dict(fluid=dict(yp=10.0)),
    "YP 45": dict(fluid=dict(yp=45.0)),
    "YP constant": dict(fluid=dict(constant_yp=True)),
}


def run(task):
    well, name = task
    setting = SETTINGS[name]
    out = dict(well=w.label(well), setting=name)
    for case in ("A", "B"):
        options = dict(fluid=mud(**setting.get("fluid", {})), annulus_model=setting.get("annulus_model"))
        result, kw, ex = w.solve(well, case, **options)
        out[f"converged_{case}"] = bool(result["success"])
        if not result["success"]:
            continue
        out[f"bhct_{case}_C"] = float(result["Tu"][-1])
        prof = f.profile(result, kw, ex, f.grid(kw["geometry"].md_bit, 1.0))
        out[f"laminar_share_{case}"] = f.shares(prof)["laminar_share"]
        out[f"model_laminar_share_{case}"] = float(np.mean(np.asarray(prof["blend_model"]) < 0.5))
    if out["converged_A"] and out["converged_B"]:
        out["drop_K"] = out["bhct_A_C"]-out["bhct_B_C"]
        out["drop_over_1_5_inlet_drop"] = out["drop_K"] > LARGE_K
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=w.MAX_WORKERS)
    args = parser.parse_args()
    if args.workers > w.MAX_WORKERS:
        raise SystemExit(f"at most {w.MAX_WORKERS} model processes")
    tasks = [(well, name) for well in w.ten() for name in SETTINGS]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(run, tasks, chunksize=1))
    fields = ["well", "setting", "converged_A", "converged_B", "bhct_A_C", "bhct_B_C", "drop_K",
              "drop_over_1_5_inlet_drop", "laminar_share_A", "laminar_share_B", "model_laminar_share_A",
              "model_laminar_share_B"]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
