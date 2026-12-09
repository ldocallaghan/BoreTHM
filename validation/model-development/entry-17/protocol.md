# Entry 17 protocol: a rotating string in the annulus films

This protocol is committed before any candidate below is run on FORGE data. It fixes the candidates, the test windows, the measures and the decision rule. The base is `origin/main` at `5ede621`, with BoreTHM 1.9.1 and the option `annulus_rotation` added, off by default. No default, declared prediction, target or score changes.

## Why

Development entry 16 found that most FORGE drilling windows have a laminar annulus by the model's own regime, and that the string rotates in them (calculated). On 58-32, 717 of 760 scored windows are laminar and 647 of those rotate above 20 rpm. On 56-32, assemblies 6 to 11, 166 of 265 are laminar.

The annulus films of the default physics leave rotation out. At 60 rpm, the rotational Reynolds number of the synthetic wells of entry 16 is at least 5.9 times the critical value for Taylor vortices without axial flow (calculated). On 78B-32 the MWD temperature of laminar windows has a bias of −6.2 K and an RMSE of 15.2 K over 32 windows. The 73 turbulent windows have −1.6 K and 5.75 K. A string-wall film that is too low would make the bore at the tool too cold (inferred). That comparison motivated this entry, so it is reported after the decision and does not count towards it.

## Terms

- **Blend.** The weight of the turbulent film in `model1_coupled.annulus_films`, as in entry 16: 0 below Re1 and 1 above Re2 of the transition band of Erge et al. (2015).
- **Classes.** A window is laminar if the median blend over the annulus length is below 0.2, turbulent if it is above 0.8, and transitional otherwise. The blend comes from the run with the option off.
- **Rotary speed.** The surface rotary speed of the string, the mean over the window of a committed rig record. Above a mud motor the string turns at that speed, and the motor's output turns only the bit, so the films use the rotary speed. Where the motor speed is committed (16B, `motor_rpm`), it is recorded and not used.
- **Rotating.** The rotary speed is above 20 rpm.
- **Inner wall.** The drill-string wall of the annulus. **Outer wall:** the hole or casing wall.

## The candidates

Both come from Tachibana, F. and Fukui, S. (1964), "Convective heat transfer of the rotational and axial flow between two concentric cylinders", Bull. JSME 7(26), 385–391, doi:10.1299/jsme1958.7.385. Its equations were read from the page images.

Their combined measurements of rotation and axial flow (section 4.3) were made with a heated rotating inner cylinder and an axial flow of air. They span:
- Taylor numbers of 71 to 3,415;
- axial Reynolds numbers of 380 to 4,200 (4,220 in the conclusion);
- radius ratios of 0.75 to 0.94 (apparatus B, as printed);
- a Prandtl number of about 0.7.

The calculated values agree with the measured heat "mostly within" 10 %. Their rotation-only correlation (eq. 7) also includes water and methanol.

**Common groups.** The Taylor number is the one in their nomenclature and Fig. 10:

    v_r = Ω R_i,  δ = R_o − R_i,  ν = μ_w / ρ,  Ta = (v_r δ / ν)(δ / R_i)^(1/2),  Pr = c_p μ_w / k

Here:
- R_i is the string radius and R_o the hole radius;
- Ω = 2π rpm / 60;
- μ_w is the slot model's wall viscosity of the axial flow (`fluids.hb_annulus`).

Their fluids were Newtonian. Taking the wall viscosity for a shear-thinning mud is an assumption: it is the viscosity of the mud at the shear rate of its own axial flow at the wall. The hydraulic diameter of the films is 2δ.

