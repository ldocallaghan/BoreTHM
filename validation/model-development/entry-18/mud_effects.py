"""Entry 18: what the `forge-median` mud would change if it were the default.

usage:
    python mud_effects.py sites OUTPUT_DIRECTORY
    python mud_effects.py wells OUTPUT.csv
    python mud_effects.py forge OUTPUT.csv
    python mud_effects.py nov OUTPUT.csv

`sites` evaluates the five built-in sites under both physics choices twice,
with the current default mud and with the preset in its place, and writes
each `result_dict` as JSON with a comparison table. `wells` solves cases A
and B of the ten synthetic wells of the cooling counterfactuals with the
preset. `forge` reruns case A of the 56-32 windows of assemblies 6 to 11 with
the preset in place of the default, to show that the recorded muds of the
FORGE comparisons do not use it. `nov` solves cases A to D of the twelve
synthetic wells that matched NOV's figures (`synthetic/nov-matches.csv`),
with the default mud and with the preset, and gives the coating effects
A minus C and B minus D.

"In place of the default" changes `fluids.PV_REF`, `fluids.YP_REF`,
`fluids.PV_REF_T` and the defaults of `fluids.Mud` inside this process only.
It is a diagnostic of a possible default; the package default is unchanged.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRESET = "forge-median"
PHYSICS = ("v1.8.0", "v1.7.0")
TOP = (("status", "label"), ("cycle", "site_verdict"), ("programme", "pipe"), ("programme", "flow"),
       ("programme", "mass_flow_kg_s"), ("programme", "bit_C"), ("programme", "return_C"),
       ("pump_check", "drilling", "spp_Pa"))


def adopt(name=PRESET):
    """Make the preset the default mud inside this process (a diagnostic)."""
    from borethm import fluids
    p = fluids.MUD_PRESETS[name]
    fluids.PV_REF, fluids.YP_REF, fluids.PV_REF_T = p["pv_ref"], p["yield_point"], p["pv_ref_T"]
    fluids.Mud.__init__.__defaults__ = (p["pv_ref"], p["yield_point"], p["pv_ref_T"], True)


def site_job(job):
    key, physics, mud, out = job
    if mud == "preset":
        adopt()
    from borethm import site_evaluation as se
    data = se._jsonable(se.result_dict(se.evaluate(se.find_site(key), physics=physics)))
    (Path(out)/f"{key}-{physics}-{mud}.json").write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
    return key, physics, mud


def leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not path and k == "versions":
                continue
            yield from leaves(v, path+(str(k),))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from leaves(v, path+(str(i),))
    else:
        yield "/".join(path), obj


def pick(d, keys):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def sites(out):
    from borethm.studies import release_v134 as release
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(k, p, m, str(out)) for p in PHYSICS for k in release.SITES for m in ("current", "preset")]
    # A fresh process for every job, so that a preset adopted in one job cannot reach the next.
    with ProcessPoolExecutor(max_workers=4, max_tasks_per_child=1) as pool:
        for done in pool.map(site_job, jobs):
            print(*done, flush=True)
    rows, counts = [], []
    for p in PHYSICS:
        for k in release.SITES:
            a = json.loads((out/f"{k}-{p}-current.json").read_text(encoding="utf-8"))
            b = json.loads((out/f"{k}-{p}-preset.json").read_text(encoding="utf-8"))
            la, lb = dict(leaves(a)), dict(leaves(b))
            changed = sum(1 for x in la if x in lb and la[x] != lb[x])
            counts.append(dict(site=k, physics=p, values=len(la), changed=changed,
                               missing=sum(1 for x in la if x not in lb), added=sum(1 for x in lb if x not in la)))
            for keys in TOP:
                va, vb = pick(a, keys), pick(b, keys)
                rows.append(dict(site=k, physics=p, value="/".join(keys), current=va, preset=vb, changed=va != vb))
    for name, data in (("site-values.csv", rows), ("site-counts.csv", counts)):
        with (out/name).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)


def well_job(well):
    sys.path.insert(0, str(ROOT/"validation/model-development/entry-16"))
    import wells as w
    from borethm import fluids
    out = dict(well=w.label(well))
    for case in ("A", "B"):
        result, kw, ex = w.solve(well, case, fluid=fluids.Mud.preset(PRESET, w.s.MUD_KG_M3))
        out[f"converged_{case}"] = bool(result["success"])
        out[f"bhct_{case}_C"] = float(result["Tu"][-1]) if result["success"] else math.nan
    out["drop_K"] = out["bhct_A_C"]-out["bhct_B_C"]
    return out


def wells(output):
    sys.path.insert(0, str(ROOT/"validation/model-development/entry-16"))
    import wells as w
    ref = {r["well"]: r for r in csv.DictReader(open(ROOT/"validation/model-development/entry-16/attribution.csv",
                                                        encoding="utf-8"))}
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(well_job, w.ten()))
    for r in rows:
        r["default_drop_K"] = float(ref[r["well"]]["drop_K"])
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


def forge_job(row):
    import forge as f16
    from borethm import model1_coupled as m1
    exposure, breaks, kw, _ = ADAPTER.problem(row)
    result = m1.solve_seeded(exposure, breaks, **kw)
    return dict(sample_id=row["sample_id"], status="converged" if result["success"] else "solver failed",
                return_C=float(result["T_return_surface"]) if result["success"] else math.nan)


ADAPTER = None


def forge_init():
    global ADAPTER
    adopt()
    sys.path.insert(0, str(ROOT/"validation/model-development/entry-16"))
    import forge as f16
    ADAPTER = f16.Well5632("56-32", ROOT)


def forge(output):
    sys.path.insert(0, str(ROOT/"validation/model-development/entry-16"))
    import forge as f16
    todo = f16.Well5632.windows("56-32", ROOT)
    declared = {r["sample_id"]: float(r["v1.8.0_return_C"]) for r in
                csv.DictReader(open(ROOT/"validation/forge56-32/predictions-v1.8.0/predictions.csv", encoding="utf-8"))
                if r["v1.8.0_return_C"]}
    with ProcessPoolExecutor(max_workers=4, initializer=forge_init) as pool:
        rows = list(pool.map(forge_job, todo, chunksize=1))
    for r in rows:
        r["declared_return_C"] = declared.get(r["sample_id"], math.nan)
        r["difference_K"] = r["return_C"]-r["declared_return_C"]
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v) for k, v in r.items()})
    print("largest difference", max(abs(r["difference_K"]) for r in rows), "K over", len(rows), "windows")


def nov_job(task):
    well, mud = task
    cooling = ROOT/"validation/cooling-counterfactuals"
    sys.path.insert(0, str(cooling))
    import cases as k
    import run_synthetic as s
    import numpy as np
    from borethm import fluids, model1_coupled as m1, site_evaluation as se, well_geometry as wg
    tvd, lateral, flow, rop = well
    out = dict(tvd_km=tvd/1e3, lateral_km=lateral/1e3, flow_m3_min=flow, rop_m_h=rop, mud=mud)
    for name in ("A", "B", "C", "D"):
        chill, thickness = k.CASES[name]
        fluid = fluids.Mud.preset(PRESET, s.MUD_KG_M3) if mud == PRESET else fluids.Mud(s.MUD_KG_M3)
        inlet = k.chilled(s.INLET_A_C) if chill else s.INLET_A_C
        pipe = k.coated(wg.CONVENTIONAL, thickness) if thickness else wg.CONVENTIONAL
        geometry, programme, md_td = s.well(tvd, lateral, pipe)
        rho = float(m1.fluid_props(np.array([inlet]), np.array([m1.P_SURF]), fluid)[0][0])
        ex = s.exposure(md_td, rop)
        kw = dict(m_dot=rho*flow/60.0, T_inj=inlet, geotherm=s.geotherm(tvd), geometry=geometry,
                  target_rock_T=s.FORMATION_TD_C, Q_face=se.Q_FACE_SITE, friction_heat=True, fluid=fluid,
                  verbose=False, hydraulics_model=programme.hydraulics_model, surface=programme.surface,
                  transitions=programme.transitions, physics=programme.physics,
                  annulus_model=programme.annulus_model, friction=programme.friction,
                  roughness=programme.roughness)
        result = m1.solve_seeded(ex, m1.exposure_breaks(ex, md_td), **kw)
        out[f"converged_{name}"] = bool(result["success"])
        out[f"bhct_{name}_C"] = float(result["Tu"][-1]) if result["success"] else math.nan
    out["chiller_A_minus_B_K"] = out["bhct_A_C"]-out["bhct_B_C"]
    out["coating_A_minus_C_K"] = out["bhct_A_C"]-out["bhct_C_C"]
    out["coating_B_minus_D_K"] = out["bhct_B_C"]-out["bhct_D_C"]
    return out


def nov(output):
    rows = list(csv.DictReader(open(ROOT/"validation/cooling-counterfactuals/synthetic/nov-matches.csv",
                                    encoding="utf-8")))
    wells = sorted({(float(r["tvd_km"])*1e3, float(r["lateral_km"])*1e3, float(r["flow_m3_min"]),
                     float(r["rop_m_h"])) for r in rows})
    tasks = [(w, m) for w in wells for m in ("default", PRESET)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        out = list(pool.map(nov_job, tasks))
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(out[0]), lineterminator="\n")
        writer.writeheader()
        for r in out:
            writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("part", choices=("sites", "wells", "forge", "nov"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    {"sites": sites, "wells": wells, "forge": forge, "nov": nov}[args.part](args.output)


if __name__ == "__main__":
    main()
