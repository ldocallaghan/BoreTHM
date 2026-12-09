# Energy check on 58-32, 16B and 16A

This folder applies the energy rule of the [56-32 diagnosis](../forge56-32/diagnosis/README.md) to three FORGE wells. On 56-32 the rule flagged 113 of the 136 shallow windows, where the inlet record was found to be faulty, and none of the 265 deeper windows. The question here is how often the rule flags a window on a record with no known fault, and what the flagged windows have in common.

On 16B and 16A the rule flags none of the 104 and 358 classified windows. On 58-32 the declared classification flags 67 of 760 windows on the primary flow, and the excess is small: in the median window the measured rise is 0.22 K above the rise the limit allows, 57 of the 67 are within 0.5 K of the limit, and 65 are on BHA 2 at bit depths of 549 to 2,133 ft, where the limit allows a rise of 0.9 to 1.9 K (calculated). Their cause is inferred: an offset between the two temperature sensors, rotary power that no bound includes, or both.

The analysis is post-hoc. Its method was committed in [`declaration.md`](declaration.md) before any new classification or diagnostic was computed. No declared prediction, target or score of any well is changed, and no well is rescored. 78B-32 is not part of this work.

Each statement below is labelled *measured* (read from a record), *calculated* (derived from records with a stated method) or *inferred* (a conclusion that the records support without proving).

## What the rule tests

For each window the **measured heat gain** is Q = ṁ c̄_p (T_return − T_inlet). The **hydraulic heat** H is the standpipe pressure times the volumetric flow. The **rock bound** R is the larger of two upper limits on the heat the rock can give the fluid: a circulation solve with every setting moved to the side that raises heat gain, and radial conduction into a wall at the inlet temperature. The **limit** is 1.25 times the sum of the rock bound and the hydraulic heat, 1.25 (R + H), and a window is **energy-inconsistent** when Q exceeds it. A ratio Q / (R + H) is therefore 1.25 times the ratio of Q to the limit. The 25 % margin allows 10 % for the flow and 15 % for the density, the heat capacity and the two temperatures.

The rule can flag a record that needs more heat than the well can supply. It cannot flag a record that needs too little: an inlet reading too warm, a return reading too cold, or a flow recorded too low all lower Q and pass. Mechanical work from turning the string is in no bound. Where a record gives torque and rotary speed with units, a secondary classification adds the rotary power to the limit.

At a small temperature rise the 15 % allowance for the temperatures is a few tenths of a kelvin. A sensor offset of 0.5 K equals 15 % of a 3.3 K rise and the whole 25 % margin of a 2 K rise (calculated).

## Declaration

[`declaration.md`](declaration.md) was committed in `e5ea9e0` before any classification below was computed. It fixes the rule, the bounds' settings, the windows and inputs of each well, the code each circulation is rerun on, the rotary secondary and the 58-32 diagnostics D1 to D9.

### Departures from the declaration

These were settled after the declaration's commit, while the terms were being computed and before any 16B or 16A class or 58-32 diagnostic existed.

- **58-32 package.** The declaration names `a2cb31b` for 58-32. That commit contains the forecast's scripts, and its [manifest](../forge58-32/predictions-v1.9.0/manifest.json) records the package as BoreTHM 1.9.0 as released. The 58-32 rerun therefore uses the `a2cb31b` scripts with 1.9.0 installed from the `v1.9.0` tag in Python 3.12.13. Every package and script hash in the manifest matches (calculated).
- **16B rate of penetration.** The declaration names `On Bottom ROP (ft_per_hr)` for the drilling rule. The 16B extract that defines the S0 rule uses `Rate Of Penetration (ft_per_hr)` ([`build_extracts.py`](../forge16b/build_extracts.py)), and that column is used. This was found before any 16B class existed. With it, the means over the selected rows equal the candidate table's flow, pressure and temperatures in the median window and differ by at most 3.5 US gal/min, 22 psi and 0.46 °F (calculated, [`forge16b/rotary.csv`](forge16b/rotary.csv)).
- **D3 pumping filter.** The declaration takes the inlet and return "while Pason `Flow In` exceeds 300 US gal/min". D3 applies that test to the 10-minute mean of `Flow In`; D5 and D7 apply it to 10-second means.
- **16B mud lighter than water.** For five windows, two of run 13, two of run 15 and one of run 16, the nearest sample with a density reads 8.3 lb/US gal, which BoreTHM's `Mud` rejects as lighter than water. The 16B S1 protocol treats such a density as an input failure. These windows are unclassified. With water properties, a labelled sensitivity, all five are energy-consistent at 0.10 to 0.15 of the limit (calculated).

