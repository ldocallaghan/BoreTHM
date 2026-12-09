# Entry 16 protocol: laminar annulus flow under chilled mud

This protocol is committed before any calculation of this entry other than the reproduction of the ten wells. It fixes the runs and their outputs, and states what each result will be taken to mean. The calculations use BoreTHM 1.9.1 at `187d9ad` on Python 3.14.4 with the lock file's packages. No file under `src/` changes, and no default, declared prediction, target or score changes.

## Background

In the synthetic wells of the [cooling counterfactuals](../../cooling-counterfactuals/README.md), chilling the inlet by 29.5 K lowered the bottom-hole circulating temperature (BHCT), the annulus fluid temperature at the bit, by 53.64 to 102.23 K in ten wells (calculated, `synthetic/chiller-drops.csv`). Nine of the ten circulate 1.5 m³/min. The energy balances put most of the change in the heat passing from the annulus into the drill string (calculated). In seven of the ten, the share of annulus length in laminar flow rose from 22–35 % to 96–100 % once the mud was chilled (calculated). That this change of flow regime causes the drop is inferred, and this entry tests it.

## Terms

The annulus films of the default physics are calculated by `model1_coupled.annulus_films` (annulus model `'herschel-bulkley-erge'`).

- **Generalised Reynolds number.** The Reynolds number of the Herschel-Bulkley slot model of Founargiotakis et al. (2008), `fluids.hb_annulus`, at the local temperature and pressure.
- **Re1 and Re2.** The start and end of the laminar to turbulent transition on that number, from Erge et al. (2015) at the local diameter ratio (`fluids.transition_band`, band `'erge'`).
- **Blend.** The weight given to the turbulent film coefficient: 0 below Re1, 1 above Re2, linear in the generalised Reynolds number between them. The laminar film coefficients are the fully developed values of Lundberg, Reynolds and Kays (1963). The turbulent ones are Gnielinski's annulus correlation on the plastic viscosity.
- **Inner-wall and outer-wall films.** The annulus film coefficients at the drill-string wall and at the hole wall.
- **Bore film.** The film coefficient inside the string, `model1_coupled.h_dittus`, with Nu = 4.36 below a Reynolds number of 2300.
- **Laminar share.** The fraction of annulus length, from surface to bit on a 1 m grid, where the blend is below 0.5. The share used in `chiller-drops.csv` is different: it counts only string pieces that are laminar along their whole length (`energy.pump`). Both are reported for the ten wells so that the two can be compared.
- **Chiller drop.** BHCT of case A minus BHCT of case B.

**The default rheology and its temperature dependence.** `fluids.Mud(1200)` reports a plastic viscosity (PV) of 27 mPa s at 26.7 °C and a yield point (YP) of 28 lbf/100 ft². Under the default physics the annulus uses `fluids.with_default_rheology`, which converts these to a power law with no yield stress through R600 = 2 PV + YP and R300 = PV + YP: n = 0.576 and K at the reference state (calculated from the code). PV follows water's viscosity with temperature. K is scaled by PV(T)/PV(26.7 °C) and n is fixed, so the whole stress at a given shear rate, including the part that comes from YP, scales with PV(T) (from the code). The yield point stored on the mud is constant, but it does not enter the films separately. In this protocol "YP scaled with PV" is therefore the default, and "YP constant" is the diagnostic setting.

## The runs

The ten wells are the rows of `chiller-drops.csv`. Each is defined by `run_synthetic.py` and `cases.py` of the cooling counterfactuals, with the default mud `fluids.Mud(1200)` and no coating.

| TVD (km) | Lateral (km) | Flow (m³/min) | Rate of penetration (m/h) |
|---|---|---|---|
| 3.5 | 2 | 1.5 | 2 |
| 3.5 | 2 | 1.5 | 20 |
| 3.5 | 2 | 2.0 | 2 |
| 3.5 | 4 | 1.5 | 2 |
| 4.5 | 2 | 1.5 | 2 |
| 4.5 | 2 | 1.5 | 20 |
| 4.5 | 4 | 1.5 | 2 |
| 5.5 | 2 | 1.5 | 2 |
| 5.5 | 2 | 1.5 | 20 |
| 5.5 | 4 | 1.5 | 2 |

Case A has the recorded inlet of 61.7 °C and case B the chilled inlet of 32.2 °C. In step 0, cases A and B of all ten wells were reproduced with 1.9.1. Every BHCT, return and bit temperature agrees with `synthetic/cases.csv` within 0.005 K, which is the rounding of that file (calculated).

## Step 2: mechanism

**Profiles.** For cases A and B of each well, on a 10 m grid along the annulus and at the bit:

- the generalised Reynolds number, Re1, Re2 and the blend;
- PV, K, n and YP;
- the inner-wall and outer-wall films, and the bore film with its Reynolds number;
- the conductance per unit length from annulus to string and from rock to annulus (`model1_coupled.conductances`);
- the heat flow per unit length from annulus to string and from rock to annulus.

