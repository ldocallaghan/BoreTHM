# Cooling counterfactuals: mud chilling and coated drill pipe

This folder calculates what a mud chiller and an insulating internal coating on the drill pipe would have changed in BoreTHM's temperatures at the bit, at the downhole sensor and at the return, on the FORGE wells 78B-32 and 58-32, whose temperatures BoreTHM forecast blind. It also calculates the bottom-hole temperatures BoreTHM gives for a declared range of horizontal wells similar to the South Texas well in a case NOV published, and compares them with NOV's figures.

Every result here is a calculation with BoreTHM 1.9.0. None changes a declared prediction, target or score. Statements are labelled *measured* (read from a committed table of recorded values or declared scores), *calculated* (derived with a stated method) or *inferred* (supported by the calculations without being shown by them).

## Why

Mud chillers and insulated drill pipe are the industry's main means of keeping downhole tools inside their temperature rating. NOV reported a case in South Texas (Geothermal Rising blog, "Keeping tools cool to reach hotter geothermal wells", 18 March 2026): a two-stage chiller lowered the mud at surface from 61.7 °C to 32.2 °C on average; with the chiller alone the bottom-hole temperature was about 186 °C, against an undisturbed formation near 196 °C; with the chiller and TK Drakōn coated drill pipe the bottom-hole circulating temperature averaged 159 °C. The blog gives no depth, well geometry, flow rate, mud or coated length, so the case cannot be reproduced as a test.

## The coating

TK Drakōn is an internal drill-pipe coating made by NOV Tuboscope. Its properties here are NOV's, as the package already records them in `well_geometry.TK_DRAKON`: a layer 0.635 mm thick at 0.162 W/(m K), from NOV's 2024 flyer, which gives the thickness as 20 to 30 mil (0.508 to 0.762 mm). NOV rates it to 204 °C "provided that circulation is maintained" (`site_evaluation.COATING_RATINGS`). This calculation tests nothing about the product.

## Declaration

[declaration.md](declaration.md) was committed in `1584e09`, with an author time of 14:44:26 +01:00 on 8 December 2026, before any counterfactual case was run. The commits of this folder were later moved onto v1.9.1 with no change to any file, which gave each a new hash and committer time; the author times are those of the original commits. The declaration fixes these choices:

| Case | Inlet | Drill pipe |
|---|---|---|
| A, as declared | recorded | as declared |
| B, chilled | recorded minus 29.5 K, not below 20 °C | as declared |
| C, coated | recorded | TK Drakōn, 0.635 mm |
| D, chilled and coated | as B | as C |
| D at 0.508 and 0.762 mm | as B | TK Drakōn at that thickness |

- The 29.5 K drop is NOV's reported mean. NOV's case study 25-102266 (2025) charts two runs: the coated pipe and the chiller together, from 61.7 to 32.2 °C (29.5 K), and the chiller alone, from 64.4 to 37.8 °C (26.6 K) (measured by NOV). Case B uses the first pair. The 20 °C floor is a declared assumption with no source.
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
| 78B-32 | `MWD Temp` sensor, part A | 108 | 9.55 | −3.00 | −15.03 / −10.43 / −26.37 |
| 58-32 | return | 760 | 1.95 | −1.18 | −24.33 / 0.07 / −24.24 |

The 78B-32 downhole errors are those of two channels. `EYE TEMP` is the Scientific Drilling tool's on BHA 14 and 15, scored in part B. `MWD Temp` is the SLB tool's, scored in part A on the 108 windows of [part-a-windows.csv](../forge78b-32/scores/part-a-windows.csv); its count, RMSE and bias match the v1.9.0 row of the committed `summary.csv` (calculated). BHA 9 has no scored part A window.

Part A score and median change at the sensor by assembly, K (calculated, [error.csv](error.csv)):

