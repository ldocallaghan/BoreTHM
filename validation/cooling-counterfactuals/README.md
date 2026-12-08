# Cooling counterfactuals: mud chilling and coated drill pipe

This folder calculates what a mud chiller and an insulating internal coating on the drill pipe would have changed in BoreTHM's temperatures at the bit, at the downhole sensor and at the return, on the FORGE wells 78B-32 and 58-32, whose temperatures BoreTHM forecast blind. It also calculates the bottom-hole temperatures BoreTHM gives for a declared range of horizontal wells similar to the South Texas well in a case NOV published, and compares them with NOV's figures.

Every result here is a calculation with BoreTHM 1.9.0. None changes a declared prediction, target or score. Statements are labelled *measured* (read from a committed table of recorded values or declared scores), *calculated* (derived with a stated method) or *inferred* (supported by the calculations without being shown by them).

## Why

Mud chillers and insulated drill pipe are the industry's main means of keeping downhole tools inside their temperature rating. NOV reported a case in South Texas (Geothermal Rising blog, "Keeping tools cool to reach hotter geothermal wells", 18 March 2026): a two-stage chiller lowered the mud at surface from 61.7 °C to 32.2 °C on average; with the chiller alone the bottom-hole temperature was about 186 °C, against an undisturbed formation near 196 °C; with the chiller and TK Drakōn coated drill pipe the bottom-hole circulating temperature averaged 159 °C. The blog gives no depth, well geometry, flow rate, mud or coated length, so the case cannot be reproduced as a test.

## The coating

TK Drakōn is an internal drill-pipe coating made by NOV Tuboscope. Its properties here are NOV's, as the package already records them in `well_geometry.TK_DRAKON`: a layer 0.635 mm thick at 0.162 W/(m K), from NOV's 2024 flyer, which gives the thickness as 20 to 30 mil (0.508 to 0.762 mm). NOV rates it to 204 °C "provided that circulation is maintained" (`site_evaluation.COATING_RATINGS`). This calculation tests nothing about the product.

## Declaration

[declaration.md](declaration.md) was committed in `dfddcee` at 14:44:26 +01:00 on 8 December 2026, before any counterfactual case was run. It fixes these choices:

| Case | Inlet | Drill pipe |
|---|---|---|
| A, as declared | recorded | as declared |
| B, chilled | recorded minus 29.5 K, not below 20 °C | as declared |
| C, coated | recorded | TK Drakōn, 0.635 mm |
| D, chilled and coated | as B | as C |
| D at 0.508 and 0.762 mm | as B | TK Drakōn at that thickness |

- The 29.5 K drop is NOV's reported mean. The 20 °C floor is a declared assumption with no source.
- Only the drill pipe is coated: the string segment above every component of the bottom-hole assembly (BHA). Heavy-weight pipe, collars and the BHA are as declared. The coating is a layer inside the declared steel bore.
- The pumped volume is as declared; the mass flow follows from the density at the case's inlet temperature.
- Each FORGE window is run with its well's own forecast script at the forecast commit (`13aa9b7` for 78B-32, `a2cb31b` for 58-32), with BoreTHM 1.9.0 from the release, Python 3.12.13 and the v1.9.0 default physics.
- 78B-32: the 209 windows with a converged declared prediction. 58-32: the 760 scored windows, at the declared primary flow.

## Case A reproduces the declared forecasts

Case A gives the declared return, bit and sensor temperatures exactly, with a largest difference of 0 K, on all 209 windows of 78B-32 and all 760 of 58-32 (calculated, [reproduction.csv](reproduction.csv)). Every run on both wells converged: 1,254 on 78B-32 and 4,560 on 58-32, case A included (calculated).

## Quantities

- **Bit temperature**: the drill-string fluid delivered to the bit, the declared `_bit_C`.
- **Bottom-hole circulating temperature (BHCT)**: the annulus fluid at the bit. In every FORGE run it lies within 1.34 K of the bit temperature, so the tables below give the bit only; both are in `cases.csv`.
- **Sensor temperature** (78B-32): the drill-string fluid at the measurement-while-drilling (MWD) sensor, the declared `_sensor_C`.
- **Return temperature**: the annulus fluid at surface.
- **Change**: the case's value minus case A's, for the same window.

## 78B-32

