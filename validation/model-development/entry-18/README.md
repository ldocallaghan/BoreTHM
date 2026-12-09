# Entry 18: a default mud from measured geothermal muds

This entry proposes plastic viscosity (PV) and yield point (YP) values for the package's default mud, based on the mud reports committed for the FORGE wells. The values are added as a named preset, `fluids.Mud.preset('forge-median', rho_surface)`, which is off by default. The entry reports what the values would change if they became the default. The default mud, `fluids.Mud` with PV 27 mPa s at 26.7 °C and YP 28 lbf/100 ft², is unchanged. The base is `origin/main` at `5ede621` (BoreTHM 1.9.1).

Each statement is labelled *measured* (read from a record or a source), *calculated* (derived with a stated method) or *inferred*.

## Measured values

**FORGE mud reports** (calculated from the committed files, [mud_values.py](mud_values.py), [mud-values.csv](mud-values.csv)). Percentiles are linear between order statistics, and every reading counts once as reported. "Thickened" leaves out readings with PV of 3 cP or less, which the reports give where the hole was drilled with water or a near-water fluid.

| Well | File | Readings (all; thickened) | Density p10, median, p90 (kg/m³) | PV p10, median, p90 (cP), all | YP p10, median, p90 (lbf/100 ft²), all | PV, thickened | YP, thickened |
|---|---|---|---|---|---|---|---|
| 58-32 | `forge58-32/mud_reports.csv` | 52; 52 | 1,007 / 1,031 / 1,114 | 6.0 / 8.0 / 14.9 | 10.1 / 14.0 / 19.9 | as all | as all |
| 56-32 | `forge56-32/mud_reports.csv` | 25; 25 | 1,031 / 1,054 / 1,078 | 12 / 15 / 19 | 6.4 / 17 / 23.6 | as all | as all |
| 78B-32 | `forge78b-32/thermal/inputs/mud_reports.csv` | 16; 6 | 995 / 995 / 1,066 | 2 / 2 / 17 | 1.5 / 2 / 18.5 | 11 / 14.5 / 31 | 8 / 14 / 25.5 |
| 16A | `forge16a/daily_well_inputs.csv` | 94; 94 | 1,054 / 1,078 / 1,078 | 12 / 17 / 21.7 | 7 / 15 / 25 | as all | as all |
| 16B | `forge16b/mud_samples.csv` | 22; 8 | 1,001 / 1,007 / 1,030 | 1 / 1.5 / 13 | 1 / 1 / 8 | 10.4 / 13 / 14.3 | 6.7 / 8 / 11.4 |
| All five | | 209; 185 | 995 / 1,042 / 1,078 | 2 / 14 / 20 | 2 / 14 / 23.2 | 7 / 15 / 20 | 7 / 14 / 24 |

**Notes on the readings.**
- Density readings number 280 over all five files. One 56-32 reading of 3,954 kg/m³ (33 lb/gal) is far above that file's 90th percentile of 1,078 kg/m³ and is probably an entry error (inferred).
- The largest 78B-32 PV, 43 cP with YP 29 on 2 July 2021, equals the funnel viscosity on the same row of the published daily report. It is probably an entry error too (inferred). It is kept in the table as committed.

**The temperature of the readings.**
- None of the reports states the temperature at which PV and YP were measured (measured).
- The field standard for water-based fluids, ISO 10414-1:2001, which API RP 13B-1 (2003) adopts, asks for the test "at a temperature as near as practical to that of the drilling fluid at the place of sampling, but not differing by more than 6 °C (10 °F)" (section 6.3.2.1). The fixed test temperatures of 50 and 65 °C belong to the oil-based standard, ISO 10414-2:2002.
- The FORGE forecasts of this repository declared 48.9 °C (120 °F) for field PV as an assumption (`forge56-32/comparison_protocol.md`; `forge58-32/mud_reports.csv`, column `pv_ref_T_primary_C`).

