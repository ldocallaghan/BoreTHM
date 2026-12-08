# Synthetic wells: declared diagnosis

This file declares checks of the 324 synthetic runs in [synthetic/cases.csv](synthetic/cases.csv) before any of them is run. The runs were reported in [README.md](README.md) with three results that need a cause: one run reported converged at 465.61 °C in the annulus at the bit with a return of 49.86 °C; chiller drops in bottom-hole circulating temperature (BHCT) of up to 102.2 K for a 29.5 K lower inlet at 1.5 m³/min; and 48 runs with a BHCT above the 196 °C formation. No committed result in `cases.csv` changes. Every check uses BoreTHM 1.9.0 from the release, as the runs did, and adds nothing to model code.

## Energy balance

Each run is solved again exactly as `run_synthetic.py` solves it, and its terms are calculated by [energy.py](energy.py) from quantities the package already computes. All are in watts, positive into the mud.

- **Heat gained by the mud** (`gain_W`): the integral along the string of ṁ c_p dT_d, plus the jump at the bit ṁ c_p (T_u − T_d), plus the integral up the annulus of ṁ c_p (−dT_u), with c_p at the local temperature and pressure. T_d and T_u are the string and annulus fluid temperatures of the solution, ṁ the mass flow. The brief form ṁ c_p (T_return − T_inlet), with c_p at the mean of the two temperatures at surface pressure, is also given (`gain_simple_W`).
- **Heat from the rock** (`rock_W`): the integral over the whole hole, cased and open, of UA_o (T_formation − T_u), where UA_o is the per-length conductance between rock and annulus from `model1_coupled.conductances`, the function the solve uses. Negative where the annulus is hotter than the formation.
- **Friction heat** in the string (`friction_string_W`) and in the annulus (`friction_annulus_W`): the heat the solve applies, as recorded in the result's own `energy_check`.
- **Heat at the bit**: the nozzle pressure drop times the flow (`nozzle_W`, from `energy_check`) and the bit-face heat of 30 kW (`face_W`).
- **Exchange** (`exchange_W`): the integral of UA_i (T_u − T_d), the heat from the annulus into the string, with UA_i from the same function. It is internal to the mud and enters no closure.
- **Closure**: the heat gained minus the sum of the rock, friction, nozzle and face terms, in watts (`closure_W`) and as a fraction of the gain (`closure_fraction`). The **closure scale** is the absolute closure over the larger of the absolute gain and the sum of the absolute source terms (`closure_scale_fraction`).

The integrals use four-point Gauss-Legendre quadrature on 0.5 m intervals.

**Tolerance.** A run closes when its closure scale is at most 1 × 10⁻³. The basis is the FORGE runs, calculated with [forge_energy.py](forge_energy.py) before this file was committed: over all six cases of the 209 78B-32 windows and cases A and D of the 760 58-32 windows, 2,774 runs, every run has `success` true and collocation status 0, and the closure scale is at most 2.12 × 10⁻⁴, with a median of about 1 × 10⁻⁵. The tolerance is about five times the largest of these. The brief form of the gain differs from the integrated form by up to 1.2 % on the same runs, because c_p changes along the path, so the closure uses the integrated form.

## Other quantities per run

- Standpipe pressure from `model1_coupled.hydraulics` on the solved run, as `site_evaluation.circulate` computes it, against `PUMP_LIMIT`, 51.7 MPa. A run whose standpipe pressure exceeds it is over the pump limit.
- The share of the annulus length in laminar flow, from the same calculation.
- The largest excess of the annulus temperature over the formation temperature at the same true vertical depth, with its measured depth, and the largest excess of the string temperature. Near surface the returning mud is warmer than the shallow rock in every run, so this largest excess can lie near surface.
- The largest annulus temperature, its measured depth, and its excess over the hottest formation in the well, 196 °C (`excess_over_hottest_K`).
- The solver's own fields: `success`, the collocation status and message of `scipy.integrate.solve_bvp`, its iteration count, node count and largest root-mean-square residual, and the status and relative residual of `energy_check`.

## Repeated solves

Each run is also solved from every one of these starting guesses, with its declared exposure and breaks: the solver's default guess (`init=None`); the solution of each uniform-exposure seed in `model1_coupled.SEED_YEARS` (1/365, 1/52, 1/12, 1, 1/730 and 3 years), the guesses `solve_seeded` uses; and the declared solution of each of the other five cases of the same well, case A's among them. Every solution found is reported with its energy balance in `synthetic/solutions.csv`.

Two solutions are distinct when their BHCTs differ by more than 0.1 K. `solve_seeded` states that where its solves converge the answer is the same to within 0.01 °C. A run **has more than one solution** when two distinct solutions both have `success` true and both close.

## Questions

1. **The 465.61 °C run** (3.5 km true vertical depth, 8 km lateral, 2.5 m³/min, 2 m/h, case B). Does its balance close? What solutions do the repeated solves find, with case A's solution among the starting guesses?
2. **Large chiller drops.** For each well where case B's BHCT is more than 1.5 times the inlet drop below case A's (more than 44.25 K below), the balances of A and B are compared term by term. The change in BHCT is set against the heat delivered to the fluid reaching the bit, the string gain plus the jump at the bit, and that heat is split into exchange, string friction, nozzle and face terms. A term accounts for the difference when its change between A and B is at least half of the change in that heat. Either case is on a different solution when it has more than one solution under the rule above.
3. **BHCT above the formation.** For each run whose BHCT exceeds 196 °C, the friction heat and the excess of its largest annulus temperature over 196 °C are reported. With the inlet below the formation, heat from the rock alone cannot take the mud above the hottest formation it meets, so the excess needs heat from friction or the bit (inferred). The heat needed to raise the flow by the excess, ṁ c_p times the excess at the depth of the largest annulus temperature, is set against the friction heat added between the bit and that depth: the annulus friction below it plus the nozzle and face heat. It is called enough when it is at least as large. The friction heat in the string, which reaches the annulus through the bit, is reported beside it. Runs over the pump limit are marked.

The causes found are labelled calculated where the balance shows them and inferred otherwise.

## Flags and the comparison with NOV

`synthetic/energy.csv` has one row per run, with three flags: the run does not close; it has more than one solution; it is over the pump limit. The README gives these flags beside the results.

The combinations whose case B BHCT is within 5 K of 186 °C, and whose case D BHCT is within 5 K of 159 °C, NOV's figures, are restated twice: among all runs, and among the runs that close, have one solution and are under the pump limit. For the second list, a combination is kept when the run of the case compared, B or D, passes all three.
