# Entry 17: a rotating string in the annulus films

This entry adds the effect of a rotating drill string to the annulus films of BoreTHM as an option, `annulus_rotation`, which is off by default. It tests two candidates from the literature on declared development windows. Each statement is labelled *measured* (read from a record or a source), *calculated* (derived with a stated method) or *inferred* (a conclusion the calculations support without proving).

By the declared rule, `tf-additive` passes and `tf-effective-velocity` does not (calculated, [decision.csv](decision.csv)). The decision windows are 16B windows run with the original mud inputs (S1). The protocol chose S1 as primary, following entry 16, which counted 16B's laminar windows with S1. These windows are laminar only because S1 filled the missing 16B mud cells with a plastic viscosity (PV) of 27 cP and a yield point (YP) of 28 lbf/100 ft², values that the protocol of the revised mud inputs (S2) rejected for 16B's low-solids mud (measured, `forge16b/comparison_protocol_s2.md`). With S2 the same windows are turbulent, and `tf-additive` changes none of them (calculated). The pass is therefore no evidence that the term describes the downhole heat transfer (inferred), and neither candidate is adopted: `annulus_rotation` is off by default and no candidate is recommended. A test of rotation in laminar flow needs downhole data from a well whose recorded mud gives a laminar annulus (inferred).

The method was fixed in the [protocol](protocol.md), committed in `5193970` before any candidate was run on FORGE data. The base is `origin/main` at `5ede621` (BoreTHM 1.9.1). No default, declared prediction, target or score changes. The terms (blend, classes, rotary speed, inner wall) are defined in the protocol.

## Result

**By the declared rule** (calculated, [decision.csv](decision.csv)):

| Candidate | Decision-set RMSE, option off (K) | With the candidate (K) | Improvement (K) | 68 % intervals separate | Groups worse by more than 0.3 K | Meets the rule |
|---|---|---|---|---|---|---|
| `tf-additive` | 37.35 (36.24–38.38) | 29.50 (28.59–30.39) | 7.85 | yes | none | yes |
| `tf-effective-velocity` | 37.35 (36.24–38.38) | 37.20 (36.09–38.23) | 0.15 | no | none | no |

**What the pass of `tf-additive` rests on.**

- **The decision set.** It is 63 16B windows with the original mud (S1): 91 pairs of window and sensor, the 63 EYE readings and the 14 run 17 windows' Sanvean bit sensor and Black Box. None of the 135 16A Sanvean windows is laminar, so 16A adds nothing to it (calculated).
- **Why these windows are laminar.** With the revised mud (S2) the same 63 windows are turbulent. The S2 protocol records why the mud was revised: S1 filled missing mud cells with the reference programme's PV of 27 cP and YP of 28 lbf/100 ft², which it found inconsistent with 16B's low-solids mud of about 99.5 % water (`forge16b/comparison_protocol_s2.md`).
- **The errors with each mud** (calculated):
  - with S1 and the option off, the EYE windows have a bias of −35.1 K and the Sanvean sensors −39.8 and −40.5 K;
  - with S2 the EYE bias is +0.04 K (RMSE 9.48 K), and the Sanvean biases are +10.2 and +10.8 K.
- **What the candidates do with S2.** `tf-additive` leaves every S2 window unchanged, because it acts only on the laminar part of the film and all S2 windows are turbulent. `tf-effective-velocity` moves the S2 biases by at most 0.22 K.

The rule is met because rotation raises the inner-wall film of an annulus made laminar by a mud input that a later review replaced. That is no evidence that the rotation term describes the downhole heat transfer (inferred).

**What the test data cannot show.** No downhole development window with the reviewed muds is laminar, so the declared data cannot test a rotation term in laminar flow (calculated).

## The candidates

Both come from Tachibana and Fukui (1964), Bull. JSME 7(26), 385–391. They are the only primary source read in full that measured heat transfer from a rotating inner cylinder with an axial flow. Their equations were read from the page images.

