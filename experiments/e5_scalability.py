"""E5: scalability.

Times the full 361-configuration energy model on every already-cached raw
NSRDB CSV (repeating a few times per file for a stable mean, since the first
call pays import/JIT warm-up costs), then extrapolates to a target grid size.
Uses only already-fetched data -- no new NSRDB calls -- so this measures
compute time only, not network fetch time.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd

from experiments import tables
from pipeline.energy_model import DEFAULT_AZIMUTHS, DEFAULT_TILTS, compute_energy_table
from pipeline.fetch_nsrdb import RAW_DIR
from pipeline.preprocess import load_and_clean

RAW_FILENAME_RE = re.compile(r"nsrdb_(?P<lat>-?\d+\.\d+)_(?P<lon>-?\d+\.\d+)_(?P<year>\d{4})\.csv$")
REPEATS_PER_FILE = 3
TARGET_POINTS = 500
TARGET_YEARS = 8


def _cached_raw_files() -> list[tuple[float, float, int, Path]]:
    found = []
    for path in sorted(RAW_DIR.glob("*.csv")):
        match = RAW_FILENAME_RE.match(path.name)
        if match:
            found.append((float(match["lat"]), float(match["lon"]), int(match["year"]), path))
    return found


def time_one_location_year(lat: float, lon: float, year: int, raw_path: Path) -> float:
    weather = load_and_clean(raw_path)
    location = {"name": f"{lat},{lon}", "lat": lat, "lon": lon}
    t0 = time.perf_counter()
    compute_energy_table(
        location, [year], DEFAULT_TILTS, DEFAULT_AZIMUTHS, weather_by_year={year: weather}
    )
    return time.perf_counter() - t0


def run() -> pd.DataFrame:
    files = _cached_raw_files()
    if not files:
        raise RuntimeError("No cached raw NSRDB CSVs found in data/raw/ to time against")

    rows = []
    for lat, lon, year, path in files:
        for _ in range(REPEATS_PER_FILE):
            seconds = time_one_location_year(lat, lon, year, path)
            rows.append({"lat": lat, "lon": lon, "year": year, "seconds": seconds})

    timing = pd.DataFrame(rows)
    mean_s = timing["seconds"].mean()
    median_s = timing["seconds"].median()
    std_s = timing["seconds"].std(ddof=0)

    target_location_years = TARGET_POINTS * TARGET_YEARS
    projected_hours = target_location_years * mean_s / 3600

    summary = pd.DataFrame(
        [
            {
                "measured_location_years": len(files),
                "measured_runs": len(timing),
                "mean_s_per_location_year": round(mean_s, 3),
                "median_s_per_location_year": round(median_s, 3),
                "std_s_per_location_year": round(std_s, 3),
                "target_points": TARGET_POINTS,
                "target_years": TARGET_YEARS,
                "target_location_years": target_location_years,
                "projected_single_core_hours": round(projected_hours, 2),
            }
        ]
    )
    tables.write_table(summary, "e5_scalability")
    print(
        "\nNote: excludes NSRDB network fetch time -- a real nationwide map also needs "
        f"{target_location_years} fetches, which are network-bound and separately "
        "rate-limited (see experiments/results/fetch_manifest.csv for observed fetch latency)."
    )
    return summary


if __name__ == "__main__":
    run()
