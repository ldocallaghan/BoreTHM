"""Build the diagnosis tables declared in diagnosis.md from the raw runs.

usage: python diagnosis_tables.py RUNS

RUNS is the directory of energy-raw.csv and solutions-raw.csv (synthetic_energy.py)
and energy-78b-32.csv and energy-58-32.csv (forge_energy.py). Writes, under
this directory: forge-closure.csv, synthetic/energy.csv, synthetic/solutions.csv,
synthetic/chiller-drops.csv, synthetic/above-formation.csv and
synthetic/nov-matches.csv.

`closure_check_rejects` in synthetic/energy.csv is true where the run's closure
scale exceeds 1e-3, the tolerance of the energy-closure check on the branch
solver-acceptance (`model1_coupled.ENERGY_CLOSURE_TOL`). Where RUNS/closure/synthetic.csv
exists, the run_synthetic.py output of BoreTHM 1.9.0 with that check added,
its BHCT is given beside the declared one.
"""
import csv
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
CLOSURE_TOL = 1e-3          # diagnosis.md
DISTINCT_K = 0.1            # diagnosis.md
DROP_FACTOR = 1.5           # diagnosis.md, question 2
FORMATION_C = 196.0
NOV = {"B": 186.0, "D": 159.0}
NOV_TOL_K = 5.0
KEY = ("tvd_m", "lateral_m", "flow_m3_min", "rop_m_h", "fluid")
TERMS = ("gain_W", "gain_simple_W", "string_gain_W", "turnaround_W", "annulus_gain_W", "exchange_W", "rock_W",
         "friction_string_W", "friction_annulus_W", "nozzle_W", "face_W", "sources_W", "closure_W")


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(dict.fromkeys(f for r in rows for f in r))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return np.nan


def fmt(value, places=4):
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, str):
        return value
    if value is None or not np.isfinite(value):
        return ""
    return f"{value:.4g}" if places == "g" else f"{value:.{places}f}"


def ident(r):
    return dict(tvd_km=fmt(num(r["tvd_m"])/1e3, 1), lateral_km=fmt(num(r["lateral_m"])/1e3, 1),
                flow_m3_min=r["flow_m3_min"], rop_m_h=fmt(num(r["rop_m_h"]), 1), fluid=r["fluid"], case=r["case"])


def closes(r):
    return bool(num(r.get("closure_scale_fraction")) <= CLOSURE_TOL)


def converged(r):
    return r.get("success") == "True" or r.get("converged") == "True"


def distinct(values):
    out = []
    for v in sorted(values):
        if not out or v-out[-1] > DISTINCT_K:
            out.append(v)
    return out


def forge_closure(runs):
    out = []
    for well in ("78b-32", "58-32"):
        path = runs/f"energy-{well}.csv"
        if not path.exists():
            continue
        rows = read(path)
        for case in ["all", *dict.fromkeys(r["case"] for r in rows)]:
            sub = [r for r in rows if case == "all" or r["case"] == case]
            f = np.array([num(r["closure_scale_fraction"]) for r in sub])
            out.append(dict(well=well, case=case, runs=len(sub), success=sum(r["success"] == "True" for r in sub),
                            collocation_status_0=sum(r["solver_status"] == "0" for r in sub),
                            closure_scale_median=fmt(float(np.median(f)), "g"),
                            closure_scale_max=fmt(float(np.max(f)), "g"),
                            largest_rms_residual=fmt(max(num(r["solver_max_rms_residual"]) for r in sub), "g")))
    write(HERE/"forge-closure.csv", out)
    return out


