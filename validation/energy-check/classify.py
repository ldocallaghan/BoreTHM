"""Apply the rule to the calculated heat terms and summarise by well.

usage: classify.py

Reads forge16b/terms.csv with forge16b/rotary.csv, forge16a/terms.csv,
forge58-32/terms_5632_settings.csv, the declared 58-32 columns of
../forge58-32/scores/windows.csv and the committed 56-32 classification.
Writes:

  forge16b/energy_balance.csv, forge16a/energy_balance.csv
      one row per window: inputs, the three terms, the limit, the ratio, the
      class, the offset to the limit in K and the rotary power to the limit,
      and the rotary secondary
  forge58-32/declared_classes.csv
      the declared part D terms of every classified window, with the same
      derived columns
  forge58-32/energy_balance_5632_settings.csv
      58-32 under the 56-32 settings, one row per window and flow
  <well>/summary.csv      counts and medians by run or assembly
  flagged_shares.csv      the table of flagged shares declared in declaration.md
  small_rise.csv          per well, the windows within 0.5 K of the limit and
                          the rise at which the median window lies 0.5 K from it
"""
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import energy_rule as rule  # noqa: E402

UNCLASSIFIED = "unclassified"


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def derive(row, measured, rock_model, conduction, hydraulic, mass_flow, cp, rotary=math.nan, classify_it=True):
    """Add the rule's columns to row."""
    if not classify_it or not all(math.isfinite(v) for v in (measured, conduction, hydraulic)):
        return row | dict(energy_class=UNCLASSIFIED, rotary_class=UNCLASSIFIED)
    c = rule.classify(measured, rock_model, conduction, hydraulic, rotary if math.isfinite(rotary) else None)
    row |= dict(rock_bound_W=c["rock_bound_W"], limit_W=c["limit_W"], ratio=c["ratio"],
                ratio_to_limit=c["ratio_to_limit"], energy_class=c["energy_class"],
                offset_K=rule.offset_K(measured, c["limit_W"], mass_flow, cp),
                rotary_to_limit_W=c["rotary_to_limit_W"])
    if "rotary_class" in c:
        row |= dict(rotary_W=rotary, rotary_limit_W=c["rotary_limit_W"], rotary_class=c["rotary_class"])
    else:
        row |= dict(rotary_class=UNCLASSIFIED)
    return row


def well_16b():
    rotary = {r["sample_id"]: num(r["rotary_W"]) for r in rule.read(HERE/"forge16b/rotary.csv")}
    out = []
    for t in rule.read(HERE/"forge16b/terms.csv"):
        keep = {k: t[k] for k in ("sample_id", "run", "time", "bit_ft", "flow_gpm", "inlet_C", "return_C", "rise_K",
                                  "spp_psi", "section", "density_ppg", "density_sample", "pv_cP", "yp",
                                  "rheology_sample", "fluid", "rho_kg_m3", "cp_J_kgK", "mass_flow_kg_s",
                                  "measured_Q_W", "hydraulic_W", "conduction_bound_W", "bound_status",
                                  "rock_model_W", "formation_bit_C", "formation_max_C")}
        keep["mud_status"] = t.get("mud_status", "")
        terms = [num(t[k]) for k in ("measured_Q_W", "rock_model_W", "conduction_bound_W", "hydraulic_W",
                                     "mass_flow_kg_s", "cp_J_kgK")]
        row = derive(keep, *terms, rotary=rotary[t["sample_id"]], classify_it=t["fluid"] == "mud")
        if t["fluid"] != "mud":
            water = derive({}, *terms, rotary=rotary[t["sample_id"]])
            row |= {"water_sensitivity_"+k: water[k] for k in ("ratio_to_limit", "energy_class", "offset_K")}
        out.append(row)
    return out


