"""E3: risk-preference sensitivity.

Per city, sweeps risk objectives (lambda presets matching the dashboard
slider, plus worst-year, a P90 proxy, and minimax-regret) and also restricts
the search to a fixed east- or west-facing roof (azimuth 90/270). All
selection uses train years only (2018-2022), for direct comparability with
E2. If every unconstrained objective agrees on tilt within one grid step
(5deg), that stability is itself the finding: fixed-panel orientation is
robust to which risk objective you use.

The P90 proxy is flagged explicitly: with only 5 training years, it is really
just interpolating between the two worst years (see docs/design_decisions.md
on why the production optimizer doesn't expose this as a real objective).
"""

from __future__ import annotations

import pandas as pd

from experiments import objectives, tables
from experiments.cities import CITIES, TRAIN_YEARS
from experiments.e2_robustness import _load_table

LAMBDA_PRESETS = (0.0, 0.5, 1.5, 3.0)
P90_CAVEAT = "proxy only; n=5 train years, effectively interpolates the two worst years"


def _selections_for_city(table: pd.DataFrame) -> list[dict]:
    rows = []
    for scope_label, scoped_table in (
        ("unconstrained", table),
        ("east-facing (azimuth=90)", objectives.restrict_azimuth(table, 90.0)),
        ("west-facing (azimuth=270)", objectives.restrict_azimuth(table, 270.0)),
    ):
        for lam in LAMBDA_PRESETS:
            tilt, azimuth = objectives.select_mean_minus_lambda_std(
                scoped_table, list(TRAIN_YEARS), lambda_=lam
            )
            rows.append(
                {
                    "scope": scope_label,
                    "objective": f"mean_minus_{lam}_std",
                    "tilt": tilt,
                    "azimuth": azimuth,
                    "note": "",
                }
            )
        tilt, azimuth = objectives.select_worst_year(scoped_table, list(TRAIN_YEARS))
        rows.append(
            {
                "scope": scope_label,
                "objective": "worst_year",
                "tilt": tilt,
                "azimuth": azimuth,
                "note": "",
            }
        )
        tilt, azimuth = objectives.select_p90_proxy(scoped_table, list(TRAIN_YEARS))
        rows.append(
            {
                "scope": scope_label,
                "objective": "p90_proxy",
                "tilt": tilt,
                "azimuth": azimuth,
                "note": P90_CAVEAT,
            }
        )
        tilt, azimuth = objectives.select_minimax_regret(scoped_table, list(TRAIN_YEARS))
        rows.append(
            {
                "scope": scope_label,
                "objective": "minimax_regret",
                "tilt": tilt,
                "azimuth": azimuth,
                "note": "",
            }
        )
    return rows


def run() -> pd.DataFrame:
    rows = []
    stability = []
    for city_id, city in CITIES.items():
        table = _load_table(city_id)
        city_rows = _selections_for_city(table)
        for row in city_rows:
            rows.append({"city": city["name"], **row})

        unconstrained_tilts = [r["tilt"] for r in city_rows if r["scope"] == "unconstrained"]
        tilt_spread = max(unconstrained_tilts) - min(unconstrained_tilts)
        stable = tilt_spread <= 5.0
        stability.append((city["name"], tilt_spread, stable))

    df = pd.DataFrame(rows)
    tables.write_table(df, "e3_risk_sensitivity")

    print("\nStability of unconstrained tilt selection across objectives (<=5deg spread = stable):")
    n_stable = 0
    for name, spread, stable in stability:
        print(f"  {name}: spread={spread:.0f}deg -> {'stable' if stable else 'NOT stable'}")
        n_stable += stable
    print(f"{n_stable}/{len(stability)} cities stable")
    return df


if __name__ == "__main__":
    run()