The chiller lowers the inlet by a median 22.2 K, between 5.1 and 29.5 K, because the 20 °C floor sets the chilled inlet on 206 of the 209 windows, whose recorded inlets are 25.1 to 49.9 °C (calculated). Across all windows the return in case B falls by 0.88 to 0.99 K for each kelvin of inlet drop, and the bit by 0.40 to 1.09 K (calculated).

Median change by assembly, K (calculated, [78b-32/by-assembly.csv](78b-32/by-assembly.csv)). BHA 11 and 21 have no MWD tool.

| BHA | Windows | B bit | B sensor | B return | C bit | C sensor | C return | D bit | D sensor | D return |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 209 | −18.39 | −18.99 | −20.59 | −16.56 | −16.16 | 0.78 | −32.27 | −31.89 | −18.83 |
| 1 | 3 | −9.43 | −9.43 | −9.38 | 0.00 | 0.00 | 0.00 | −9.42 | −9.43 | −9.37 |
| 3 | 21 | −23.20 | −23.20 | −22.45 | 0.00 | 0.00 | 0.01 | −23.20 | −23.20 | −22.42 |
| 4 | 19 | −26.30 | −26.31 | −25.65 | 0.02 | 0.02 | 0.03 | −26.28 | −26.28 | −25.62 |
| 6 | 29 | −11.74 | −11.74 | −11.68 | −7.05 | −7.05 | 0.24 | −19.11 | −19.11 | −11.43 |
| 7 | 62 | −14.53 | −14.53 | −15.14 | −16.28 | −16.28 | 0.77 | −32.00 | −32.00 | −14.29 |
| 9 | 1 | −11.09 | −11.10 | −11.79 | −22.52 | −22.52 | 1.13 | −34.77 | −34.78 | −10.59 |
| 10 | 25 | −20.51 | −20.51 | −22.75 | −26.02 | −26.02 | 1.40 | −49.42 | −49.42 | −21.21 |
| 11 | 3 | −3.46 | | −6.44 | −50.01 | | 6.21 | −56.55 | | 0.20 |
| 14 | 22 | −21.71 | −21.71 | −24.92 | −32.79 | −32.79 | 1.82 | −59.91 | −59.92 | −22.82 |
| 15 | 23 | −21.55 | −21.55 | −26.29 | −42.55 | −42.55 | 2.55 | −69.95 | −69.96 | −23.20 |
| 21 | 1 | −2.07 | | −4.79 | −88.68 | | 8.14 | −93.26 | | 3.61 |

The coating alone changes the bit temperature by at most 0.19 K on BHA 1, 3 and 4, which have 0 to 625 m of drill pipe, and lowers it by a median 42.55 K on BHA 15, with 2,013 to 2,268 m (calculated). In case C the return changes by 0 to +8.14 K: heat that the coating stops from entering the string stays in the annulus (inferred). The two largest changes at the bit, on BHA 11 (−50.01 K) and BHA 21 (−88.68 K), come with mass flows of 19.2 to 21.6 kg/s, against 33.8 to 68.5 kg/s on the other assemblies (calculated). BHA 21 runs the 3.5 in pipe whose weight the forecast protocol flags as unchecked.

## 58-32

The chiller lowers the inlet by a median 25.5 K, between 14.4 and 29.5 K; the floor sets the chilled inlet on 528 of the 760 windows, whose recorded inlets are 34.4 to 63.5 °C (calculated). The return in case B falls by 0.92 to 1.00 K for each kelvin of inlet drop, and the bit by 0.99 to 1.15 K (calculated).

Median change by assembly, K (calculated, [58-32/by-assembly.csv](58-32/by-assembly.csv)):

