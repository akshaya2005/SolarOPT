"""Pure per-configuration evaluation metrics over a long-format energy table.

Operates directly on the energy_model.py output schema (location, tilt,
azimuth, year, kwh) -- see docs/data_contract.md. No selection logic lives
here; see objectives.py for that. Kept separate from pipeline/optimize.py
deliberately: these metrics (worst-year, regret) are evaluation-only tools
for the E2-E5 experiments, not part of the production optimizer's contract
(docs/design_decisions.md already rejected adding them there).
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd


def _filter_years(table: pd.DataFrame, years: Iterable[int] | None) -> pd.DataFrame:
    if years is None:
        return table
    return table[table["year"].isin(set(years))]


def annual_series(
    table: pd.DataFrame, tilt: float, azimuth: float, years: Iterable[int] | None = None
) -> pd.Series:
    """kWh indexed by year for one (tilt, azimuth) pair."""
    subset = _filter_years(table, years)
    subset = subset[(subset["tilt"] == tilt) & (subset["azimuth"] == azimuth)]
    if subset.empty:
        raise ValueError(f"No rows for tilt={tilt}, azimuth={azimuth} in the requested years")
    return subset.set_index("year")["kwh"].sort_index()


def best_kwh_by_year(table: pd.DataFrame, years: Iterable[int] | None = None) -> pd.Series:
    """Oracle per year: the best kWh achievable by any configuration that year."""
    subset = _filter_years(table, years)
    if subset.empty:
        raise ValueError("No rows in the requested years")
    return subset.groupby("year")["kwh"].max().sort_index()


def regret_by_year(
    table: pd.DataFrame, tilt: float, azimuth: float, years: Iterable[int] | None = None
) -> pd.Series:
    """best_kwh_by_year - annual_series for this configuration, aligned by year."""
    best = best_kwh_by_year(table, years)
    mine = annual_series(table, tilt, azimuth, years)
    return (best - mine).reindex(best.index)


def worst_year_kwh(
    table: pd.DataFrame, tilt: float, azimuth: float, years: Iterable[int] | None = None
) -> float:
    return float(annual_series(table, tilt, azimuth, years).min())


def mean_regret(
    table: pd.DataFrame, tilt: float, azimuth: float, years: Iterable[int] | None = None
) -> float:
    return float(regret_by_year(table, tilt, azimuth, years).mean())


def summarize_config(
    table: pd.DataFrame, tilt: float, azimuth: float, years: Iterable[int] | None = None
) -> dict:
    """{mean_kwh, worst_year_kwh, mean_regret, n_years} -- the one function E2/E4 call
    identically for the recommended configuration and both baselines."""
    series = annual_series(table, tilt, azimuth, years)
    return {
        "mean_kwh": float(series.mean()),
        "worst_year_kwh": float(series.min()),
        "mean_regret": mean_regret(table, tilt, azimuth, years),
        "n_years": int(len(series)),
    }
