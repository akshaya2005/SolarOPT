"""Alternative configuration-selection objectives for experiment E3.

These exist only for E3's risk-sensitivity sweep. They deliberately live
outside pipeline/optimize.py: docs/design_decisions.md already considered and
rejected adding worst-year/P90/min-regret as toggleable production objectives
(small-sample noise with n~5-10 years per city). Selection here uses the
PUBLIC pipeline.optimize.score() only -- never the private baseline helpers.

Tie-breaking matches pipeline/optimize.py's convention: among tied scores,
prefer the smaller tilt, then the smaller azimuth.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

import numpy as np
import pandas as pd

from experiments import metrics
from pipeline.optimize import DEFAULT_LAMBDA, score


def restrict_azimuth(table: pd.DataFrame, azimuth: float) -> pd.DataFrame:
    """Filter to one azimuth, e.g. 90 (east) or 270 (west) -- a roof that can't face south."""
    subset = table[table["azimuth"] == azimuth]
    if subset.empty:
        raise ValueError(f"No rows at azimuth={azimuth}")
    return subset


def _select_best(
    table: pd.DataFrame, train_years: Iterable[int], score_fn: Callable[[pd.Series], float]
) -> tuple[float, float]:
    """argmax over (tilt, azimuth) of score_fn(annual_series(..., train_years)).

    Pairs are visited in ascending (tilt, azimuth) order and ties kept strictly
    greater-than, so the first max encountered -- smallest tilt, then smallest
    azimuth -- wins, matching optimize.py's tie-break.
    """
    train = table[table["year"].isin(set(train_years))]
    pairs = sorted(train[["tilt", "azimuth"]].drop_duplicates().itertuples(index=False, name=None))
    if not pairs:
        raise ValueError("No (tilt, azimuth) pairs available for the requested train_years")
    best_pair, best_value = None, None
    for tilt, azimuth in pairs:
        value = score_fn(metrics.annual_series(table, tilt, azimuth, train_years))
        if best_value is None or value > best_value:
            best_value, best_pair = value, (tilt, azimuth)
    return float(best_pair[0]), float(best_pair[1])


def select_mean_minus_lambda_std(
    table: pd.DataFrame, train_years: Iterable[int], lambda_: float = DEFAULT_LAMBDA
) -> tuple[float, float]:
    """Same objective as pipeline.optimize, re-derived here via the public score()."""
    return _select_best(table, train_years, lambda s: score(s, lambda_))


def select_worst_year(table: pd.DataFrame, train_years: Iterable[int]) -> tuple[float, float]:
    return _select_best(table, train_years, lambda s: float(s.min()))


def select_p90_proxy(
    table: pd.DataFrame, train_years: Iterable[int], q: float = 10.0
) -> tuple[float, float]:
    """10th-percentile proxy. With n~5-8 years this is really interpolating between
    the two worst years -- noisy, per docs/design_decisions.md. Report with that caveat."""
    return _select_best(
        table, train_years, lambda s: float(np.percentile(s.to_numpy(), q, method="linear"))
    )


def select_minimax_regret(table: pd.DataFrame, train_years: Iterable[int]) -> tuple[float, float]:
    """Minimize the worst-case regret across train years (Savage's minimax regret)."""
    best_by_year = metrics.best_kwh_by_year(table, train_years)

    def neg_max_regret(series: pd.Series) -> float:
        return float(-(best_by_year.reindex(series.index) - series).max())

    return _select_best(table, train_years, neg_max_regret)