**Published values for water-based geothermal muds** (measured, as the sources report them; read through saved excerpts):

| Source | Well and type | Section and mud | Density | PV (cP) | YP (lbf/100 ft²) | Temperatures stated |
|---|---|---|---|---|---|---|
| Rivas (2021), 56-32 end-of-well report, GDR 1295 | Utah FORGE 56-32, monitoring well in an enhanced geothermal system | 17½ in, lime/gel/water | 8.7 lb/gal | 12–22, mean 17 | 10–21, mean 15.5 | Planned interval temperature below 100 °F; test temperature not stated |
| Rivas (2021) | As above | 12¼ in, HT-treated gel/water/polymer | 8.8 lb/gal | 15 | 16 | Planned interval temperature below 200 °F; test temperature not stated |
| GRG daily drilling reports, 78B-32, 27 June to 31 July 2021, GDR 1330 | Utah FORGE 78B-32, vertical | 22 in to 10⅝ in, spud mud then low-solids non-dispersed | 8.6–9.1 lb/gal | 8–19 | 7–22 | Pit samples; maximum logged bottom-hole temperature 416 °F (29 July 2021); test temperature not stated |
| Naganawa and Okabe (2014), Stanford Geothermal Workshop SGP-TR-202 | "Well B", Japanese exploration well | 12¼ in, 1,322–1,457 m | about 1.5 SG | 19 | 28 | Not stated |
| Finger and Blankenship (2010), SAND2010-6048, p. 33 | "A number of geothermal wells in several reservoirs", not named | Range | 1.03–1.15 g/cm³ | 10–20 (0.01–0.02 Pa s) | Given in kPa, a unit that cannot be right for a yield point; not used | Not stated |

**The package default.** The default's PV and YP (27 cP and 28 lbf/100 ft² at 26.7 °C) are the 80 °F values of Anawe and Folayan (2018), a laboratory bentonite, CMC and barite mud (`fluids.py`). In the same table, PV at 80, 120, 160 and 200 °F is 27, 19, 13 and 9 cP, and YP is 28, 23.5, 18 and 14 (measured, read through a fetched summary of the paper).

**How the default compares with FORGE.** Where the FORGE muds were thickened, the median YP of 14 is half the default's 28 (calculated). For PV the comparison depends on the unstated test temperature:
- at 26.7 °C, the median of 15 cP is 0.56 of the default's 27 cP;
- at 48.9 °C, it corresponds to 23 cP at 26.7 °C, 0.85 of the default (calculated with the package's rule that PV follows water's viscosity).

## Proposal

**The values.** PV 15 cP and YP 14 lbf/100 ft², the medians of the 185 thickened FORGE readings, with PV referenced to 48.9 °C (`fluids.MUD_PRESETS['forge-median']`).

**Why these values.**
- They are the measured values of geothermal wells drilled with water-based mud in granite at the one site with committed reports. They lie within the published ranges above.
- The water-like readings are left out because a mud default describes a mud. A well drilled with water uses `fluids.water()`.
- The reference temperature of 48.9 °C is the one this repository's FORGE forecasts already declare for the same readings. This is an assumption, as above. With 26.7 °C the preset's PV at that temperature would be 15 cP in place of 23 cP.

**The temperature dependence stays as it is.** PV follows water's viscosity, and in the default physics the part of the stress that YP gives scales with PV (entry 16).
- In the Anawe and Folayan table, PV falls from 80 to 200 °F about as water's viscosity does (0.33 of its 80 °F value against about 0.35 for water), and YP falls to 0.50 (measured; ratios calculated).
- So in that mud YP falls to half its 80 °F value while PV falls to a third. The package's rule makes the part of the stress that YP gives fall in proportion to PV.
- This is the same for the default and the preset, and is not changed here.

**Density.** It is unchanged: the preset takes the surface density as its argument, as `fluids.Mud` does.

## What it would change

