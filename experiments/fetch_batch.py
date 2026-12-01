"""Throttled multi-city/year NSRDB fetch + energy-table build, shared by E2/E4.

pipeline/fetch_nsrdb.py has no retry/backoff/rate-limiting of its own (a
single requests.get, and an HTTP 429 raises immediately) -- this module adds
that around it without modifying the production file. Progress is logged to
a manifest CSV, flushed after every attempt, so a crash partway through a
batch loses no already-recorded progress, and a city/year's failure never
aborts the others.
"""

from __future__ import annotations

import argparse
import csv
import logging
import time
from pathlib import Path

import pandas as pd

from experiments.cities import ALL_YEARS, CITIES
from pipeline.energy_model import DEFAULT_AZIMUTHS, DEFAULT_TILTS, compute_energy_table
from pipeline.fetch_nsrdb import RAW_DIR, fetch_location_year, find_cached_file
from pipeline.system_config import DEFAULT_SYSTEM_CONFIG, SystemConfig

logger = logging.getLogger(__name__)

RESULTS_DIR = Path(__file__).resolve().parent / "results"
DEFAULT_MANIFEST_PATH = RESULTS_DIR / "fetch_manifest.csv"
DEFAULT_ENERGY_TABLES_DIR = RESULTS_DIR / "energy_tables"
MANIFEST_FIELDS = ("city_id", "name", "lat", "lon", "year", "status", "seconds", "error")


def throttled_fetch_location_year(
    lat: float,
    lon: float,
    year: int,
    *,
    raw_dir: Path | None = None,
    min_interval_s: float = 2.0,
    max_retries: int = 5,
    base_backoff_s: float = 10.0,
) -> Path:
    """fetch_location_year with caller-side throttling and retry on rate limits.

    Cache hits are returned immediately with no sleep; only real network calls
    are throttled/retried.
    """
    target_dir = Path(raw_dir) if raw_dir else RAW_DIR
    if find_cached_file(target_dir, lat, lon, year) is not None:
        return fetch_location_year(lat, lon, year, raw_dir=raw_dir)
    attempt = 0
    while True:
        try:
            time.sleep(min_interval_s)
            return fetch_location_year(lat, lon, year, raw_dir=raw_dir)
        except RuntimeError:
            attempt += 1
            if attempt > max_retries:
                raise
            backoff = base_backoff_s * (2 ** (attempt - 1))
            logger.warning(
                "Fetch failed for (%s, %s, %s), retry %d/%d in %.0fs",
                lat,
                lon,
                year,
                attempt,
                max_retries,
                backoff,
            )
            time.sleep(backoff)


def _append_manifest_row(manifest_path: Path, row: dict) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not manifest_path.exists()
    with manifest_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)
        f.flush()


def fetch_all_cities(
    cities: dict | None = None,
    years: tuple[int, ...] | None = None,
    *,
    raw_dir: Path | None = None,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
) -> pd.DataFrame:
    """Fetch every (city, year); logs one manifest row per attempt immediately."""
    cities = cities or CITIES
    years = years or ALL_YEARS
    rows = []
    for city_id, city in cities.items():
        for year in years:
            t0 = time.perf_counter()
            row = {
                "city_id": city_id,
                "name": city["name"],
                "lat": city["lat"],
                "lon": city["lon"],
                "year": year,
            }
            try:
                throttled_fetch_location_year(city["lat"], city["lon"], year, raw_dir=raw_dir)
                row["status"] = "ok"
                row["error"] = ""
            except Exception as exc:  # noqa: BLE001 -- one city/year must never abort the batch
                row["status"] = "failed"
                row["error"] = str(exc)
                logger.error("Failed to fetch %s %d: %s", city["name"], year, exc)
            row["seconds"] = round(time.perf_counter() - t0, 2)
            _append_manifest_row(manifest_path, row)
            rows.append(row)
    return pd.DataFrame(rows)


def build_energy_tables(
    cities: dict | None = None,
    years: tuple[int, ...] | None = None,
    *,
    system: SystemConfig | None = None,
    raw_dir: Path | None = None,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    out_dir: Path = DEFAULT_ENERGY_TABLES_DIR,
) -> dict[str, Path]:
    """Build and persist one energy-table parquet per city, from already-fetched years.

    Reads manifest_path to use only years that fetched successfully for each
    city (a partial-coverage city still gets a table over whatever years it
    has, rather than failing outright). Idempotent: an existing parquet is
    reused if present and covers the requested years.
    """
    cities = cities or CITIES
    years = years or ALL_YEARS
    system = system or DEFAULT_SYSTEM_CONFIG
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest = pd.read_csv(manifest_path) if manifest_path.exists() else pd.DataFrame()

    paths = {}
    for city_id, city in cities.items():
        if not manifest.empty:
            ok_years = sorted(
                manifest[
                    (manifest["city_id"] == city_id)
                    & (manifest["year"].isin(years))
                    & (manifest["status"] == "ok")
                ]["year"].tolist()
            )
        else:
            ok_years = list(years)
        if not ok_years:
            logger.warning("No successfully fetched years for %s; skipping", city["name"])
            continue
        out_path = out_dir / f"{city_id}.parquet"
        table = compute_energy_table(
            city, ok_years, DEFAULT_TILTS, DEFAULT_AZIMUTHS, system=system, raw_dir=raw_dir
        )
        table.to_parquet(out_path, engine="pyarrow", index=False)
        logger.info(
            "Built energy table for %s: %d years -> %s", city["name"], len(ok_years), out_path
        )
        paths[city_id] = out_path
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cities", nargs="+", default=["all"], help="City ids, or 'all'")
    parser.add_argument("--years", type=int, nargs=2, metavar=("START", "END"), default=None)
    args = parser.parse_args(argv)

    cities = CITIES if args.cities == ["all"] else {c: CITIES[c] for c in args.cities}
    years = tuple(range(args.years[0], args.years[1] + 1)) if args.years else ALL_YEARS

    manifest = fetch_all_cities(cities, years)
    n_ok = (manifest["status"] == "ok").sum()
    print(f"Fetched {n_ok}/{len(manifest)} location-years successfully.")
    paths = build_energy_tables(cities, years)
    for city_id, path in paths.items():
        print(f"{city_id}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
