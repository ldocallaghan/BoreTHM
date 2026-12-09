"""Entry 16, laminar annulus flow under chilled mud: the committed tables are complete and consistent."""
import csv
import gzip
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT/"validation/model-development/entry-16"
COOLING = ROOT/"validation/cooling-counterfactuals"
WELLS = 10
SETTINGS = ("default", "annulus herschel-bulkley", "annulus v1.6.0", "PV 15", "PV 40", "YP 10", "YP 45", "YP constant")
FORGE = {"78b-32": 165, "58-32": 760, "56-32": 265, "16a": 358, "16b-s1": 109, "16b-s2": 109}


def read(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_ten_wells_reproduce_the_cooling_counterfactuals():
    rows = read(HERE/"reproduction.csv")
    assert len(rows) == 2*WELLS
    assert all(r["converged"] == "True" and r["within_tolerance"] == "True" for r in rows)
    for r in rows:
        for q in ("bhct", "return", "bit"):
            assert abs(float(r[f"difference_{q}_K"])) <= 0.01


def test_attribution_shares_follow_from_the_runs():
    rows = read(HERE/"attribution.csv")
    drops = {(float(r["tvd_km"])*1e3, float(r["lateral_km"])*1e3, float(r["flow_m3_min"]), float(r["rop_m_h"])):
             float(r["bhct_drop_K"]) for r in read(COOLING/"synthetic/chiller-drops.csv")}
    assert len(rows) == len(drops) == WELLS
    for ours, theirs in zip(sorted(float(r["drop_K"]) for r in rows), sorted(drops.values())):
        assert ours == pytest.approx(theirs, abs=0.01)
    for r in rows:
        drop = float(r["drop_K"])
        assert drop == pytest.approx(float(r["bhct_A_C"])-float(r["bhct_B_C"]), abs=1e-3)
        for run in ("run1_blend", "run2_inner", "run3_outer", "run4_bore"):
            assert r[f"{run}_converged"] == "True"
            share = (float(r[f"{run}_bhct_C"])-float(r["bhct_B_C"]))/drop
            assert float(r[f"{run}_share_removed"]) == pytest.approx(share, abs=1e-4)
    removed = [float(r["run1_blend_share_removed"]) for r in rows]
    assert sum(s >= 0.75 for s in removed) == 9 and min(removed) > 0.25


def test_totals_and_profiles_cover_both_cases():
    totals = read(HERE/"mechanism-totals.csv")
    assert len(totals) == 2*WELLS
    profiles = read(HERE/"mechanism-profiles.csv.gz")
    keys = {(r["well"], r["case"]) for r in profiles}
    assert keys == {(r["well"], r["case"]) for r in totals}
    for r in profiles[:500]:
        assert 0.0 <= float(r["blend"]) <= 1.0
        assert float(r["h_inner_W_m2K"]) > 0 and float(r["h_outer_W_m2K"]) > 0


def test_sensitivity_grid_is_complete_and_default_matches_mechanism():
    rows = read(HERE/"sensitivity.csv")
    assert len(rows) == WELLS*len(SETTINGS)
    assert {r["setting"] for r in rows} == set(SETTINGS)
    assert all(r["converged_A"] == "True" and r["converged_B"] == "True" for r in rows)
    att = {r["well"]: float(r["drop_K"]) for r in read(HERE/"attribution.csv")}
    for r in rows:
        drop = float(r["drop_K"])
        assert drop == pytest.approx(float(r["bhct_A_C"])-float(r["bhct_B_C"]), abs=1e-3)
        assert (r["drop_over_1_5_inlet_drop"] == "True") == (drop > 44.25)
        if r["setting"] == "default":
            assert drop == pytest.approx(att[r["well"]], abs=1e-3)


def test_applicability_tables():
    summary = read(HERE/"entrance-summary.csv")
    assert len(summary) == 2*WELLS
    for r in summary:
        assert float(r["laminar_length_m"]) > 0
        assert float(r["mean_developing_over_developed_film"]) >= 1.0
    taylor = read(HERE/"taylor.csv")
    assert len(taylor) == 2*WELLS*2
    for r in taylor:
        assert 70.0 < float(r["critical_median"]) < 80.0
        assert float(r["re_theta_min"]) > float(r["critical_median"])


def test_forge_reruns_reproduce_declared_predictions():
    for well, count in FORGE.items():
        rows = read(HERE/"forge-runs"/f"{well}.csv")
        assert len(rows) == count
        assert all(r["status"] == "converged" for r in rows)
    for r in read(HERE/"forge-reproduction.csv"):
        assert abs(float(r["difference_K"])) < 1e-3
        if r.get("sensor_difference_K"):
            diff = float(r["sensor_difference_K"])
            assert math.isnan(diff) or abs(diff) < 1e-2


def test_forge_classes_follow_the_declared_thresholds():
    windows = read(HERE/"forge-windows.csv")
    for r in windows:
        median = float(r["median_blend"])
        expected = "laminar" if median < 0.2 else ("turbulent" if median > 0.8 else "transitional")
        assert r["regime_class"] == expected
        assert float(r["error_K"]) == pytest.approx(float(r["modelled_C"])-float(r["measured_C"]), abs=1e-3)
    classes = read(HERE/"forge-classes.csv")
    for r in classes:
        if r["regime_class"] == "all" and r["rotation"] == "all":
            n = sum(1 for w in windows if w["well"] == r["well"] and w["target"] == r["target"])
            assert int(r["count"]) == n
        if int(r["count"]) < 5:
            assert r["bias_K"] == ""
