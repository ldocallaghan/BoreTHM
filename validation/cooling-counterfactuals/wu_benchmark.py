"""BoreTHM's coating effect on the wells of Wu et al. (2025), beside theirs.

usage: python wu_benchmark.py

Runs `borethm.studies.benchmark_utaustin.tables()`, the package's own
benchmark, and adds: the horizontal well with internally coated pipe at the
five reservoir temperatures of their Fig. 5, which `tables()` runs for the
vertical well only; BoreTHM's conventional pipe where the paper gives only
coated results; and one declared case, TK Drakon (`well_geometry.TK_DRAKON`,
0.635 mm at 0.162 W/(m K)) in the place of the 1 mm internal coating, in the
vertical and horizontal base cases at 600 gal/min. The temperature compared is
the package benchmark's, the mud delivered to the bit. Writes wu-benchmark.csv
and wu-effects.csv under this directory and prints the time taken.

The benchmark also runs a second reading of their coated pipe, in which the
conductivity of their Table 5, 0.47 W/(m K), is applied across the whole pipe
wall (`benchmark_utaustin.WHOLE_WALL`). wu-whole-wall.csv gives that reading
beside the 1 mm layer and their value for every internally coated row run
here, both base cases and the rows of their Figs. 5 and 6, with the coating
effect of each reading where BoreTHM's conventional pipe is run.
"""
import os

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_name] = "1"

import contextlib
import csv
import io
from pathlib import Path
import time

import borethm
from borethm import well_geometry as wg
from borethm.studies import benchmark_utaustin as b

HERE = Path(__file__).resolve().parent
READING_K = 3.0     # their figure readings, src/borethm/data/benchmarks/utaustin2025.md
# Which of their values are stated in the text; the rest are read off figures. The
# 600 gal/min point of their flow figure is the 400 C case of the text.
TEXT = {("fig2", "horizontal", "internal"), ("fig5", "internal", 21.3), ("fig5", "internal", 44.5),
        ("fig6", "internal", 600)}
# Their Fig. 5, horizontal well, internally coated pipe, 200 to 400 C (utaustin2025.md)
FIG5_HORIZONTAL_INTERNAL = (92, 101, 109, 122, 134)


def fmt(value, places=2):
    return "" if value is None else f"{value:.{places}f}"


def row(section, well, pipe, condition, wu, wu_source, ours):
    unc = 0.0 if wu_source == "text" else READING_K
    return dict(section=section, well=well, pipe=pipe, condition=condition, wu_C=fmt(wu, 0) if wu is not None else "",
                wu_source=wu_source, wu_reading_uncertainty_K=fmt(unc, 0) if wu is not None else "",
                borethm_C=fmt(ours), difference_K=fmt(ours-wu) if wu is not None else "",
                within_reading_uncertainty=str(abs(ours-wu) <= unc) if wu is not None else "")


def whole_row(section, well, condition, wu, wu_source, conventional, layer, wall, wu_conventional=None):
    """Their coated value beside BoreTHM's 1 mm layer and whole-wall readings, in C."""
    unc = 0.0 if wu_source == "text" else READING_K
    return dict(section=section, well=well, condition=condition, wu_C=fmt(wu, 0), wu_source=wu_source,
                wu_reading_uncertainty_K=fmt(unc, 0), borethm_conventional_C=fmt(conventional),
                borethm_layer_1mm_C=fmt(layer), borethm_whole_wall_C=fmt(wall),
                layer_minus_wu_K=fmt(layer-wu), whole_wall_minus_wu_K=fmt(wall-wu),
                whole_wall_within_reading_uncertainty=str(abs(wall-wu) <= unc),
                wu_effect_K=fmt(wu_conventional-wu, 0) if wu_conventional is not None else "",
                layer_effect_K=fmt(conventional-layer), whole_wall_effect_K=fmt(conventional-wall))


