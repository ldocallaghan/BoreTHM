"""The coating effect on bottom-hole temperature, side by side across sources.

usage: python coating_effects.py

The effect is the temperature at the bottom of the hole without the coating
minus that with it, in kelvin, so a positive effect is a cooler bottom hole.
Reads wu-effects.csv (wu_benchmark.py), synthetic/energy.csv and
synthetic/cases.csv (diagnosis_tables.py and build_tables.py), 78b-32/cases.csv
(build_tables.py) and the 78B-32 window inputs, and writes coating-effects.csv
under this directory. Rows:

- Wu et al. (2025), their model: conventional minus internally coated pipe on
  their base cases, read off their Fig. 2 except the horizontal coated value,
  which is in their text; uncertainty 3 K for each value read off a figure.
- BoreTHM on their wells, from wu-effects.csv: their 1 mm coating and TK
  Drakon at 0.635 mm. The temperature is the mud delivered to the bit, as the
  package benchmark compares.
- BoreTHM on the synthetic wells, BHCT: case A minus C (no chiller) and B
  minus D (chiller), over the wells where both runs close, have one solution
  and are under the pump limit.
- BoreTHM on 78B-32, BHCT: A minus C and B minus D over the 209 windows.
- NOV's South Texas case: 186 minus 159 C, the two figures of their blog,
  both with the chiller on.
"""
import csv
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WINDOWS = ROOT/"validation"/"forge78b-32"/"thermal"/"samples"/"windows.csv"
FT = 0.3048
GPM = 3.78541e-3        # m3 per US gallon
WU_TVD_KM = 8.6
WU_COATED_M = {"vertical": 8233.2, "horizontal": 10378.6}   # drill pipe, benchmark_utaustin.well
WU_EXPOSURE = "uniform 1,500 min, hole already drilled"


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def span(values, places=1):
    lo, hi = min(values), max(values)
    return f"{lo:.{places}f}" if f"{lo:.{places}f}" == f"{hi:.{places}f}" else f"{lo:.{places}f} to {hi:.{places}f}"


def stats(effects):
    return dict(runs=len(effects), effect_median_K=f"{statistics.median(effects):.2f}",
                effect_min_K=f"{min(effects):.2f}", effect_max_K=f"{max(effects):.2f}")


def row(source, wells, coating, chiller, quantity, effects, uncertainty, depth, flow, coated, exposure):
    return dict(source=source, wells=wells, coating=coating, chiller=chiller, quantity=quantity, **effects,
                effect_uncertainty_K=uncertainty, depth_km=depth, flow_m3_min=flow, coated_m=coated,
                exposure=exposure)


def wu_rows():
    out = []
    wu_flow = f"{600*GPM:.2f}"
    for r in read(HERE/"wu-effects.csv"):
        if r["condition"] != "600 gal/min, 24 C/km":
            continue
        coated = f"{WU_COATED_M[r['well']]:.0f}"
        if r["wu_effect_K"]:
            out.append(row("Wu et al. (2025), their model", f"their {r['well']} well", "internal 1 mm, 0.47 W/(m K)",
                           "no", "BHCT", dict(runs=1, effect_median_K=r["wu_effect_K"], effect_min_K=r["wu_effect_K"],
                                              effect_max_K=r["wu_effect_K"]),
                           r["wu_effect_uncertainty_K"], f"{WU_TVD_KM} (true vertical)", wu_flow, coated, WU_EXPOSURE))
        coating = ("internal 1 mm, 0.47 W/(m K)" if r["coating"] == "internal 1 mm"
                   else "TK Drakon 0.635 mm, 0.162 W/(m K)")
        out.append(row("BoreTHM 1.9.0", f"Wu's {r['well']} well", coating, "no", "mud delivered to the bit",
                       dict(runs=1, effect_median_K=r["borethm_effect_K"], effect_min_K=r["borethm_effect_K"],
                            effect_max_K=r["borethm_effect_K"]),
                       "", f"{WU_TVD_KM} (true vertical)", wu_flow, coated, WU_EXPOSURE))
    return out


def synthetic_rows():
    energy = {tuple(r[k] for k in ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "case")): r
              for r in read(HERE/"synthetic"/"energy.csv")}
    cases = {tuple(r[k] for k in ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "case")): r
             for r in read(HERE/"synthetic"/"cases.csv")}
    passes = lambda r: (r["closes"] == "True" and r["more_than_one_solution"] == "False"
                        and r["over_pump_limit"] == "False")
    wells = sorted({k[:4] for k in energy})
    out = []
    for base, coated, chiller in (("A", "C", "no"), ("B", "D", "yes")):
        effects, depths, flows, lengths = [], [], [], []
        for w in wells:
            a, c = energy[(*w, base)], energy[(*w, coated)]
            if passes(a) and passes(c):
                effects.append(float(a["bhct_C"])-float(c["bhct_C"]))
                depths.append(float(w[0]))
                flows.append(float(w[2]))
                lengths.append(float(cases[(*w, coated)]["coated_m"]))
        out.append(row("BoreTHM 1.9.0", f"synthetic wells passing the diagnosis flags, {base} minus {coated}",
                       "TK Drakon 0.635 mm, 0.162 W/(m K)", chiller, "BHCT", stats(effects), "",
                       span(depths)+" (true vertical)", span(flows), span(lengths, 0), "drilled from surface at 2 or 20 m/h"))
    return out


def forge_rows():
    rows = read(HERE/"78b-32"/"cases.csv")
    by = {}
    for r in rows:
        by.setdefault(r["sample_id"], {})[r["case"]] = r
    windows = {r["sample_id"]: r for r in read(WINDOWS)}
    ids = sorted(by)
    depth = span([float(windows[i]["bit_ft"])*FT/1e3 for i in ids], 2)
    flow = span([float(windows[i]["flow_gpm"])*GPM for i in ids], 2)
    out = []
    for base, coated, chiller in (("A", "C", "no"), ("B", "D", "yes")):
        effects = [float(by[i][base]["bhct_C"])-float(by[i][coated]["bhct_C"]) for i in ids]
        lengths = [float(by[i][coated]["coated_m"]) for i in ids]
        out.append(row("BoreTHM 1.9.0", f"78B-32 drilling windows, {base} minus {coated}",
                       "TK Drakon 0.635 mm, 0.162 W/(m K)", chiller, "BHCT", stats(effects), "",
                       f"{depth} (bit measured depth)", flow, span(lengths, 0), "as drilled, by window"))
    return out


def nov_row():
    return row("NOV, Geothermal Rising blog, 18 March 2026", "South Texas well", "TK Drakon", "yes",
               "BHCT as reported", dict(runs=1, effect_median_K="27.00", effect_min_K="27.00", effect_max_K="27.00"),
               "", "not published", "not published", "not published", "not published")


def main():
    out = wu_rows()+synthetic_rows()+forge_rows()+[nov_row()]
    with (HERE/"coating-effects.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(out[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)


if __name__ == "__main__":
    main()
