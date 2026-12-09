# Entry 16: laminar annulus flow under chilled mud

In ten synthetic wells of the [cooling counterfactuals](../../cooling-counterfactuals/README.md), chilling the inlet by 29.5 K lowered the bottom-hole circulating temperature (BHCT) by 53.64 to 102.23 K. This entry asks whether that drop comes from the physics or from the model. Its method was fixed in the [protocol](protocol.md), committed in `2774526` before any calculation beyond the reproduction of the ten wells. No model code, default, declared prediction, target or score changes. Every calculation uses BoreTHM 1.9.1 at `187d9ad`.

Each statement is labelled *measured* (read from a record or a source), *calculated* (derived with a stated method) or *inferred* (a conclusion the calculations support without proving). The terms are defined in the protocol:
- the **blend** is the weight of the turbulent annulus film coefficient, 0 below the start of the transition band and 1 above its end;
- the **laminar share** is the fraction of annulus length where the blend is below 0.5;
- the **inner-wall film** is the annulus film coefficient at the drill-string wall.

## Answers

1. **Mechanism.** The drop comes from the change of flow regime in the annulus (calculated).
   - Giving case B case A's blend at each depth removes 77–90 % of the drop in nine wells and 69 % in the tenth.
   - The change acts through the inner-wall film. Giving case B case A's inner-wall film removes 72–91 % of the drop. The outer-wall film removes 1–26 %, and the bore film 0–4 %.
2. **Sensitivity.** The large drop appears only where case A is partly turbulent and case B laminar (calculated).
   - Where both cases are fully laminar, the drop is 21–28 K: with a yield point (YP) that does not change with temperature, with YP 45 in nine wells, and with PV 40 in three.
   - Where case B is at most 40 % laminar, it is 1–21 K: with YP 10, with the `'v1.6.0'` annulus model, and with PV 15 in W3.
   - PV 15 or PV 40 moves wells across the switch in both directions, giving drops of 20–112 K.
   - By the protocol's rule, the large drop depends on the annulus model, PV, YP and YP's temperature dependence. It does not depend on the choice between the two Herschel-Bulkley transition bands.
3. **Applicability.** Two effects are missing from the laminar inner-wall film. For a Newtonian fluid both raise it (measured in the sources). For a shear-thinning mud their size is not established, and for rotation neither is the sign.
   - **Thermal entrance.** Case B's thermal entrance length is about 1.9–2.7 km above the bit. Over the laminar length, published entrance-region solutions give a film 7–10 % above the fully developed value on average, and 25 % in the well at 2 m³/min (calculated). The protocol's entrance criterion is met in one well of ten.
   - **Rotation.** At 60 rpm the rotational Reynolds number is at least 5.9 times the critical value for Taylor vortices without axial flow, over the whole laminar length of every well, and 6.6 to 8.8 times at the median (calculated). This meets the protocol's rotation criterion. The critical value at these axial Reynolds numbers, and the size of the effect on a shear-thinning mud, are not available from the sources read. One Newtonian study reports Nusselt numbers more than doubled by rotation at axial Reynolds numbers of 30–1200 (Jeng et al. 2007, abstract only).
4. **Evidence.** FORGE has laminar windows, so it can test the laminar treatment, but only in shallow, warm conditions (calculated).
   - Five sets have at least five laminar windows: 58-32 (717), 56-32 (166), 16B with its original mud (73), 78B-32 MWD (32) and 16A (8).
   - The return error in laminar windows is small: biases of −0.53 and −1.18 K and RMSEs of 1.25 and 1.99 K on 56-32 and 58-32 (calculated from declared predictions).
   - Laminar and turbulent windows have the same bias within its interval on 56-32 and on 78B-32 MWD. On 16A and 16B the laminar windows are warmer by 5.0 and 2.8 K, with intervals that exclude zero. Those two wells are development data, and the class of 16B depends on which mud record is used.
   - No FORGE window tests a chilled inlet at the depths of the synthetic wells.

## Step 2: mechanism

The ten wells are those of `chiller-drops.csv`, in its order (W1 to W10).

