"""The cooling counterfactuals: case A reproduces the declared forecasts, and the cases are as declared."""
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
