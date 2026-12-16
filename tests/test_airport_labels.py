"""airport_labels: what the pages' hover text needs, without the coordinates and without the airports the data never mentions."""
import re
from pathlib import Path

import pytest
import yaml

from tests.helpers import ROOT, _insert, add_airports, add_overrides, get_json, make_datasette

FIELDS = ("code", "name", "icao", "place")


@pytest.fixture
def ds(db_path):
    add_airports(db_path, [dict(iata_code="ATL", name="Atlanta Intl", city="Atlanta", country="United States", latitude=33.6, longitude=-84.4, icao_code="KATL"),
                           dict(iata_code="LHR", name="Heathrow", city="London", country="United Kingdom", latitude=51.5, longitude=-0.5, icao_code="EGLL"),
                           dict(iata_code="ZZQ", name="Never Flown", city="Nowhere", country="Nowhere", latitude=1.0, longitude=1.0, icao_code="ZZZQ")])
    add_overrides(db_path, [dict(code="OLD", name="Old Field", city="Oldtown", country="United States", latitude=40.0, longitude=-90.0)])
    _insert(db_path, "airport_names", [dict(code="ATL", name="Atlanta, GA"), dict(code="LHR", name="London, United Kingdom"), dict(code="OLD", name="Oldtown, IL")])
    return make_datasette(db_path)


def rows(ds, query):
    return get_json(ds, f"/t100/{query}.json?_shape=objects")["rows"]


def test_the_labels_are_the_airports_querys_for_the_airports_in_the_data(ds):
    full = {r["code"]: {k: r[k] for k in FIELDS} for r in rows(ds, "airports")}
    assert "ZZQ" in full
    assert rows(ds, "airport_labels") == [full[c] for c in ("ATL", "LHR", "OLD")]


def test_the_european_labels_have_the_same_fields():
    queries = yaml.safe_load((ROOT / "datasette.yml").read_text())["databases"]["t_avia"]["queries"]
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE airport_info (icao, code, name, city, country, latitude, longitude, is_us, reporting, placeholder)")
    conn.executemany("INSERT INTO airport_info VALUES (?, ?, ?, ?, ?, 0, 0, 0, 1, ?)",
                     [("EGLL", "LHR", "Heathrow", "London", "United Kingdom", 0), ("LFPG", "CDG", "Charles de Gaulle", None, "France", 0), ("ZZZZ", "ZZZ", "Other", None, None, 1)])
    get = lambda name: [dict(r) for r in conn.execute(queries[name]["sql"])]
    assert get("airport_labels") == [{k: r[k] for k in FIELDS} for r in get("airports")]


# the maps place airports, so they need coordinates; everything else only names them
MAPS = {"globe/main.js", "charts/airlineglobe.js", "charts/airportsglobe.js", "home/main.js"}


def test_only_the_maps_load_the_full_airports_query():
    static = ROOT / "static"
    loading = {str(p.relative_to(static)) for p in static.rglob("*.js")
               if not {"dist", "vendor", "test"} & set(p.relative_to(static).parts) and re.search(r"queryUrl\('airports'", p.read_text())}
    assert loading == MAPS