| BHA | Windows | B bit | B return | C bit | C return | D bit | D return |
|---|---:|---:|---:|---:|---:|---:|---:|
| all | 760 | −25.25 | −24.33 | 0.01 | 0.07 | −25.25 | −24.24 |
| 1 | 6 | −17.39 | −17.33 | 0.01 | 0.01 | −17.38 | −17.32 |
| 2 | 105 | −28.64 | −28.00 | 0.03 | 0.03 | −28.61 | −27.96 |
| 3 | 63 | −29.33 | −28.32 | 0.03 | 0.04 | −29.30 | −28.27 |
| 5 | 92 | −29.25 | −28.10 | 0.05 | 0.06 | −29.20 | −28.03 |
| 6 | 10 | −29.23 | −28.02 | 0.05 | 0.07 | −29.18 | −27.94 |
| 7 | 42 | −22.75 | −21.74 | 0.04 | 0.07 | −22.72 | −21.67 |
| 8 | 61 | −21.85 | −19.56 | −1.24 | 0.11 | −21.80 | −19.47 |
| 9 | 52 | −19.50 | −18.42 | −0.00 | 0.06 | −19.50 | −18.36 |
| 10 | 158 | −20.19 | −19.11 | 0.01 | 0.07 | −20.17 | −19.04 |
| 11 | 55 | −22.37 | −21.18 | 0.01 | 0.07 | −22.35 | −21.09 |
| 13 | 7 | −28.17 | −26.42 | −0.02 | 0.08 | −28.20 | −26.33 |
| 17 | 67 | −27.04 | −25.27 | −0.04 | 0.08 | −27.08 | −25.18 |
| 18 | 31 | −28.81 | −26.89 | −0.05 | 0.08 | −28.86 | −26.79 |
| 20 | 11 | −28.56 | −26.60 | −0.06 | 0.09 | −28.62 | −26.50 |

On 58-32 the coating alone changes the median bit temperature of each assembly by 1.24 K or less, with up to 2,154 m of drill pipe coated (calculated). In the declared forecast the fluid in the string gains a median of 0.2 to 3.1 K between inlet and bit by assembly, against a median of 21.8 K over all 78B-32 windows, and the return is 0.9 to 7.2 K above the inlet (calculated from case A). So on 58-32 the model moves little heat across the drill-pipe wall for the coating to reduce (inferred).

The three thicknesses of case D give median changes at the bit of −31.71, −32.27 and −32.67 K on 78B-32, and −25.26, −25.25 and −25.25 K on 58-32, for 0.508, 0.635 and 0.762 mm (calculated).

## The changes beside the model's error

The error at a position is the declared v1.9.0 score on the same windows: the root mean square error (RMSE) and the bias, the mean of prediction minus measurement, both calculated from the committed score tables. No measurement exists at the bit, so a change at the bit is compared with the error of the nearest scored position, and that comparison is inferred. The full table, by assembly and for every case, is [error.csv](error.csv).

| Well | Scored at | Windows | RMSE, K | Bias, K | Median change at that position, B / C / D, K |
|---|---|---:|---:|---:|---|
| 78B-32 | return | 75 | 2.25 | −1.38 | −24.32 / 1.85 / −22.10 |
| 78B-32 | EYE sensor | 32 | 19.23 | 0.10 | −21.17 / −36.62 / −60.87 |
| 58-32 | return | 760 | 1.95 | −1.18 | −24.33 / 0.07 / −24.24 |

The 78B-32 downhole error is that of the `EYE TEMP` channel of the Scientific Drilling tool on BHA 14 and 15. The part A scores of the SLB `MWD Temp` channel are outside the files this analysis reads.

- **Return.** The chiller's change at the return, −24.32 K on 78B-32 and −24.33 K on 58-32, is 10.8 and 12.5 times the RMSE. The coating's change at the return, 1.85 K on 78B-32 and 0.07 K on 58-32, is smaller than the RMSE on both wells, and on 78B-32 it is of the size of the bias, −1.38 K. By assembly on 78B-32 the coating's change at the return is smaller than the RMSE on BHA 9, 10 and 14, and larger on BHA 11, 15 and 21 (calculated).
- **Downhole sensor, 78B-32.** The RMSE of 19.23 K is of the size of the chiller's change at the sensor, −21.17 K. On BHA 15 the chiller's change, −21.16 K, is smaller than that assembly's RMSE of 22.24 K. The coating's change, −36.62 K, and the combined change, −60.87 K, are 1.9 and 3.2 times the RMSE (calculated).
- **Bit, by inference.** On 78B-32 the median changes at the bit and at the sensor agree to within 0.01 K on every assembly with a sensor (calculated), so the sensor's error is the nearest guide to the error at the bit. On 58-32 the only scored position is the return, at surface, with the bit up to 2,295 m below it, so the return's error of 1.95 K says little about the error at the bit (inferred).

## Synthetic wells like NOV's