The comparisons below put the preset in place of the default inside an analysis script ([mud_effects.py](mud_effects.py)). They patch `fluids.PV_REF`, `fluids.YP_REF`, `fluids.PV_REF_T` and the defaults of `fluids.Mud` in that process only. Each site evaluation runs in a fresh process.

### The five built-in sites

Calculated, [sites/site-counts.csv](sites/site-counts.csv) and [sites/site-values.csv](sites/site-values.csv):
- **Unchanged code with the default mud.** The evaluations with the current default reproduce the v1.9.1 results in all 71,976 leaf values of `result_dict` apart from `versions`, so the new options leave the sites unchanged.
- **With the preset.** 29,204 of the 71,976 values change.
- **What does not change.** Status, verdict, pipe and flow are the same at every site under both physics choices.
- **Newberry** is drilled with water and does not change.

| Site | Physics | Bit (°C), current → preset | Return (°C) | Standpipe pressure (MPa) | Values changed |
|---|---|---|---|---|---|
| Soultz | v1.8.0 | 194.05 → 194.15 | 80.06 → 79.78 | 43.04 → 41.95 | 6,128 of 13,141 |
| Soultz | v1.7.0 | 196.28 → 196.12 | 80.95 → 80.64 | 48.97 → 47.58 | 6,121 of 13,125 |
| United Downs | v1.8.0 | 226.37 → 226.43 | 77.16 → 76.87 | 48.26 → 47.02 | 3,772 of 8,551 |
| United Downs | v1.7.0 | 239.43 → 239.40 | 75.29 → 75.00 | 44.42 → 43.13 | 4,231 of 9,552 |
| Larderello | v1.8.0 | 46.17 → 60.79 | 59.60 → 62.09 | 7.81 → 7.14 | 1,120 of 2,743 |
| Larderello | v1.7.0 | 68.68 → 68.81 | 62.29 → 61.98 | 8.97 → 7.61 | 1,229 of 3,021 |
| Pannonian | v1.8.0 | 193.58 → 193.82 | 76.53 → 76.28 | 33.76 → 32.89 | 3,305 of 7,448 |
| Pannonian | v1.7.0 | 195.23 → 195.25 | 77.16 → 76.90 | 38.09 → 37.00 | 3,298 of 7,431 |
| Newberry | both | unchanged | unchanged | unchanged | 0 |

**Where the changes are large.**
- Apart from Larderello under v1.8.0, the bit temperature changes by −0.16 to +0.24 K, the return by −0.25 to −0.31 K, and the standpipe pressure by −0.67 to −1.39 MPa.
- Larderello's bit temperature under v1.8.0 rises by 14.6 K, and its mass flow by 0.11 kg/s (calculated). That is the largest change of any site. The next section traces it.

### Why Larderello changes under v1.8.0

Both evaluations were rerun with every Model 1 solve logged. The solves at the chosen flow were then repeated from other seeds and over a range of flows. The diagnostic scripts are not part of this entry.

- **The same path.** Both evaluations take three fluid passes and make the same 33 circulation runs. They choose the same pipe (TK-Drakon coated) and flow (30 L/s), need no seeded retry and no backpressure, and every solve converges (calculated).
- **The first difference** is the first solve with the mud, at 5 L/s in the second fluid pass. Its bit temperature is 100.06 °C with the current default and 99.97 °C with the preset (calculated). Below 30 L/s the solves of the two evaluations differ by at most 0.21 K. At 30 L/s the one-year solves differ by 0.04 K, and both annuli are laminar at every depth.
- **Where the 14.6 K arises.** The final solve at 30 L/s includes the rock's exposure and is seeded from the one-year solve. Its annulus regime differs between the muds (calculated, at the second pass's 31.12 kg/s):
  - with the current default, the largest generalised Reynolds number in the annulus is 2,609. That is 0.3 % below the lower bound of the Erge transition band (2,616), so the annulus is laminar at every depth and the bit is at 46.19 °C;
  - with the preset, the largest is 4,073 against a lower bound of 2,653. Every depth is in the band, with a median blend of 0.29, and the bit is at 60.92 °C.
