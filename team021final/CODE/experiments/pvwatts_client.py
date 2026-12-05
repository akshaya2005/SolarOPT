"""Minimal client for the real NREL PVWatts Calculator API (E1 only).

Not to be confused with pipeline/energy_model.py's use of pvlib's internal
PVWatts *model* functions (pvwatts_dc / inverter.pvwatts) -- those run our own
physical simulation locally. This module calls the actual hosted PVWatts
Calculator service, as an independent point of comparison.

Confirmed working (smoke-tested live): the NSRDB_API_KEY already in .env
authorizes PVWatts v8 calls, and https://developer.nlr.gov/api/pvwatts/v8.json
is the real, reachable endpoint for this NREL developer account (NOT a typo
for developer.nrel.gov, which does not resolve in this environment).
"""

from __future__ import annotations

import requests

from pipeline.fetch_nsrdb import load_credentials
from pipeline.system_config import SystemConfig

PVWATTS_URL = "https://developer.nlr.gov/api/pvwatts/v8.json"
DEFAULT_TIMEOUT = 60

# Fixed, open-rack mounting (array_type=0) -- matches SystemConfig's
# temperature_model="open_rack_glass_polymer". array_type=1 is roof-mounted.
ARRAY_TYPE_OPEN_RACK = 0
MODULE_TYPE_STANDARD = 0


def system_config_to_pvwatts_params(
    system: SystemConfig,
    lat: float,
    lon: float,
    tilt: float,
    azimuth: float,
    dataset: str = "nsrdb",
) -> dict:
    """Map our SystemConfig + a configuration onto PVWatts v8 query params.

    module_type has no SystemConfig equivalent (PVWatts bakes in its own
    temperature-coefficient-by-module-type, which won't exactly equal our
    gamma_pdc) -- using the standard module is a documented approximation,
    not a hidden one.
    """
    return {
        "lat": lat,
        "lon": lon,
        "system_capacity": system.capacity_kw,
        "module_type": MODULE_TYPE_STANDARD,
        "losses": system.losses_percent,
        "array_type": ARRAY_TYPE_OPEN_RACK,
        "dc_ac_ratio": system.dc_ac_ratio,
        "inv_eff": system.inverter_efficiency * 100,
        "tilt": tilt,
        "azimuth": azimuth,
        "dataset": dataset,
        "format": "json",
    }


def fetch_pvwatts_output(
    lat: float,
    lon: float,
    tilt: float,
    azimuth: float,
    system: SystemConfig,
    *,
    api_key: str | None = None,
    dataset: str = "nsrdb",
    timeout: int = DEFAULT_TIMEOUT,
) -> dict:
    """One PVWatts v8 call. Returns AC output already on a kWh/kWp basis when
    system.capacity_kw == 1.0 (our default); divide by capacity_kw otherwise."""
    if api_key is None:
        api_key, _ = load_credentials()
    params = system_config_to_pvwatts_params(system, lat, lon, tilt, azimuth, dataset)
    params["api_key"] = api_key
    response = requests.get(PVWATTS_URL, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise RuntimeError(f"PVWatts API returned errors: {payload['errors']}")
    outputs = payload["outputs"]
    return {
        "ac_annual_kwh": float(outputs["ac_annual"]),
        "ac_monthly_kwh": [float(v) for v in outputs["ac_monthly"]],
        "capacity_factor": float(outputs.get("capacity_factor", float("nan"))),
        "raw_response": payload,
    }
