# Energy check on 58-32, 16B and 16A: declaration

9 December 2026. This file fixes the method of a post-hoc analysis before any new classification or diagnostic is computed. Its commit is the record of that order. The analysis changes no declared prediction, target or score of any well, and 78B-32 is not part of it.

## The rule

The rule is the one written for the 56-32 diagnosis ([`../forge56-32/diagnosis/README.md`](../forge56-32/diagnosis/README.md), sections "Method" and "Classification rule (post-hoc)"), applied unchanged. For each window:

- the **measured heat gain** is Q = ṁ c̄_p (T_return − T_inlet). The mass flow ṁ is the volumetric flow times the mud density at the inlet temperature and surface pressure. The heat capacity c̄_p is the mean of nine values at temperatures spaced evenly from the inlet to the return, at surface pressure. Both come from `fluid_props` of the code named below for the well;
- the **hydraulic heat** H is the standpipe pressure times the volumetric flow;
- the **rock bound** R is the larger of two calculated upper limits on the heat the rock can give the fluid, `rock_model_W` and `conduction_bound_W`, defined below;
- the **limit** is 1.25 (R + H).

A window is **energy-inconsistent** when Q exceeds the limit and **energy-consistent** otherwise. A window without a standpipe pressure, flow, inlet or return is **unclassified**.

`rock_model_W` is a circulation solve on the well's code with the settings below, with friction heat and motor face heat switched off. It is ṁ c̄_p (T_return,model − T_inlet), with ṁ and c̄_p as for Q. If the solve fails, or reports `success` false, the window takes the conduction bound alone and the solver status is recorded.

`conduction_bound_W` is radial conduction from the formation into a wall at the inlet temperature, with no film, casing or cement:

∫ max(T_formation(z) − T_inlet, 0) / R_rock(t(z), r(z)) dz, from surface to the bit,

on 4,001 equally spaced points, where R_rock is the cylinder resistance of `borethm.rock_response.resistance`, r(z) the drilled radius and t(z) the smaller of the recorded exposure at that depth and one hour, and at least 1 s. `rock_response.py` has not changed since `6de7abe`; where a forecast commit predates it, the file is loaded from this checkout.

### Settings of the bounds

These are the 56-32 settings, chosen to raise the heat the rock can supply.

| Setting | Value |
|---|---|
| Formation temperature | the hotter of the well's declared profiles at each true vertical depth (TVD) |
| Casing and cement | none: open hole of the drilled diameter to surface |
| Exposure, `rock_model_W` | one hour at every depth |
| Exposure, `conduction_bound_W` | the recorded exposure, at most one hour and at least 1 s |
| Annulus film coefficient | multiplied by 100 |
| Rock conductivity | 3.087 W/(m K), the top of `K_ROCK_RANGE` |
| Rock volumetric heat capacity | 2,680 kg/m³ × 1,091.1 J/(kg K) |
| Friction and motor face heat | off |

### Rotary secondary

Turning the string adds mechanical work to the well that no bound above includes. Where a well's record gives surface torque and rotary speed with units stated in the file, a secondary classification adds the rotary power P_rot = 2π (N/60) T to the bound, with N in revolutions per minute and T the surface torque in N m. The secondary limit is 1.25 (R + H + P_rot). Where the units are not stated, the secondary is left out for that well.

### Quantities reported for every window

- the temperature rise, T_return − T_inlet;
- the ratio Q / (R + H), and the ratio of Q to the limit;
- the **offset to the limit**, δ = (Q − 1.25 (R + H)) / (ṁ c̄_p), in K. It is the change in the measured rise that puts the window on the limit, with ṁ, c̄_p, R and H unchanged. A positive δ is an excess and a negative δ a margin;
- the **rotary power to the limit**, Q / 1.25 − (R + H), in W: the rotary power that would put the window on the limit.

For each well the write-up gives the number of windows with |δ| ≤ 0.5 K, which a sensor offset of 0.5 K alone could move across the limit, and the rise 0.5 K / |1 − x| at the well's median ratio x of the limit to Q. At that rise a window with the median ratio lies 0.5 K from the limit.

## Code for the circulation rerun

| Well | Forecast commit | Code used | Reason |
|---|---|---|---|
| 56-32 | `ba56445` | `ba56445` | regression only |
| 58-32 | `a2cb31b` | `a2cb31b` | |
| 16B | `85f23db` | `85f23db`, with `validate_forge16b_wholewell.py` of `d4a4c12` loaded by path | the 16B runs built their geometry with that module, which `85f23db` lacks. Its SHA-256 and those of the `85f23db` package files equal the hashes recorded in [`../forge16b/s2/plan.json`](../forge16b/s2/plan.json) |
| 16A | `b9a8a93` | `85f23db` | `b9a8a93` has no 16A study module to build the geometry. The `b9a8a93` and `85f23db` package files both equal the hashes in [`../forge16a/evidence-manifest.json`](../forge16a/evidence-manifest.json), and the `85f23db` `validate_forge16a.py` equals the hash in the S2 plan, which replayed the 16A comparison |