| BHA | Windows | RMSE | Bias | B | C | D |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 3 | 42.47 | −25.78 | −9.43 | 0.00 | −9.43 |
| 3 | 18 | 5.90 | −3.29 | −23.20 | 0.00 | −23.20 |
| 4 | 10 | 0.88 | 0.63 | −26.35 | 0.02 | −26.32 |
| 6 | 15 | 10.42 | −6.56 | −11.75 | −6.85 | −18.91 |
| 7 | 44 | 5.42 | −0.79 | −14.57 | −15.65 | −31.37 |
| 10 | 18 | 6.98 | −3.36 | −20.41 | −25.22 | −49.33 |

- **Return.** The chiller's change at the return, −24.32 K on 78B-32 and −24.33 K on 58-32, is 10.8 and 12.5 times the RMSE. The coating's change at the return, 1.85 K on 78B-32 and 0.07 K on 58-32, is smaller than the RMSE on both wells, and on 78B-32 it is of the size of the bias, −1.38 K. By assembly on 78B-32 the coating's change at the return is smaller than the RMSE on BHA 9, 10 and 14, and larger on BHA 11, 15 and 21 (calculated).
- **`MWD Temp` sensor, 78B-32, part A.** Over the 108 windows the median changes of B, C and D, −15.03, −10.43 and −26.37 K, are each larger than the RMSE of 9.55 K, by 1.6, 1.1 and 2.8 times. By assembly: on BHA 1, with an RMSE of 42.47 K, all three changes are smaller than the RMSE; on BHA 3, 4 and 6 the coating's change is smaller and those of B and D are larger; on BHA 7 and 10 all three are larger (calculated).
- **EYE sensor, 78B-32.** The RMSE of 19.23 K is of the size of the chiller's change at the sensor, −21.17 K. On BHA 15 the chiller's change, −21.16 K, is smaller than that assembly's RMSE of 22.24 K. The coating's change, −36.62 K, and the combined change, −60.87 K, are 1.9 and 3.2 times the RMSE (calculated).
- **Bit, by inference.** On 78B-32 the median changes at the bit and at the sensor agree to within 0.01 K on every assembly with a sensor (calculated), so the sensor's error is the nearest guide to the error at the bit. On 58-32 the only scored position is the return, at surface, with the bit up to 2,295 m below it, so the return's error of 1.95 K says little about the error at the bit (inferred).

## Synthetic wells like NOV's

Each well is vertical to a kick-off point, builds at 3 degrees per 30 m and reaches its true vertical depth at 90 degrees, then continues horizontally. The formation is 196 °C at that depth, on a linear geotherm from 15 °C at surface. The string, casing, bit nozzles and rock are the package's reference programme and defaults, the mud is the package's water-based mud at 1,200 kg/m³, and the well is drilled from surface at a constant rate with continuous circulation. Case A takes NOV's 61.7 °C at the inlet and case B its 32.2 °C. The declaration gives each value and its source. No oil-based mud was run, because the package has no oil-based fluid model and adding one is a change to model code.

All 324 runs report converged (calculated, [synthetic/cases.csv](synthetic/cases.csv)). One of them is spurious: case B at 3.5 km depth, 8 km lateral, 2.5 m³/min and 2 m/h gives 465.61 °C in the annulus at the bit and a return of 49.86 °C, while case A of the same well gives 230.00 °C at the bit and a return of 70.41 °C. The solver's test of convergence accepts temperatures up to 480 °C. The row is kept as run, and no other run has a case B above its case A. Its energy balance does not close, and the solution of the same run that closes gives 227.02 °C; four runs are flagged. Both are set out under [Diagnosis of the synthetic runs](#diagnosis-of-the-synthetic-runs).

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

- 48 of the 324 runs give a BHCT above the 196 °C formation, up to 233.56 °C, leaving out the spurious run. All are case A or B on a 4 or 8 km lateral. Solved without friction heat, all fall below 196 °C; see the diagnosis.
- The chiller alone lowers the BHCT by 0.4 to 102.2 K, a median of 12.7 K, for an inlet drop of 29.5 K, leaving out the spurious run. Every drop above 55 K is at 1.5 m³/min, the largest 102.2 K at 3.5 km depth, 4 km lateral and 2 m/h. The diagnosis compares the balances of A and B in these wells.
- The coating alone lowers the BHCT by 22.3 to 84.4 K, a median of 57.2 K. Case D at 0.508 mm is 1.2 to 23.1 K warmer than at 0.762 mm, a median of 13.0 K.