def synthetic(runs):
    raw = read(runs/"energy-raw.csv")
    sols = read(runs/"solutions-raw.csv")
    committed = {tuple(r[k] for k in ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "fluid", "case")): r
                 for r in read(HERE/"synthetic"/"cases.csv")}
    checked = {}
    if (runs/"closure"/"synthetic.csv").exists():
        checked = {tuple(ident(r).values()): r for r in read(runs/"closure"/"synthetic.csv")}
    by_run = {}
    for s in sols:
        by_run.setdefault((*(s[k] for k in KEY), s["case"]), []).append(s)
    energy, solutions = [], []
    for r in raw:
        rid = ident(r)
        c = committed[tuple(rid.values())]
        found = [r] + by_run.get((*(r[k] for k in KEY), r["case"]), [])
        conv = [num(x["bhct_C"]) for x in found if converged(x) and np.isfinite(num(x.get("bhct_C")))]
        good = [num(x["bhct_C"]) for x in found if converged(x) and closes(x) and np.isfinite(num(x.get("bhct_C")))]
        d_conv, d_good = distinct(conv), distinct(good)
        rec = rid | dict(inlet_C=fmt(num(r["inlet_C"]), 2), mass_flow_kg_s=fmt(num(r["mass_flow_kg_s"])),
                         bhct_C=fmt(num(r["bhct_C"]), 2), committed_bhct_C=c["bhct_C"],
                         return_C=fmt(num(r["return_C"]), 2), bit_C=fmt(num(r["bit_C"]), 2))
        rec |= {t: fmt(num(r.get(t)), 0) for t in TERMS}
        rec |= dict(closure_fraction=fmt(num(r.get("closure_fraction")), "g"),
                    closure_scale_fraction=fmt(num(r.get("closure_scale_fraction")), "g"),
                    closes=str(closes(r)),
                    spp_MPa=fmt(num(r.get("spp_Pa"))/1e6, 2), over_pump_limit=r.get("over_pump_limit", ""),
                    annulus_laminar_fraction=fmt(num(r.get("annulus_laminar_fraction")), 3),
                    max_annulus_excess_K=fmt(num(r.get("max_annulus_excess_K")), 2),
                    max_excess_md_m=fmt(num(r.get("max_excess_md_m")), 1),
                    max_string_excess_K=fmt(num(r.get("max_string_excess_K")), 2),
                    max_annulus_C=fmt(num(r.get("max_annulus_C")), 2), max_annulus_md_m=fmt(num(r.get("max_annulus_md_m")), 1),
                    excess_over_hottest_K=fmt(num(r.get("excess_over_hottest_K")), 2),
                    excess_heat_W=fmt(num(r.get("excess_heat_W")), 0),
                    friction_below_max_W=fmt(num(r.get("friction_below_max_W")), 0),
                    success=r.get("success", ""), solver_status=r.get("solver_status", ""),
                    solver_message=r.get("solver_message", ""), solver_iterations=r.get("solver_iterations", ""),
                    solver_nodes=r.get("solver_nodes", ""),
                    solver_max_rms_residual=fmt(num(r.get("solver_max_rms_residual")), "g"),
                    energy_check_status=r.get("energy_check_status", ""),
                    starts=len(found)-1, starts_converged=sum(converged(x) for x in found[1:]),
                    distinct_converged_bhct_C=";".join(f"{v:.2f}" for v in d_conv),
                    distinct_closing_bhct_C=";".join(f"{v:.2f}" for v in d_good),
                    more_than_one_solution=str(len(d_good) > 1))
        rec["closure_check_rejects"] = str(not closes(r))
        if checked:
            k = checked[tuple(rid.values())]
            rec["bhct_with_closure_check_C"] = fmt(num(k.get("bhct_C")), 2)
            rec["closure_check_changes_bhct"] = str(rec["bhct_with_closure_check_C"] != c["bhct_C"])
        energy.append(rec)
        for x in found[1:]:
            solutions.append(ident(x) | dict(start=x["start"], status=x.get("status", ""), success=x.get("success", ""),
                                            bhct_C=fmt(num(x.get("bhct_C")), 2), return_C=fmt(num(x.get("return_C")), 2),
                                            closure_scale_fraction=fmt(num(x.get("closure_scale_fraction")), "g"),
                                            closes=str(closes(x)) if x.get("closure_scale_fraction") else ""))
    write(HERE/"synthetic"/"energy.csv", energy)
    write(HERE/"synthetic"/"solutions.csv", solutions)
    return energy


def well_key(r):
    return tuple(r[k] for k in ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "fluid"))