| Well | TVD (km) | Lateral (km) | Flow (m³/min) | Rate of penetration (m/h) |
|---|---|---|---|---|
| W1 | 3.5 | 2 | 1.5 | 2 |
| W2 | 3.5 | 2 | 1.5 | 20 |
| W3 | 3.5 | 2 | 2.0 | 2 |
| W4 | 3.5 | 4 | 1.5 | 2 |
| W5 | 4.5 | 2 | 1.5 | 2 |
| W6 | 4.5 | 2 | 1.5 | 20 |
| W7 | 4.5 | 4 | 1.5 | 2 |
| W8 | 5.5 | 2 | 1.5 | 2 |
| W9 | 5.5 | 2 | 1.5 | 20 |
| W10 | 5.5 | 4 | 1.5 | 2 |

Cases A and B of all ten wells reproduce `synthetic/cases.csv` within 0.005 K, the rounding of that file (calculated, [reproduction.csv](reproduction.csv)).

**Diagnostic runs.** Each run gives case B one quantity from case A's solution at each depth:

| Run | Quantity taken from case A |
|---|---|
| 1 | The blend |
| 2 | The inner-wall film |
| 3 | The outer-wall film |
| 4 | The bore film inside the string |

The share removed is the change in BHCT divided by the drop. These runs patch functions inside [mechanism.py](mechanism.py) through [films.py](films.py). They are diagnostics and are offered as no model.

Calculated, [attribution.csv](attribution.csv) and [mechanism-totals.csv](mechanism-totals.csv):

| Well | BHCT A (°C) | BHCT B (°C) | Drop (K) | Run 1 | Run 2 | Run 3 | Run 4 | Annulus to string, A→B (MW) | Rock to annulus, A→B (MW) | Laminar share A→B | Piece share A→B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| W1 | 125.27 | 55.77 | 69.50 | 69 % | 72 % | 3 % | 0 % | 6.1→2.1 | 1.3→2.0 | 0.74→1.00 | 0.30→1.00 |
| W2 | 158.05 | 62.29 | 95.76 | 86 % | 88 % | 5 % | 0 % | 9.3→2.8 | 1.3→2.6 | 0.55→1.00 | 0.30→1.00 |
| W3 | 168.53 | 113.63 | 54.91 | 77 % | 81 % | 1 % | 4 % | 13.8→10.4 | 0.5→1.9 | 0.05→0.54 | 0.02→0.30 |
| W4 | 172.94 | 70.71 | 102.23 | 90 % | 91 % | 4 % | 0 % | 10.8→3.6 | 1.3→2.6 | 0.49→1.00 | 0.22→1.00 |
| W5 | 142.30 | 61.40 | 80.90 | 78 % | 81 % | 4 % | 0 % | 7.7→2.7 | 1.2→2.1 | 0.67→1.00 | 0.33→1.00 |
| W6 | 167.31 | 69.61 | 97.71 | 89 % | 91 % | 26 % | 0 % | 10.2→3.5 | 1.2→2.6 | 0.56→1.00 | 0.33→1.00 |
| W7 | 179.74 | 100.89 | 78.86 | 89 % | 91 % | 12 % | 2 % | 11.4→6.5 | 1.1→2.6 | 0.50→0.98 | 0.25→0.96 |
| W8 | 154.59 | 67.50 | 87.09 | 83 % | 86 % | 3 % | 0 % | 8.9→3.3 | 1.0→2.1 | 0.64→1.00 | 0.35→1.00 |
| W9 | 174.33 | 118.44 | 55.88 | 85 % | 87 % | 9 % | 2 % | 10.9→8.3 | 1.0→2.5 | 0.56→0.88 | 0.35→0.35 |
| W10 | 184.99 | 131.35 | 53.64 | 87 % | 89 % | 8 % | 2 % | 11.9→9.5 | 1.0→2.4 | 0.50→0.82 | 0.28→0.28 |

**The two shares of laminar flow.** The piece share is the measure of `chiller-drops.csv`. It counts a string piece only if its whole length is laminar, so it gives lower values. By length, the annulus of case A is already 49–74 % laminar in the wells at 1.5 m³/min. In W9 and W10 the piece share does not change from A to B. Their length share rises from 0.56 to 0.88 and from 0.50 to 0.82 (calculated). In both, the mean blend over the annulus falls from 0.46 to 0.14 and from 0.51 to 0.19.

