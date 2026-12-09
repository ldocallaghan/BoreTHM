"""Entry 18: density, plastic viscosity and yield point of the committed FORGE mud reports.

usage: python mud_values.py OUTPUT.csv

Percentiles are linear between order statistics. Each reading counts once as
reported; a sample repeated on two daily reports counts twice. "Thickened"
leaves out readings with PV of 3 cP or less, which the reports give where the
hole was drilled with water or a near-water fluid.
"""
import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V = ROOT/"validation"
PPG = 119.8264273          # kg/m3 per lb/US gal, as the 16A and 16B studies convert
WATER_LIKE_PV_CP = 3.0
FILES = {
    "58-32": ("forge58-32/mud_reports.csv", "mud_weight_ppg", "plastic_viscosity_cP", "yield_point_lbf_100ft2"),
    "56-32": ("forge56-32/mud_reports.csv", "mud_weight_ppg", "plastic_viscosity_cP", "yield_point_lbf_100ft2"),
    "78B-32": ("forge78b-32/thermal/inputs/mud_reports.csv", "mud_weight_ppg", "plastic_viscosity_cP",
               "yield_point_lbf_100ft2"),
    "16A": ("forge16a/daily_well_inputs.csv", "mud_weight_ppg", "plastic_viscosity_cP", "yield_point_lbf_100ft2"),
    "16B": ("forge16b/mud_samples.csv", "density_ppg", "PV_cP", "YP_lbf_100ft2"),
}


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def percentile(values, q):
    a = sorted(values)
    k = (len(a)-1)*q
    f = int(k)
    c = min(f+1, len(a)-1)
    return a[f]+(a[c]-a[f])*(k-f)


def readings():
    """{well: {'density': [...], 'pv': [(pv, yp), ...]}} from the committed files."""
    out = {}
    for well, (path, d, p, y) in FILES.items():
        with open(V/path, encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        density = [number(r.get(d))*PPG for r in rows if number(r.get(d)) and number(r.get(d)) > 0]
        pairs = [(number(r.get(p)), number(r.get(y))) for r in rows
                 if number(r.get(p)) and number(r.get(p)) > 0 and number(r.get(y)) is not None and number(r.get(y)) >= 0]
        out[well] = dict(density=density, pairs=pairs, file=path)
    return out


def table():
    data = readings()
    rows = []
    groups = list(data.items())+[("all", dict(density=[x for v in data.values() for x in v["density"]],
                                               pairs=[x for v in data.values() for x in v["pairs"]], file="all five"))]
    for well, v in groups:
        for subset, pairs in (("all", v["pairs"]), ("thickened", [p for p in v["pairs"] if p[0] > WATER_LIKE_PV_CP])):
            for quantity, values in (("density_kg_m3", v["density"] if subset == "all" else []),
                                     ("pv_cP", [p for p, _ in pairs]), ("yp_lbf_100ft2", [y for _, y in pairs])):
                if not values:
                    continue
                rows.append(dict(well=well, file=v["file"], subset=subset, quantity=quantity, count=len(values),
                                 p10=percentile(values, 0.1), median=percentile(values, 0.5),
                                 p90=percentile(values, 0.9), minimum=min(values), maximum=max(values)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = table()
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: (f"{v:.4g}" if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