- **One solution for each mud.** Seeded from the other mud's solution, each mud returns its own solution within 0.001 K (calculated). From a laminar seed and from a seed in the band, the preset gives the same bit temperature within 0.005 K at each flow from 29.0 to 30.0 kg/s, in steps of 0.1 kg/s (calculated). No second solution was found, and the runs show no fault of the solver or the evaluator (inferred).
- **A steep response.** With the preset, the bit is at 47.08 °C at 29.5 kg/s, 57.18 °C at 30.0 kg/s and 60.72 °C at 31.0 kg/s. With the current default it is at 46.44 °C at 30.0 kg/s, and at most 6.2 % of the depths are in the band up to 35 kg/s (calculated). The preset's lower PV and YP lower the annulus viscosity and raise the Reynolds number. Once the annulus is in the band, its films rise towards their turbulent values. The warmer annulus has a lower viscosity and so a higher Reynolds number (inferred).
- **What follows.** The 14.6 K comes from the preset's rheology, which moves Larderello's annulus into the transition band at a flow where the current default's annulus is 0.3 % below it in Reynolds number (calculated). With the current default, flows from 24 to 35 kg/s give bit temperatures from 45.9 to 48.7 °C, so in this range the flow alone moves the bit by at most 2.8 K (calculated). The other sites change by less than 0.3 K, so their annuli are inferred to be away from the edge of the band at their chosen flows; their regimes were not calculated here. The mass flow differs by 0.11 kg/s because the last fluid pass builds the mud at 1,036.0 kg/m³ with the preset and at 1,032.4 kg/m³ with the current default (calculated).

### The ten wells of entry 16

These are cases A and B: a recorded inlet of 61.7 °C, and a chilled inlet of 32.2 °C (calculated, [mud-wells.csv](mud-wells.csv)).

| Well | Drop, default mud (K) | Drop, preset (K) | BHCT A, preset (°C) | BHCT B, preset (°C) |
|---|---|---|---|---|
| 3.5 km TVD, 2 km lateral, 1.5 m³/min, 2 m/h | 69.50 | 90.56 | 169.31 | 78.75 |
| 3.5, 2, 1.5, 20 | 95.76 | 38.76 | 179.68 | 140.91 |
| 3.5, 2, 2.0, 2 | 54.91 | 18.12 | 172.35 | 154.23 |
| 3.5, 4, 1.5, 2 | 102.23 | 35.01 | 191.97 | 156.96 |
| 4.5, 2, 1.5, 2 | 80.90 | 61.29 | 176.56 | 115.27 |
| 4.5, 2, 1.5, 20 | 97.71 | 28.78 | 184.64 | 155.86 |
| 4.5, 4, 1.5, 2 | 78.86 | 26.50 | 195.25 | 168.75 |
| 5.5, 2, 1.5, 2 | 87.09 | 45.25 | 181.90 | 136.66 |
| 5.5, 2, 1.5, 20 | 55.88 | 21.49 | 188.21 | 166.72 |
| 5.5, 4, 1.5, 2 | 53.64 | 20.23 | 197.64 | 177.41 |