## Flagged shares

| Well and classification | Classified | Energy-inconsistent | Share | With rotary power |
|---|---:|---:|---:|---|
| 56-32 assemblies 2 to 5, committed | 136 | 113 | 83.1 % | no torque record used |
| 56-32 assemblies 6 to 11, committed | 265 | 0 | 0 % | no torque record used |
| 58-32 declared, primary flow | 760 | 67 | 8.8 % | no torque unit found |
| 58-32 declared, secondary flow | 760 | 78 | 10.3 % | no torque unit found |
| 58-32 under the 56-32 settings, primary flow | 760 | 58 | 7.6 % | no torque unit found |
| 58-32 under the 56-32 settings, secondary flow | 760 | 72 | 9.5 % | no torque unit found |
| 16B | 104 | 0 | 0 % | 0 of 104 |
| 16A | 358 | 0 | 0 % | 0 of 358 |

All counts are calculated ([`flagged_shares.csv`](flagged_shares.csv)). The 56-32 rows rebuild the committed [`classification.csv`](../forge56-32/diagnosis/classification.csv) byte for byte through [`energy_rule.py`](energy_rule.py), and its `conduction_bound_W` is recomputed for all 401 windows with a largest relative difference of 0 (calculated). The 58-32 declared rows rebuild 693 consistent, 67 inconsistent and 61 unclassified windows on the primary flow and 11 more inconsistent on the secondary flow only, each with its declared class (calculated).

## Results by well

### 16B

Of the 109 windows, 104 are classified and none is energy-inconsistent, with or without rotary power (calculated, [`forge16b/energy_balance.csv`](forge16b/energy_balance.csv)). The median measured heat gain is 1.29 MW, the hydraulic heat 0.47 MW and the rock bound 6.45 MW; the median rise is 7.8 K and the median ratio Q / (R + H) is 0.19. The conduction bound is the larger rock bound in every window. The rotary power from `Top Drive Torque (kft_lb)` and `Top Drive Rotary (RPM)` has a median of 147 kW (24 to 341 kW), a median of 2.5 % of R + H (calculated, [`forge16b/rotary.csv`](forge16b/rotary.csv)).

The window closest to the limit is `16b-03-202304302330`, run 3, at 0.74 of the limit: 1.09 MW below it, or 3.7 K below it in rise at a measured rise of 10.6 K (calculated).

| Run | Windows | Classified | Inconsistent | Q, MW | H, MW | R, MW | Rise, K | Largest ratio to limit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 3 | 3 | 0 | 2.00 | 1.63 | 1.57 | 6.8 | 0.74 |
| 4 | 2 | 2 | 0 | 1.96 | 1.62 | 2.21 | 7.0 | 0.41 |
| 11 | 4 | 4 | 0 | 1.32 | 0.58 | 3.37 | 8.5 | 0.37 |
| 12 | 12 | 12 | 0 | 0.49 | 0.31 | 3.97 | 3.1 | 0.19 |
| 13 | 14 | 12 | 0 | 1.13 | 0.30 | 5.14 | 7.2 | 0.23 |
| 15 | 4 | 2 | 0 | 1.03 | 0.31 | 6.06 | 6.6 | 0.13 |
| 16 | 15 | 14 | 0 | 1.33 | 0.32 | 6.43 | 8.4 | 0.19 |
| 17 | 14 | 14 | 0 | 0.99 | 0.44 | 6.63 | 6.3 | 0.18 |
| 18 | 10 | 10 | 0 | 2.32 | 0.54 | 6.03 | 13.0 | 0.41 |
| 19 | 10 | 10 | 0 | 3.08 | 0.66 | 8.13 | 17.0 | 0.32 |
| 20 | 11 | 11 | 0 | 1.22 | 0.74 | 9.56 | 7.0 | 0.11 |
| 27 | 5 | 5 | 0 | 2.17 | 0.73 | 10.08 | 13.0 | 0.20 |
| 38 | 5 | 5 | 0 | 1.31 | 0.70 | 10.93 | 8.3 | 0.12 |