## Diagnosis of the synthetic runs

[diagnosis.md](diagnosis.md) was committed alone in `30340f0`, with an author time of 16:12:22 +01:00 on 8 December 2026, before any of the checks below was run. It defines an energy balance for each run, a tolerance for its closure, the repeated solves, three questions and three flags. Every check uses BoreTHM 1.9.0 from the release. No result in [synthetic/cases.csv](synthetic/cases.csv) changes.

The **closure scale** of a run is the heat the mud gains, less the heat from the rock, the friction heat and the bit heat, over the larger of the gain and the sum of those sources, all in absolute value. A run **closes** when its closure scale is at most 1 × 10⁻³. Over the 2,774 FORGE runs of cases A to D, all with `success` true, the closure scale is at most 2.12 × 10⁻⁴ (calculated, [forge-closure.csv](forge-closure.csv)), and the tolerance is about five times that.

Flags (calculated, [synthetic/energy.csv](synthetic/energy.csv)), with each run's balance, standpipe pressure (SPP), laminar share of the annulus and solver fields:

| Flag | Runs |
|---|---:|
| does not close | 1 |
| has more than one solution | 3 |
| over the pump limit of 51.7 MPa | 1 |
| any of the three | 4 |

All 324 runs have `success` true and collocation status 0. Over the 323 runs that close, the closure scale is at most 3.15 × 10⁻⁴, with a median of 1.34 × 10⁻⁵. SPP ranges from 8.87 to 72.44 MPa; the next highest after 72.44 MPa is 44.23 MPa (calculated).

### The run at 465.61 °C

Case B at 3.5 km depth, 8 km lateral, 2.5 m³/min and 2 m/h does not close: its closure is −64 kW, 2.1 % of the gain of 2.99 MW, and its closure scale is 3.71 × 10⁻³ (calculated). Its terms are 6.09 MW of string friction, 2.03 MW of annulus friction, 2.03 MW at the nozzles and −7.13 MW from the rock, which means the annulus gives 7.13 MW to the rock. Its SPP is 72.44 MPa, over the pump limit (calculated).

The repeated solves, 12 in all, find two solutions (calculated, [synthetic/solutions.csv](synthetic/solutions.csv)):

| Starting guess | Converged | BHCT, °C | Closure scale |
|---|---|---:|---:|
| default guess | yes | 465.60 | 3.68 × 10⁻³ |
| 1/12-year seed, the one `solve_seeded` takes | yes | 465.61 | 3.71 × 10⁻³ |
| 1/365 and 1/52-year seeds | no | | |
| 1, 1/730 and 3-year seeds | yes | 227.02 | 4.4 × 10⁻⁵ |
| case A's solution, and those of C, D and both other thicknesses | yes | 227.02 | 4.4 × 10⁻⁵ |

The solution at 227.02 °C closes and is 2.98 K below case A's 230.00 °C (calculated). The one at 465.61 °C does not close, so it is a spurious solution of the collocation and the run's BHCT is 227.02 °C (inferred from the balance).

Two other wells have more than one solution that closes (calculated):

- Case A at 3.5 km, 4 km lateral, 2.5 m³/min and 20 m/h: 203.83 °C, as declared, and 399.99 °C from the 1-year seed, which closes at 5.05 × 10⁻⁴ with a return of 283 °C. The 3-year seed reached 527.46 °C and did not converge.
- Case D and case D at 0.508 mm, at 5.5 km, 2 km lateral, 1.5 m³/min and 20 m/h: 70.10 and 85.09 °C for D, of which 70.10 °C is declared, and 71.53 and 92.17 °C for D at 0.508 mm, of which 92.17 °C is declared. The second D solution came from case C's solution and closes at 8.7 × 10⁻⁴.

### Large chiller drops

