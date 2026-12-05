"""E4: data-version sensitivity.

Repeats E2's selection restricted to years that share a single NSRDB
source_version, and compares against E2's full-training-set result. Reuses
E2's already-built parquet tables -- no refetch.

In this data: train years 2018-2022 mix two source_versions (2018 is 4.0.1;
2019-2022 are 4.0.0), and none of the held-out years (2023-2025) share any
version with the training majority (each of 2023/2024/2025 is its own
version). So a true "version-consistent held-out" robustness comparison
is not possible with current NSRDB coverage -- that absence is itself the
headline finding here. What we *can* and do measure: does dropping the
single off-version training year (2018) change which configuration gets
selected?
"""

from __future__ import annotations

from collections import Counter

import pandas as pd

from experiments import tables
from experiments.cities import CITIES, TRAIN_YEARS
from experiments.e2_robustness import _load_table
from pipeline.optimize import recommend_configuration


def _majority_version_years(table: pd.DataFrame, years: tuple[int, ...]) -> tuple[str, list[int]]:
    sources = table.attrs["weather_sources"]
    versions = {int(y): sources[str(y)]["source_version"] for y in years}
    majority_version, _ = Counter(versions.values()).most_common(1)[0]
    kept_years = sorted(y for y, v in versions.items() if v == majority_version)
    return majority_version, kept_years


def run() -> pd.DataFrame:
    rows = []
    for city_id, city in CITIES.items():
        table = _load_table(city_id)
        full_result = recommend_configuration(
            table, train_years=list(TRAIN_YEARS), lambda_=0.5, latitude=city["lat"]
        )
        majority_version, version_years = _majority_version_years(table, TRAIN_YEARS)
        # recommend_configuration requires held-out years to be strictly later than
        # every training year; restrict the table itself to the version-consistent
        # years so none of the dropped/off-version years are treated as "held out".
        version_only_table = table[table["year"].isin(version_years)]
        version_result = recommend_configuration(
            version_only_table, train_years=version_years, lambda_=0.5, latitude=city["lat"]
        )
        changed = full_result["recommended"] != version_result["recommended"]
        rows.append(
            {
                "city": city["name"],
                "full_train_years": f"{min(TRAIN_YEARS)}-{max(TRAIN_YEARS)}",
                "full_train_tilt": full_result["recommended"]["tilt"],
                "full_train_azimuth": full_result["recommended"]["azimuth"],
                "majority_source_version": majority_version,
                "version_consistent_years": ",".join(str(y) for y in version_years),
                "version_train_tilt": version_result["recommended"]["tilt"],
                "version_train_azimuth": version_result["recommended"]["azimuth"],
                "selection_changed": changed,
            }
        )

    df = pd.DataFrame(rows)
    tables.write_table(df, "e4_data_version_sensitivity")

    n_changed = int(df["selection_changed"].sum())
    print(
        f"\n{n_changed}/{len(df)} cities changed their selected configuration when "
        "restricted to the majority-version training years."
    )
    print(
        "No held-out year (2023-2025) shares a source_version with any training-year "
        "majority in this data, so a version-consistent held-out comparison could not "
        "be computed -- see docstring."
    )
    return df


if __name__ == "__main__":
    run()
