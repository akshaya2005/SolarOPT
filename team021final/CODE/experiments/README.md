# Experiments

Evaluation scripts for the proposal's planned experiments E1-E5 (E6 is a
manual user study, not code). These are poster-prep scripts, separate from
the production `pipeline/` package — they never modify `pipeline/optimize.py`'s
contract; alternative objectives (worst-year, P90, minimax-regret) live only
here, since `docs/design_decisions.md` already rejected adding them to the
production optimizer.

Run from the repo root with the project's `.venv` activated. Every script
writes its result table to `experiments/results/<name>.csv` and `.md`, and
also prints it.

| Script | Purpose | Run | Needs |
|---|---|---|---|
| `fetch_batch.py` | Fetch NSRDB data + build energy tables for all 6 cities, 2018-2025 | `python -m experiments.fetch_batch` | `NSRDB_API_KEY`/`NSRDB_EMAIL` in `.env`; ~5s/call, ~5-10 min for a full run |
| `e1_pvwatts_validation.py` | Compare our model's output against the real PVWatts Calculator API for Denver & Miami | `python -m experiments.e1_pvwatts_validation` | `fetch_batch` run first for Denver/Miami; same API key authorizes PVWatts |
| `e2_robustness.py` | Out-of-sample robustness: recommendation vs. both baselines on held-out years (mean/worst-year/regret) | `python -m experiments.e2_robustness` | `fetch_batch` run first |
| `e3_risk_sensitivity.py` | Sweep risk objectives (λ presets, worst-year, P90, minimax-regret) and fixed-azimuth roofs; checks whether the chosen tilt is stable | `python -m experiments.e3_risk_sensitivity` | `fetch_batch` run first |
| `e4_data_version_sensitivity.py` | Re-run E2 restricted to a single NSRDB `source_version`, diff against E2 | `python -m experiments.e4_data_version_sensitivity` | `e2_robustness.py` run first (reuses its parquet, no refetch) |
| `e5_scalability.py` | Time the energy model per location-year on already-cached data, extrapolate to a nationwide grid | `python -m experiments.e5_scalability` | Any cached raw CSVs in `data/raw/` |

`cities.py` defines the 6-city list (Denver, Miami, Phoenix, Seattle,
Minneapolis, Atlanta) and the 2018-2022 train / 2023-2025 held-out split.
`metrics.py` / `objectives.py` are shared library code for E2-E5, not
standalone scripts.