Ten wells have a case B BHCT more than 44.25 K, 1.5 times the inlet drop of 29.5 K, below case A (calculated, [synthetic/chiller-drops.csv](synthetic/chiller-drops.csv)). Their BHCT falls by 53.64 to 102.23 K. All ten are at 1.5 m³/min except one at 2.0 m³/min, and none is on a second solution. In each, the heat delivered to the mud reaching the bit falls by 2.34 to 7.19 MW from A to B, and the exchange from annulus to string accounts for that change; string friction changes by +11 to +21 kW and the heat from the rock rises by 0.73 to 1.51 MW (calculated). In seven of the ten the annulus is laminar over 22 to 35 % of its length in case A and over 96 to 100 % in case B; in the well at 2.0 m³/min it is laminar over 2 % in A and 30 % in B; in the other two the laminar share is the same in both (calculated). That the switch to laminar flow, by lowering the annulus film coefficient, causes the larger drop is inferred.

These large drops depend on the annulus switching to laminar flow under the package's default mud rheology (inferred): `fluids.Mud` with a plastic viscosity of 27 mPa s at 26.7 °C and a yield point of 28 lbf/100 ft², in the annulus model of the default physics. No measured case has tested the model's laminar annulus with a chilled inlet, so this part of the result is not validated. It is open work.

[Development entry 16](../model-development/entry-16/README.md) examines these drops. Under the package's default mud they arise where the annulus of case A is partly turbulent and that of case B laminar, and giving case B the film blend of case A removes 69 to 90 % of each drop (calculated there). With a yield point of 10 lbf/100 ft², below the median of 14 in the committed FORGE mud reports, the drop in the ten wells is 3.7 to 13.8 K (calculated there).

### BHCT above the formation

48 runs have a BHCT above 196 °C, all case A or B on a 4 or 8 km lateral (calculated, [synthetic/above-formation.csv](synthetic/above-formation.csv)). Leaving out the spurious run, in all 47 the hottest annulus fluid is at the bit, 1.32 to 37.56 K above 196 °C, and heating the flow by that excess needs 0.23 to 6.48 MW. The heat added at the bit, nozzle and face, is 50 to 134 kW, below the need in every run, and the total friction heat is at least the need in 9 of the 47 (calculated). All 47 close and are under the pump limit.

Solved again without friction heat, all 48 runs converge at a BHCT of 158.26 to 195.62 °C, below the formation (calculated, [synthetic/friction-off.csv](synthetic/friction-off.csv); this check was added after the diagnosis was run and is not in diagnosis.md). So the excess comes from friction heat. That the counterflow between string and annulus, through which heat passes from the annulus back into the string, lets friction heat build up near the bit is inferred.

### NOV's figures among runs that pass

The twelve combinations within 5 K of NOV's figures all close, have one solution and are under the pump limit, so the lists above are unchanged among the runs that pass all three flags (calculated, [synthetic/nov-matches.csv](synthetic/nov-matches.csv)).

### A check of the balance in the solver

BoreTHM 1.9.1 sets `success` false in `model1_coupled.solve` when a converged solution's closure scale exceeds 1 × 10⁻³ (`ENERGY_CLOSURE_TOL`), so that `solve_seeded` moves on to its next seed. With the check, case A on all 209 windows of 78B-32 and all 760 of 58-32 gives output files identical byte for byte to those without it, run both with 1.9.0 with the check added and with 1.9.1 (calculated). Of the 324 synthetic runs it rejects one, the run at 465.61 °C, whose seeded solve then gives 227.02 °C; every other run gives the same BHCT (calculated, `closure_check_rejects` and `bhct_with_closure_check_C` in [synthetic/energy.csv](synthetic/energy.csv)). It does not catch the second solution at 399.99 °C, which closes.

## Comparison with Wu et al. (2025)

