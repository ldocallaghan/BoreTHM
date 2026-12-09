"""Heat terms of the energy rule for the 16B and 16A windows, on the forecasts' code.

usage: bounds_forge16.py {16b,16a} FORECAST_TREE [--wholewell PATH] [--workers N]

FORECAST_TREE is a checkout of 85f23db with its package installed in the
running interpreter. The 16B and 16A package files there equal the hashes
recorded for both forecasts (declaration.md). For 16B, PATH is
validate_forge16b_wholewell.py as committed in d4a4c12, written out with
`git show d4a4c12:src/borethm/studies/validate_forge16b_wholewell.py`; its
SHA-256 is checked against the S2 plan before use.

For every declared window the script writes, to forge16b/terms.csv or
forge16a/terms.csv, the measured heat gain, the hydraulic heat, the model
rock bound (`rock_model_W`, the circulation solve with the heat-raising
settings of declaration.md) and the conduction bound, with the inputs of each.
classify.py turns these into energy_balance.csv.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import energy_rule as rule  # noqa: E402

REPO = rule.REPO
FT, INCH, PSI, GPM = rule.FT, rule.INCH, rule.PSI, rule.GPM
PPG, YP_PA = 119.8264273, 0.4788025898
WHOLEWELL_SHA256 = "654cb84d7075926f896919f54b2bcc800d415fccbeadb63190863456b45ee6aa"
# Drilled diameters (bottom ft, diameter in), as declared.
SECTIONS = {"16b": ((1136., 22.), (4837., 14.75), (math.inf, 9.5)),
            "16a": ((130., 20.), (1629., 17.5), (5110., 12.25), (math.inf, 8.75))}
CEMENTED = "2023-05-03 21:50:00"   # 16B intermediate casing cemented
STATE = {}


def epoch(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp()


def load_path(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def open_hole(well, depth):
    import borethm.well_geometry as wg
    out, top = [], 0.
    for bottom_ft, diameter in SECTIONS[well]:
        bottom = min(bottom_ft*FT, depth+1e-6)
        if top < bottom:
            out.append(wg.open_hole(top, bottom, diameter*INCH))
        top = bottom
    return out


def radius(well, z):
    return np.select([z <= b*FT for b, _ in SECTIONS[well]], [d*INCH/2 for _, d in SECTIONS[well]])


# ---------- 16B ----------

def mud_16b():
    """mud_samples.csv rows with sample time, hole section and numeric fields."""
    out = []
    for i, r in enumerate(rule.read(REPO/"validation/forge16b/mud_samples.csv"), 1):
        t = datetime.strptime(r["sample"][:15], "%d-%b-%y %H:%M").replace(tzinfo=timezone.utc).timestamp()
        values = {k: float(r[k]) if r[k].strip() else math.nan for k in ("density_ppg", "PV_cP", "YP_lbf_100ft2")}
        out.append(dict(row=i, sample=r["sample"], time_s=t, section="14.75 in" if t < epoch(CEMENTED) else "9.5 in", **values))
    return out


def nearest(samples, t, keys):
    """Nearest sample in time with every key finite; ties to the earlier sample."""
    have = [s for s in samples if all(math.isfinite(s[k]) for k in keys)]
    if not have:
        return None
    return min(have, key=lambda s: (abs(s["time_s"]-t), s["time_s"]))


def windows_16b():
    plan = json.loads((REPO/"validation/forge16b/s2/plan.json").read_text())
    frozen = {s["sample_id"]: s for s in plan["samples"] if s["well"] == "16B"}
    muds = mud_16b()
    out = []
    for r in rule.read(REPO/"validation/forge16b/candidate_samples.csv"):
        s = frozen[r["sample_id"]]
        t = epoch(r["time"])
        section = "14.75 in" if t < epoch(CEMENTED) else "9.5 in"
        pool = [m for m in muds if m["section"] == section]
        dens, rheo = nearest(pool, t, ("density_ppg",)), nearest(pool, t, ("PV_cP", "YP_lbf_100ft2"))
        out.append(dict(sample_id=r["sample_id"], run=r["eow_bha"], time=r["time"], time_s=t,
                        bit_ft=float(r["bit_depth_ft"]), flow_gpm=float(r["flow_gpm"]),
                        inlet_C=(float(r["temp_in_F"])-32)/1.8, return_C=(float(r["temp_out_F"])-32)/1.8,
                        spp_psi=float(r["spp_psi"]), section=section,
                        density_ppg=dens["density_ppg"], density_sample=dens["sample"],
                        pv_cP=rheo["PV_cP"] if rheo else math.nan, yp=rheo["YP_lbf_100ft2"] if rheo else math.nan,
                        rheology_sample=rheo["sample"] if rheo else "water rheology",
                        frozen=s))
    return out


# ---------- 16A ----------

def mudlog_16a():
    rows = rule.read(REPO/"validation/forge16a/mud_log_by_depth.csv")
    num = lambda v: float(v) if v.strip() else math.nan
    md = np.array([num(r["md_ft"]) for r in rows])
    rules = {"temp_in_F": lambda v: (v > 32) & (v < 300), "temp_out_F": lambda v: (v > 32) & (v < 300),
             "pump_pressure_psi": lambda v: np.isfinite(v) & (v > 0), "flow_gpm": lambda v: np.isfinite(v) & (v > 0),
             "rpm": lambda v: np.isfinite(v) & (v >= 0), "torque_ft_lb": lambda v: np.isfinite(v) & (v >= 0)}
    out = {}
    for key, ok in rules.items():
        v = np.array([num(r[key]) for r in rows])
        with np.errstate(invalid="ignore"):
            good = ok(v) & np.isfinite(md)
        out[key] = (md[good], v[good])
    return out


def at_depth(log, key, depth):
    x, y = log[key]
    gap = float(np.min(np.abs(x-depth))) if len(x) else math.inf
    return float(np.interp(depth, x, y)), gap


def windows_16a():
    plan = json.loads((REPO/"validation/forge16b/s2/plan.json").read_text())
    frozen = {s["sample_id"]: s for s in plan["samples"] if s["well"] == "16A"}
    log = mudlog_16a()
    out = []
    for r in rule.read(REPO/"validation/forge16a/circulation-primary.csv"):
        s = frozen[r["sample_id"]]
        depth = float(r["bit_ft"])
        row = dict(sample_id=r["sample_id"], run=r["run"], source=r["source"], time=r["time"], time_s=s["time_s"],
                   bit_ft=depth, flow_gpm=s["flow_gpm"], density_ppg=s["mud_weight_ppg"], pv_cP=s["pv_cP"],
                   yp=s["yp_lbf_100ft2"], frozen=s)
        for key, name in (("temp_in_F", "inlet"), ("temp_out_F", "return"), ("pump_pressure_psi", "spp"),
                          ("flow_gpm", "mudlog_flow"), ("rpm", "rpm"), ("torque_ft_lb", "torque")):
            value, gap = at_depth(log, key, depth)
            row[f"{name}_gap_ft"] = gap
            row[{"inlet": "inlet_F", "return": "return_F", "spp": "spp_psi", "mudlog_flow": "mudlog_flow_gpm",
                 "rpm": "rpm", "torque": "torque_ft_lb"}[name]] = value
        row["inlet_C"], row["return_C"] = (row["inlet_F"]-32)/1.8, (row["return_F"]-32)/1.8
        row["comparison_inlet_C"] = s["T_in_C"]
        row["comparison_return_C"] = float(r["measured_return_C"])
        out.append(row)
    return out


def clock_16a():
    """Observed circulation from rig_history_1min.csv, as the S2 runner builds it."""
    rows = rule.read(REPO/"validation/forge16a/rig_history_1min.csv")
    num = lambda v: float(v) if v.strip() else math.nan
    times = np.array([epoch(r["time"]) for r in rows])
    frac = np.array([num(r["circulating_fraction"]) for r in rows])
    circ = np.cumsum(np.where(np.isfinite(frac), frac, 0.)*60)
    depths, last = [], 0.
    for r in rows:
        d = num(r["hole_depth_ft"])
        last = max(last, d) if math.isfinite(d) else last
        depths.append(last*FT)
    return times, circ, np.array(depths)


def formation_16a(survey):
    """The hotter of the 216-day and 57-day logs by TVD [m]; the 57-day log only within its depths."""
    def log(days):
        rows = rule.read(REPO/f"validation/forge16a/formation_temperature_{days}day.csv")
        return np.array([float(r["tvd_ft"]) for r in rows])*FT, np.array([float(r["temp_C"]) for r in rows])
    t216, v216 = log(216)
    t57, v57 = log(57)

    def hottest(z):
        z = np.asarray(z, float)
        out = np.interp(z, t216, v216)
        inside = (z >= t57.min()) & (z <= t57.max())
        return np.where(inside, np.maximum(out, np.interp(z, t57, v57)), out)
    return hottest


# ---------- both ----------

def initialize(well, tree, wholewell):
    tree = Path(tree).resolve()
    import borethm
    if not Path(borethm.__file__).resolve().is_relative_to(tree):
        raise RuntimeError(f"borethm is imported from {borethm.__file__}, outside {tree}")
    from borethm import fluids, model1_coupled as m1
    STATE.update(well=well, fluids=fluids, m1=m1)
    if well == "16b":
        whole = load_path("validate_forge16b_wholewell", wholewell)
        from borethm.studies import validate_forge16b as b
        plan = json.loads((REPO/"validation/forge16b/s2/plan.json").read_text())
        _, times, circ, depth = whole.clock(REPO/"validation/forge16b")
        STATE.update(whole=whole, form=b.T_FORM, survey=b.SURVEY, components=plan["components_b"],
                     k_idp=plan["k_idp"], clock=(times, circ, depth))
    else:
        from borethm.studies import validate_forge16a as a
        plan = json.loads((REPO/"validation/forge16b/s2/plan.json").read_text())
        survey = a.survey()
        STATE.update(a=a, survey=survey, form=formation_16a(survey), components=plan["components_a"],
                     clock=clock_16a())


def geometry(w):
    if STATE["well"] == "16b":
        s = dict(w["frozen"])
        return STATE["whole"].geometry(s, STATE["components"], STATE["k_idp"])
    return STATE["a"].geometry(w["run"], w["bit_ft"], STATE["components"])


def terms(w):
    import borethm.well_geometry as wg
    m1, fluids, well = STATE["m1"], STATE["fluids"], STATE["well"]
    row = {k: v for k, v in w.items() if k != "frozen"}
    pv = w["pv_cP"]
    try:
        fluid = fluids.Mud(w["density_ppg"]*PPG, pv_ref=pv*1e-3 if math.isfinite(pv) else None,
                           yield_point=w["yp"]*YP_PA if math.isfinite(w["yp"]) else 0.)
        row["fluid"] = "mud"
    except ValueError as error:
        # A density outside the Mud domain is an input failure (16B S1 protocol). The window is
        # unclassified; its terms are calculated with water properties as a labelled sensitivity.
        fluid = None
        row.update(fluid="water sensitivity", mud_status=f"input: {error}")
    t_in, t_out, q = w["inlet_C"], w["return_C"], w["flow_gpm"]*GPM
    rho = float(m1.fluid_props(np.array([t_in]), np.array([m1.P_SURF]), fluid)[0][0])
    cp = rule.mean_cp(m1.fluid_props, fluid, t_in, t_out, m1.P_SURF)
    mdot = rho*q
    row.update(rho_kg_m3=rho, cp_J_kgK=cp, mass_flow_kg_s=mdot, rise_K=t_out-t_in,
               measured_Q_W=mdot*cp*(t_out-t_in),
               hydraulic_W=w["spp_psi"]*PSI*q if math.isfinite(w["spp_psi"]) else math.nan)
    try:
        g = geometry(w)
    except (ValueError, KeyError, IndexError) as error:
        return row | dict(bound_status=f"input: {error}")
    depth = g.md_bit
    survey, form = STATE["survey"], STATE["form"]
    tvd_bit = float(survey.tvd(depth))
    times, circ, history_depth = STATE["clock"]
    now = float(np.interp(w["time_s"], times, circ))
    raw = m1.exposure_from_history(circ, history_depth, now)
    z = np.linspace(0., depth, 4001)
    row.update(md_bit_m=depth, tvd_bit_ft=tvd_bit/FT, formation_bit_C=float(form(tvd_bit)),
               formation_max_C=float(np.max(form(survey.tvd(z)))),
               conduction_bound_W=rule.conduction_bound(z, radius(well, z), raw(z), form(survey.tvd(z)), t_in))
    settings = dict(m_dot=mdot, T_inj=t_in, geotherm=form, target_rock_T=float(form(tvd_bit)),
                    geometry=wg.WellGeometry(g.string, open_hole(well, depth), g.survey),
                    Q_face=0., k_rock=rule.K_ROCK_MAX, rhocp_rock=rule.RHOCP_ROCK_MAX, friction_heat=False,
                    tfa=w["frozen"]["tfa_m2"], film_mult=rule.FILM_MULT, fluid=fluid, verbose=False)
    exposure = lambda s: np.full_like(np.asarray(s, float), rule.EXPOSURE_S)
    try:
        result = m1.solve_seeded(exposure, (), **settings)
    except (ValueError, RuntimeError, ArithmeticError) as error:
        return row | dict(bound_status=f"solver: {error}")
    if not result["success"]:
        return row | dict(bound_status="solver failed")
    returned = float(result["Tu"][0])
    return row | dict(bound_status="converged", rock_model_return_C=returned, rock_model_W=mdot*cp*(returned-t_in))


def commit_of(tree):
    return subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("well", choices=("16b", "16a"))
    parser.add_argument("tree", type=Path)
    parser.add_argument("--wholewell", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.workers > 4:
        raise SystemExit("at most 4 worker processes")
    if args.well == "16b":
        if args.wholewell is None:
            raise SystemExit("16b needs --wholewell")
        if hashlib.sha256(args.wholewell.read_bytes()).hexdigest() != WHOLEWELL_SHA256:
            raise SystemExit("validate_forge16b_wholewell.py does not match the S2 plan")
    ws = windows_16b() if args.well == "16b" else windows_16a()
    ws = ws[:args.limit] if args.limit else ws
    with ProcessPoolExecutor(max_workers=args.workers, initializer=initialize,
                             initargs=(args.well, str(args.tree), args.wholewell)) as pool:
        rows = list(pool.map(terms, ws, chunksize=1))
    out = HERE/f"forge{args.well}"
    out.mkdir(exist_ok=True)
    name = "terms.csv" if not args.limit else "terms-trial.csv"
    rule.write(out/name, rows)
    meta = dict(forecast_code_commit=commit_of(args.tree), well=args.well, windows=len(rows),
                film_mult=rule.FILM_MULT, k_rock_W_mK=rule.K_ROCK_MAX, rhocp_rock_J_m3K=rule.RHOCP_ROCK_MAX,
                exposure_model_s=rule.EXPOSURE_S, friction_heat=False, motor_heat=False,
                hole_sections=[dict(bottom_ft=b if math.isfinite(b) else "bit", diameter_in=d)
                               for b, d in SECTIONS[args.well]])
    if args.well == "16b":
        meta.update(wholewell_module="validate_forge16b_wholewell.py at d4a4c12", wholewell_sha256=WHOLEWELL_SHA256)
    (out/(Path(name).stem+"-source.json")).write_text(json.dumps(meta, indent=2)+"\n", encoding="utf-8", newline="\n")
    print(name, len(rows), "rows;", sum(r.get("bound_status") == "converged" for r in rows), "converged")


if __name__ == "__main__":
    main()