Q, H, R and the rise are medians over the classified windows (calculated, [`forge16b/summary.csv`](forge16b/summary.csv)).

### 16A

All 358 windows are classified and none is energy-inconsistent, with or without rotary power (calculated, [`forge16a/energy_balance.csv`](forge16a/energy_balance.csv)). The median measured heat gain is 1.95 MW, the hydraulic heat 0.91 MW and the rock bound 5.33 MW; the median rise is 13.0 K and the median ratio Q / (R + H) is 0.31. The rotary power from the mud log has a median of 51 kW (0 to 142 kW). The window closest to the limit is `s0263`, BHA 35 first run, at 20:45 on 8 December 2020, at 0.45 of the limit and 5.4 MW below it, with a rise of 26.2 K. In rise, the smallest margin is 20.6 K, in `s0141` on BHA 18 (calculated). One window, `s0249`, has a negative rise of −1.7 K and so a negative Q.

The inlet and return are the depth-indexed final mud log at the bit depth, the inputs of the 16A comparison, and equal its values in every window (calculated). The inlet is a depth-indexed substitute for a time record. The nearest valid mud-log row is at most 0.77 ft from the bit depth for every channel. The mud-log flow at the same depth is a median 1.001 times the comparison's flow, with a range of 0.53 to 2.03 (calculated).

| BHA | Windows | Inconsistent | Q, MW | H, MW | R, MW | Rise, K | Largest ratio to limit |
|---|---:|---:|---:|---:|---:|---:|---:|
| 18 | 48 | 0 | 1.11 | 0.72 | 2.80 | 7.8 | 0.37 |
| 23 | 50 | 0 | 1.66 | 0.84 | 4.10 | 11.1 | 0.32 |
| 30 | 72 | 0 | 1.78 | 0.81 | 4.75 | 11.9 | 0.40 |
| 34 | 23 | 0 | 1.88 | 0.88 | 5.33 | 12.3 | 0.36 |
| 35, first run | 12 | 0 | 2.42 | 1.10 | 5.42 | 14.4 | 0.45 |
| 35, second run | 9 | 0 | 2.75 | 1.05 | 5.95 | 16.8 | 0.36 |
| 38 | 45 | 0 | 2.79 | 0.97 | 7.72 | 16.7 | 0.33 |
| 39 | 61 | 0 | 2.68 | 0.98 | 8.66 | 16.1 | 0.31 |
| 42 | 38 | 0 | 2.87 | 1.17 | 10.69 | 17.2 | 0.21 |

### 58-32

The declared classification stands as committed in [`../forge58-32/scores/windows.csv`](../forge58-32/scores/windows.csv). The medians quoted for its 67 primary-flow inconsistent windows recompute as follows (calculated): inlet 48.8 °C, return 50.8 °C, primary flow 597 US gal/min (Pason 846 US gal/min), ratio of Q to the limit 1.18 (Q / (R + H) 1.47, which is 1.25 times 1.18), and 65 of the 67 on BHA 2, from 00:30 on 4 August to 10:30 on 6 August 2017, at bit depths up to 2,133 ft.

Under the 56-32 settings (D8) the rule flags 58 windows on the primary flow and 72 on the secondary flow (calculated, [`forge58-32/energy_balance_5632_settings.csv`](forge58-32/energy_balance_5632_settings.csv)). Every window flagged under these settings is also flagged in the declared classification; 9 primary and 6 secondary declared flags clear. For the 67 primary-flow flags the settings raise the median rock bound from 25 kW to 33 kW, and by a median factor of 1.36 in the 54 windows whose declared rock bound is above zero. On BHA 2 the limit is set mainly by the hydraulic heat: the median H is 163 kW and the median R 33 kW, against a median Q of 258 kW (calculated). The conduction bound is the larger rock bound in all 1,520 solves.