**Heat flows.** From A to B:
- the heat passing from annulus to string falls by 2.4 to 7.2 MW;
- the heat from the rock rises by 0.7 to 1.5 MW.

The bore of the string is turbulent along its whole length in every case (calculated). [mechanism-profiles.csv.gz](mechanism-profiles.csv.gz) gives every profile of the protocol on a 10 m grid.

## Step 3: sensitivity

**What changes.** Each setting changes one input from the default and reruns cases A and B. The settings and the sources of their values are in the protocol.

**Rheology under the default physics.** The default converts PV and YP to a power law with no yield stress, whose consistency scales with PV at the local temperature. The part of the stress that YP gives therefore scales with PV as well (calculated from the code). In the setting "YP constant", n and K are recomputed at each temperature from PV there and the reference YP. That setting is a diagnostic in [sensitivity.py](sensitivity.py).

**What each cell gives.** The drop in K, with the laminar share in A and in B in brackets. An asterisk marks a drop above 44.25 K, 1.5 times the inlet drop (calculated, [sensitivity.csv](sensitivity.csv)).

| Setting | W1 | W2 | W3 | W4 | W5 | W6 | W7 | W8 | W9 | W10 | Above 44.25 K |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Default | 69.5* (0.74/1.00) | 95.8* (0.55/1.00) | 54.9* (0.05/0.54) | 102.2* (0.49/1.00) | 80.9* (0.67/1.00) | 97.7* (0.56/1.00) | 78.9* (0.50/0.98) | 87.1* (0.64/1.00) | 55.9* (0.56/0.88) | 53.6* (0.50/0.82) | 10 |
| Annulus `'herschel-bulkley'` | 73.8* (0.69/1.00) | 93.9* (0.52/1.00) | 47.9* (0.03/0.49) | 100.0* (0.46/1.00) | 81.9* (0.63/1.00) | 82.6* (0.52/1.00) | 68.3* (0.47/0.98) | 86.3* (0.61/1.00) | 48.7* (0.53/0.85) | 47.9* (0.47/0.79) | 10 |
| Annulus `'v1.6.0'` | 7.4 (0.30/0.39) | 4.4 (0.28/0.36) | 10.7 (0.03/0.19) | 3.3 (0.22/0.28) | 5.0 (0.31/0.38) | 2.8 (0.31/0.36) | 2.2 (0.24/0.29) | 3.4 (0.32/0.38) | 1.8 (0.33/0.37) | 1.4 (0.25/0.31) | 0 |
| PV 15 mPa s | 109.3* (0.42/1.00) | 57.9* (0.37/0.77) | 20.5 (0.00/0.25) | 51.8* (0.31/0.71) | 111.6* (0.43/1.00) | 40.3 (0.40/0.71) | 37.0 (0.34/0.66) | 69.3* (0.45/0.87) | 29.2 (0.42/0.68) | 27.3 (0.36/0.64) | 5 |
| PV 40 mPa s | 26.1 (1.00/1.00) | 52.3* (0.98/1.00) | 108.8* (0.19/1.00) | 63.2* (0.81/1.00) | 25.2 (1.00/1.00) | 66.2* (0.81/1.00) | 73.6* (0.73/1.00) | 24.1 (1.00/1.00) | 73.7* (0.75/1.00) | 78.8* (0.69/1.00) | 7 |
| YP 10 lbf/100 ft² | 13.8 (0.00/0.16) | 8.0 (0.00/0.14) | 11.8 (0.00/0.00) | 6.4 (0.00/0.12) | 10.6 (0.00/0.18) | 5.8 (0.00/0.16) | 4.9 (0.00/0.14) | 8.1 (0.00/0.20) | 4.2 (0.00/0.18) | 3.7 (0.00/0.16) | 0 |
| YP 45 lbf/100 ft² | 26.1 (1.00/1.00) | 25.4 (1.00/1.00) | 84.7* (0.59/1.00) | 24.3 (1.00/1.00) | 25.2 (1.00/1.00) | 24.2 (1.00/1.00) | 23.1 (1.00/1.00) | 24.1 (1.00/1.00) | 22.9 (1.00/1.00) | 21.7 (1.00/1.00) | 1 |
| YP constant | 26.1 (1.00/1.00) | 24.9 (1.00/1.00) | 27.6 (1.00/1.00) | 23.9 (1.00/1.00) | 25.0 (1.00/1.00) | 23.5 (1.00/1.00) | 22.7 (1.00/1.00) | 23.8 (1.00/1.00) | 22.1 (1.00/1.00) | 21.4 (1.00/1.00) | 0 |

