"""E2: out-of-sample robustness.

For each of the 6 cities, select a configuration using 2018-2022 (train) and
evaluate the recommendation and both baselines on 2023-2025 (held out, never
used for selection): mean kWh, worst-year kWh, and mean regret. Success:
the recommended configuration has lower mean regret than both baselines.
"""

from __future__ import annotations

import pandas as pd

from experiments import metrics, tables
from experiments.cities import CITIES, HELD_OUT_YEARS, TRAIN_YEARS
from experiments.fetch_batch import DEFAULT_ENERGY_TABLES_DIR, build_energy_tables
from pipeline.optimize import recommend_configuration


def _load_table(city_id: str) -> pd.DataFrame:
    path = DEFAULT_ENERGY_TABLES_DIR / f"{city_id}.parquet"
    if not path.exists():
        build_energy_tables({city_id: CITIES[city_id]})
    return pd.read_parquet(path)


def run() -> pd.DataFrame:
    rows = []
    comparisons = []
    for city_id, city in CITIES.items():
        table = _load_table(city_id)
        result = recommend_configuration(
            table, train_years=list(TRAIN_YEARS), lambda_=0.5, latitude=city["lat"]
        )
        configs = {"recommended": result["recommended"]}
        if result["baselines"]["lat_tilt"] is not None:
            configs["lat_tilt"] = result["baselines"]["lat_tilt"]
        configs["tmy_best"] = result["baselines"]["tmy_best"]

        regrets = {}
        for config_type, cfg in configs.items():
            summary = metrics.summarize_config(table, cfg["tilt"], cfg["azimuth"], HELD_OUT_YEARS)
            regrets[config_type] = summary["mean_regret"]
            rows.append(
                {
                    "city": city["name"],
                    "config_type": config_type,
                    "tilt": cfg["tilt"],
                    "azimuth": cfg["azimuth"],
                    "mean_kwh": round(summary["mean_kwh"], 2),
                    "worst_year_kwh": round(summary["worst_year_kwh"], 2),
                    "mean_regret": round(summary["mean_regret"], 2),
                    "n_held_out_years": summary["n_years"],
                }
            )
        for other in ("lat_tilt", "tmy_best"):
            if other not in regrets:
                continue
            same_config = (configs["recommended"]["tilt"], configs["recommended"]["azimuth"]) == (
                configs[other]["tilt"],
                configs[other]["azimuth"],
            )
            verdict = (
                "tie (same config)"
                if same_config
                else ("beats" if regrets["recommended"] < regrets[other] else "loses to")
            )
            comparisons.append((city["name"], other, verdict))

    df = pd.DataFrame(rows)
    tables.write_table(df, "e2_robustness")

    print("\nRecommended vs. each baseline on held-out mean regret:")
    for city_name, baseline, verdict in comparisons:
        print(f"  {city_name} vs {baseline}: {verdict}")
    n_at_least_as_good = sum(1 for _, _, v in comparisons if v != "loses to")
    print(
        f"{n_at_least_as_good}/{len(comparisons)} comparisons: "
        "recommended beats or ties the baseline"
    )
    return df


if __name__ == "__main__":
    run()
