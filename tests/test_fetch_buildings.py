import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import fetch_buildings  # noqa: E402

PHOENIX = (33.4484, -112.0740)


def test_reads_cities_from_locations_js():
    cities = fetch_buildings.read_cities()
    ids = [c["id"] for c in cities]
    assert "phoenix_az" in ids
    assert "miami_fl" in ids
    assert "denver_co" in ids

    phoenix = cities[ids.index("phoenix_az")]
    assert phoenix["lat"] == 33.4484
    assert phoenix["lon"] == -112.0740


def test_north_is_negative_z_and_east_is_positive_x():
    lat, lon = PHOENIX
    x, z = fetch_buildings.to_meters(lat + 0.001, lon, lat, lon)  # a bit north
    assert x == 0
    assert z == pytest.approx(-111, abs=1)

    x, z = fetch_buildings.to_meters(lat, lon + 0.001, lat, lon)  # a bit east
    assert x == pytest.approx(93, abs=1)
    assert z == 0


def test_read_number():
    assert fetch_buildings.read_number("25") == 25
    assert fetch_buildings.read_number("25 m") == 25
    assert fetch_buildings.read_number("12.5") == 12.5
    assert fetch_buildings.read_number("100 ft") == pytest.approx(30.48)
    assert fetch_buildings.read_number("tall") is None
    assert fetch_buildings.read_number(None) is None


def test_get_height():
    assert fetch_buildings.get_height({"height": "40", "building:levels": "3"}) == (40, "height")
    assert fetch_buildings.get_height({"building:levels": "4"}) == (12, "floors")
    assert fetch_buildings.get_height({}) == (8, "default")


def test_process_city_saves_buildings(tmp_path, monkeypatch):
    lat, lon = PHOENIX
    corner = lambda dlat, dlon: {"lat": lat + dlat, "lon": lon + dlon}  # noqa: E731
    square = [corner(0.002, 0), corner(0.002, 0.001), corner(0.003, 0.001), corner(0.003, 0)]
    fake_elements = [
        {"geometry": square + [square[0]], "tags": {"building": "yes", "height": "30"}},
        {"geometry": [corner(0, 0)], "tags": {}},  # broken shape, should be skipped
    ]

    monkeypatch.setattr(fetch_buildings, "download_buildings", lambda lat, lon: fake_elements)
    monkeypatch.setattr(fetch_buildings, "OUTPUT_FOLDER", tmp_path)

    fetch_buildings.process_city("phoenix_az", lat, lon)

    saved = json.loads((tmp_path / "phoenix_az.json").read_text())
    assert len(saved["buildings"]) == 1
    building = saved["buildings"][0]
    assert building["height"] == 30
    assert len(building["footprint"]) == 4  # repeated closing corner removed
    assert all(z < 0 for x, z in building["footprint"])  # the building is north of center