**Settings that meet the protocol's rule.** Each of these takes the drop to 44.25 K or below in at least half of the ten wells:
- the `'v1.6.0'` model (ten wells);
- PV 15 (five);
- YP 10 (ten) and YP 45 (nine);
- YP constant (ten).

The `'herschel-bulkley'` model, with the band of Founargiotakis et al. (2008) and the wall viscosity, gives drops from 15.1 K below to 4.3 K above the default and leaves the drop above 44.25 K in all ten wells.

**Where the large drops occur.** Calculated from the table:
- all 22 runs in which both cases are fully laminar give drops of 21.4–27.6 K;
- all 21 runs in which case B is at most 40 % laminar give 1.4–20.5 K;
- in all 33 drops above 44.25 K, case B is more laminar than case A, and in 32 of them the share rises by 0.19 or more;
- the drops above 95 K come with a laminar share in A of 0.19–0.56 and in B of 1.00.

## Step 4: applicability of the laminar treatment

### Thermal entrance

**Entrance length.** The laminar thermal entrance length is about 0.05 Re Pr D. This is Incropera et al. (2007), eq. 8.23, citing Kays and Crawford. Lienhard and Lienhard (2024, eq. 7.24) give 0.043 for uniform heat flux, after Shah and London (1978). Re Pr is the Péclet number ρ c_p V d_h / k, here 4.8 × 10⁵ to 6.8 × 10⁵ in case B (calculated).

**Entrance-region film.** No closed-form correlation for a concentric annulus could be read: Hirbodi et al. (2022) and Gnielinski's VDI Heat Atlas chapter G2 were not accessible. The entrance-region film is therefore calculated from the tabulated local Nusselt numbers of Lundberg, Reynolds and Kays (1963), table II.I.3: inner wall heated at constant flux, outer wall insulated. The tables are given at r* = 0.25 and 0.5. They are interpolated in r*, and the r* = 0.5 values are used above 0.5. Distance is measured upward from the lower end of each laminar stretch.

These are calculations only. No film in a solve was changed. The table's boundary condition is one of the fundamental solutions, which a well's walls do not follow exactly.

Calculated, [entrance-summary.csv](entrance-summary.csv) and [entrance-lengths.csv](entrance-lengths.csv). The longest laminar stretch of case B runs from the bit upward in every well.

| Well | Laminar length in B (m) | Entrance length, 0.05 Pe d_h (m) | Entrance length over stretch length | Mean film over fully developed film | Share of laminar length above 1.05 times |
|---|---|---|---|---|---|
| W1 | 5,827 | 1,984 | 0.34 | 1.10 | 0.29 |
| W2 | 5,827 | 1,966 | 0.34 | 1.10 | 0.29 |
| W3 | 3,160 | 2,719 | 0.86 | 1.25 | 0.74 |
| W4 | 7,827 | 1,958 | 0.25 | 1.07 | 0.21 |
| W5 | 6,827 | 1,966 | 0.29 | 1.08 | 0.24 |
| W6 | 6,827 | 1,949 | 0.29 | 1.08 | 0.24 |
| W7 | 8,680 | 1,950 | 0.22 | 1.07 | 0.19 |
| W8 | 7,827 | 1,949 | 0.25 | 1.07 | 0.21 |
| W9 | 6,850 | 1,954 | 0.29 | 1.08 | 0.24 |
| W10 | 8,020 | 1,947 | 0.24 | 1.07 | 0.20 |

**Against the protocol's criterion.** The entrance length is half the stretch length or more in W3 only, so the criterion is not met. The entrance region still covers the 1.9–2.7 km above the bit, where the annulus flow starts. There the inner-wall film is up to several times its fully developed value close to the bit, falling to within 5 % of it at the end of that length (calculated from the table).

**Case A.** Case A's laminar stretches are shorter. They begin above turbulent sections, and their mean film is 1.12–2.36 times the fully developed value (calculated).

### Rotation

**Definitions.** The rotational Reynolds number is Re_θ = Ω R_i d / ν. Here:
- R_i is the string radius and d the gap;
- ν is the slot model's wall viscosity divided by density.