Wu et al. (2025) modelled a 1 mm internal coating at 0.47 W/(m K) on a vertical well of 8.6 km and on a well of the same depth with a 2 km lateral, at 600 gal/min (2.27 m³/min), run for 1,500 minutes; the benchmark takes the hole as already drilled, with its whole wall exposed for those 1,500 minutes. The package's benchmark, `borethm.studies.benchmark_utaustin`, rebuilds their wells from their inputs; its inputs and their results are in `src/borethm/data/benchmarks/utaustin2025.md`. [wu_benchmark.py](wu_benchmark.py) runs it with BoreTHM 1.9.0 and adds conventional pipe where the paper gives coated results only, the horizontal well at their five reservoir temperatures, and a TK Drakōn case at 0.635 mm on both base cases, which was committed in `77f9d18`, author time 18:46:14 +01:00, before it was run. On one machine `tables()` took 11 s and all runs 13 s. Their values read off a figure have an uncertainty of ±3 °C. The temperature compared is the benchmark's, the mud delivered to the bit.

Base cases, 24 °C/km, °C ([wu-benchmark.csv](wu-benchmark.csv)):

| Well | Pipe | Wu et al. | BoreTHM | Difference, K |
|---|---|---:|---:|---:|
| vertical | conventional | 179 (figure) | 169.76 | −9.24 |
| vertical | internal 1 mm | 76 (figure) | 126.84 | +50.84 |
| vertical | TK Drakōn 0.635 mm | | 108.76 | |
| horizontal | conventional | 206 (figure) | 205.07 | −0.93 |
| horizontal | internal 1 mm | 100 (text) | 161.69 | +61.69 |
| horizontal | TK Drakōn 0.635 mm | | 140.37 | |

Of their values, only the horizontal conventional BHCT is matched within the reading uncertainty (calculated). With the 1 mm coating BoreTHM is warmer than their model by 45.64 to 97.32 K on the vertical well and 55.39 to 136.22 K on the horizontal well over reservoir temperatures of 200 to 400 °C, and by 89.73 to 100.84 K over flows of 400 to 800 gal/min at 400 °C; on both wells the difference grows with reservoir temperature (calculated).

The coating effect is the BHCT without the coating minus that with it. Their effect is 103 ± 6 K on the vertical well and 106 ± 3 K on the horizontal well, taking the sum of the reading uncertainties. BoreTHM's with the 1 mm layer on the same wells is 42.92 and 43.38 K, 0.42 and 0.41 of theirs (calculated, [wu-effects.csv](wu-effects.csv)). The next section compares a second reading of their coating. TK Drakōn gives 61.01 and 64.70 K, larger than BoreTHM's effect of the 1 mm coating: its thickness over its conductivity is 3.9 × 10⁻³ m² K/W, against 2.1 × 10⁻³ m² K/W for the 1 mm layer (calculated). BoreTHM's effect of the 1 mm coating rises from 37.85 to 81.40 K over reservoir temperatures of 200 to 400 °C on the vertical well, and from 57.42 to 100.24 K over flows of 400 to 800 gal/min at 400 °C (calculated).

### A second reading of their coating

The package benchmark also runs their coated pipe with the conductivity of their Table 5, 0.47 W/(m K), applied across the whole pipe wall, 10.15 mm thick (`benchmark_utaustin.WHOLE_WALL`). Their paper describes a 1 mm coating and does not say how their model represents the layer. [wu-whole-wall.csv](wu-whole-wall.csv) gives this whole-wall reading beside the 1 mm layer for every internally coated row run here.

Base cases, 24 °C/km, 600 gal/min (calculated):

| Well | Wu et al., °C | BoreTHM conventional, °C | BoreTHM 1 mm layer, °C | BoreTHM whole wall, °C | Wu effect, K | 1 mm effect, K | Whole-wall effect, K |
|---|---:|---:|---:|---:|---:|---:|---:|
| vertical | 76 (figure) | 169.76 | 126.84 | 66.57 | 103 ± 6 | 42.92 | 103.19 |
| horizontal | 100 (text) | 205.07 | 161.69 | 81.77 | 106 ± 3 | 43.38 | 123.30 |

