"""Step 4 of entry 16: thermal entrance lengths and Taylor numbers along the annulus of the ten wells.

usage: python applicability.py PROFILES.csv.gz OUTPUT_DIRECTORY

PROFILES is mechanism.py's mechanism-profiles.csv.gz. Writes
entrance-lengths.csv (one row per laminar stretch), entrance-summary.csv and
taylor.csv (one row per well, case and rotary speed). These are calculations;
no film is changed by them.
"""
import argparse
import csv
import gzip
import math
from pathlib import Path

import numpy as np

ENTRANCE_CONSTANT = 0.05      # x_fd,t / (D Re Pr), Incropera et al. (2007), eq. 8.23
ENTRANCE_CONSTANT_FLUX = 0.043  # the same for uniform heat flux (Lienhard and Lienhard 2024, eq. 7.24)
RPM = (60.0, 120.0)
ESSER_ALPHA = 0.1556
# Lundberg, Reynolds and Kays (1963), table II.I.3: x_bar and local Nu_ii, inner wall heated at constant
# flux, outer insulated; the last entry is the fully developed value.
LRK_XBAR = np.array([0.0001, 0.0005, 0.001, 0.0025, 0.005, 0.010, 0.015, 0.025, 0.05, 0.10, 0.15, 1e6])
LRK_NU_025 = np.array([39.5, 23.3, 18.9, 14.52, 12.08, 10.2251, 9.3848, 8.5746, 7.9387, 7.7645, 7.7541, 7.7535])
LRK_NU_050 = np.array([34.6, 20.4, 16.4, 12.37, 10.13, 8.433, 7.667, 6.931, 6.353, 6.192, 6.182, 6.181])


def taylor_critical(eta):
    """Critical rotational Reynolds number Re_c = Omega R_i d / nu for the onset of Taylor vortices,
    inner cylinder rotating and outer at rest, at radius ratio eta = R_i / R_o, with no axial flow.

    Esser and Grossmann (1996), Phys. Fluids 8, 1814, eq. 7, with alpha = 0.1556 from the
    narrow-gap critical Taylor number 3416.
    """
    eta = np.asarray(eta, float)
    return (1.0/ESSER_ALPHA**2)*(1.0+eta)**2/(2.0*eta*np.sqrt((1.0-eta)*(3.0+eta)))


def entrance_ratio(xbar, rstar):
    """Local inner-wall Nusselt number over its fully developed value, at x_bar = (x/D_h)/(Re Pr) from the
    start of heating, for the inner wall heated at constant flux and the outer insulated.

    Lundberg, Reynolds and Kays (1963), NASA TN D-1972, table II.I.3, at r* = 0.25 and 0.5, interpolated
    linearly in log x_bar and in r*; r* above 0.5 takes the r* = 0.5 values.
    """
    xbar = np.clip(np.asarray(xbar, float), LRK_XBAR[0], None)
    lx = np.log(xbar)
    t = np.log(LRK_XBAR)
    r25 = np.interp(lx, t, LRK_NU_025/LRK_NU_025[-1], right=1.0)
    r50 = np.interp(lx, t, LRK_NU_050/LRK_NU_050[-1], right=1.0)
    w = np.clip((np.asarray(rstar, float)-0.25)/0.25, 0.0, 1.0)
    return (1.0-w)*r25+w*r50