The critical value for Taylor vortices, with the inner cylinder rotating and no axial flow, is that of Esser and Grossmann (1996, eq. 7). It is 70.2 at a radius ratio of 0.5, and about 75 at the wells' ratio near 0.6.

Calculated, [taylor.csv](taylor.csv). The critical value at the wells' median radius ratio is 75.5.

| Case | rpm | Re_θ, smallest per well | Re_θ, median per well | Axial Reynolds number on the wall viscosity, median per well |
|---|---|---|---|---|
| A | 60 | 585–674 | 743–1,606 | 3,750–11,100 |
| B | 60 | 446–493 | 496–668 | 2,510–4,490 |
| B | 120 | 892–985 | 992–1,336 | 2,510–4,490 |

At 60 rpm, Re_θ exceeds the critical value over the whole laminar length of case B in every well, by a factor of 5.9 or more. The protocol's rotation criterion is met (calculated).

**What the critical value leaves out.** The critical value is for no axial flow:
- The fitted shifts with axial flow cover axial Reynolds numbers up to 20 (Pinter et al. 2003), where the flow raises the critical value by a few per cent.
- No source read gives the critical value at axial Reynolds numbers of 2,500–11,000.
- For shear-thinning fluids, the onset moves in either direction depending on which viscosity defines the Reynolds number (Cagney and Balabani 2019; Alibenyahia et al. 2012, abstract).

Whether Taylor vortices form in these annuli is therefore not established (inferred).

**What the experiments with axial flow show.** Tachibana and Fukui (1964) measured heat transfer with rotation and axial flow at axial Reynolds numbers of 380–4,200. Their Taylor numbers, Ta = (v_r δ/ν)(δ/r)^½, reached 3,415. They describe the heat transfer as that of "vortices plus turbulent flow" at Taylor numbers below 10⁴ and axial Reynolds numbers below 2,000 (measured, air, water and methanol). On their definition, the median Ta of case B is 376–506 at 60 rpm and 752–1,013 at 120 rpm (calculated). That is inside their range, at a Prandtl number about ten times theirs.

### Literature on rotation and heat transfer

**Newtonian fluids.**
- Jeng et al. (2007, abstract) report Nu/Nu₀ above two for axial Reynolds numbers of 30–1,200 and rotational Reynolds numbers up to 2,922.
- Nouri and Whitelaw (1994, abstract) measured a 28 % rise in drag coefficient at 300 rpm in laminar Newtonian annular flow. For 0.2 % CMC the effect was smaller.

**Shear-thinning and yield-stress fluids.** The sources give no number for the change in heat transfer with rotation and axial flow.
- Masuda et al. (2019) found lower Nusselt numbers with stronger shear thinning in Taylor vortex flow without axial flow.
- Nouar et al. (1998, snippet) found that inner rotation reduced heat transfer at a heated outer wall for a Herschel-Bulkley fluid.
- Naimi et al. (1990) and Nouar et al. (1987) measured Couette-Taylor-Poiseuille heat transfer with Carbopol and CMC. They are known here only through a citing summary, which reports Taylor vortices delayed by the axial flow and the yield stress.

## Step 5: evidence from FORGE

**The rerun.** Case A of every window was rerun with a capture of the blend ([forge.py](forge.py), outputs in [forge-runs](forge-runs)). Every window converged. The rerun reproduces the declared return predictions of 78B-32, 58-32 and 56-32 within 0.0001 K, and the 78B-32 sensor predictions within 0.0005 K (calculated, [forge-reproduction.csv](forge-reproduction.csv)).

**The classes.** Classes come from the median blend over the annulus: laminar below 0.2, turbulent above 0.8. The errors are modelled minus measured: declared predictions for 78B-32, 58-32 and 56-32, and this entry's rerun for 16A and 16B.

Calculated, [forge-classes.csv](forge-classes.csv) and [forge-windows.csv](forge-windows.csv). Each cell gives the count, the bias in K and the RMSE in K. Classes with fewer than five windows show the count only.