## 58-32 diagnosis

The tables are in [`forge58-32/`](forge58-32): [`window_diagnostics.csv`](forge58-32/window_diagnostics.csv) for every declared window from 1 to 8 August and the flagged window of 15 August, [`same_day.csv`](forge58-32/same_day.csv), [`hour_of_day.csv`](forge58-32/hour_of_day.csv), [`pit_events.csv`](forge58-32/pit_events.csv) and [`surface_10min.csv`](forge58-32/surface_10min.csv). The surface record is the Pason files for 1 to 8 August 2017.

**The flagged windows (D1).** Of the 67 primary-flow flags, 65 are on BHA 2 in 12.25 in hole and 2 on BHA 1 at about 300 ft on 1 August (measured). Their median rise is 1.80 K (0.95 to 3.22 K), and the rise the limit allows, 1.25 (R + H) / (ṁ c̄_p), is a median 1.51 K (0.89 to 1.87 K). The offset to the limit has a median of 0.22 K, an interquartile range of 0.14 to 0.43 K and a largest value of 1.42 K; 57 of the 67 are within 0.5 K of the limit and 65 within 1 K. The excess heat, Q less the limit, has a median of 34 kW (2 to 223 kW). The 11 windows flagged on the secondary flow only exceed its limit by 0.006 to 0.33 K and lie at 0.84 to 1.00 of the primary-flow limit. Ten are on BHA 2 on 5 and 6 August, and one on BHA 7 at 4,148 ft on 15 August, drilled with a mud motor (calculated).

**Same assembly, same days (D2).** On each of 4, 5 and 6 August the flagged and unflagged BHA 2 windows have median inlets within 0.8 K of each other and median flows within 17 US gal/min (calculated). The flagged windows have the larger rise and lie deeper on 4 and 5 August:

| Day | Group | Windows | Inlet, °C | Return, °C | Rise, K | Allowed rise, K | Flow, US gal/min | Bit, ft |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 4 August | flagged | 24 | 45.8 | 47.1 | 1.39 | 1.16 | 599 | 1,296 |
| 4 August | unflagged | 12 | 45.0 | 45.6 | 0.63 | 1.07 | 615 | 751 |
| 5 August | flagged | 27 | 49.0 | 50.9 | 1.79 | 1.57 | 594 | 1,787 |
| 5 August | unflagged | 8 | 49.2 | 50.2 | 1.07 | 1.52 | 607 | 1,706 |
| 6 August | flagged | 24 | 53.3 | 55.4 | 1.99 | 1.84 | 593 | 2,068 |
| 6 August | unflagged | 5 | 53.7 | 55.3 | 1.59 | 1.96 | 577 | 2,164 |

Medians, with flags on either flow counted as flagged (calculated). Over the 105 BHA 2 windows the measured rise and the allowed rise have a correlation of 0.71, and 75 of the 105 are flagged on one flow or both.

**Inlet and return (D3).** In the 10-minute bins within three hours of each of the 67 primary-flow flagged windows whose mean `Flow In` exceeds 300 US gal/min, the median of `Temp Out` − `Temp In` is 1.75 K across the windows (0.53 to 2.15 K), and the correlation of the two series has a median of 0.85 (0.29 to 0.98). Around the unflagged BHA 2 windows of the same days the difference is 1.17 K and the correlation 0.92. No 10-second bin of 1 to 8 August with `Flow In` above 300 US gal/min lacks an inlet reading, and the largest step of the inlet between 10-second bins within three hours of a flagged window is 1.36 K (calculated). On 56-32 the inlet lost its signal for 25 minutes and returned 32 K higher ([56-32 diagnosis](../forge56-32/diagnosis/README.md)).