**Totals.** For each well and case:

- the laminar share and the piece share of `energy.pump`;
- the length-weighted mean blend;
- the heat from annulus to string and from rock to annulus, integrated over the well.

**Diagnostic runs of case B.** Each run patches a function inside the analysis script and is labelled diagnostic in the script and the README. None is a model.

| Run | What takes case A's value at each depth |
|---|---|
| 1 | The blend |
| 2 | The inner-wall film only |
| 3 | The outer-wall film only |
| 4 | The bore film only |

Case A's value comes from case A's converged solution, on a 1 m grid in measured depth, interpolated linearly. In run 1 the laminar and turbulent film values are still evaluated at case B's local state, and only their weights take case A's values. The friction heat and pressure loss of the annulus are left at case B's state in every run. Run 4 is added to the three runs of the brief, because the bore film lies in series with the inner-wall film between the annulus and the string.

For each well and run, the share of the drop removed is (BHCT of the run minus BHCT of B) divided by (BHCT of A minus BHCT of B).

## Step 3: sensitivity

For each well, cases A and B are rerun with one setting changed from the default at a time. With the default this gives eight settings and 160 solves.

| Setting | Values | Source |
|---|---|---|
| Annulus model | `'herschel-bulkley-erge'` (default), `'herschel-bulkley'`, `'v1.6.0'` | `model1_coupled.ANNULUS_MODELS` |
| PV at 26.7 °C, mPa s | 15, 27 (default), 40 | 27 is the package default, from Anawe and Folayan (2018). Across 187 committed FORGE mud reports (58-32, 56-32, 78B-32 and 16A), the median PV is 15 cP and the largest are 40 (56-32) and 43 (78B-32) (measured) |
| YP, lbf/100 ft² | 10, 28 (default), 45 | 28 is the package default, from Anawe and Folayan (2018). 10 lies between the 10th percentile (7) and the median (14) of the same FORGE reports (measured). 45 is the value set in the brief. It is above every committed FORGE report, whose largest YP is 31, so it has no measured FORGE counterpart |
| YP's temperature dependence | scaled with PV (default); constant (diagnostic) | Default from the code, as described above. Constant: n and K are recomputed at each local temperature from R600 = 2 PV(T) + YP and R300 = PV(T) + YP, with YP fixed at its reference value. This patches the mud's rheology in the script |

Changing PV or YP gives `fluids.Mud(1200, pv_ref=PV, yield_point=YP)`, with n and K following from the default conversion.

For each well and setting the table reports:
- the chiller drop;
- the laminar share in case B, with that in case A beside it.

It marks every setting in which the drop exceeds 44.25 K, 1.5 times the inlet drop.

## Step 4: applicability of the laminar treatment

These are calculations to report. No film coefficient changes because of them.

**Thermal entrance length.** For each laminar stretch of the annulus in cases A and B (a continuous length with blend below 0.5), the entrance length is about 0.05 Re Pr d_h. Here d_h is the hydraulic diameter, the outer diameter less the inner. Re Pr is the Péclet number ρ c_p V d_h / k, which does not depend on the viscosity. The constant 0.05 is the textbook value for laminar flow (Incropera et al., Fundamentals of Heat and Mass Transfer, section 8.2). Step 6 checks it against Shah and London (1978) and states the equation number.

The entrance length is compared with the stretch's length, measured upward from its lower end because the annulus flows upward. If the entrance length is half the stretch length or more, the fully developed Nusselt numbers understate the laminar films over most of that stretch (inferred).

If a published correlation for the thermally developing region of a concentric annulus can be read in full, the film it gives is reported as a calculation along each stretch. Candidates are Hirbodi, Yaghoubi and Warsinger (2022) and Gnielinski's chapter G2 of the VDI Heat Atlas. The one used is named.

**Rotation.** For the inner wall rotating at 60 and 120 rpm, in cases A and B along the annulus:
- the Taylor number, with the kinematic viscosity taken as the slot model's wall viscosity divided by density;
- its critical value for Taylor vortices at the local diameter ratio.

The definition and the critical value come from one cited source, named in the README. The same is done with the axial flow included, where a published criterion gives the critical value at the axial Reynolds number of these wells. The literature of step 6 gives how far inner-wall rotation raises heat transfer in laminar annular flow, for Newtonian and for yield-stress fluids.

## Step 5: evidence from FORGE

**Windows.**