| Well, target | Laminar | Transitional | Turbulent | Median bit depth, laminar and turbulent (m MD) |
|---|---|---|---|---|
| 78B-32, MWD (part A) | 32; −6.20; 15.22 | 3 | 73; −1.64; 5.75 | 814; 1,517 |
| 78B-32, return (part B) | 0 | 0 | 75; −1.38; 2.25 | ; 2,177 |
| 58-32, return | 717; −1.18; 1.99 | 43; −1.12; 1.27 | 0 | 1,453; |
| 56-32 assemblies 6–11, return | 166; −0.53; 1.25 | 64; −1.12; 1.54 | 35; −0.68; 1.43 | 2,061; 2,651 |
| 16A, return | 8; −0.37; 4.24 | 4 | 346; −5.38; 5.93 | 1,795; 2,484 |
| 16B with original mud (S1), return | 73; +0.05; 2.85 | 0 | 36; −2.75; 4.51 | 2,153; 2,861 |
| 16B with revised mud (S2), return | 0 | 0 | 109; −1.72; 3.48 | ; 2,340 |

Laminar minus turbulent bias, with an approximate 95 % interval from the window standard deviations (calculated, [forge-differences.csv](forge-differences.csv)). Windows close in time are not independent, so these intervals are too narrow (inferred).

| Well, target | Difference (K) | Interval (K) |
|---|---|---|
| 56-32, return | +0.15 | −0.31 to +0.60 |
| 78B-32, MWD | −4.56 | −9.62 to +0.49 |
| 16A, return | +5.01 | +1.87 to +8.15 |
| 16B (S1), return | +2.80 | +1.45 to +4.15 |

**Rotation.** Laminar windows that were not rotating exist on 58-32 and 56-32 only. The laminar classes of 16A, 16B and 78B-32 are all rotating.

| Well, laminar windows | Rotating: count; bias; RMSE | Not rotating: count; bias; RMSE |
|---|---|---|
| 58-32 | 647; −1.10; 1.95 | 70; −1.97; 2.32 |
| 56-32 | 130; −0.42; 1.12 | 36; −0.94; 1.64 |

The non-rotating windows of 58-32 have a median mass flow of 28.4 kg/s, against 33.4 kg/s for the rotating ones. So rotation is not separated from flow in this split (calculated).

**What limits the comparison.**
- **Depth and flow.** Within a well, laminar windows are shallower and, on 16A, at lower flow (median 23 kg/s against 40 kg/s). The class differences therefore mix regime with depth and flow (inferred).
- **The 16B class depends on the mud record.** With the original mud, 73 of 109 windows are laminar. With the revised mud, none is.
- **How much the return tests the films.** The measured return is 5–13 K above the inlet in the median window of every class (calculated). A return error of about 1 K is 10–20 % of that rise.
- **56-32.** All 265 windows of assemblies 6 to 11 lie after the 25-minute gap in the inlet channel at 18:12 on 15 February 2021 ([../../forge56-32/diagnosis/README.md](../../forge56-32/diagnosis/README.md)).
- **Depth range.** The FORGE windows reach 3.3 km measured depth, against 5.8–9.8 km in the ten wells. No window tests a chilled inlet at the depths and temperatures of the synthetic wells.

## Step 6: field cases of chilled mud

**NOV case study 25-102266 (2025).** It gives two charts for Eagle Ford laterals beyond 20,000 ft total depth (measured by NOV, method not stated).

| Chart | Chiller inlet | Chiller outlet | Drop | Bottom-hole temperature |
|---|---|---|---|---|
| Tundra Max Mud Chiller (chiller alone) | 148 °F (64.4 °C) | 100 °F (37.8 °C) | 48 °F (26.6 K) | 366 °F (185.5 °C) |
| TK-Drakōn Coated Drill Pipe and Tundra Max Mud Chiller | 143 °F (61.7 °C) | 90 °F (32.2 °C) | 53 °F (29.5 K) | 318 °F (158.9 °C) |

Both charts set their bottom-hole temperature beside an "Average Operating BHT Without NOV's Offerings" of 385 °F (196.1 °C).

The inlet and outlet of the cooling counterfactuals' case B, 61.7 and 32.2 °C, are the averages of the chart with coated pipe. The chiller-alone chart's drop is 26.6 K. Neither chart is a paired comparison in one well, and no flow rate is given (measured from the document).

