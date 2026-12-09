"""58-32 heat terms under the 56-32 settings (diagnostic D8 of declaration.md).

usage: bounds_5832.py FORECAST_TREE [--workers N]

FORECAST_TREE is a checkout of a2cb31b, the commit of the 58-32 forecast
scripts, run with BoreTHM 1.9.0 as released (the v1.9.0 tag) installed in the
running interpreter, as the forecast was. The script builds each circulation
with the forecast's own setup() and changes only the settings of the 56-32
bound: annulus films times 100, rock conductivity 3.087 W/(m K), the highest
core density and heat capacity, and in the conduction bound the recorded
exposure up to one hour in place of a fixed hour. The measured heat gain uses
the nine-point mean heat capacity of the 56-32 rule.

Writes forge58-32/terms_5632_settings.csv, one row per window with complete
inputs and per flow. The declared part D values are not changed.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import energy_rule as rule  # noqa: E402

FLOWS = {"primary": "flow_primary_gpm", "secondary": "flow_pason_gpm"}
STATE = {}


def initialize(tree):
    sys.path.insert(0, str(Path(tree).resolve()))
    import borethm
    if borethm.__version__ != "1.9.0" or "site-packages" not in borethm.__file__:
        raise RuntimeError(f"needs the released BoreTHM 1.9.0, found {borethm.__version__} at {borethm.__file__}")
    pt = import_module("validation.forge58-32.thermal.predict_thermal")
    pt.initialize()
    STATE.update(pt=pt)


def terms(job):
    from borethm import fluids, model1_coupled as m1
    pt = STATE["pt"]
    c = pt.c
    row, measured = job
    fluid = pt.fluid_for(row)
    t_in, t_out = c.number(row["inlet_C"]), measured
    srv, form, clock = pt.STATE["survey"], pt.STATE["form"], pt.STATE["clock"]
    floor = lambda z: np.full(np.shape(z), rule.EXPOSURE_S, float)
    out = []
    conduction = None
    for flow, key in FLOWS.items():
        q_gpm = c.number(row[key])
        base = dict(sample_id=row["sample_id"], time=row["time"], bha=row["bha"], bit_ft=c.number(row["bit_ft"]),
                    flow=flow, flow_gpm=q_gpm, inlet_C=t_in, return_C=t_out, spp_psi=c.number(row["spp_psi"]))
        try:
            _, kw, _ = pt.setup(row["bha"], c.number(row["bit_ft"]), c.number(row["hole_ft"]), row["time"], q_gpm,
                                t_in, c.number(row["tfa_in2"]), fluid, casing=False, exposure=floor)
        except (ValueError, KeyError, IndexError) as error:
            out.append(base | dict(bound_status=f"input: {error}"))
            continue
        g, mdot = kw["geometry"], kw["m_dot"]
        cp = rule.mean_cp(m1.fluid_props, fluids.with_default_rheology(fluid), t_in, t_out, m1.P_SURF)
        if conduction is None:
            z = np.linspace(0., g.md_bit, 4001)
            raw = m1.exposure_from_history(clock.circ, clock.depth, clock.circulated(row["time"]))
            conduction = rule.conduction_bound(z, np.asarray(g.at(z)["r_rock"], float), raw(z), form(srv.tvd(z)), t_in)
        base.update(mass_flow_kg_s=mdot, cp_J_kgK=cp, rise_K=t_out-t_in, measured_Q_W=mdot*cp*(t_out-t_in),
                    hydraulic_W=base["spp_psi"]*rule.PSI*q_gpm*rule.GPM, conduction_bound_W=conduction)
        settings = kw | dict(friction_heat=False, film_mult=rule.FILM_MULT, k_rock=rule.K_ROCK_MAX,
                             rhocp_rock=rule.RHOCP_ROCK_MAX)
        try:
            result = m1.solve_seeded(floor, (), **settings)
        except (ValueError, RuntimeError, ArithmeticError) as error:
            out.append(base | dict(bound_status=f"solver: {error}"))
            continue
        if not result["success"]:
            out.append(base | dict(bound_status="solver failed"))
            continue
        returned = float(result["T_return_surface"])
        out.append(base | dict(bound_status="converged", rock_model_return_C=returned,
                               rock_model_W=mdot*cp*(returned-t_in)))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tree", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.workers > 4:
        raise SystemExit("at most 4 worker processes")
    measured = {r["sample_id"]: float(r["measured_C"]) for r in rule.read(rule.REPO/"validation/forge58-32/scores/windows.csv")
                if r["measured_C"]}
    conditions = [r for r in rule.read(args.tree/"validation/forge58-32/thermal/samples/conditions.csv")
                  if r["input_status"] == "complete" and r["sample_id"] in measured]
    jobs = [(r, measured[r["sample_id"]]) for r in conditions][:args.limit]
    with ProcessPoolExecutor(max_workers=args.workers, initializer=initialize, initargs=(str(args.tree),)) as pool:
        rows = [x for part in pool.map(terms, jobs, chunksize=1) for x in part]
    out = HERE/"forge58-32"
    out.mkdir(exist_ok=True)
    name = "terms_5632_settings.csv" if not args.limit else "terms_5632_settings-trial.csv"
    rule.write(out/name, rows)
    commit = subprocess.run(["git", "-C", str(args.tree), "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()
    meta = dict(forecast_scripts_commit=commit, package="borethm 1.9.0 (v1.9.0 tag)", windows=len(jobs),
                film_mult=rule.FILM_MULT, k_rock_W_mK=rule.K_ROCK_MAX, rhocp_rock_J_m3K=rule.RHOCP_ROCK_MAX,
                exposure_model_s=rule.EXPOSURE_S, conduction_exposure="recorded, between 1 s and one hour",
                friction_heat=False, motor_heat=False, profile="PT118")
    (out/(Path(name).stem+"-source.json")).write_text(json.dumps(meta, indent=2)+"\n", encoding="utf-8", newline="\n")
    print(name, len(rows), "rows;", sum(r.get("bound_status") == "converged" for r in rows), "converged")


if __name__ == "__main__":
    main()