def well_16a():
    out = []
    for t in rule.read(HERE/"forge16a/terms.csv"):
        keep = {k: t[k] for k in ("sample_id", "run", "source", "time", "bit_ft", "flow_gpm", "mudlog_flow_gpm",
                                  "inlet_C", "return_C", "comparison_inlet_C", "comparison_return_C", "rise_K",
                                  "spp_psi", "rpm", "torque_ft_lb", "inlet_gap_ft", "return_gap_ft", "spp_gap_ft",
                                  "rpm_gap_ft", "torque_gap_ft", "density_ppg", "pv_cP", "yp", "rho_kg_m3",
                                  "cp_J_kgK", "mass_flow_kg_s", "measured_Q_W", "hydraulic_W",
                                  "conduction_bound_W", "bound_status", "rock_model_W", "formation_bit_C",
                                  "formation_max_C")}
        rotary = float(rule.rotary_power(num(t["rpm"]), num(t["torque_ft_lb"])*rule.LBF_FT))
        terms = [num(t[k]) for k in ("measured_Q_W", "rock_model_W", "conduction_bound_W", "hydraulic_W",
                                     "mass_flow_kg_s", "cp_J_kgK")]
        out.append(derive(keep, *terms, rotary=rotary))
    return out


def well_5832_settings():
    out = []
    for t in rule.read(HERE/"forge58-32/terms_5632_settings.csv"):
        keep = {k: t.get(k, "") for k in ("sample_id", "time", "bha", "bit_ft", "flow", "flow_gpm", "inlet_C",
                                          "return_C", "rise_K", "spp_psi", "mass_flow_kg_s", "cp_J_kgK",
                                          "measured_Q_W", "hydraulic_W", "conduction_bound_W", "bound_status",
                                          "rock_model_W")}
        terms = [num(t.get(k)) for k in ("measured_Q_W", "rock_model_W", "conduction_bound_W", "hydraulic_W",
                                         "mass_flow_kg_s", "cp_J_kgK")]
        out.append(derive(keep, *terms))
    return out


def well_5832_declared():
    out = []
    for w in rule.read(rule.REPO/"validation/forge58-32/scores/windows.csv"):
        for flow in ("primary", "secondary"):
            if not w[f"{flow}_energy_class"]:
                continue
            q, limit = num(w[f"{flow}_measured_heat_W"]), num(w[f"{flow}_energy_limit_W"])
            mdot, cp = num(w[f"{flow}_mass_flow_kg_s"]), num(w["cp_J_kgK"])
            rock, hyd = num(w[f"{flow}_rock_bound_W"]), num(w[f"{flow}_hydraulic_power_W"])
            out.append(dict(sample_id=w["sample_id"], time=w["time"], bha=w["bha"], bit_ft=w["bit_ft"], flow=flow,
                            flow_gpm=w["flow_primary_gpm" if flow == "primary" else "flow_pason_gpm"],
                            inlet_C=w["inlet_C"], return_C=w["measured_C"], rise_K=num(w["measured_C"])-num(w["inlet_C"]),
                            spp_psi=w["spp_psi"], mass_flow_kg_s=mdot, cp_J_kgK=cp, measured_Q_W=q,
                            rock_bound_W=rock, hydraulic_W=hyd, limit_W=limit, ratio=q/(rock+hyd),
                            ratio_to_limit=q/limit, energy_class="energy-"+w[f"{flow}_energy_class"],
                            offset_K=rule.offset_K(q, limit, mdot, cp), rotary_to_limit_W=q/rule.MARGIN-(rock+hyd),
                            allowed_rise_K=limit/(mdot*cp)))
    return out


def median(values):
    values = [v for v in values if math.isfinite(v)]
    return float(np.median(values)) if values else ""