def main():
    start = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):
        out = b.tables()
    tables_s = time.perf_counter()-start
    rows, effects, whole = [], [], []
    for orient in ("vertical", "horizontal"):
        h = orient == "horizontal"
        conv = out[("fig2", orient, "conventional")]
        coat = out[("fig2", orient, "internal")]
        whole.append(whole_row("base case", orient, "600 gal/min, 24 C/km", coat[0],
                               "text" if ("fig2", orient, "internal") in TEXT else "figure",
                               conv[1], coat[1], coat[4], wu_conventional=conv[0]))
        src = lambda name: "text" if ("fig2", orient, name) in TEXT else "figure"
        rows.append(row("base case", orient, "conventional", "600 gal/min, 24 C/km", conv[0], src("conventional"), conv[1]))
        rows.append(row("base case", orient, "internal 1 mm", "600 gal/min, 24 C/km", coat[0], src("internal"), coat[1]))
        tk = b.bhct(b.run(wg.TK_DRAKON, horizontal=h))
        rows.append(row("declared case", orient, "TK-Drakon 0.635 mm", "600 gal/min, 24 C/km", None, "", tk))
        unc = sum(0.0 if src(n) == "text" else READING_K for n in ("conventional", "internal"))
        effects.append(dict(well=orient, condition="600 gal/min, 24 C/km", coating="internal 1 mm",
                            wu_effect_K=fmt(conv[0]-coat[0], 0), wu_effect_uncertainty_K=fmt(unc, 0),
                            borethm_effect_K=fmt(conv[1]-coat[1])))
        effects.append(dict(well=orient, condition="600 gal/min, 24 C/km", coating="TK-Drakon 0.635 mm",
                            wu_effect_K="", wu_effect_uncertainty_K="", borethm_effect_K=fmt(conv[1]-tk)))
    for G, T in zip(b.FIG5_G, b.FIG5_T):
        wu, ours = out[("fig5", "internal", G)][:2]
        conv = b.bhct(b.run(wg.CONVENTIONAL, G_per_km=G))
        source = "text" if ("fig5", "internal", G) in TEXT else "figure"
        rows.append(row("reservoir temperature", "vertical", "internal 1 mm", f"{T} C at 8.6 km, 600 gal/min", wu, source, ours))
        rows.append(row("reservoir temperature", "vertical", "conventional", f"{T} C at 8.6 km, 600 gal/min", None, "", conv))
        whole.append(whole_row("reservoir temperature", "vertical", f"{T} C at 8.6 km, 600 gal/min", wu, source,
                               conv, ours, out[("fig5", "internal", G)][2]))
        effects.append(dict(well="vertical", condition=f"{T} C at 8.6 km, 600 gal/min", coating="internal 1 mm",
                            wu_effect_K="", wu_effect_uncertainty_K="", borethm_effect_K=fmt(conv-ours)))
    for G, T, wu in zip(b.FIG5_G, b.FIG5_T, FIG5_HORIZONTAL_INTERNAL):
        ours = b.bhct(b.run(wg.INTERNALLY_COATED, G_per_km=G, horizontal=True))
        conv = b.bhct(b.run(wg.CONVENTIONAL, G_per_km=G, horizontal=True))
        wall = b.bhct(b.run(b.WHOLE_WALL["internal"], G_per_km=G, horizontal=True))
        whole.append(whole_row("reservoir temperature", "horizontal", f"{T} C at 8.6 km, 600 gal/min", wu, "figure",
                               conv, ours, wall))
        rows.append(row("reservoir temperature", "horizontal", "internal 1 mm", f"{T} C at 8.6 km, 600 gal/min", wu, "figure", ours))
        rows.append(row("reservoir temperature", "horizontal", "conventional", f"{T} C at 8.6 km, 600 gal/min", None, "", conv))
        effects.append(dict(well="horizontal", condition=f"{T} C at 8.6 km, 600 gal/min", coating="internal 1 mm",
                            wu_effect_K="", wu_effect_uncertainty_K="", borethm_effect_K=fmt(conv-ours)))
    for q in b.FIG6_GPM:
        wu, ours = out[("fig6", "internal", q)][:2]
        conv = b.bhct(b.run(wg.CONVENTIONAL, G_per_km=44.5, gpm=q))
        source = "text" if ("fig6", "internal", q) in TEXT else "figure"
        rows.append(row("flow", "vertical", "internal 1 mm", f"400 C at 8.6 km, {q} gal/min", wu, source, ours))
        rows.append(row("flow", "vertical", "conventional", f"400 C at 8.6 km, {q} gal/min", None, "", conv))
        whole.append(whole_row("flow", "vertical", f"400 C at 8.6 km, {q} gal/min", wu, source,
                               conv, ours, out[("fig6", "internal", q)][2]))
        effects.append(dict(well="vertical", condition=f"400 C at 8.6 km, {q} gal/min", coating="internal 1 mm",
                            wu_effect_K="", wu_effect_uncertainty_K="", borethm_effect_K=fmt(conv-ours)))
    total_s = time.perf_counter()-start
    for path, data in ((HERE/"wu-benchmark.csv", rows), (HERE/"wu-effects.csv", effects),
                       (HERE/"wu-whole-wall.csv", whole)):
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    print(f"BoreTHM {borethm.__version__}: tables() {tables_s:.0f} s, all runs {total_s:.0f} s")


if __name__ == "__main__":
    main()
