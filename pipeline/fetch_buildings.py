"""
Download building outlines and heights from OpenStreetMap for the 3D sun view.

For every city in web/src/data/locations.js, this script:
  1. Asks the Overpass API for all buildings within RADIUS_METERS of the city's coordinates
  2. Converts each building's corners from lat/lon to meters from the city center
  3. Figures out each building's height
  4. Saves the result to web/public/data/buildings/<city id>.json

To add a city, add it to locations.js and run this script again.

How to run (from the repo root):
  python -m pipeline.fetch_buildings               # all cities
  python -m pipeline.fetch_buildings phoenix_az    # just one city
"""

import json
import math
import re
import sys
import time
from pathlib import Path

import requests

# ---------- Settings ----------

RADIUS_METERS = 500  # how far around the city center to get buildings
METERS_PER_FLOOR = 3  # used when we only know how many floors a building has
DEFAULT_HEIGHT = 8  # used when we know nothing about the building's height

REPO_ROOT = Path(__file__).parent.parent
LOCATIONS_FILE = REPO_ROOT / "web" / "src" / "data" / "locations.js"
OUTPUT_FOLDER = REPO_ROOT / "web" / "public" / "data" / "buildings"

# Free Overpass servers. If the first one is busy, we try the next one
OVERPASS_SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

# Overpass blocks requests that use Python's default "python-requests" name (error 406),
# so we tell it who we are, like a browser does.
HEADERS = {
    "User-Agent": "SolarOPT student project (github.com/akshaya2005/SolarOPT)",
    "Referer": "https://github.com/akshaya2005/SolarOPT",
    "Accept": "*/*",
}

# Optional: show buildings around a different spot than the weather coordinates.
# For example, Denver's weather point is out near the airport, not downtown
CENTER_OVERRIDES = {
    "denver_co": (39.7392, -104.9903),
}


# ---------- Step 0: read the cities ----------


def read_cities():
    """Find each city's id and coordinates in locations.js."""
    text = LOCATIONS_FILE.read_text()

    # Matches things like:  id: 'phoenix_az', ... coordinates: [33.4484, -112.0740]
    pattern = r"id: '(\w+)'.*?coordinates: \[([-\d.]+), ([-\d.]+)\]"
    matches = re.findall(pattern, text, re.DOTALL)

    cities = []
    for city_id, lat, lon in matches:
        cities.append({"id": city_id, "lat": float(lat), "lon": float(lon)})
    return cities


# ---------- Step 1: download buildings ----------


def download_buildings(lat, lon):
    """Ask Overpass for every building within RADIUS_METERS of (lat, lon)."""
    query = f"""
        [out:json][timeout:90];
        way["building"](around:{RADIUS_METERS},{lat},{lon});
        out geom;
    """

    for server in OVERPASS_SERVERS:
        print(f"  Asking {server} ...")
        try:
            response = requests.post(server, data={"data": query}, headers=HEADERS, timeout=120)
            if response.status_code == 200:
                return response.json()["elements"]
            print(f"  Got error {response.status_code}, trying the next server")
        except requests.exceptions.RequestException as error:
            print(f"  Couldn't connect ({error}), trying the next server")
        time.sleep(10)  # wait a bit so we don't get error 429 (too many requests)

    raise RuntimeError("Every Overpass server failed. Try again in a few minutes.")


# ---------- Step 2: lat/lon -> meters ----------


def to_meters(lat, lon, center_lat, center_lon):
    """
    Convert a lat/lon point to meters away from the city center.
      x = meters east  (west is negative)
      z = meters south (north is negative, to match the compass in SunView3D)
    """
    meters_per_degree_lat = 111_320
    meters_per_degree_lon = 111_320 * math.cos(math.radians(center_lat))

    x = (lon - center_lon) * meters_per_degree_lon
    z = -(lat - center_lat) * meters_per_degree_lat
    return [round(x, 2), round(z, 2)]


# ---------- Step 3: building height ----------


def read_number(text):
    """Pull the number out of tags like '25', '25 m', or '82 ft'. Returns meters or None."""
    if not text:
        return None

    match = re.search(r"\d+(\.\d+)?", text)
    if not match:
        return None

    number = float(match.group())
    if "ft" in text or "'" in text:
        number = number * 0.3048  # feet to meters
    return number


def get_height(tags):
    """Use the height tag if there is one, otherwise floors x 3 m, otherwise a default."""
    height = read_number(tags.get("height"))
    if height:
        return height, "height"

    floors = read_number(tags.get("building:levels"))
    if floors:
        return floors * METERS_PER_FLOOR, "floors"

    return DEFAULT_HEIGHT, "default"


# ---------- Put it together ----------


def process_city(city_id, lat, lon):
    print(f"\n{city_id}: getting buildings within {RADIUS_METERS} m of ({lat}, {lon})")
    elements = download_buildings(lat, lon)

    buildings = []
    for element in elements:
        corners = element.get("geometry", [])

        # OSM repeats the first corner at the end to close the shape. We don't need it
        corners = corners[:-1]
        if len(corners) < 3:
            continue  # not a real shape

        height, height_source = get_height(element.get("tags", {}))
        buildings.append(
            {
                "height": round(height, 1),
                "height_source": height_source,
                "footprint": [to_meters(c["lat"], c["lon"], lat, lon) for c in corners],
            }
        )

    result = {
        "city": city_id,
        "center": [lat, lon],
        "radius": RADIUS_METERS,
        "units": "meters. x = east, z = south (north is -z)",
        "attribution": "© OpenStreetMap contributors",
        "buildings": buildings,
    }

    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    output_file = OUTPUT_FOLDER / f"{city_id}.json"
    output_file.write_text(json.dumps(result))

    guessed = sum(1 for b in buildings if b["height_source"] == "default")
    print(f"  Saved {len(buildings)} buildings to {output_file.name} ({guessed} heights guessed)")


def main():
    cities = read_cities()

    # If a city id was given (python -m pipeline.fetch_buildings phoenix_az), only do that one
    if len(sys.argv) > 1:
        cities = [c for c in cities if c["id"] == sys.argv[1]]
        if not cities:
            print(f"No city called '{sys.argv[1]}' in locations.js")
            return

    for city in cities:
        lat, lon = CENTER_OVERRIDES.get(city["id"], (city["lat"], city["lon"]))
        try:
            process_city(city["id"], lat, lon)
        except RuntimeError as error:
            print(f"  Skipping {city['id']}: {error}")  # keep going with the other cities
        time.sleep(5)


if __name__ == "__main__":
    main()
