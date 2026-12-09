"""Check the energy check of 58-32, 16B and 16A against its committed tables.

None of these tests opens an archive or solves the model. They rebuild the
56-32 classification and the declared 58-32 classes through the rule module,
and rebuild each new well's classes from the terms in its energy_balance.csv.
"""
import csv
import importlib
import math
from pathlib import Path

import numpy as np
import pytest

rule = importlib.import_module("validation.energy-check.energy_rule")
HERE = Path(rule.__file__).resolve().parent


def read(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def num(value):
    try:
        return float(value)
    except ValueError:
        return math.nan


def test_5632_classification_rebuilds_byte_for_byte():
    rows = rule.rebuild_5632_rows()
    assert rule.csv_bytes(rows) == (rule.DIAGNOSIS/"classification.csv").read_bytes()
    shallow = [r for r in rows if r["bha"] in ("2", "3", "4", "5")]
    deep = [r for r in rows if r["bha"] not in ("2", "3", "4", "5")]
    assert (len(shallow), sum(r["energy_class"] == "energy-inconsistent" for r in shallow)) == (136, 113)
    assert (len(deep), sum(r["energy_class"] == "energy-inconsistent" for r in deep)) == (265, 0)


def test_5832_declared_classes_are_reproduced():
    rows = rule.rebuild_5832_rows()
    count = lambda flow, cls: sum(r[f"{flow}_class"] == cls for r in rows)
    assert (count("primary", "consistent"), count("primary", "inconsistent"), count("primary", "")) == (693, 67, 61)
    assert count("secondary", "inconsistent") == 78
    assert sum(r["secondary_class"] == "inconsistent" and r["primary_class"] != "inconsistent" for r in rows) == 11
    for r in rows:
        for flow in ("primary", "secondary"):
            assert r[f"{flow}_class"] == r.get(f"{flow}_declared_class", "")
            if r[f"{flow}_class"]:
                assert r[f"{flow}_limit_W"] == pytest.approx(r[f"{flow}_declared_limit_W"], rel=1e-12)


def check_rebuild(rows):
    """Each classified row's class, limit and offset follow from its own terms."""
    for r in rows:
        if r["energy_class"] == "unclassified":
            continue
        c = rule.classify(num(r["measured_Q_W"]), num(r["rock_model_W"]), num(r["conduction_bound_W"]),
                          num(r["hydraulic_W"]), num(r.get("rotary_W", "")) if r.get("rotary_W") else None)
        assert c["energy_class"] == r["energy_class"]
        assert c["limit_W"] == pytest.approx(num(r["limit_W"]), rel=1e-12)
        assert num(r["measured_Q_W"]) == pytest.approx(
            num(r["mass_flow_kg_s"])*num(r["cp_J_kgK"])*num(r["rise_K"]), rel=1e-9)
        offset = (num(r["measured_Q_W"])-c["limit_W"])/(num(r["mass_flow_kg_s"])*num(r["cp_J_kgK"]))
        assert offset == pytest.approx(num(r["offset_K"]), rel=1e-9, abs=1e-12)
        if r.get("rotary_W"):
            assert c["rotary_class"] == r["rotary_class"]


def test_16b_classification_rebuilds_from_its_energy_balance():
    rows = read(HERE/"forge16b/energy_balance.csv")
    assert len(rows) == 109
    check_rebuild(rows)
    unclassified = [r for r in rows if r["energy_class"] == "unclassified"]
    assert all(r["fluid"] == "water sensitivity" and r["mud_status"] for r in unclassified)
    assert all(num(r["density_ppg"]) < 8.34 for r in unclassified)


def test_16a_classification_rebuilds_from_its_energy_balance():
    rows = read(HERE/"forge16a/energy_balance.csv")
    assert len(rows) == 358
    check_rebuild(rows)
    for r in rows:
        assert num(r["inlet_C"]) == pytest.approx(num(r["comparison_inlet_C"]), abs=1e-9)
        assert num(r["return_C"]) == pytest.approx(num(r["comparison_return_C"]), abs=1e-9)


def test_5832_under_5632_settings_rebuilds_from_its_energy_balance():
    rows = read(HERE/"forge58-32/energy_balance_5632_settings.csv")
    assert {r["flow"] for r in rows} == {"primary", "secondary"}
    assert len(rows) == 2*760
    check_rebuild(rows)


def test_flagged_shares_match_the_tables():
    shares = {r["well"]: r for r in read(HERE/"flagged_shares.csv")}
    for label, path in (("16B", "forge16b/energy_balance.csv"), ("16A", "forge16a/energy_balance.csv")):
        rows = read(HERE/path)
        done = [r for r in rows if r["energy_class"] != "unclassified"]
        assert int(shares[label]["classified"]) == len(done)
        assert int(shares[label]["inconsistent"]) == sum(r["energy_class"] == "energy-inconsistent" for r in done)
    assert (shares["58-32 declared, primary flow"]["classified"], shares["58-32 declared, primary flow"]["inconsistent"]) == ("760", "67")


def test_conduction_bound_counts_only_rock_hotter_than_the_inlet():
    z = np.linspace(0., 1000., 4001)
    r = np.full_like(z, 0.1)
    t = np.full_like(z, 3600.)
    assert rule.conduction_bound(z, r, t, np.full_like(z, 30.), 40.) == 0.
    hot = rule.conduction_bound(z, r, t, np.full_like(z, 60.), 40.)
    hotter = rule.conduction_bound(z, r, t, np.full_like(z, 80.), 40.)
    assert hot > 0 and hotter == pytest.approx(2*hot, rel=1e-12)
    # Exposure is clipped to at most one hour and at least one second.
    assert rule.conduction_bound(z, r, np.full_like(z, 7200.), np.full_like(z, 60.), 40.) == pytest.approx(hot)
    assert rule.conduction_bound(z, r, np.zeros_like(z), np.full_like(z, 60.), 40.) == pytest.approx(
        rule.conduction_bound(z, r, np.ones_like(z), np.full_like(z, 60.), 40.))
