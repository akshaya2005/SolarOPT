"""Tests for experiments/metrics.py and experiments/objectives.py."""

from __future__ import annotations

import pandas as pd
import pytest

from experiments.metrics import (
    annual_series,
    best_kwh_by_year,
    mean_regret,
    regret_by_year,
    summarize_config,
    worst_year_kwh,
)
from experiments.objectives import (
    restrict_azimuth,
    select_mean_minus_lambda_std,
    select_minimax_regret,
    select_p90_proxy,
    select_worst_year,
)


def _make_table(location: str, rows: list[tuple[float, float, int, float]]) -> pd.DataFrame:
    """Build an energy table from (tilt, azimuth, year, kwh) rows."""
    return pd.DataFrame(
        [
            {"location": location, "tilt": tilt, "azimuth": azimuth, "year": year, "kwh": kwh}
            for tilt, azimuth, year, kwh in rows
        ]
    )


# Two configs, three years: (20, 180) is steady, (40, 180) swings and sometimes wins.
TABLE = _make_table(
    "Denver, CO",
    [
        (20.0, 180.0, 2018, 1000.0),
        (20.0, 180.0, 2019, 1000.0),
        (20.0, 180.0, 2020, 1000.0),
        (40.0, 180.0, 2018, 1300.0),
        (40.0, 180.0, 2019, 1000.0),
        (40.0, 180.0, 2020, 700.0),
    ],
)


def test_annual_series_returns_kwh_indexed_by_year():
    series = annual_series(TABLE, 20.0, 180.0)
    assert series.to_dict() == {2018: 1000.0, 2019: 1000.0, 2020: 1000.0}


def test_annual_series_respects_years_filter():
    series = annual_series(TABLE, 40.0, 180.0, years=[2018, 2019])
    assert series.to_dict() == {2018: 1300.0, 2019: 1000.0}


def test_annual_series_raises_for_unknown_configuration():
    with pytest.raises(ValueError, match="No rows"):
        annual_series(TABLE, 99.0, 180.0)


def test_best_kwh_by_year_takes_the_max_across_configs():
    best = best_kwh_by_year(TABLE)
    assert best.to_dict() == {2018: 1300.0, 2019: 1000.0, 2020: 1000.0}


def test_regret_by_year_is_zero_for_the_best_config_each_year():
    regret = regret_by_year(TABLE, 40.0, 180.0, years=[2018])
    assert regret.loc[2018] == pytest.approx(0.0)


def test_worst_year_kwh():
    assert worst_year_kwh(TABLE, 40.0, 180.0) == pytest.approx(700.0)
    assert worst_year_kwh(TABLE, 20.0, 180.0) == pytest.approx(1000.0)


def test_mean_regret_favors_the_consistently_best_config():
    """(10,180) is never far off the oracle; (30,180) wins once, loses badly twice."""
    asymmetric = _make_table(
        "Denver, CO",
        [
            (10.0, 180.0, 2018, 1000.0),
            (10.0, 180.0, 2019, 1000.0),
            (10.0, 180.0, 2020, 1000.0),
            (30.0, 180.0, 2018, 1300.0),
            (30.0, 180.0, 2019, 900.0),
            (30.0, 180.0, 2020, 700.0),
        ],
    )
    assert mean_regret(asymmetric, 10.0, 180.0) == pytest.approx(100.0)
    assert mean_regret(asymmetric, 30.0, 180.0) == pytest.approx(400.0 / 3)
    assert mean_regret(asymmetric, 10.0, 180.0) < mean_regret(asymmetric, 30.0, 180.0)


def test_summarize_config_keys_and_values():
    summary = summarize_config(TABLE, 20.0, 180.0)
    assert summary == {
        "mean_kwh": pytest.approx(1000.0),
        "worst_year_kwh": pytest.approx(1000.0),
        "mean_regret": pytest.approx(100.0),
        "n_years": 3,
    }


def test_restrict_azimuth_filters_rows():
    subset = restrict_azimuth(TABLE, 180.0)
    assert (subset["azimuth"] == 180.0).all()
    assert len(subset) == len(TABLE)


def test_restrict_azimuth_raises_when_empty():
    with pytest.raises(ValueError, match="No rows"):
        restrict_azimuth(TABLE, 90.0)


def test_select_mean_minus_lambda_std_picks_steadier_config():
    """Matches pipeline.optimize.recommend_configuration's own test case/result."""
    tilt, azimuth = select_mean_minus_lambda_std(TABLE, train_years=[2018, 2019, 2020], lambda_=0.5)
    assert (tilt, azimuth) == (20.0, 180.0)


def test_select_mean_minus_lambda_std_at_zero_picks_higher_mean():
    """At lambda=0, variability is ignored -- the higher-mean config should win
    even though it swings more (mirrors optimize.py's own lambda=0 test)."""
    table = _make_table(
        "Denver, CO",
        [
            (10.0, 180.0, 2018, 1300.0),
            (10.0, 180.0, 2019, 1100.0),
            (10.0, 180.0, 2020, 1000.0),
            (30.0, 180.0, 2018, 1100.0),
            (30.0, 180.0, 2019, 1100.0),
            (30.0, 180.0, 2020, 1100.0),
        ],
    )
    tilt, azimuth = select_mean_minus_lambda_std(table, train_years=[2018, 2019, 2020], lambda_=0.0)
    assert (tilt, azimuth) == (10.0, 180.0)


def test_select_worst_year_picks_the_config_with_the_better_floor():
    tilt, azimuth = select_worst_year(TABLE, train_years=[2018, 2019, 2020])
    assert (tilt, azimuth) == (20.0, 180.0)


def test_select_p90_proxy_matches_numpy_percentile():
    tilt, azimuth = select_p90_proxy(TABLE, train_years=[2018, 2019, 2020])
    assert (tilt, azimuth) == (20.0, 180.0)


def test_select_minimax_regret_prefers_lower_worst_case_regret():
    """(20,180) and (40,180) tie at a worst-case regret of 300 (2018 and 2020
    respectively) -- tie broken by smaller tilt, so (20,180) wins."""
    tilt, azimuth = select_minimax_regret(TABLE, train_years=[2018, 2019, 2020])
    assert (tilt, azimuth) == (20.0, 180.0)


def test_select_functions_agree_across_objectives_when_one_config_dominates():
    """A config that's simply better every single year should win under every objective."""
    dominant_table = _make_table(
        "Miami, FL",
        [
            (10.0, 180.0, 2018, 900.0),
            (10.0, 180.0, 2019, 950.0),
            (30.0, 180.0, 2018, 1100.0),
            (30.0, 180.0, 2019, 1150.0),
        ],
    )
    train_years = [2018, 2019]
    results = {
        select_mean_minus_lambda_std(dominant_table, train_years),
        select_worst_year(dominant_table, train_years),
        select_p90_proxy(dominant_table, train_years),
        select_minimax_regret(dominant_table, train_years),
    }
    assert results == {(30.0, 180.0)}
