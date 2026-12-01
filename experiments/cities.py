"""City registry and year splits shared by experiments E2-E5.

Denver uses the already-cached/shipped NSRDB grid point (39.62, -104.61), the
same one the live dashboard bundle (web/public/data/denver_co.json) uses --
not the uncached, ~15km-different coordinate from the original proposal text.
"""

from __future__ import annotations

CITIES = {
    "denver_co": {"name": "Denver, CO", "lat": 39.62, "lon": -104.61},
    "miami_fl": {"name": "Miami, FL", "lat": 25.7617, "lon": -80.1918},
    "phoenix_az": {"name": "Phoenix, AZ", "lat": 33.4484, "lon": -112.0740},
    "seattle_wa": {"name": "Seattle, WA", "lat": 47.6062, "lon": -122.3321},
    "minneapolis_mn": {"name": "Minneapolis, MN", "lat": 44.9778, "lon": -93.2650},
    "atlanta_ga": {"name": "Atlanta, GA", "lat": 33.7490, "lon": -84.3880},
}

ALL_YEARS = tuple(range(2018, 2026))
TRAIN_YEARS = tuple(range(2018, 2023))
HELD_OUT_YEARS = tuple(range(2023, 2026))