**1. `tf-additive`** (eqs. 10, 11 and 14).
- **The rule.** The heat leaving the rotating cylinder is the sum of an axial part and a rotational part, with Uδ/λ = 0.046 (Ta² Pr)^(1/3) (eq. 11). On the hydraulic diameter the rotational part is Nu_rot = 2 × 0.046 (Ta² Pr)^(1/3).
- **Where it applies.** Nu_rot is added to the laminar Nusselt number of the inner wall. The turbulent part and the outer wall are unchanged.
- **Below the critical value.** Nu_rot is zero below Ta = 41, the critical value they give for the onset of Taylor vortices (p. 391).
- **Above their range.** Ta is limited to 3,415, the largest value of their combined measurements.
- **Prandtl number.** It is not limited: their (Ta² Pr)^(1/3) form is applied at the annulus's Pr (assumption).
- **Temperature difference.** In eq. 10 the rotational part is proportional to the difference between the two wall temperatures. Here it is added to the inner wall's own film, which uses the difference between that wall and the annulus fluid (assumption).

**2. `tf-effective-velocity`** (eq. 15).
- **The rule.** The axial velocity is replaced by the effective velocity v_e = (v_a² + v_r²/4)^(1/2), which they attribute to Gazley (1958), in the regime blend and in the turbulent Nusselt number of the inner wall. The laminar value and the outer wall are unchanged.
- **Limit.** Eq. 15 is stated for R_ee < 1.1 R_ea (p. 390), so v_e is limited to 1.1 v_a (assumption at faster rotation).

**Why the inner wall only.**
- Both of their correlations are for heat leaving a heated rotating inner cylinder.
- For a heated outer wall with a rotating inner cylinder, the one result found for a yield-stress fluid is a decrease in heat transfer (Nouar, Desaubry and Zenaidi 1998, from the abstract and from Naccache and Souza Mendes 2000).

**Why the laminar part only for `tf-additive`.**
- Their eq. 14 adds rotation to a turbulent axial term, and they found "vortices plus turbulent flow" in the combined range.
- At axial Reynolds numbers far above their range, Childs et al. (via Howey, Childs and Holmes 2012, eq. 31) give a rise of 0.068 (u_φ/u_z)² over the turbulent value. That is a few per cent at the speed ratios of these wells (calculated).
- The turbulent part, Gnielinski's correlation, is therefore left as it is.
- `tf-effective-velocity` acts through the blend and the turbulent value, as their eq. 15 does.

**How far the drilling annulus lies outside their measurements** (calculated from the profiles of entry 16):
- Pr on the wall viscosity is 49–162 in case A and 90–210 in case B (5th–95th percentiles), against about 0.7.
- The radius ratio is 0.64–0.78.
- At 60 rpm the median Ta per well is 376–506 in case B, inside their range. Axial Reynolds numbers on the wall viscosity are 2,260–26,000, partly above it.
- Their fluid was Newtonian.

**Considered and not chosen.**
- **Simmers and Coney (1979), as given by Chang et al. (2018, eq. 20).** It is the one laminar Taylor-vortex correlation found in a drilling model. It was not chosen for three reasons: as printed, the term B leaves unclear whether the −1 lies inside the exponential; neither source states which viscosity defines Re_a and Ta for a mud; and Howey et al. (2012) describe it as a correlation for the outer annulus surface.
- **Kuzay and Scott (1977).** Its heated wall is the stationary outer wall.
- **Gazley (1958) and Kosterin and Finat'ev (1962).** Read only through reviews, and for turbulent air flow.
- **Masuda, Shimoyamada and Ohmura (2019).** No axial flow, and a heated outer wall.

## The test windows

| Set | Windows | Target | Model quantity | Set-up |
|---|---|---|---|---|
| 16A | The 135 Sanvean on-bottom samples of `forge16b/s2/plan.json` | `measured_bit_box_C` | Bore fluid at the bit, the scoreboard's proxy for the bit box (G3) | `scoreboard.py` mode `current`, recorded mud, through entry 16's `forge.py` |
| 16B EYE, decision runs | EOW 11, 12, 13, 15, 16 (sensor 22 ft above the bit) and 17 (84 ft): 63 windows | `measured_MWD_C`, the Pason EYE window mean | Bore fluid at the sensor | As 16A; original mud (S1, primary) and revised mud (S2) |
| 16B run 17 Sanvean | The 14 EOW 17 windows | Mean of `sanvean_C` (bit sensor) and of `bb_mean_C` (Black Box) over the window | Bore fluid at the bit, and at 111 ft, the midpoint of the Black Box carrier (107.97–113.94 ft) | As 16B |
| 58-32 | The 760 scored windows | Return, `scores/windows.csv` | Return | The forecast set-up at `a2cb31b` |
| 56-32 | The 265 scored windows of assemblies 6 to 11 | Return, `scores/windows.csv` | Return | `predict_thermal.py`, physics v1.8.0 |
| 78B-32 (post-hoc) | The 108 scored part A windows | MWD, `scores/part-a-windows.csv` | The declared sensor position | The forecast set-up at `13aa9b7` |