**Other NOV cases.**
- **Eagle Ford, 2015.** NOV's success story credits a reduction of 22 °F (12 °C) in bottom-hole temperature to the chiller "at a high flow rate" (measured by NOV). It gives no rate.

**No published low-flow case was found.** No source gave a chiller case at a stated low circulation rate, or a measured annular film coefficient for a drilling mud.

## What the large chiller drops now mean

**What the model does.** The drops of 54–102 K in the cooling counterfactuals follow from the default film model's switch from turbulent to laminar inner-wall films between case A and case B (calculated, step 2). They depend on where the mud's rheology at downhole temperature places the two cases relative to that switch (calculated, step 3). No measurement gives that rheology for these wells. The laminar inner-wall film also leaves out the thermal entrance and string rotation (step 4). For a Newtonian fluid both raise the film. A larger laminar film would make the drop smaller (inferred).

**How to read them.** The large drops are conditional on the default rheology and the fully developed laminar films. They are no estimate of what a chiller does at low flow (inferred). For a chiller-alone run, NOV reports a bottom-hole temperature 19 °F (10.6 K) below its average without NOV's equipment, in long Eagle Ford laterals, with no flow rate (measured by NOV). The other cooling counterfactual results, with BHCT drops near or below the inlet drop, do not rest on the switch in the same way (inferred from step 3: with both cases on one side of the switch the drop is 1–28 K).

## Candidate model changes and the tests that would decide them

None of these is built here.

1. **A laminar inner-wall film that includes string rotation.** For example, an additive form after Tachibana and Fukui (1964), with the rotary speed from the rig record.
   - *Test.* A declared comparison on the laminar FORGE windows classified here: 717 on 58-32, 166 on 56-32 and 32 MWD windows on 78B-32. The candidate passes if it lowers the RMSE of laminar windows and leaves turbulent windows within their present RMSE.
   - *Caveat.* A return error moves only a fraction of the 5–13 K return rise, so the bit and MWD comparisons are the more sensitive tests.
2. **An entrance-region laminar film.** The local Nusselt number from the Lundberg, Reynolds and Kays solutions, measured from the start of each laminar stretch.
   - *Test.* The same comparison, and a rerun of the ten wells to show how much of each drop remains.
3. **Measured mud rheology at temperature.** This is an input change.
   - *Test.* PV and YP measured at downhole temperatures for the mud of a well that is drilled with a chiller.
   - *What it settles.* Whether the annulus of case A is turbulent and that of case B laminar.

**The direct test of the chiller result.** A well drilled at low flow with the chiller switched on and off at the same depth, with a downhole temperature measured near the bit. The flow must put the annulus near the transition.

## Changes from the protocol

- **16A rotary speed.** `forge16a/rig_history_1min.csv` has no rotary speed column. 16A rotary speed is the mean `rpm` of `forge16a/mud_log_by_depth.csv` over the 30 ft above the sample's bit depth. This was decided before the errors were grouped by class.
- **Entrance-region film.** No correlation for a thermally developing annulus could be read. The entrance-region film is calculated from the tables of Lundberg, Reynolds and Kays (1963), as described above.
- **Taylor criterion with axial flow.** No published criterion covers the axial Reynolds numbers of these wells, so it was not evaluated. The Taylor number on the definition of Tachibana and Fukui (1964) is reported beside Re_θ.
- **78B-32 window count.** The 78B-32 windows are the 165 scored in part A, part B return or both.

## Sources

**Read in full.**
- **Entrance length and annulus Nusselt numbers.**
  - Lundberg, R.E., Reynolds, W.C. and Kays, W.M. (1963). Heat transfer with laminar flow in concentric annuli with constant and variable wall temperature and heat flux. NASA TN D-1972.
  - Incropera, F.P., DeWitt, D.P., Bergman, T.L. and Lavine, A.S. (2007). Fundamentals of Heat and Mass Transfer, 6th ed., Wiley. Sections 8.2 and 8.6.
  - Lienhard, J.H. IV and Lienhard, J.H. V (2024). A Heat Transfer Textbook, 6th ed., Phlogiston Press. Section 7.2.
  - Everts, M. and Meyer, J.P. (2020). Exp. Thermal Fluid Sci. 118, 110153.