Each well is vertical to a kick-off point, builds at 3 degrees per 30 m and reaches its true vertical depth at 90 degrees, then continues horizontally. The formation is 196 °C at that depth, on a linear geotherm from 15 °C at surface. The string, casing, bit nozzles and rock are the package's reference programme and defaults, the mud is the package's water-based mud at 1,200 kg/m³, and the well is drilled from surface at a constant rate with continuous circulation. Case A takes NOV's 61.7 °C at the inlet and case B its 32.2 °C. The declaration gives each value and its source. No oil-based mud was run, because the package has no oil-based fluid model and adding one is a change to model code.

All 324 runs report converged (calculated, [synthetic/cases.csv](synthetic/cases.csv)). One of them is spurious: case B at 3.5 km depth, 8 km lateral, 2.5 m³/min and 2 m/h gives 465.61 °C in the annulus at the bit and a return of 49.86 °C, while case A of the same well gives 230.00 °C at the bit and a return of 70.41 °C. The solver's test of convergence accepts temperatures up to 480 °C. The row is kept as run, and no other run has a case B above its case A.

BHCT, °C (calculated). Combinations within 5 K of NOV's 186 °C (case B) or 159 °C (case D) are in bold.

| Depth, km | Lateral, km | Flow, m³/min | Rate, m/h | A | B | C | D |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 3.5 | 2 | 1.5 | 2 | 125.27 | 55.77 | 97.35 | 52.31 |
| 3.5 | 2 | 1.5 | 20 | 158.05 | 62.29 | 119.14 | 57.70 |
| 3.5 | 2 | 2.0 | 2 | 168.54 | 113.63 | 104.48 | 72.36 |
| 3.5 | 2 | 2.0 | 20 | 177.75 | 148.05 | 114.98 | 91.78 |
| 3.5 | 2 | 2.5 | 2 | 172.53 | 153.79 | 99.18 | 74.59 |
| 3.5 | 2 | 2.5 | 20 | 180.03 | 167.30 | 107.38 | 85.10 |
| 3.5 | 4 | 1.5 | 2 | 172.94 | 70.71 | 130.12 | 65.01 |
| 3.5 | 4 | 1.5 | 20 | 186.92 | 145.16 | 146.85 | 110.48 |
| 3.5 | 4 | 2.0 | 2 | 194.45 | 166.67 | 125.42 | 103.12 |
| 3.5 | 4 | 2.0 | 20 | 197.90 | **183.71** | 137.10 | 119.80 |
| 3.5 | 4 | 2.5 | 2 | 202.32 | 191.56 | 117.87 | 96.50 |
| 3.5 | 4 | 2.5 | 20 | 203.83 | 197.32 | 127.88 | 109.24 |
| 3.5 | 8 | 1.5 | 2 | 202.10 | **181.25** | 166.70 | 139.51 |
| 3.5 | 8 | 1.5 | 20 | 203.06 | 195.36 | 176.72 | **161.12** |
| 3.5 | 8 | 2.0 | 2 | 215.26 | 207.40 | 158.79 | 145.07 |
| 3.5 | 8 | 2.0 | 20 | 211.58 | 208.41 | 168.39 | **158.31** |
| 3.5 | 8 | 2.5 | 2 | 230.00 | 465.61 (spurious) | 151.48 | 135.98 |
| 3.5 | 8 | 2.5 | 20 | 222.67 | 221.40 | 160.89 | 148.39 |
| 4.5 | 2 | 1.5 | 2 | 142.30 | 61.40 | 107.96 | 57.15 |
| 4.5 | 2 | 1.5 | 20 | 167.32 | 69.61 | 127.59 | 63.86 |
| 4.5 | 2 | 2.0 | 2 | 177.46 | 133.39 | 112.27 | 83.96 |
| 4.5 | 2 | 2.0 | 20 | 184.28 | 160.43 | 123.11 | 102.34 |
| 4.5 | 2 | 2.5 | 2 | 183.51 | 168.68 | 106.42 | 83.43 |
| 4.5 | 2 | 2.5 | 20 | 188.29 | 178.70 | 115.23 | 94.81 |
| 4.5 | 4 | 1.5 | 2 | 179.74 | 100.89 | 137.19 | 70.71 |
| 4.5 | 4 | 1.5 | 20 | 190.62 | 161.28 | 152.45 | 122.80 |
| 4.5 | 4 | 2.0 | 2 | 199.24 | 176.38 | 132.73 | 112.38 |
| 4.5 | 4 | 2.0 | 20 | 200.95 | **189.54** | 144.04 | 128.56 |
| 4.5 | 4 | 2.5 | 2 | 208.87 | 200.54 | 125.23 | 105.42 |
| 4.5 | 4 | 2.5 | 20 | 208.15 | 203.36 | 135.23 | 118.32 |
| 4.5 | 8 | 1.5 | 2 | 203.61 | **188.27** | 170.45 | 147.44 |
| 4.5 | 8 | 1.5 | 20 | 203.70 | 198.30 | 179.50 | 166.06 |
| 4.5 | 8 | 2.0 | 2 | 216.54 | 210.18 | 164.08 | 151.61 |
| 4.5 | 8 | 2.0 | 20 | 212.22 | 209.76 | 172.78 | **163.80** |
| 4.5 | 8 | 2.5 | 2 | 232.08 | 230.00 | 157.63 | 143.46 |
| 4.5 | 8 | 2.5 | 20 | 223.75 | 223.01 | 166.30 | **155.09** |
| 5.5 | 2 | 1.5 | 2 | 154.59 | 67.50 | 116.81 | 62.13 |
| 5.5 | 2 | 1.5 | 20 | 174.33 | 118.44 | 134.76 | 70.10 |
| 5.5 | 2 | 2.0 | 2 | 184.16 | 148.61 | 119.52 | 94.22 |
| 5.5 | 2 | 2.0 | 20 | 189.02 | 170.07 | 130.33 | 111.68 |
| 5.5 | 2 | 2.5 | 2 | 191.94 | 180.34 | 113.45 | 92.06 |
| 5.5 | 2 | 2.5 | 20 | 194.36 | **187.20** | 122.53 | 103.92 |
| 5.5 | 4 | 1.5 | 2 | 184.99 | 131.35 | 143.28 | 95.78 |
| 5.5 | 4 | 1.5 | 20 | 193.45 | 172.05 | 157.23 | 132.35 |
| 5.5 | 4 | 2.0 | 2 | 202.77 | **184.16** | 139.28 | 120.67 |
| 5.5 | 4 | 2.0 | 20 | 203.15 | 194.10 | 150.03 | 136.14 |
| 5.5 | 4 | 2.5 | 2 | 213.78 | 207.40 | 132.10 | 113.82 |
| 5.5 | 4 | 2.5 | 20 | 211.28 | 207.81 | 141.85 | 126.56 |
| 5.5 | 8 | 1.5 | 2 | 204.76 | 193.43 | 173.69 | 153.87 |
| 5.5 | 8 | 1.5 | 20 | 204.17 | 200.31 | 181.85 | 170.22 |
| 5.5 | 8 | 2.0 | 2 | 217.46 | 212.39 | 168.66 | **157.33** |
| 5.5 | 8 | 2.0 | 20 | 212.64 | 210.79 | 176.48 | 168.46 |
| 5.5 | 8 | 2.5 | 2 | 233.56 | 232.20 | 163.17 | 150.24 |
| 5.5 | 8 | 2.5 | 20 | 224.49 | 224.14 | 171.04 | **161.00** |