| Well | Windows | Inputs and model call | Errors from |
|---|---|---|---|
| 78B-32 (thermal) | Rows of `thermal/samples/windows.csv` with complete inputs that are scored in part A (108) or in part B return (75) | `thermal/predict_thermal.py` at the forecast commit `13aa9b7`, as `cooling-counterfactuals/run_forge.py` calls it | `scores/part-a-windows.csv` (MWD) and `scores/part-b-return-windows.csv` (return), declared v1.9.0 predictions |
| 58-32 | The 760 scored windows of `scores/windows.csv` | `thermal/predict_thermal.py` at `a2cb31b`, as `run_forge.py` calls it | `scores/windows.csv`, primary v1.9.0 prediction (return) |
| 56-32 | Assemblies 6 to 11 scored in `scores/windows.csv` (265) | `predict_thermal.py`, circulation under physics v1.8.0 | `scores/windows.csv`, declared v1.8.0 prediction (return) |
| 16A | The 358 16A samples of `forge16b/s2/plan.json` | `scoreboard/scoreboard.py`, mode `current`, recorded mud (`blind_original`) | This entry's rerun against the sample's measured return |
| 16B | The 109 16B samples of the same plan | As 16A, once with the original mud (S1, `s1_original`) and once with the revised mud (S2) | As 16A |

Only 78B-32 and 58-32 have declared v1.9.0 forecasts. 56-32 has declared v1.8.0 predictions. 16A and 16B have none under the default physics, so their errors come from this entry's rerun.

For 78B-32, the only files read are those the brief permits: `thermal_protocol.md`, `thermal/` including `thermal/samples/windows.csv`, `predictions-v1.9.0/`, and the part A, EYE and return files in `scores/`. No file or column of 78B-32 whose name or heading mentions pressure, SPP, differential or ECD is read. Of 16B, only surface records are used. The Sanvean downhole channels of runs 11 to 16 are not read.

**Rerun.** Case A of each window is run with the recorded inlet under the default physics. The blend is captured on a 1 m grid from the solved annulus temperatures, using `fluids.hb_annulus` with the same arguments as `annulus_films`. Where a declared prediction exists, the rerun's return temperature is compared with it, and the largest difference is reported. The class of a window comes from the rerun, and its error from the declared prediction where one exists.

**Per window:**
- the blend at the bit;
- the laminar share;
- the length-weighted median blend.

**Classes:** laminar (median blend below 0.2), transitional (0.2 to 0.8) and turbulent (above 0.8).

**Errors by class.** For each well and class, the table gives the count, the bias (modelled minus measured) and the RMSE of the return temperature against the scored target. For 78B-32 it adds the MWD error of part A. For 16B, S1 and S2 are reported separately.

**Rotation.** The surface rotary speed of each window is the mean over the window of a committed rig record:

| Well | Record | Window |
|---|---|---|
| 78B-32 | `rpm` of `thermal/inputs/rig_inputs_10s.csv.gz` | `window_start` to `window_end` |
| 58-32 | `rpm` of `rig_inputs_10s.csv.gz` | `sample_start` to `sample_end` |
| 56-32 | `rpm` of `rig_inputs_10s.csv.gz` | `sample_start` to `sample_end` |
| 16A | `rpm` of `forge16a/rig_history_1min.csv` | 15 minutes either side of the sample time |
| 16B | `rotary_rpm` of `forge16b/pason_selected_1min.csv` | 15 minutes either side of the sample time |

Each class is split into rotating (mean above 20 rpm) and not rotating, and the same errors are reported.

**Small classes.** A well and class with fewer than five windows is reported with its count and no statistics. If no well has five laminar windows, FORGE cannot test the laminar treatment, and that is reported as the result.

## Step 6: literature

Published measurements of heat transfer or circulating temperature are reported:
- in laminar annular flow of drilling muds or other yield-stress fluids, with and without inner rotation;
- in any field case of a mud chiller at low flow, including NOV's Eagle Ford case (12 °C, 2015) as NOV publishes it.

Each source is given with:
- its full reference;
- what was measured and under what conditions;
- how it bears on the questions;
- whether it was read in full or only in abstract.

## What counts as each answer

**1. Mechanism.** For each well, the switch accounts for the drop if run 1 removes at least three quarters of it. It accounts for part of the drop if run 1 removes a quarter to three quarters, and for little of it below a quarter. The answer states how many of the ten wells fall in each group. Runs 2 to 4 say at which wall the change acts.

**2. Sensitivity.** The large drop depends on a setting if, at one of that setting's other values, the drop falls to 44.25 K or below in at least half of the wells where it exceeds 44.25 K under the default. The answer lists the settings that meet this, and the size of the change for each.

**3. Applicability.**
- **Entrance length.** The fully developed laminar films are taken to understate the films in case B if the entrance length is half the stretch length or more over at least half of the laminar length of case B, in at least half of the wells (inferred).
- **Rotation.** Rotation is taken to change the laminar flow if the Taylor number at 60 rpm exceeds its critical value over at least half of the laminar length of case B (inferred). The cited literature then gives the likely size of the change.
- In either case the answer names a candidate model change and the test that would decide it, and builds nothing.

**4. Evidence.**
- **Whether FORGE can test it.** FORGE can test the laminar treatment in a well with at least five scored laminar windows.
- **Bias by class.** Where it can, the difference in bias between laminar and turbulent windows is reported with an approximate 95 % interval from the window standard deviations. Windows close in time are not independent, so this interval is too narrow (inferred).
- **What counts as a difference.** The errors are taken to differ by class when that interval excludes zero in a well, and the answer states this with the caveat.
