"""The cooling counterfactuals: case A reproduces the declared forecasts, the cases are as declared, and the diagnosis and Wu tables are consistent."""
import csv
import importlib
from pathlib import Path

import pytest

from borethm import well_geometry as wg

cases = importlib.import_module("validation.cooling-counterfactuals.cases")

HERE = Path(cases.__file__).resolve().parent
ROOT = HERE.parent.parent
DECLARED = {
    "78b-32": ("v1.9.0", ("return", "bit", "sensor")),
    "58-32": ("primary_v1.9.0", ("return", "bit")),
}


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.mark.parametrize("well", DECLARED)
def test_case_a_reproduces_declared_predictions(well):
    prefix, keys = DECLARED[well]
    declared = {r["sample_id"]: r for r in read(ROOT/f"validation/forge{well}/predictions-v1.9.0/predictions.csv")
                if r[f"{prefix}_status"] == "converged"}
    case_a = {r["sample_id"]: r for r in read(HERE/well/"cases.csv") if r["case"] == "A"}
    assert set(case_a) == set(declared)
    for sid, row in case_a.items():
        assert row["status"] == "converged", sid
        for key in keys:
            ours, theirs = row[f"{key}_C"], declared[sid][f"{prefix}_{key}_C"]
            assert bool(ours) == bool(theirs), (sid, key)
            if ours:
                assert abs(float(ours)-float(theirs)) <= 0.01, (sid, key)


@pytest.mark.parametrize("well", DECLARED)
def test_cases_change_only_the_declared_inputs(well):
    rows = read(HERE/well/"cases.csv")
    for r in rows:
        recorded, inlet = float(r["recorded_inlet_C"]), float(r["inlet_C"])
        if r["case"] in ("A", "C"):
            assert inlet == recorded
        else:
            assert inlet == pytest.approx(max(recorded-29.5, min(recorded, 20.0)), abs=1e-4)
        coated = r["case"] not in ("A", "B")
        assert (float(r["coating_mm"]) > 0) == coated
        if not coated:
            assert float(r["coated_m"]) == 0.0


def test_coating_matches_the_package_tk_drakon():
    pipe = cases.coated(wg.CONVENTIONAL, cases.COATING_MM)
    assert pipe.layers == wg.TK_DRAKON.layers
    assert (cases.THIN_MM, cases.COATING_MM, cases.THICK_MM) == (0.508, 0.635, 0.762)


SYNTH_KEY = ("tvd_km", "lateral_km", "flow_m3_min", "rop_m_h", "fluid", "case")
SPURIOUS = ("3.5", "8.0", "2.5", "2.0", "water-based mud", "B")


def test_part_a_score_is_in_the_error_table():
    rows = [r for r in read(HERE/"error.csv") if r["scored_target"] == "MWD Temp sensor (part A)"
            and r["position"] == "sensor" and r["case"] == "B"]
    by_bha = {r["bha"]: r for r in rows}
    assert (by_bha["all"]["scored_windows"], by_bha["all"]["rmse_K"], by_bha["all"]["bias_K"]) == ("108", "9.55", "-3.00")
    assert sum(int(r["scored_windows"]) for b, r in by_bha.items() if b != "all") == 108
    for r in read(HERE/"error.csv"):
        if r["error_position"] == "scored at this position":
            assert (r["abs_median_below_rmse"] == "True") == (abs(float(r["median_change_K"])) < float(r["rmse_K"]))


def test_energy_table_matches_the_committed_runs():
    energy = read(HERE/"synthetic"/"energy.csv")
    committed = {tuple(r[k] for k in SYNTH_KEY): r for r in read(HERE/"synthetic"/"cases.csv")}
    assert len(energy) == len(committed) == 324
    for r in energy:
        assert r["bhct_C"] == r["committed_bhct_C"] == committed[tuple(r[k] for k in SYNTH_KEY)]["bhct_C"]
        assert r["success"] == "True" and r["solver_status"] == "0"
        assert r["closes"] == str(float(r["closure_scale_fraction"]) <= 1e-3)
        assert r["over_pump_limit"] == str(float(r["spp_MPa"]) > 51.7)
        terms = sum(float(r[t]) for t in ("rock_W", "friction_string_W", "friction_annulus_W", "nozzle_W", "face_W"))
        assert float(r["gain_W"])-terms == pytest.approx(float(r["closure_W"]), abs=5.0)