**Inlet and pit volume (D4).** The correlation of the 10-minute inlet with `Pit Total` around the same 67 windows has a median of −0.17 (−0.93 to 0.78). While pumping, `Pit Total` rose by more than 10 bbl within 30 minutes 27 times from 1 to 8 August; the inlet fell in 15 of them, by a median of 0.16 K, and the return by a median of 0.24 K (calculated).

**Hour of day (D5).** The median of `Temp Out` − `Temp In` while pumping lies between 0.43 and 1.93 K by hour, lowest from 02:00 to 04:59. The 78 flagged windows fall in 23 of the 24 hours, at most six in one hour (calculated). The median inlet by hour, 42.5 to 54.5 °C, also changes with the depth drilled over the eight days, so it does not isolate a daily cycle (inferred).

**Flow (D6).** For 4, 5 and 6 August, entry 11's table A2 gives report-to-Pason flow ratios of 0.708, 0.725 and 0.730, against the declared 0.70551 from September rows (calculated). With these ratios the primary flow would be 0.3 to 3.4 % higher, and Q higher by the same fraction. To put the flagged windows on the limit, the primary flow would have to be lower by a median factor of 0.26 (0.00 to 0.92), with R at its primary-flow value. The secondary-only windows cross the limit at 1.005 to 1.40 times the primary flow; the secondary flow is 1.417 times it (calculated).

**Rotary power.** The rotary power that would put a flagged window on the limit has a median of 27 kW (1.4 to 178 kW). At the median `Rotary Speed` of 86 in these windows, 27 kW is a surface torque of 3.0 kN m (2.2 kft lbf), and 178 kW is 19.8 kN m (14.6 kft lbf) (calculated, with `Rotary Speed` taken as revolutions per minute; the daily reports give 90 RPM). No unit for this channel was found: the Pason heading gives none, `1006.zip` contains no mud log as LAS or text, the depth record `MU-ESW1 data to 7536'(TD).csv` names it `Surface Torque (psi)`, a pressure with no stated conversion to torque, and the committed operations rows give report torques only (measured). Its median is 137 in the flagged BHA 2 windows and 98 in the unflagged BHA 2 windows of the same days. Across the 105 BHA 2 windows it has a correlation of 0.38 with the offset to the limit, and 0.29 after a linear trend with bit depth is removed from both (calculated). The 16B record gives a median top-drive torque of 15.5 kft lbf at 60 RPM, 147 kW (calculated), on another rig and in another hole size.

**Lag (D7).** The time for one circulation, from the string and annulus volume, is a median 21 minutes (4.9 to 25.4 minutes). Taking the inlet one circulation earlier raises the median offset to the limit from 0.22 K to 0.33 K and removes the excess in 4 of the 67 windows; with 0.5 and 1.5 circulations it removes 2 and 9 (calculated).

**Notes for the period (D9).** The daily reports for 4 to 6 August record BHA 2 drilling 12.25 in hole at 90 RPM and 25 klbf weight on bit with full mud returns, work on the rotary table from 10:00 to 10:45 on 4 August, the repair of a broken rotary chain from 19:30 to 20:30 on 5 August, and the replacement of the rotary table for bad bearings on 7 August (measured, [`operations-extended.csv`](../forge58-32/thermal/inputs/operations-extended.csv)). The mud reports give 9.0 to 9.2 lb/US gal, a plastic viscosity of 14 to 16 cP and a yield point of 20 to 24 lbf/100 ft² on those days (measured, [`mud_reports.csv`](../forge58-32/mud_reports.csv)). Six rows of those days have their description suppressed by the extract's rule. No committed row names a mud cooler or a surface temperature sensor for the period.

### Candidate causes

Each assessment is inferred.