- On the vertical well the whole-wall reading gives a coating effect of 103.19 K, which matches their 103 ± 6 K (calculated). On the horizontal well it gives 123.30 K, 17.30 K above their 106 ± 3 K (calculated).
- In every internally coated row, the two base cases and the 15 rows of their reservoir-temperature and flow figures, their temperature lies between BoreTHM's two readings: the 1 mm layer is 45.64 to 136.22 K warmer than their value and the whole wall 7.26 to 26.65 K colder, so their value is nearer the whole wall in every row (calculated). No whole-wall temperature is within the reading uncertainty of theirs.
- So the larger effect in their model most likely comes from how it represents a 1 mm coating, with a thermal resistance nearer that of the whole wall at 0.47 W/(m K) than that of a 1 mm layer (inferred). Physics missing from BoreTHM is the less likely cause (inferred): the change of reading alone moves BoreTHM's effect from 0.42 of theirs to 1.00 on the vertical well, and from 0.41 to 1.16 on the horizontal well (calculated). Their paper does not say how the layer is represented, and gives no field data on the coated pipe.

### Coating effects in order

The coating effect from each source, with the conditions that differ (calculated, except Wu et al.'s and NOV's, which are as published). [coating-effects.csv](coating-effects.csv), built by [coating_effects.py](coating_effects.py), gives every row with its range, and the TK Drakōn case on Wu's wells.

| Source | Coating | Effect, K | Depth, km | Flow, m³/min | Coated, m |
|---|---|---|---|---|---|
| Wu et al., their model | 1 mm at 0.47 W/(m K) | 103 ± 6 vertical, 106 ± 3 horizontal | 8.6 vertical | 2.27 | 8,233 and 10,379 |
| BoreTHM on Wu's wells, whole wall | 10.15 mm at 0.47 W/(m K) | 103.19 vertical, 123.30 horizontal | 8.6 vertical | 2.27 | 8,233 and 10,379 |
| BoreTHM on Wu's wells, 1 mm layer | 1 mm at 0.47 W/(m K) | 42.92 vertical, 43.38 horizontal | 8.6 vertical | 2.27 | 8,233 and 10,379 |
| BoreTHM, synthetic wells passing the flags | TK Drakōn 0.635 mm | median 56.91 without the chiller, 58.03 with it | 3.5 to 5.5 vertical | 1.5 to 2.5 | 5,460 to 13,460 |
| BoreTHM, 78B-32 windows | TK Drakōn 0.635 mm | median 16.57 without the chiller, 17.77 with it | 0.08 to 2.61 bit measured depth | 1.16 to 3.80 | 0 to 2,325 |
| NOV, South Texas | TK Drakōn | 27 with the chiller | not published | not published | not published |

What differs between the rows:

- **Depth.** Their wells reach 8.6 km true vertical depth, the synthetic wells 3.5 to 5.5 km, and the bit on 78B-32 is at 0.08 to 2.61 km measured depth (calculated from the inputs).
- **Coated length.** Their coated pipe runs 8.2 and 10.4 km, the synthetic wells' 5.5 to 13.5 km, and that on 78B-32 up to 2.3 km. On 78B-32 the median effect is under a third of the synthetic wells'; that the shorter coated length accounts for it is inferred, in line with the change by assembly above.
- **Flow.** The flows overlap: 2.27 m³/min on their wells, 1.5 to 2.5 m³/min on the synthetic wells and 1.16 to 3.80 m³/min on 78B-32.
- **Exposure.** Their wells and BoreTHM's runs of them have the whole wall exposed for 1,500 minutes, a steady state with the hole already drilled. The synthetic wells and 78B-32 are solved with the exposure of the hole being drilled, so the wall near the bit is freshly cut.
- **Coating.** Their coating is 1 mm at 0.47 W/(m K), and BoreTHM's whole-wall reading applies that conductivity over 10.15 mm; the other rows use TK Drakōn at 0.635 mm and 0.162 W/(m K), as recorded in the package.
- **NOV.** The 27 K is the difference between the two figures in NOV's blog, 186 and 159 °C. NOV gives no depth, flow, coated length or time for either figure.

## What this does not cover