**Comparison with NOV's case.** Six combinations give a case B BHCT within 5 K of 186 °C, and six give a case D BHCT within 5 K of 159 °C. No combination does both (calculated). In the six that match NOV's chiller-only figure, case D is 40.8 to 83.3 K below case B; NOV's two figures differ by 27 K. In the six that match NOV's figure with the coating, case B is 195.4 to 224.1 °C. So within this range BoreTHM gives a coated-pipe reduction larger than the one NOV reports for every well that matches NOV's chiller-only temperature (calculated). NOV's coated length, flow and well are not published, and NOV's two figures may come from different sections or times of the well, so this is no test of the model (inferred).

Other features of the range (calculated):

- 48 of the 324 runs give a BHCT above the 196 °C formation, up to 233.56 °C, leaving out the spurious run. All are case A or B on a 4 or 8 km lateral. The model's friction heating is on in every run; that it causes the excess is inferred and was not tested.
- The chiller alone lowers the BHCT by 0.4 to 102.2 K, a median of 12.7 K, for an inlet drop of 29.5 K, leaving out the spurious run. Every drop above 55 K is at 1.5 m³/min, the largest 102.2 K at 3.5 km depth, 4 km lateral and 2 m/h. The cause was not examined.
- The coating alone lowers the BHCT by 22.3 to 84.4 K, a median of 57.2 K. Case D at 0.508 mm is 1.2 to 23.1 K warmer than at 0.762 mm, a median of 13.0 K.

