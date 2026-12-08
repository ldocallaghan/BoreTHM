# Cooling counterfactuals: declaration

This file declares a calculation before any of its counterfactual cases is run. It asks what a mud chiller and an insulating internal coating on the drill pipe would have changed in BoreTHM's calculated temperatures on two FORGE wells whose temperatures were forecast blind, and whether BoreTHM gives bottom-hole temperatures of the size NOV reports for a well in South Texas. Every result it produces is a calculation. No declared prediction, target or score changes.

## Sources of the two measures

**Mud chiller.** NOV reported a case in South Texas in which a two-stage mud chiller lowered the mud temperature at surface from 61.7 °C to 32.2 °C on average, a drop of 29.5 K (Geothermal Rising blog, "Keeping tools cool to reach hotter geothermal wells", 18 March 2026). With the chiller alone the bottom-hole temperature was about 186 °C, with the undisturbed formation near 196 °C. With the chiller and TK Drakōn coated drill pipe the bottom-hole circulating temperature averaged 159 °C. The blog gives no depth, well geometry, flow rate, mud or coated length.

**Coating.** TK Drakōn is an internal drill-pipe coating made by NOV Tuboscope. BoreTHM already models it as the pipe type `well_geometry.TK_DRAKON`: a layer 0.635 mm thick at 0.162 W/(m K) inside the steel, from NOV's 2024 flyer, which gives a thickness of 20 to 30 mil (0.508 to 0.762 mm, `TK_DRAKON_THICKNESS`). `site_evaluation.COATING_RATINGS` gives NOV's rating of 204 °C "provided that circulation is maintained". This calculation takes these values from NOV and tests nothing about the product.

## Model

Each FORGE window is run with the forecast script of its well at the commit that made the declared forecast: `13aa9b7` for 78B-32 and `a2cb31b` for 58-32 (from each prediction manifest). Both commits define `TK_DRAKON`. BoreTHM 1.9.0 is installed from the `v1.9.0` tag, whose `model1_coupled.py`, `physics.py`, `well_geometry.py`, `fluids.py`, `rock_response.py`, `wall_thermal.py` and `site_evaluation.py` have the SHA-256 hashes recorded in both manifests (calculated). Python is 3.12.13, as recorded in both manifests. The physics is the v1.9.0 default, the declared primary predictor of both wells.

The 78B-32 input `survey-source.csv` is stored with LF line endings by the repository's `.gitattributes`. The declared forecast hashed it with CRLF row endings: restoring CRLF at the end of each CSV row gives the manifest's SHA-256 exactly (calculated). The survey reader parses both forms to the same values.

Case A, run this way, must reproduce the declared return, bit and sensor temperatures of every window to 0.01 K before any other case is run. It was run before this file was committed and gives the declared values exactly, with a largest difference of 0 K, on all 209 windows of 78B-32 and all 760 of 58-32 (calculated).

## Windows

**78B-32.** Every window with a converged declared v1.9.0 prediction in `validation/forge78b-32/predictions-v1.9.0/predictions.csv`: 209 windows. Each row has the `part_a`, `part_b_eye` and `part_b_return` flags of `thermal/samples/windows.csv`, and a flag for each window scored in `scores/part-b-return-windows.csv` and `scores/part-b-eye-windows.csv`.

**58-32.** Every window scored in `validation/forge58-32/scores/windows.csv`: 760 windows, at the primary (scaled) flow of the declared headline.

## Cases

| Case | Inlet | Drill pipe |
|---|---|---|
| A, as declared | recorded | as declared |
| B, chilled | recorded minus 29.5 K, not below 20 °C | as declared |
| C, coated | recorded | TK Drakōn, 0.635 mm |
| D, chilled and coated | as B | as C |
| D at 0.508 mm | as B | TK Drakōn, 0.508 mm |
| D at 0.762 mm | as B | TK Drakōn, 0.762 mm |

**Chilled inlet.** The inlet of case B is the larger of the recorded inlet less 29.5 K and the lesser of the recorded inlet and 20 °C. A recorded inlet already below 20 °C is left as recorded. The drop of 29.5 K is NOV's reported mean. The floor of 20 °C is a declared assumption, with no source. The pumped volume of each window is the declared one; the mass flow follows from the fluid density at the case's inlet temperature, as the forecast scripts compute it.

**Coated drill pipe.** Only the drill pipe is coated, since NOV coats drill pipe. The drill pipe is the top string segment, above every component of the window's bottom-hole assembly (BHA), as listed on the BHA sheet (78B-32) or in the component table (58-32). Its length is calculated from that list with the forecast's own rule, and the run stops with an error if the top segment differs from it. The walls of the heavy-weight pipe, the collars and every other assembly component are as declared. A component that the declared forecast gives the drill-pipe envelope for want of a recorded bore also stays uncoated. The 58-32 assembly BHA 1 has no component table, so its declared string is drill pipe to the bit; it is coated to the bit, and its 6 windows are flagged.

The coating is a layer at 0.162 W/(m K) inside the declared steel bore, which narrows the bore by twice its thickness, as in `TK_DRAKON`. The declared hydraulic joint of the pipe is kept. The thermal joint fraction stays at zero, as declared, so the coating covers the full length of the drill pipe in the heat calculation.