- Connections, trips, pumps-off periods and shut-ins. The FORGE runs are steady circulation in drilling windows; the synthetic wells circulate continuously.
- The coating's own temperature limit. The temperature of the coating was not calculated against NOV's rating of 204 °C.
- Heat from the BHA's tools, which is zero in the declared forecasts.
- Standpipe pressure on 78B-32 and 58-32. It was calculated for the synthetic wells only.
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
| [diagnosis.md](diagnosis.md) | The declared checks of the synthetic runs: energy balance, tolerance, repeated solves, questions and flags |
| [energy.py](energy.py) | The energy balance, standpipe pressure and laminar share of a solved run |
| [forge_energy.py](forge_energy.py) | Solves the FORGE windows as run_forge.py does and adds the balance of each run |
| [synthetic_energy.py](synthetic_energy.py) | Solves each synthetic run with its balance, and again from each starting guess |
| [diagnosis_tables.py](diagnosis_tables.py) | Writes the diagnosis tables below from those runs |
| [friction_off.py](friction_off.py) | Solves the runs above the formation without friction heat (added after the diagnosis) |
| [forge-closure.csv](forge-closure.csv) | Closure scale and solver status of the FORGE runs, by well and case |
| [synthetic/energy.csv](synthetic/energy.csv) | One row per synthetic run: balance terms, closure, standpipe pressure, solver fields, solutions found, flags and the closure check |
| [synthetic/solutions.csv](synthetic/solutions.csv) | One row per synthetic run and starting guess, with the solution's BHCT and closure |
| [synthetic/chiller-drops.csv](synthetic/chiller-drops.csv) | Question 2: the wells with large chiller drops, with the change in each term from A to B |
| [synthetic/above-formation.csv](synthetic/above-formation.csv) | Question 3: the runs with a BHCT above 196 °C, with friction heat and the heat the excess needs |
| [synthetic/friction-off.csv](synthetic/friction-off.csv) | Those runs solved without friction heat |
| [synthetic/nov-matches.csv](synthetic/nov-matches.csv) | The combinations within 5 K of NOV's figures, with their flags |
| [wu_benchmark.py](wu_benchmark.py) | Runs the package benchmark on the wells of Wu et al. (2025), with conventional pipe, TK Drakōn and the whole-wall reading added |
| [wu-benchmark.csv](wu-benchmark.csv) | Their BHCT and BoreTHM's, by well, pipe and condition |
| [wu-effects.csv](wu-effects.csv) | The coating effect on their wells, theirs and BoreTHM's |
| [wu-whole-wall.csv](wu-whole-wall.csv) | Their coated values beside BoreTHM's 1 mm layer and whole-wall readings, with the coating effect of each |
| [coating_effects.py](coating_effects.py) | Writes the side-by-side table of coating effects |
| [coating-effects.csv](coating-effects.csv) | The coating effect from each source, with depth, flow, coated length and exposure |

`tests/test_cooling_counterfactuals.py` checks that case A in `cases.csv` reproduces the declared predictions to 0.01 K, that each case changes only its declared inputs, and that the coating on the package's reference pipe equals `TK_DRAKON`. It also checks that the diagnosis tables agree with `cases.csv` and with each other, that the flags follow from their columns, and that the Wu and coating-effect tables contain the values the README gives.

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

The diagnosis and the Wu comparison, in the same way:

```bash
(cd ../trees/13aa9b7 && .venv/bin/python $D/forge_energy.py 78b-32 . $RUNS/energy-78b-32.csv --cases A,B,C,D,D_thin,D_thick)
(cd ../trees/a2cb31b && .venv/bin/python $D/forge_energy.py 58-32 . $RUNS/energy-58-32.csv --cases A,D)
(cd ../trees/13aa9b7 && .venv/bin/python $D/synthetic_energy.py $RUNS)
../trees/13aa9b7/.venv/bin/python $D/diagnosis_tables.py $RUNS
(cd ../trees/13aa9b7 && .venv/bin/python $D/friction_off.py)
(cd ../trees/13aa9b7 && .venv/bin/python $D/wu_benchmark.py)
../trees/13aa9b7/.venv/bin/python $D/coating_effects.py
```

On the same machine the FORGE balances took 9 and 15 minutes, the synthetic balances and repeated solves 32 minutes, and the rest under a minute each.