| Name | Rule | Wall and part | Measured range of the source | Range rules (assumptions) |
|---|---|---|---|---|
| `tf-additive` | Nu_rot = 2 × 0.046 (Ta² Pr)^(1/3) added to the laminar inner-wall Nusselt number (eqs. 10, 11, 14) | Inner wall, laminar part | Ta 71–3,415, axial Re 380–4,200, radius ratio 0.75–0.94, air (Pr ≈ 0.7) | Zero below Ta 41 (their critical value); Ta limited to 3,415; Pr not limited |
| `tf-effective-velocity` | Regime blend and turbulent Nusselt number of the inner wall at v_e = (v_a² + v_r²/4)^(1/2) (eq. 15, after Gazley 1958) | Inner wall, blend and turbulent part | As above; eq. 15 is stated for R_ee < 1.1 R_ea | v_e limited to 1.1 v_a |

**Groups.** Ta = (v_r δ/ν)(δ/R_i)^(1/2) and Pr = c_p μ_w / k, with:
- v_r the string's surface speed;
- δ the gap;
- R_i the string radius;
- μ_w the slot model's wall viscosity of the axial flow (assumption for a shear-thinning mud).

**Why the inner wall only.** The protocol gives the reasons. Both correlations are for a heated rotating inner cylinder, and the one yield-stress result found is a lower heat transfer at a heated outer wall (Nouar, Desaubry and Zenaidi 1998).

**Considered and not chosen.**
- Simmers and Coney (1979), as given by Chang et al. (2018): the printed form is ambiguous, the viscosity for a mud is not stated, and it may describe the outer wall.
- Kuzay and Scott (1977): an outer heated wall.
- Gazley (1958) and Kosterin and Finat'ev (1962): read only through reviews.
- Masuda et al. (2019): no axial flow.