- **An offset between the inlet and return sensors.** The evidence fits. The offsets to the limit are small and close together, with an interquartile range 0.29 K wide, and 57 of the 67 lie within 0.5 K. The flagged windows are those whose rise is closest to the allowed rise. The 58-32 record has no third temperature reading to tell an inlet error from a return error.
- **An inlet record fault like 56-32's.** The evidence does not fit. The inlet has no gap or step of the 56-32 kind near the flagged windows, and it moves with the return (median correlation 0.85). The size of the excess does not separate the two wells: the median Q / (R + H) of the flagged windows is 1.47, inside the range of 1.43 to 3.03 of the 56-32 shallow assemblies' medians, while the rise is 1.8 K here.
- **The flow scaling.** The evidence does not fit. The August report ratios would raise the flow, and the flags would need the flow lower by a median factor of 0.26.
- **Rotary power.** The size fits. The median excess corresponds to 2.2 kft lbf at 86 RPM, below the median of 15.5 kft lbf on 16B, and the unitless torque channel reads higher in the flagged windows. Without a unit for that channel the rotary power cannot be calculated.
- **A changing inlet.** The evidence does not fit in general: the lagged inlet removes the excess in 4 of 67 windows.
- **The settings of the bound.** They account for 9 of the 67 flags.

The offset and the rotary power both fit, and they can act together. A torque unit for the 58-32 Pason `Surface Torq` channel would give the rotary power directly. A third temperature of the mud, from another source, or a period in which both sensors are in the same mud, would give the offset.

## Behaviour at a small rise

| Well | Windows with Q > 0 | Median limit / Q | Rise at which the median window lies 0.5 K from the limit | Windows within 0.5 K of the limit | Their rise | Of them inconsistent |
|---|---:|---:|---:|---:|---|---:|
| 58-32 declared, primary flow | 731 | 3.18 | 0.23 K | 89 | 0.45 to 2.20 K | 57 |
| 58-32 under the 56-32 settings, primary flow | 731 | 3.70 | 0.18 K | 87 | 0.45 to 2.24 K | 49 |
| 16B | 104 | 6.52 | 0.09 K | 0 | | 0 |
| 16A | 357 | 4.06 | 0.16 K | 0 | | 0 |

A sensor offset of 0.5 K alone can move a window across the limit when its offset to the limit is within 0.5 K. On 58-32 every such window has a rise of 2.24 K or less; on 16B and 16A none exists, and the smallest margins are 3.7 K and 20.6 K (calculated, [`small_rise.csv`](small_rise.csv)).

An absolute allowance of 0.5 K on the rise, beside the 25 % margin, would clear 57 of the 67 58-32 flags on the primary flow. On 56-32 it would clear 1 of the 113 flags: 112 exceed the limit by more than 0.5 K and one by 0.28 K. These 56-32 figures were calculated after the declaration from the committed [`energy_balance.csv`](../forge56-32/diagnosis/energy_balance.csv) and are not part of the rule. The allowance is a possible change and was not made: its size would be chosen after seeing these results, so the rule stays as declared.

## Limits

The rule is one-sided, as described above. The bounds are upper limits under settings chosen for the 56-32 diagnosis, and the margin is that diagnosis's choice; neither is changed here. The 58-32 surface record used for the diagnosis covers 1 to 8 August, so the flagged window of 15 August has the committed tables only. The 16A inlet is a depth-indexed substitute for a time record. The 16B mud is the nearest sample in the hole section, which may belong to a fluid system other than the window's; the S1 and S2 protocols separate those systems. Five 16B windows are unclassified. The rotary power of 16B and 16A is the whole surface power, and only part of it heats the mud.

## Files

