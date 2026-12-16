import sqlite3

from tests.helpers import get, get_json

# the shape scripts/airport_connecting.sql gives the table; it is not in schema.sql, so the test databases lack it
DDL = """CREATE TABLE airport_connecting_year (origin TEXT NOT NULL, year INTEGER NOT NULL, connecting_pct REAL NOT NULL,
         sample_boardings INTEGER NOT NULL, PRIMARY KEY (origin, year))"""


def with_table(db_path, rows):
    conn = sqlite3.connect(db_path)
    conn.execute(DDL)
    conn.executemany("INSERT INTO airport_connecting_year VALUES (?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()


def connecting(ds, year):
    return {r["origin"]: (r["connecting_pct"], r["sample_boardings"])
            for r in get_json(ds, f"/t100/airport_connecting.json?year={year}&_shape=objects")["rows"]}


def test_one_year_at_a_time_and_nothing_for_all_years(ds, db_path):
    with_table(db_path, [("ATL", 2024, 55.0, 1000), ("ATL", 2025, 56.0, 1000), ("SFO", 2025, 12.0, 400)])
    assert connecting(ds, 2025) == {"ATL": (56.0, 1000), "SFO": (12.0, 400)}
    assert connecting(ds, "all") == connecting(ds, "") == {}
    assert connecting(ds, 2009) == {}


def test_without_the_table_the_query_fails_and_the_page_still_renders(ds):
    assert get(ds, "/t100/airport_connecting.json?year=2025").status_code >= 400
    page = get(ds, "/airports")
    assert page.status_code == 200
    assert 'id="connecting-col"' in page.text and 'id="direct-col" data-sort="direct"' in page.text
    assert 'id="connecting-note" hidden' in page.text