## Outputs

For each window and case:

- the bottom-hole circulating temperature, the annulus fluid temperature at the bit (`Tu` at total depth);
- the bit temperature, the drill-string fluid delivered to the bit (`T_bottom_delivered`), which is the declared `_bit_C`;
- for 78B-32, the drill-string fluid temperature at the sensor of the measurement-while-drilling (MWD) tool, the declared `_sensor_C`;
- the surface return temperature, the declared `_return_C`;
- the change of each from case A for the same window, case minus A;
- the solver status. A run that does not converge is kept with its reason.

The cases are summarised by assembly with the median change and its range.

## Comparison with the model's error

The model's error at a position is the declared score of v1.9.0 on the same windows: the root mean square error (RMSE) and the mean error (bias, prediction minus measurement).

- 78B-32 return: the windows scored in `scores/part-b-return-windows.csv`.
- 78B-32 downhole sensor: the windows scored in `scores/part-b-eye-windows.csv`, the `EYE TEMP` channel of the Scientific Drilling tool on BHA 14 and 15. The part A scores of the SLB `MWD Temp` channel are outside the files this analysis reads, so the downhole error of 78B-32 is the EYE error.
- 58-32 return: the windows scored in `scores/windows.csv`, primary flow.

No measurement exists at the bit or in the annulus at the bit. The change there is set beside the error of the nearest measured position, the downhole sensor on 78B-32 and the return on 58-32, and that comparison is labelled inferred. A change is called smaller than the model's error where the absolute median change is smaller than the RMSE.

## Synthetic wells like NOV's

The wells are built with the reference hydraulic programme (`programme.HydraulicProgramme.reference_programme`) and solved with `model1_coupled.solve_seeded`, as `site_evaluation.circulate` does. Each well is vertical to a kick-off point, builds to 90 degrees at a constant rate, reaching its true vertical depth at 90 degrees, and continues horizontally for its lateral length. Every combination of the values below is run and reported.

| Quantity | Values | Source |
|---|---|---|
| Formation temperature at total depth | 196 °C | NOV's undisturbed formation |
| Surface temperature | 15 °C | `geo_constants.SURFACE_TEMP` |
| Geotherm | linear from surface to total depth, constant along the lateral | declared |
| True vertical depth | 3.5, 4.5 and 5.5 km | declared range |
| Lateral length | 2, 4 and 8 km | declared range; the blog says laterals approach 8 km |
| Build rate | 3 degrees per 30 m | declared assumption, no source |
| Flow rate | 1.5, 2.0 and 2.5 m³/min at surface | declared range |
| Rate of penetration, constant while drilling from surface with continuous circulation | 2 m/h and 20 m/h | 2 m/h is `geo_constants.ROP`, the package's rate for hard granite; 20 m/h is a declared assumption for a sedimentary lateral, with no source |
| Drilling fluid | `fluids.Mud` at 1,200 kg/m³ (10.0 lb/gal) with the package's default rheology (plastic viscosity 27 cP and yield point 28 lbf/100 ft² at 80 °F, Anawe and Folayan 2018) | package model; the density is a declared assumption |
| String and hole | the reference programme's: 5-1/2 in drill pipe (Wu et al. 2025, Table 5) with its tool joints, 223 m of heavy-weight pipe, then 143.8 m of collars, the reference MWD pulser and MWD collar, and the bit; Wu et al.'s casings with the conductor, surface and intermediate shoes at the lesser of 100, 1,000 and 4,000 m and 5, 25 and 50 % of the true vertical depth, and 0.22 m open hole below | package defaults |
| Bit nozzles | 7.759 × 10⁻⁴ m², eight 14/32 in nozzles | `model1_coupled.BIT_TFA_DEFAULT` |
| Bit-face heat | 30 kW | `site_evaluation.Q_FACE_SITE` |
| Rock | 2.5 W/(m K) and 2.7 MJ/(m³ K) | package defaults, granite values |
| Inlet, cases A and C | 61.7 °C | NOV's chiller inlet |
| Inlet, cases B and D | 32.2 °C | 61.7 °C less 29.5 K |
| Drill pipe, cases C and D | `TK_DRAKON` layers on the reference pipe, 0.635 mm, with 0.508 and 0.762 mm on case D | NOV flyer via `well_geometry` |

One web search found no published South Texas horizontal well design that gives both hole and drill-pipe sizes, so the package defaults are used for the string and hole.

**Oil-based mud.** The package has no oil-based fluid model in 1.9.0 or on `main`. A run with one would need a new fluid model, which is a change to model code, so the oil-based mud is not run.

**Comparison with NOV's case.** A combination is reported as matching NOV's chiller-only case when its case B bottom-hole circulating temperature is within 5 K of 186 °C, and NOV's chiller and coating case when its case D value is within 5 K of 159 °C. The tolerance of 5 K is declared here. The range is not fitted: no value above is chosen or changed after a result is seen, and every combination is reported.

## Not covered

Connections, trips, pumps-off periods and shut-ins; the coating's own temperature limit; heat from the BHA's tools, which is zero in the declared forecasts (the motor differential pressure of 78B-32 is withheld for a later test and no rotary power is supplied); and any change to the model's error that a chilled inlet or a coated pipe might bring.