**What the preset changes.**
- With the preset, three of the ten drops stay above 44.25 K, 1.5 times the inlet drop: 90.56, 61.29 and 45.25 K.
- Case A's BHCT is higher in all ten wells, by 3.8–44.0 K (calculated).
- Entry 16 showed that the large drops arise where case A is partly turbulent and case B laminar. With the thinner mud more of case A is turbulent, so its BHCT is higher, and the switch still happens between A and B in three wells (inferred from entry 16's mechanism).

### The twelve wells that matched NOV's figures

These are cases A to D for the wells of `cooling-counterfactuals/synthetic/nov-matches.csv`. Cases C and D are A and B with the TK-Drakōn coated drill pipe of 0.635 mm. The table gives the chiller drop (A − B) and the coating effects (A − C and B − D) for the default mud and the preset (calculated, [mud-nov.csv](mud-nov.csv)).

| Well (TVD km, lateral km, m³/min, m/h) | A − B default | A − B preset | A − C default | A − C preset | B − D default | B − D preset |
|---|---|---|---|---|---|---|
| 3.5, 4, 2.0, 20 | 14.18 | 5.12 | 60.80 | 62.03 | 63.91 | 72.54 |
| 3.5, 8, 1.5, 2 | 20.86 | 7.56 | 35.40 | 36.09 | 41.73 | 42.68 |
| 3.5, 8, 1.5, 20 | 7.69 | 2.62 | 26.34 | 25.90 | 34.24 | 31.98 |
| 3.5, 8, 2.0, 20 | 3.17 | 0.82 | 43.19 | 43.37 | 50.10 | 51.84 |
| 4.5, 4, 2.0, 20 | 11.42 | 3.75 | 56.91 | 57.86 | 60.98 | 67.91 |
| 4.5, 8, 1.5, 2 | 15.34 | 5.65 | 33.16 | 32.79 | 40.83 | 40.14 |
| 4.5, 8, 2.0, 20 | 2.46 | 0.49 | 39.44 | 39.55 | 45.96 | 47.18 |
| 4.5, 8, 2.5, 20 | 0.75 | 0.28 | 57.45 | 57.66 | 67.92 | 68.49 |
| 5.5, 2, 2.5, 20 | 7.16 | 5.05 | 71.83 | 73.03 | 83.28 | 86.37 |
| 5.5, 4, 2.0, 2 | 18.61 | 5.51 | 63.49 | 64.83 | 63.49 | 74.77 |
| 5.5, 8, 2.0, 2 | 5.08 | 1.07 | 48.80 | 49.11 | 55.06 | 57.85 |
| 5.5, 8, 2.5, 20 | 0.34 | −0.04 | 53.45 | 53.61 | 63.14 | 63.58 |

**What the preset changes in these wells.**
- The chiller drop falls in every well, from 0.34–20.86 K to −0.04–7.56 K.
- The coating effect without the chiller (A − C) changes by −0.44 to +1.34 K.
- The coating effect with the chiller (B − D) changes by −2.26 to +11.28 K. Four wells have a default chiller drop above 14 K. The largest rises, 11.28 and 8.63 K, are in two of them (default drops 18.61 and 14.18 K). In the other two (20.86 and 15.34 K), B − D changes by +0.95 and −0.69 K (calculated).

### FORGE comparisons

The FORGE comparisons use the recorded muds of each well. Case A of the 265 windows of 56-32, assemblies 6 to 11, was rerun with the preset in place of the default. It reproduces the declared v1.8.0 return predictions within 2 × 10⁻⁹ K (calculated, [mud-forge-56-32.csv](mud-forge-56-32.csv)), so no FORGE validation result changes.

## Files

| File | Contents |
|---|---|
| [mud_values.py](mud_values.py), [mud-values.csv](mud-values.csv) | The measured FORGE values |
| [mud_effects.py](mud_effects.py) | The site, well and FORGE comparisons |
| [sites](sites) | The site comparison tables; the `result_dict` files are not kept |
| [mud-wells.csv](mud-wells.csv), [mud-nov.csv](mud-nov.csv), [mud-forge-56-32.csv](mud-forge-56-32.csv) | The well and FORGE comparisons |

## Reproduce

From this folder, with BoreTHM installed from the checkout and at most four processes:

```text
python mud_values.py mud-values.csv
python mud_effects.py sites sites
python mud_effects.py wells mud-wells.csv
python mud_effects.py nov mud-nov.csv
python mud_effects.py forge mud-forge-56-32.csv
```

The site comparison took about 30 minutes on four processes, and the others a few minutes each.