def test_only_the_spurious_run_fails_or_is_rejected():
    energy = {tuple(r[k] for k in SYNTH_KEY): r for r in read(HERE/"synthetic"/"energy.csv")}
    assert {k for k, r in energy.items() if r["closes"] == "False"} == {SPURIOUS}
    assert {k for k, r in energy.items() if r["over_pump_limit"] == "True"} == {SPURIOUS}
    assert {k for k, r in energy.items() if r["closure_check_rejects"] == "True"} == {SPURIOUS}
    assert {k for k, r in energy.items() if r["closure_check_changes_bhct"] == "True"} == {SPURIOUS}
    assert energy[SPURIOUS]["bhct_with_closure_check_C"] == "227.02"
    assert sum(r["more_than_one_solution"] == "True" for r in energy.values()) == 3
    solutions = [r for r in read(HERE/"synthetic"/"solutions.csv") if tuple(r[k] for k in SYNTH_KEY) == SPURIOUS]
    closing = {r["bhct_C"] for r in solutions if r["closes"] == "True"}
    assert closing == {"227.02"}
    assert any(r["start"] == "case A" and r["bhct_C"] == "227.02" for r in solutions)


def test_question_tables_follow_their_rules():
    energy = read(HERE/"synthetic"/"energy.csv")
    above = read(HERE/"synthetic"/"above-formation.csv")
    assert len(above) == sum(float(r["bhct_C"]) > 196.0 for r in energy) == 48
    off = read(HERE/"synthetic"/"friction-off.csv")
    assert len(off) == 48 and all(float(r["bhct_without_friction_C"]) < 196.0 for r in off)
    for r in read(HERE/"synthetic"/"chiller-drops.csv"):
        assert float(r["bhct_drop_K"]) > 1.5*float(r["inlet_drop_K"])
    matches = read(HERE/"synthetic"/"nov-matches.csv")
    assert len(matches) == 12 and all(r["passes_all"] == "True" for r in matches)
    assert all(abs(float(r["bhct_C"])-float(r["nov_C"])) <= 5.0 for r in matches)


def test_forge_runs_close():
    for r in read(HERE/"forge-closure.csv"):
        assert r["success"] == r["runs"] == r["collocation_status_0"]
        assert float(r["closure_scale_max"]) < 1e-3


def test_wu_tables_and_coating_effects():
    rows = {(r["well"], r["pipe"], r["condition"]): r for r in read(HERE/"wu-benchmark.csv")}
    base = "600 gal/min, 24 C/km"
    assert rows[("horizontal", "internal 1 mm", base)]["wu_source"] == "text"
    for r in rows.values():
        if r["wu_C"]:
            assert float(r["difference_K"]) == pytest.approx(float(r["borethm_C"])-float(r["wu_C"]), abs=0.011)
            assert r["within_reading_uncertainty"] == str(abs(float(r["difference_K"])) <= float(r["wu_reading_uncertainty_K"]))
    effects = {(r["well"], r["coating"], r["condition"]): r for r in read(HERE/"wu-effects.csv")}
    for well in ("vertical", "horizontal"):
        conv = float(rows[(well, "conventional", base)]["borethm_C"])
        for pipe, coating in (("internal 1 mm", "internal 1 mm"), ("TK-Drakon 0.635 mm", "TK-Drakon 0.635 mm")):
            coated = float(rows[(well, pipe, base)]["borethm_C"])
            assert float(effects[(well, coating, base)]["borethm_effect_K"]) == pytest.approx(conv-coated, abs=0.011)
    side = read(HERE/"coating-effects.csv")
    assert [r["effect_median_K"] for r in side] == ["103", "42.92", "61.01", "106", "43.38", "64.70",
                                                    "56.91", "58.03", "16.57", "17.77", "27.00"]


def test_whole_wall_reading_of_the_wu_coating():
    rows = read(HERE/"wu-whole-wall.csv")
    assert len(rows) == 17
    base = {r["well"]: r for r in rows if r["section"] == "base case"}
    assert float(base["vertical"]["borethm_whole_wall_C"]) == pytest.approx(66.57, abs=0.01)
    assert float(base["horizontal"]["borethm_whole_wall_C"]) == pytest.approx(81.77, abs=0.01)
    vertical = base["vertical"]
    assert abs(float(vertical["whole_wall_effect_K"])-float(vertical["wu_effect_K"])) <= 6.0
    effects = {(r["well"], r["coating"], r["condition"]): r for r in read(HERE/"wu-effects.csv")}
    benchmark = {(r["well"], r["pipe"], r["condition"]): r for r in read(HERE/"wu-benchmark.csv")}
    for r in rows:
        wu, layer, wall = (float(r[k]) for k in ("wu_C", "borethm_layer_1mm_C", "borethm_whole_wall_C"))
        conv = float(r["borethm_conventional_C"])
        assert wall < wu < layer
        assert float(r["layer_effect_K"]) == pytest.approx(conv-layer, abs=0.011)
        assert float(r["whole_wall_effect_K"]) == pytest.approx(conv-wall, abs=0.011)
        assert r["borethm_layer_1mm_C"] == benchmark[(r["well"], "internal 1 mm", r["condition"])]["borethm_C"]
        assert r["borethm_conventional_C"] == benchmark[(r["well"], "conventional", r["condition"])]["borethm_C"]
        assert r["layer_effect_K"] == effects[(r["well"], "internal 1 mm", r["condition"])]["borethm_effect_K"]