## What this does not cover

- Connections, trips, pumps-off periods and shut-ins. The FORGE runs are steady circulation in drilling windows; the synthetic wells circulate continuously.
- The coating's own temperature limit. The temperature of the coating was not calculated against NOV's rating of 204 °C.
- Heat from the BHA's tools, which is zero in the declared forecasts.
- Whether the synthetic wells could be pumped at these flows. Pump pressure was not checked.
- The model's known errors outside drilling windows. Run-in peaks on 16A are underpredicted by about 20 to 50 °C (`validation/model-development/LOG.md`, G4), and the 58-32 timed logs after shut-in at 6,798 ft have a bias of −36.03 °C (`docs/science/validation.md`). Whether a chilled inlet or a coated pipe changes those errors is not measured here.

## The 56-32 mud cooler

56-32 was drilled with a mud cooler from 10 February 2021. Its daily report of 13 February 2021 says "Mud Cooler were turned on 2-10-2021", and the mud logger's reports give "Cooling Tower on" from 15 February (measured, [../forge56-32/diagnosis/README.md](../forge56-32/diagnosis/README.md)). With the recorded Pason inlet as input, the v1.8.0 return on the energy-consistent windows of assemblies 6 to 11 has an RMSE of 1.35 °C (post-hoc secondary score, calculated there). So the model can take a chilled inlet as an input and match the return that follows (inferred). It is no test of the cooler's effect: no 56-32 window has a run with the cooler off to compare with. The shallow assemblies 2 to 5, drilled from 9 to 15 February, have a bias of −33.35 °C, and that diagnosis could not establish where the inlet sensor was relative to the cooler and tanks.

## Files

| File | Contents |
|---|---|
| [declaration.md](declaration.md) | The declared cases, windows, outputs and synthetic range |
| [cases.py](cases.py) | The chilled inlet, the coated pipe and the outputs of a run |
| [run_forge.py](run_forge.py) | Runs the cases on the 78B-32 or 58-32 windows with the forecast script of that well |
| [run_synthetic.py](run_synthetic.py) | Runs the cases on the synthetic wells |
| [build_tables.py](build_tables.py) | Writes the tables below from the runs |
| [reproduction.csv](reproduction.csv) | Case A against the declared predictions |
| [78b-32/cases.csv](78b-32/cases.csv), [58-32/cases.csv](58-32/cases.csv) | One row per window and case: inlet, coated length, mass flow, status, temperatures and changes from case A |
| [78b-32/by-assembly.csv](78b-32/by-assembly.csv), [58-32/by-assembly.csv](58-32/by-assembly.csv) | Median, least and greatest change by case and assembly |
| [error.csv](error.csv) | Median change on the scored windows beside the declared RMSE and bias |
| [synthetic/cases.csv](synthetic/cases.csv) | One row per synthetic well and case, with the comparison with NOV's figures |

`tests/test_cooling_counterfactuals.py` checks that case A in `cases.csv` reproduces the declared predictions to 0.01 K, that each case changes only its declared inputs, and that the coating on the package's reference pipe equals `TK_DRAKON`.

## Reproduce

Each run needs a checkout of the forecast commit with BoreTHM 1.9.0 installed from the release, as the forecast scripts require. These runs installed it from the `v1.9.0` tag, whose package files have the hashes recorded in both prediction manifests.

```bash
git worktree add ../trees/13aa9b7 13aa9b7
git worktree add ../trees/a2cb31b a2cb31b
# in each: python3.12 -m venv .venv && .venv/bin/pip install -r requirements-lock.txt borethm==1.9.0
```

From the repository root, with `RUNS` a directory outside the repository:

```bash
D=$PWD/validation/cooling-counterfactuals
(cd ../trees/13aa9b7 && .venv/bin/python $D/run_forge.py 78b-32 . $RUNS/78b-32-all.csv)
(cd ../trees/a2cb31b && .venv/bin/python $D/run_forge.py 58-32 . $RUNS/58-32-all.csv)
(cd ../trees/13aa9b7 && .venv/bin/python $D/run_synthetic.py $RUNS/synthetic.csv)
../trees/13aa9b7/.venv/bin/python $D/build_tables.py $RUNS
```

The runs use four processes. On one machine they took 9 minutes for 78B-32, 43 minutes for 58-32 and 3 minutes for the synthetic wells.