**How far the drilling annulus lies outside the measurements** (calculated from entry 16's profiles):
- the Prandtl number on the wall viscosity is 49–210, against about 0.7;
- the radius ratio is 0.64–0.78;
- axial Reynolds numbers reach 26,000;
- the fluid is shear-thinning.

**The code.**
- The option is `annulus_rotation` with `rotary_rpm`, in `model1_coupled.solve`, `circulating_temperatures` and `HydraulicProgramme`.
- The candidates are in `src/borethm/annulus_rotation.py`.
- `tests/test_annulus_rotation.py` checks:
  - the option off and zero rpm give the current films bit for bit;
  - each candidate reproduces a value calculated by hand from the source;
  - the option is refused with the `'v1.6.0'` annulus model.

## Rotary speed

Every test window has a committed rotary speed (calculated, [speeds.py](speeds.py)):

| Set | Windows | Record |
|---|---|---|
| 16A Sanvean | 135 | `rpm` of `mud_log_by_depth.csv`, mean over the 30 ft above the bit |
| 16B | 109 | `rotary_rpm` of `pason_selected_1min.csv`, the 30-minute window; `motor_rpm` recorded |
| 58-32 | 760 | `rpm` of `rig_inputs_10s.csv.gz` |
| 56-32 | 265 | `rpm` of `rig_inputs_10s.csv.gz` |
| 78B-32 | 108 | `rpm` of `thermal/inputs/rig_inputs_10s.csv.gz` |

Windows with zero rotary speed (1 of 16A, 2 of 56-32, 49 of 58-32) are the same with every candidate.

## Reproduction

The runs with the option off reproduce (calculated, [reproduction.csv](reproduction.csv)):
- the declared predictions of 78B-32 (sensor), 58-32 and 56-32 (return) within 5.1 × 10⁻⁹ K;
- the returns of entry 16's rerun of the 16A and 16B windows within 5.0 × 10⁻⁵ K, the rounding of entry 16's table.

## Results by set and target

Calculated, [errors.csv](errors.csv), over all windows of each target. Each cell gives the count, the bias (K) and the RMSE (K). Modelled minus measured.

| Set, target | Classes (laminar / transitional / turbulent) | Option off | `tf-additive` | `tf-effective-velocity` |
|---|---|---|---|---|
| 16A bit box | 0 / 2 / 133 | 135; −5.08; 9.42 | −5.06; 9.38 | −4.99; 9.34 |
| 16B EYE, S1, decision runs | 63 / 0 / 0 | 63; −35.09; 35.86 | −28.34; 28.96 | −34.99; 35.75 |
| 16B EYE, S2, decision runs | 0 / 0 / 63 | 63; +0.04; 9.48 | +0.04; 9.48 | +0.26; 9.47 |
| 16B run 17 Sanvean bit, S1 | 14 / 0 / 0 | 14; −40.47; 40.81 | −30.54; 30.97 | −40.23; 40.58 |
| 16B run 17 Sanvean bit, S2 | 0 / 0 / 14 | 14; +10.22; 11.01 | +10.22; 11.01 | +10.39; 11.16 |
| 16B run 17 Black Box, S1 | 14 / 0 / 0 | 14; −39.83; 40.20 | −29.90; 30.39 | −39.59; 39.97 |
| 16B run 17 Black Box, S2 | 0 / 0 / 14 | 14; +10.85; 11.67 | +10.85; 11.67 | +11.01; 11.82 |
| 58-32 return | 717 / 43 / 0 | 760; −1.18; 1.95 | −1.23; 2.00 | −1.18; 1.95 |
| 56-32 return, assemblies 6–11 | 166 / 64 / 35 | 265; −0.69; 1.35 | −0.74; 1.37 | −0.70; 1.35 |

**Laminar windows that rotate** (calculated):

| Set | Count | RMSE off | `tf-additive` | Change |
|---|---|---|---|---|
| 58-32 | 647 | 1.949 K | 2.000 K | +0.05 K |
| 56-32 | 130 | 1.116 K | 1.118 K | +0.00 K |

The laminar windows that do not rotate change by less than 0.01 K.

**Supplementary 16B runs** (EOW 18–20, 27 and 38; 41 windows), not counted:
- with S1, the EYE RMSE is 8.36 K with the option off, 7.71 K with `tf-additive` and 8.38 K with `tf-effective-velocity`;
- with S2, it is 7.68 K off and with `tf-additive`, and 7.77 K with `tf-effective-velocity`.

## 78B-32 MWD, post-hoc

This comparison motivated the entry, so it is reported after the decision and does not count towards it (calculated, [errors.csv](errors.csv)).

| Windows | Count | Option off | `tf-additive` | `tf-effective-velocity` |
|---|---|---|---|---|
| All | 108 | −3.00; 9.55 | −2.79; 9.47 | −2.96; 9.53 |
| Laminar, all rotating | 32 | −6.20; 15.22 | −5.52; 15.05 | −6.18; 15.21 |

`tf-additive` moves the laminar bias by +0.68 K and the RMSE by −0.16 K. The laminar windows' RMSE of 15 K is not explained by the rotation terms tested here (inferred).

## Limits

- **Rotary speed.** It is the surface rotary speed, taken as the speed of the whole string. Above a mud motor this is the string's speed. Torsional oscillation of the string and the motor's own rotation of the bit are not represented.
- **Eccentricity.** The annulus is concentric. A string lying on the low side of a deviated hole changes both the axial flow and the rotation's effect. No source read gives this for heat transfer.
- **Measured ranges.** Both candidates are extrapolated by two orders of magnitude in Prandtl number, and from air to a shear-thinning mud. The critical Taylor number with axial flow at these axial Reynolds numbers was not found (entry 16).
- **The decision set.** It depends on the 16B mud input, as above.

## Files

| File | Contents |
|---|---|
| [protocol.md](protocol.md) | The declared method |
| [speeds.py](speeds.py) | Rotary speed of each window |
| [rotation_runs.py](rotation_runs.py) | The test windows with the option off and each candidate, through entry 16's set-up |
| [rotation_tables.py](rotation_tables.py) | Reproduction, errors and the decision rule |
| [runs](runs) | One file per set: each window and configuration |
| [reproduction.csv](reproduction.csv), [windows.csv](windows.csv), [errors.csv](errors.csv), [decision.csv](decision.csv) | The tables |

## Reproduce

From this folder, with BoreTHM installed from the checkout and at most four processes:

```text
python rotation_runs.py 16a runs/16a.csv
python rotation_runs.py 16b-s1 runs/16b-s1.csv
python rotation_runs.py 16b-s2 runs/16b-s2.csv
python rotation_runs.py 56-32 runs/56-32.csv
python rotation_runs.py 78b-32 runs/78b-32.csv --tree TREE_13aa9b7
python rotation_runs.py 58-32 runs/58-32.csv --tree TREE_a2cb31b
python rotation_tables.py runs .
```

`TREE_13aa9b7` and `TREE_a2cb31b` are checkouts of the 78B-32 and 58-32 forecast commits. The runs took 47 minutes on four processes.