**The 16B runs.**
- The brief for this entry names runs 1 to 17. Of the 16B windows, EOW 3 and 4 have an unresolved sensor position (5 windows), and they are reported with the 84 ft position and not counted.
- EOW 18 to 20, 27 and 38 (41 windows) are reported as supplementary and not counted. EOW 18 and 19 use the fitted insulated-pipe conductivity of the 16B trial.

**The run 17 Sanvean windows.**
- The window is the 30 minutes centred on the sample time, on the Pason clock.
- A second counts if:
  - the flow is above 300 and at most 2,000 US gal/min;
  - the bit is within 5 ft of hole depth;
  - the channel is finite.
- Only `forge16b/sanvean/bha-17-inputs.csv.gz` is read. No value from runs 11 to 16 of the Sanvean archive is used.

**78B-32.** Only the files named in its thermal rules are read: `thermal/`, `predictions-v1.9.0/` and the part A file of `scores/`.

**Rotary speed** (`speeds.py` in this entry):

| Set | Record | Window |
|---|---|---|
| 78B-32 | `rpm` of `thermal/inputs/rig_inputs_10s.csv.gz` | the window bounds |
| 58-32 and 56-32 | `rpm` of `rig_inputs_10s.csv.gz` | the window bounds |
| 16A | `rpm` of `mud_log_by_depth.csv` | mean over the 30 ft above the bit |
| 16B | `rotary_rpm` of `pason_selected_1min.csv` | the 30-minute window |

Every test window has a rotary speed (calculated). A window without one would be left out of the rotation split.

## The runs

Each window is solved with the option off and with each candidate, with the window's own rotary speed and nothing else changed.

**Reproduction.** The run with the option off must reproduce:
- the declared predictions of 78B-32, 58-32 and 56-32 within 0.0005 K;
- for 16A and 16B, the return of entry 16's rerun of the same windows within 0.0005 K.

If it does not, the comparison stops.

## Measures

For each set, target, class (laminar, transitional, turbulent, all) and rotation (rotating, not rotating, all), the tables give:
- the count;
- the bias (modelled minus measured);
- the RMSE;
- bootstrap 68 % and 95 % intervals over windows, from 2,000 resamples with seed 17. All sensors of one window are resampled together.

Groups with fewer than five windows show the count only.

## Decision rule

**The decision set.** All (window, sensor) pairs from the downhole targets of 16A and 16B whose window is laminar and rotating:
- the 16A bit box;
- the 16B EYE of the decision runs, original mud;
- the run 17 Sanvean bit sensor and Black Box, original mud.

**A candidate improves the model** if, on the decision set:
- its RMSE is lower than with the option off by at least 1 K;
- the bootstrap 68 % intervals of the two RMSEs do not overlap;
- and no other group gets worse by more than 0.3 K in RMSE.

**The groups checked for "no other group".** Every group with at least five windows of these targets:
- 16A bit box;
- 16B EYE of the decision runs with the original and the revised mud;
- run 17 Sanvean with both muds;
- 58-32 return;
- 56-32 return.

Each target is checked by class and by rotation, and over all windows.

The supplementary 16B runs and 78B-32 are reported but not counted.

## 78B-32, post-hoc

The MWD comparison of the 108 part A windows is reported for the option off and each candidate, by class and rotation, with the same measures. It is labelled post-hoc and does not count towards the decision.