def read(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def stretches(md, laminar):
    """Contiguous laminar stretches as (index of upper end, index of lower end)."""
    out, start = [], None
    for i, lam in enumerate(laminar):
        if lam and start is None:
            start = i
        if not lam and start is not None:
            out.append((start, i-1))
            start = None
    if start is not None:
        out.append((start, len(laminar)-1))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("profiles", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = read(args.profiles)
    keys = list(dict.fromkeys((r["well"], r["case"]) for r in rows))
    lengths, summary, taylor = [], [], []
    for well, case in keys:
        p = [r for r in rows if r["well"] == well and r["case"] == case]
        get = lambda name: np.array([float(r[name]) for r in p])
        md, blend = get("md_m"), get("blend")
        rho, cp, k, v, dh = get("rho_kg_m3"), get("cp_J_kgK"), get("k_W_mK"), get("velocity_m_s"), get("dh_m")
        peclet = rho*cp*v*dh/k
        l_th = ENTRANCE_CONSTANT*peclet*dh
        laminar = blend < 0.5
        rstar = get("kappa")
        film_ratio_sum = [0.0, 0]
        total_laminar = 0.0
        long_entrance = 0.0
        for top, bottom in stretches(md, laminar):
            length = md[bottom]-md[top]
            if length <= 0:
                continue
            sel = slice(top, bottom+1)
            mean_l = float(np.mean(l_th[sel]))
            ratio = mean_l/length
            # distance upward from the stretch's lower end, the start of the laminar flow
            x = md[bottom]-md[sel]
            xbar = x/(dh[sel]*peclet[sel])
            nu_ratio = entrance_ratio(np.maximum(xbar, 1e-9), rstar[sel])
            film_ratio_sum[0] += float(np.sum(nu_ratio)); film_ratio_sum[1] += len(nu_ratio)
            above_5 = float(np.mean(nu_ratio > 1.05))
            total_laminar += length
            if ratio >= 0.5:
                long_entrance += length
            lengths.append(dict(well=well, case=case, top_md_m=md[top], bottom_md_m=md[bottom], length_m=length,
                                mean_peclet=float(np.mean(peclet[sel])), mean_entrance_length_m=mean_l,
                                mean_entrance_length_flux_m=mean_l*ENTRANCE_CONSTANT_FLUX/ENTRANCE_CONSTANT,
                                entrance_over_length=ratio, mean_developing_over_developed_film=float(np.mean(nu_ratio)),
                                share_with_film_over_1_05=above_5))
        summary.append(dict(well=well, case=case, laminar_length_m=total_laminar,
                            laminar_length_with_entrance_at_least_half_m=long_entrance,
                            share_of_laminar_length=long_entrance/total_laminar if total_laminar else math.nan,
                            mean_developing_over_developed_film=film_ratio_sum[0]/film_ratio_sum[1]
                            if film_ratio_sum[1] else math.nan))
        r_i, r_o, mu_w = get("r_string_m"), get("r_hole_m"), get("mu_wall_mPa_s")*1e-3
        gap = r_o-r_i
        nu = mu_w/rho
        crit = taylor_critical(r_i/r_o)
        for rpm in RPM:
            omega = 2*math.pi*rpm/60.0
            re_theta = omega*r_i*gap/nu
            above = re_theta > crit
            # Tachibana and Fukui (1964): Ta = (v_r delta / nu) sqrt(delta / r), critical 41
            ta_tf = omega*r_i*gap/nu*np.sqrt(gap/r_i)
            re_axial = rho*v*dh/mu_w
            taylor.append(dict(well=well, case=case, rpm=rpm,
                               re_theta_min=float(np.min(re_theta)), re_theta_median=float(np.median(re_theta)),
                               re_theta_max=float(np.max(re_theta)),
                               critical_median=float(np.nanmedian(crit)) if np.isfinite(crit).any() else math.nan,
                               share_of_laminar_length_above_critical=float(np.mean(above[laminar]))
                               if laminar.any() else math.nan,
                               ta_tachibana_median=float(np.median(ta_tf)),
                               re_axial_wall_viscosity_median=float(np.median(re_axial)),
                               re_axial_wall_viscosity_min=float(np.min(re_axial)),
                               re_axial_wall_viscosity_max=float(np.max(re_axial))))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, out in (("entrance-lengths.csv", lengths), ("entrance-summary.csv", summary), ("taylor.csv", taylor)):
        with (args.output/name).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, list(out[0]), lineterminator="\n")
            writer.writeheader()
            for r in out:
                writer.writerow({k2: (f"{v2:.6g}" if isinstance(v2, float) else v2) for k2, v2 in r.items()})


if __name__ == "__main__":
    main()