- **Onset of Taylor vortices.**
  - Esser, A. and Grossmann, S. (1996). Analytic expression for Taylor-Couette stability boundary. Phys. Fluids 8, 1814.
  - Pinter, A., Lücke, M. and Hoffmann, Ch. (2003). Phys. Rev. E 67, 026318.
  - Cagney, N. and Balabani, S. (2019). Phys. Fluids 31, 053102.
- **Heat transfer with rotation.**
  - Tachibana, F. and Fukui, S. (1964). Bull. JSME 7(26), 385–391.
  - Masuda, H., Shimoyamada, M. and Ohmura, N. (2019). Int. J. Heat Mass Transfer 130, 274–281.
  - Naccache, M.F. and Souza Mendes, P.R. (2000). ENCIT 2000.
- **Drilling models and records.**
  - Chang, X. et al. (2018). Energies 11, 2414 (about three quarters read).
  - Wooley, G.R. (1980). SAND79-7116.
  - Sui, D. and Langåker, V.H. (2018). Modeling, Identification and Control 39(2), 131–149.
- **NOV.**
  - Case studies 25-102266 and 25-102826.
  - "Staying cool under pressure" (nov.com).
  - Geothermal Rising blog, 18 March 2026.

**Abstract or citing summary only.**
- Hirbodi, Yaghoubi and Warsinger (2022), Int. Commun. Heat Mass Transfer 134, 105936.
- Jeng, Tzeng and Lin (2007), Int. J. Heat Mass Transfer 50, 381–390.
- Nouri and Whitelaw (1994), J. Fluids Eng. 116, 821–827.
- Alibenyahia et al. (2012); Nouar et al. (1987, 1998); Naimi et al. (1990).
- Fénot et al. (2011), Int. J. Thermal Sci. 50, 1138–1155.
- Shah and London (1978): not accessible; cited through Lienhard and Lienhard.
- Gnielinski, VDI Heat Atlas chapter G2: not accessible.

## Files

| File | Contents |
|---|---|
| [protocol.md](protocol.md) | The declared method, committed before the runs |
| [wells.py](wells.py) | The ten wells and their cases, from the cooling counterfactuals' definitions |
| [films.py](films.py) | Regime, films and conductances along a solved well; the diagnostic patches |
| [reproduce.py](reproduce.py), [reproduction.csv](reproduction.csv) | Step 0: cases A and B against `synthetic/cases.csv` |
| [mechanism.py](mechanism.py), [attribution.csv](attribution.csv), [mechanism-totals.csv](mechanism-totals.csv), [mechanism-profiles.csv.gz](mechanism-profiles.csv.gz) | Step 2 |
| [sensitivity.py](sensitivity.py), [sensitivity.csv](sensitivity.csv) | Step 3 |
| [applicability.py](applicability.py), [entrance-lengths.csv](entrance-lengths.csv), [entrance-summary.csv](entrance-summary.csv), [taylor.csv](taylor.csv) | Step 4 |
| [forge.py](forge.py), [forge-runs](forge-runs) | Step 5: case A of every FORGE window with the blend |
| [forge_classes.py](forge_classes.py), [forge-windows.csv](forge-windows.csv), [forge-classes.csv](forge-classes.csv), [forge-differences.csv](forge-differences.csv), [forge-reproduction.csv](forge-reproduction.csv) | Step 5: classes, rotation and errors |

## Reproduce

From this folder, with BoreTHM 1.9.1 installed from the checkout and at most four processes:

```text
python reproduce.py reproduction.csv
python mechanism.py .
python sensitivity.py sensitivity.csv
python applicability.py mechanism-profiles.csv.gz .
python forge.py 78b-32 forge-runs/78b-32.csv --tree TREE_13aa9b7
python forge.py 58-32 forge-runs/58-32.csv --tree TREE_a2cb31b
python forge.py 56-32 forge-runs/56-32.csv
python forge.py 16a forge-runs/16a.csv
python forge.py 16b-s1 forge-runs/16b-s1.csv
python forge.py 16b-s2 forge-runs/16b-s2.csv
python forge_classes.py forge-runs .
```

`TREE_13aa9b7` and `TREE_a2cb31b` are checkouts of the 78B-32 and 58-32 forecast commits, for example `git worktree add --detach TREE_13aa9b7 13aa9b7`. Steps 0 to 4 take about two minutes, and step 5 about 20 minutes, on four processes.