Each commit runs in a worktree with an environment built from its own `requirements-lock.txt`.

## 58-32

**Classification.** The declared part D classification of the [58-32 protocol](../forge58-32/thermal_protocol.md) is kept as it stands: 693 consistent, 67 inconsistent and 61 unclassified on the primary flow, and 11 more inconsistent on the secondary flow only. It is rebuilt from the committed columns of [`../forge58-32/scores/windows.csv`](../forge58-32/scores/windows.csv) as a check. Its settings differ from those above: films × 1,000, a fixed one-hour exposure in the conduction bound, and the central rock conductivity of 2.497 W/(m K).

**Rotary secondary.** None. The Pason heading names `Surface Torq` and `Rotary Speed` and states no unit for either.

**Diagnostics** on the 67 primary and 11 secondary-only flagged windows. The surface record comes from the Pason files for 1 to 8 August 2017 in `1006.zip`, read by column. The one flagged window outside those days, on BHA 7 on 15 August, uses the committed tables only.

| Diagnostic | Calculation |
|---|---|
| D1 list | each flagged window by date, bit depth and assembly, with the rise, the excess heat Q − limit, δ and the rotary power to the limit |
| D2 same assembly, same days | medians of inlet, return, rise, flow and bit depth for the flagged and unflagged windows of the same assembly on the same days |
| D3 inlet and return | over the three hours either side of each flagged window, while Pason `Flow In` exceeds 300 US gal/min: the median of `Temp Out` − `Temp In` in K, and the correlation of their 10-minute means |
| D4 inlet and pit volume | over the same hours: the correlation of the 10-minute means of `Temp In` and `Pit Total`, and every change in `Pit Total` above 10 bbl within 30 minutes, with the inlet change over the same interval |
| D5 hour of day | the median `Temp In` by hour of day over 1 to 8 August while pumping, and the hours of the flagged windows |
| D6 flow | the primary and secondary classes of each flagged window; the factor f on the primary flow that puts each window on the limit, f Q = 1.25 (R + f H), with R at its primary-flow value; the report-to-Pason flow ratios of [entry 11's table A2](../model-development/entry-11/results/A2-report-comparison.csv) for August, beside the declared 0.70551 |
| D7 lag | the rise with the inlet taken one circulation earlier, T_return(t) − T_inlet(t − τ), where τ is the string and annulus volume over the flow, from the drilled diameter, the 3.340 in bore and the 4.000 in pipe; the same with 0.5 τ and 1.5 τ |
| D8 settings of the bound | the 56-32 rule with the settings above on the 58-32 inputs, for all 760 windows with complete inputs and both flows, on `a2cb31b` with the PT118 profile, the only declared 58-32 profile |
| D9 notes | the committed operations rows ([`operations-extended.csv`](../forge58-32/thermal/inputs/operations-extended.csv)) and mud reports ([`mud_reports.csv`](../forge58-32/mud_reports.csv)) for the flagged periods |

What each candidate cause predicts is listed below. A cause suggested from the results is labelled inferred, and more than one cause may apply.

- **An offset between the inlet and return sensors.** δ of a few tenths of a kelvin, with an interquartile range below 0.5 K across the flagged windows; flagged windows concentrated where the allowed rise, 1.25 (R + H) / (ṁ c̄_p), is smallest; the same median `Temp Out` − `Temp In` in D3 on flagged and unflagged days. Telling the inlet sensor from the return sensor needs a third reading, which the 58-32 record lacks.
- **An inlet record fault like 56-32's.** A step, gap or out-of-range run in `Temp In` near the flagged windows; a correlation of 10-minute means below 0.5 in D3 while the return varies; an inlet that changes with `Pit Total` (D4) or with the hour of day (D5) and not with the return; δ of several kelvin.
- **The flow scaling.** Flags that depend on the flow choice in D6, and August report-to-Pason ratios below 0.70551 by the fraction that removes the excess. The primary flow scales Pason `Flow In` by one constant from September rows.
- **Rotary power.** A rotary power to the limit within the range a top drive delivers at the recorded `Rotary Speed`; flagged windows with higher `Rotary Speed` or `Surface Torq` than unflagged windows of the same days. With no unit on the torque channel, this stays a comparison within the record.
- **An inlet that is changing.** The rule compares the inlet and the return at the same time, while the mud returning entered the well about one circulation earlier. If the inlet is falling, the simultaneous rise overstates the heat gain. D7 removing the excess points to this cause.
- **The settings of the bound.** D8 removing the flags points to the declared settings and away from the records.

## 16B

**Windows.** The 109 windows in [`../forge16b/candidate_samples.csv`](../forge16b/candidate_samples.csv). The inlet (`temp_in_F`), return (`temp_out_F`), flow (`flow_gpm`) and standpipe pressure (`spp_psi`) are its columns. No EYE, MWD or Sanvean temperature column is read.

**Mud.** Density for ṁ and c̄_p, and the rheology of the circulation solve, come from the nearest sample in [`../forge16b/mud_samples.csv`](../forge16b/mud_samples.csv) by sample time, in either direction, with ties to the earlier sample, as the 58-32 rule chooses mud. The density is from the nearest sample with a density, and the plastic viscosity (PV) and yield point (YP) from the nearest sample with both. Samples are taken from the same hole section: the 14.75 in hole before the intermediate casing was cemented at 21:50 on 3 May 2023, and the 9.5 in hole after it, as in the [S1 protocol](../forge16b/comparison_protocol_s1.md). Where no sample in the section has both PV and YP, the solve uses water rheology at the recorded density, the S2 rule. The `Mud` object is built as in the S2 runner.

**Formation.** The 16B protocols declare one profile, the 16A 216-day log by TVD on the 16B survey (`validate_forge16b.T_FORM`), so the hotter profile is that one.

**Geometry.** The string of each window from the S1 components and conductivity in the S2 plan, built by `validate_forge16b_wholewell.geometry`. The hole is opened at its drilled diameters: 22 in to 1,136 ft, 14.75 in to 4,837 ft and 9.5 in below.

**Exposure.** The 16B circulation history ([`circulation_history_10min.csv`](../forge16b/circulation_history_10min.csv)) through `validate_forge16b_wholewell.clock`, at each window's time.

**Rotary secondary.** `Top Drive Torque (kft_lb)` and `Top Drive Rotary (RPM)` from `16B_Pason.zip/10 Second Data.csv`, read by heading, averaged as a product over the rows in each window's source-row range that meet the drilling rule of the [S0 protocol](../forge16b/comparison_protocol.md) without its EYE rule: `Total Pump Output (gal_per_min)` above 300 and at most 2,000, bit within 5 ft of hole depth, and `On Bottom ROP (ft_per_hr)` above 1. A window with no such row with both channels finite is unclassified in the secondary.

## 16A

**Windows.** The 358 windows of the 16A comparison in [`../forge16a/circulation-primary.csv`](../forge16a/circulation-primary.csv): 135 Sanvean on-bottom windows and 223 return-only rig windows. A committed table lists them, so no 50 ft bins are formed.

**Inputs.** The 16A comparison takes the inlet and return from the depth-indexed final mud log, and so does this analysis. The rig channel `MUD TEMP` is outlet-like, and its position is unknown. From [`mud_log_by_depth.csv`](../forge16a/mud_log_by_depth.csv), at each window's bit depth, by linear interpolation in depth over valid rows:

- the inlet `temp_in_F` and the return `temp_out_F`, valid above 32 °F and below 300 °F, as in `validate_forge16a.mudlog`;
- the pump pressure `pump_pressure_psi`, valid when finite and positive;
- `rpm` and `torque_ft_lb`, valid when finite and not negative.

The inlet is a depth-indexed substitute for a time record. The flow is the comparison's own input at the window's time, as frozen in the S2 plan; the mud-log flow at the same depth is reported beside it. The depth to the nearest valid row of each channel is recorded.

**Mud.** The run's mean mud of the comparison (`mud_weight_ppg`, `pv_cP`, `yp_lbf_100ft2` in the S2 plan).

**Formation.** The hotter of the 216-day log and the 57-day log at each TVD, the 57-day log only within its measured depths. Beyond 10,740 ft MD the 216-day end value applies at greater depth, as in the comparison's primary.

**Geometry.** The string from `validate_forge16a.geometry` with the components in the S2 plan. The hole is opened at its drilled diameters: 20 in to 130 ft, the conductor's outside diameter, as in the 56-32 bound; 17.5 in to 1,629 ft; 12.25 in to 5,110 ft; and 8.75 in below.

**Exposure.** Observed circulation from [`rig_history_1min.csv`](../forge16a/rig_history_1min.csv), the circulating fraction times 60 s each minute, with the running maximum hole depth, as the S2 runner builds it.

**Rotary secondary.** The mud log's `rpm` and `torque_ft_lb`. The LAS file states `rev/min` and `lb-ft` for these curves.

## Diagnostics on 16B and 16A

Any window flagged on 16B or 16A gets D1 to D3, D5 and D7 as for 58-32, with these channels:

- 16B: `TEMP IN MANIFOLD (DEGREES)`, `TEMP OUT FLOW (DEGREES)`, `Total Mud Volume (barrels)` and `Total Pump Output (gal_per_min)` from `10 Second Data.csv`;
- 16A: the mud log by depth, the rig `Pit Volume Active` and `Flow In` from the 10-second rig record, and `MUD TEMP` as an outlet-like reading.

The committed operating notes of each well are reported for the flagged periods. If no window is flagged on a well, the write-up says so and gives the smallest margin between Q and the limit.

## Flagged shares

The results table has one row for each of these, with the windows classified, the number energy-inconsistent and the share, with and without rotary power where a secondary exists:

- 56-32 assemblies 2 to 5 and 6 to 11, from the committed classification;
- 58-32, declared, primary and secondary flow;
- 58-32 under the 56-32 settings (D8), primary and secondary flow;
- 16B;
- 16A.

## What is not done

No declared number is changed and no well is rescored on its consistent windows. The rule and its margin are not changed. The rule can flag a record that needs more heat than the well can supply. It cannot flag a record that needs too little.