| File | Contents |
|---|---|
| [`declaration.md`](declaration.md) | the method, committed before the classification |
| [`energy_rule.py`](energy_rule.py) | the rule and the conduction bound; the 56-32 and 58-32 rebuilds |
| [`bounds_forge16.py`](bounds_forge16.py) | 16B and 16A heat terms on `85f23db`; writes `forge16b/terms.csv`, `forge16a/terms.csv` |
| [`bounds_5832.py`](bounds_5832.py) | 58-32 heat terms under the 56-32 settings on `a2cb31b` with BoreTHM 1.9.0; writes `forge58-32/terms_5632_settings.csv` |
| [`surface_16b.py`](surface_16b.py) | 16B surface channels from GDR 1516; writes `forge16b/rotary.csv` |
| [`classify.py`](classify.py) | the classes and summaries; writes `*/energy_balance*.csv`, `*/summary*.csv`, `forge58-32/declared_classes.csv`, `flagged_shares.csv`, `small_rise.csv` |
| [`diagnose_5832.py`](diagnose_5832.py) | 58-32 diagnostics from GDR 1006; writes the other files in `forge58-32/` |
| [`flagged_shares.csv`](flagged_shares.csv) | windows classified and energy-inconsistent, by well and classification |
| [`small_rise.csv`](small_rise.csv) | windows within 0.5 K of the limit, and the rise at which the median window lies 0.5 K from it |
| [`forge16b/terms.csv`](forge16b/terms.csv), [`forge16a/terms.csv`](forge16a/terms.csv) | the heat terms and their inputs, one row per window |
| [`forge16b/terms-source.json`](forge16b/terms-source.json), [`forge16a/terms-source.json`](forge16a/terms-source.json) | the code commit and settings of the rerun |
| [`forge16b/rotary.csv`](forge16b/rotary.csv) | 16B rotary power per window, with the check of the row selection |
| [`forge16b/energy_balance.csv`](forge16b/energy_balance.csv), [`forge16a/energy_balance.csv`](forge16a/energy_balance.csv) | each window with its terms, limit, ratio, class, offset to the limit, rotary power to the limit and rotary secondary |
| [`forge16b/summary.csv`](forge16b/summary.csv), [`forge16a/summary.csv`](forge16a/summary.csv) | counts and medians by run |
| [`forge58-32/declared_classes.csv`](forge58-32/declared_classes.csv) | the declared part D terms of every classified window and flow, with the offset to the limit and the allowed rise |
| [`forge58-32/terms_5632_settings.csv`](forge58-32/terms_5632_settings.csv), [`forge58-32/terms_5632_settings-source.json`](forge58-32/terms_5632_settings-source.json) | the D8 heat terms, one row per window and flow, and the settings |
| [`forge58-32/energy_balance_5632_settings.csv`](forge58-32/energy_balance_5632_settings.csv), [`forge58-32/summary_5632_settings.csv`](forge58-32/summary_5632_settings.csv) | D8 classes, and counts and medians by assembly and flow |
| [`forge58-32/window_diagnostics.csv`](forge58-32/window_diagnostics.csv) | D1, D3, D4, D6 and D7 for every declared window of 1 to 8 August and the flagged window of 15 August |
| [`forge58-32/same_day.csv`](forge58-32/same_day.csv) | D2 |
| [`forge58-32/hour_of_day.csv`](forge58-32/hour_of_day.csv) | D5 |
| [`forge58-32/pit_events.csv`](forge58-32/pit_events.csv) | D4, changes of `Pit Total` above 10 bbl within 30 minutes |
| [`forge58-32/surface_10min.csv`](forge58-32/surface_10min.csv) | 10-minute means of the Pason channels for 1 to 8 August, all rows and pumping rows |

To reproduce, from the repository root:

1. `python validation/energy-check/energy_rule.py rebuild-5632 --check-bound TREE` with a checkout of `ba56445` whose package is installed, and `python validation/energy-check/energy_rule.py rebuild-5832`.
2. `python validation/energy-check/bounds_forge16.py 16b TREE --wholewell PATH` and `python validation/energy-check/bounds_forge16.py 16a TREE` with a checkout of `85f23db` whose package is installed. PATH is the output of `git show d4a4c12:src/borethm/studies/validate_forge16b_wholewell.py`.
3. `python validation/energy-check/bounds_5832.py TREE` with a checkout of `a2cb31b` and BoreTHM 1.9.0 installed from the `v1.9.0` tag.
4. `python validation/energy-check/surface_16b.py 1516.zip SCRATCH`, then `python validation/energy-check/classify.py`, then `python validation/energy-check/diagnose_5832.py 1006.zip SCRATCH`. SCRATCH is a folder outside the repository.

[`../../tests/test_energy_check.py`](../../tests/test_energy_check.py) checks the 56-32 rebuild, the 58-32 reproduction and the rebuild of each new well's classes from its `energy_balance.csv`.