def passes(r):
    return r["closes"] == "True" and r["more_than_one_solution"] == "False" and r["over_pump_limit"] == "False"


def questions(energy):
    wells = {}
    for r in energy:
        wells.setdefault(well_key(r), {})[r["case"]] = r
    drops = []
    for key, cs in wells.items():
        a, b = cs["A"], cs["B"]
        inlet_drop = num(a["inlet_C"])-num(b["inlet_C"])
        drop = num(a["bhct_C"])-num(b["bhct_C"])
        if drop <= DROP_FACTOR*inlet_drop:
            continue
        to_bit = {x: num(cs[x]["string_gain_W"])+num(cs[x]["turnaround_W"]) for x in "AB"}
        change = to_bit["B"]-to_bit["A"]
        parts = {t: num(b[t])-num(a[t]) for t in ("exchange_W", "friction_string_W", "nozzle_W", "face_W")}
        accounts = [t for t, v in parts.items() if abs(v) >= 0.5*abs(change)]
        rec = dict(zip(("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "fluid"), key))
        rec |= dict(bhct_A_C=a["bhct_C"], bhct_B_C=b["bhct_C"], bhct_drop_K=fmt(drop, 2), inlet_drop_K=fmt(inlet_drop, 2),
                    heat_to_bit_A_W=fmt(to_bit["A"], 0), heat_to_bit_B_W=fmt(to_bit["B"], 0), heat_to_bit_change_W=fmt(change, 0))
        rec |= {f"change_{t}": fmt(v, 0) for t, v in parts.items()}
        rec |= {f"change_{t}": fmt(num(b[t])-num(a[t]), 0) for t in ("rock_W", "friction_annulus_W", "gain_W")}
        rec |= dict(laminar_fraction_A=a["annulus_laminar_fraction"], laminar_fraction_B=b["annulus_laminar_fraction"],
                    mass_flow_A=a["mass_flow_kg_s"], mass_flow_B=b["mass_flow_kg_s"],
                    closes_A=a["closes"], closes_B=b["closes"],
                    more_than_one_solution_A=a["more_than_one_solution"], more_than_one_solution_B=b["more_than_one_solution"],
                    terms_accounting=";".join(accounts) or "none")
        drops.append(rec)
    write(HERE/"synthetic"/"chiller-drops.csv", drops)
    above = []
    for r in energy:
        if num(r["bhct_C"]) <= FORMATION_C:
            continue
        friction = num(r["friction_string_W"])+num(r["friction_annulus_W"])+num(r["nozzle_W"])
        need, have = num(r["excess_heat_W"]), num(r["friction_below_max_W"])
        above.append({k: r[k] for k in ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "fluid", "case", "bhct_C",
                                         "max_annulus_C", "max_annulus_md_m", "excess_over_hottest_K",
                                         "max_annulus_excess_K", "max_excess_md_m", "rock_W", "friction_string_W",
                                         "friction_annulus_W", "nozzle_W", "face_W", "excess_heat_W",
                                         "friction_below_max_W", "closes", "more_than_one_solution", "spp_MPa",
                                         "over_pump_limit")}
                     | dict(friction_total_W=fmt(friction, 0), friction_below_enough=str(bool(have >= need))))
    write(HERE/"synthetic"/"above-formation.csv", above)
    matches = []
    for key, cs in wells.items():
        for case, target in NOV.items():
            r = cs[case]
            if abs(num(r["bhct_C"])-target) <= NOV_TOL_K:
                matches.append(dict(zip(("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "fluid"), key))
                               | dict(case=case, nov_C=target, bhct_C=r["bhct_C"], closes=r["closes"],
                                      more_than_one_solution=r["more_than_one_solution"],
                                      over_pump_limit=r["over_pump_limit"], passes_all=str(passes(r))))
    write(HERE/"synthetic"/"nov-matches.csv", matches)
    return drops, above, matches


def main():
    runs = Path(sys.argv[1])
    forge_closure(runs)
    if (runs/"energy-raw.csv").exists():
        questions(synthetic(runs))


if __name__ == "__main__":
    main()