def summary(rows, group):
    out = []
    for key in sorted({r[group] for r in rows}, key=lambda k: (len(str(k)), str(k))):
        sel = [r for r in rows if r[group] == key]
        done = [r for r in sel if r["energy_class"] != UNCLASSIFIED]
        rot = [r for r in sel if r["rotary_class"] != UNCLASSIFIED]
        out.append({group: key, "windows": len(sel), "classified": len(done),
                    "inconsistent": sum(r["energy_class"] == "energy-inconsistent" for r in done),
                    "rotary_classified": len(rot),
                    "rotary_inconsistent": sum(r["rotary_class"] == "energy-inconsistent" for r in rot),
                    "measured_Q_MW_median": median([num(r["measured_Q_W"])/1e6 for r in done]),
                    "hydraulic_MW_median": median([num(r["hydraulic_W"])/1e6 for r in done]),
                    "rock_bound_MW_median": median([num(r["rock_bound_W"])/1e6 for r in done]),
                    "rise_K_median": median([num(r["rise_K"]) for r in done]),
                    "ratio_median": median([num(r["ratio"]) for r in done]),
                    "ratio_to_limit_max": max((num(r["ratio_to_limit"]) for r in done), default=""),
                    "offset_K_max": max((num(r["offset_K"]) for r in done), default="")})
    return out


def share_row(label, rows, cls="energy_class"):
    done = [r for r in rows if r[cls] != UNCLASSIFIED]
    flagged = sum(r[cls] == "energy-inconsistent" for r in done)
    return dict(well=label, classified=len(done), inconsistent=flagged, share=flagged/len(done) if done else "")


def small_rise(label, rows):
    done = [r for r in rows if r["energy_class"] != UNCLASSIFIED and num(r["measured_Q_W"]) > 0]
    x = float(np.median([1/num(r["ratio_to_limit"]) for r in done]))
    near = [r for r in done if abs(num(r["offset_K"])) <= 0.5]
    return dict(well=label, classified=len(done), median_limit_over_Q=x, rise_at_0p5K_from_limit_K=0.5/abs(1-x),
                windows_within_0p5K=len(near),
                rise_K_range_within_0p5K=(f"{min(num(r['rise_K']) for r in near):.2f} to "
                                          f"{max(num(r['rise_K']) for r in near):.2f}") if near else "",
                inconsistent_within_0p5K=sum(r["energy_class"] == "energy-inconsistent" for r in near))


def main():
    b, a = well_16b(), well_16a()
    s, d = well_5832_settings(), well_5832_declared()
    rule.write(HERE/"forge16b/energy_balance.csv", b)
    rule.write(HERE/"forge16a/energy_balance.csv", a)
    rule.write(HERE/"forge58-32/energy_balance_5632_settings.csv", s)
    rule.write(HERE/"forge58-32/declared_classes.csv", d)
    rule.write(HERE/"forge16b/summary.csv", summary(b, "run"))
    rule.write(HERE/"forge16a/summary.csv", summary(a, "run"))
    rule.write(HERE/"forge58-32/summary_5632_settings.csv",
               summary([r | {"bha_flow": f"{r['bha']} {r['flow']}"} for r in s], "bha_flow"))
    c5632 = rule.read(rule.DIAGNOSIS/"classification.csv")
    shallow = [r | {"rotary_class": UNCLASSIFIED} for r in c5632 if r["bha"] in ("2", "3", "4", "5")]
    deep = [r | {"rotary_class": UNCLASSIFIED} for r in c5632 if r["bha"] not in ("2", "3", "4", "5")]
    shares = [share_row("56-32 assemblies 2 to 5 (committed)", shallow),
              share_row("56-32 assemblies 6 to 11 (committed)", deep)]
    for flow in ("primary", "secondary"):
        shares.append(share_row(f"58-32 declared, {flow} flow", [r for r in d if r["flow"] == flow]))
    for flow in ("primary", "secondary"):
        shares.append(share_row(f"58-32 under the 56-32 settings, {flow} flow", [r for r in s if r["flow"] == flow]))
    for label, rows in (("16B", b), ("16A", a)):
        shares.append(share_row(label, rows))
        shares.append(share_row(label+" with rotary power", rows, "rotary_class"))
    rule.write(HERE/"flagged_shares.csv", shares)
    rule.write(HERE/"small_rise.csv", [small_rise("58-32 declared, primary flow", [r for r in d if r["flow"] == "primary"]),
                                       small_rise("58-32 under the 56-32 settings, primary flow",
                                                  [r for r in s if r["flow"] == "primary"]),
                                       small_rise("16B", b), small_rise("16A", a)])
    for r in shares:
        print(r)


if __name__ == "__main__":
    main()
