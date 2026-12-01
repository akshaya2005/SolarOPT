"""E1: validation against the real PVWatts Calculator API.

For Denver & Miami, compares our model's output against NREL's actual hosted
PVWatts Calculator (not pvlib's internal PVWatts *model* functions used
inside pipeline/energy_model.py -- this calls the real external service) for
the recommended configuration and the lat-tilt baseline, with matched system
settings (see pvwatts_client.system_config_to_pvwatts_params).

PVWatts evaluates one internal typical-meteorological-year dataset; our model
reports a multi-year mean over real historical years. Per
docs/design_decisions.md, this comparison demonstrates *agreement* between
calculators, not independent validation against measured panel output --
expect a few percent difference, not an exact match. Monthly comparison uses
one representative real year (the tmy_best baseline's representative_year)
against PVWatts' own typical-year monthly breakdown, for the same reason.

"""

from __future__ import annotations

import calendar

import pandas as pd

from experiments import tables
from experiments.cities import CITIES, TRAIN_YEARS
from experiments.e2_robustness import _load_table
from experiments.pvwatts_client import fetch_pvwatts_output
from pipeline.energy_model import simulate_configuration
from pipeline.fetch_nsrdb import fetch_location_year
from pipeline.optimize import recommend_configuration
from pipeline.preprocess import load_and_clean
from pipeline.system_config import DEFAULT_SYSTEM_CONFIG

VALIDATION_CITIES = ("denver_co", "miami_fl")


def _pct_diff(ours: float, theirs: float) -> float:
    return (ours - theirs) / theirs * 100


def _annual_comparison_rows(city_id: str) -> tuple[list[dict], dict, int]:
    """Returns (rows, result dict, representative_year) for one city."""
    city = CITIES[city_id]
    table = _load_table(city_id)
    result = recommend_configuration(
        table, train_years=list(TRAIN_YEARS), lambda_=0.5, latitude=city["lat"]
    )
    representative_year = result["baselines"]["tmy_best"]["representative_year"]

    configs = {"recommended": result["recommended"], "lat_tilt": result["baselines"]["lat_tilt"]}
    rows = []
    for config_type, cfg in configs.items():
        if cfg is None:
            continue
        subset = table[(table["tilt"] == cfg["tilt"]) & (table["azimuth"] == cfg["azimuth"])]
        our_mean = float(subset[subset["year"].isin(TRAIN_YEARS)]["kwh"].mean())

        pvwatts = fetch_pvwatts_output(
            city["lat"], city["lon"], cfg["tilt"], cfg["azimuth"], DEFAULT_SYSTEM_CONFIG
        )
        rows.append(
            {
                "city": city["name"],
                "config_type": config_type,
                "tilt": cfg["tilt"],
                "azimuth": cfg["azimuth"],
                "our_mean_annual_kwh": round(our_mean, 2),
                "pvwatts_ac_annual_kwh": round(pvwatts["ac_annual_kwh"], 2),
                "pct_diff": round(_pct_diff(our_mean, pvwatts["ac_annual_kwh"]), 2),
            }
        )
    return rows, result, representative_year


def _monthly_comparison_rows(city_id: str, result: dict, representative_year: int) -> list[dict]:
    city = CITIES[city_id]
    tilt, azimuth = result["recommended"]["tilt"], result["recommended"]["azimuth"]

    raw_path = fetch_location_year(city["lat"], city["lon"], representative_year)
    weather = load_and_clean(raw_path)
    hourly = simulate_configuration(weather, tilt, azimuth, system=DEFAULT_SYSTEM_CONFIG)
    our_monthly = hourly["kwh"].groupby(hourly.index.month).sum()

    pvwatts = fetch_pvwatts_output(city["lat"], city["lon"], tilt, azimuth, DEFAULT_SYSTEM_CONFIG)

    rows = []
    for month in range(1, 13):
        our_kwh = float(our_monthly.get(month, 0.0))
        pvwatts_kwh = pvwatts["ac_monthly_kwh"][month - 1]
        rows.append(
            {
                "city": city["name"],
                "representative_year": representative_year,
                "month": calendar.month_abbr[month],
                "our_kwh": round(our_kwh, 2),
                "pvwatts_kwh": round(pvwatts_kwh, 2),
                "pct_diff": round(_pct_diff(our_kwh, pvwatts_kwh), 2),
            }
        )
    return rows


def run() -> tuple[pd.DataFrame, pd.DataFrame]:
    annual_rows = []
    monthly_rows = []
    for city_id in VALIDATION_CITIES:
        rows, result, representative_year = _annual_comparison_rows(city_id)
        annual_rows.extend(rows)
        monthly_rows.extend(_monthly_comparison_rows(city_id, result, representative_year))

    annual_df = pd.DataFrame(annual_rows)
    monthly_df = pd.DataFrame(monthly_rows)
    tables.write_table(annual_df, "e1_pvwatts_validation_annual")
    tables.write_table(monthly_df, "e1_pvwatts_validation_monthly")

    max_pct_diff = annual_df["pct_diff"].abs().max()
    print(f"\nMax |% diff| on annual energy across all comparisons: {max_pct_diff:.2f}%")
    return annual_df, monthly_df


if __name__ == "__main__":
    run()
