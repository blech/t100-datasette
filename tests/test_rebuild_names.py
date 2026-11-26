import sqlite3
import sys
from pathlib import Path

import pytest

from build_database import rebuild_derived_tables
from tests.helpers import add_coordinates, add_segments
from tests.test_rollups import add_carriers, flight

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from rebuild_names import NAME_TABLES, rebuild_names, write_update


def names_file(tmp_path, rows):
    path = tmp_path / "names.csv"
    path.write_text("airline_id,name,brand,source,note\n" + "".join(f"{a},{n},{b},curated,\n" for a, n, b in rows))
    return path


def built(db_path):
    add_carriers(db_path, ("19393", "WN", "Southwest Airlines Co."))
    add_segments(db_path, "t100_domestic", [flight(carrier_entity="WN")])
    add_coordinates(db_path, ["ATL", "LAX"])
    conn = sqlite3.connect(db_path)
    rebuild_derived_tables(conn)
    return conn


def test_a_new_name_reaches_every_table_that_copies_it(db_path, tmp_path):
    conn = built(db_path)
    rebuild_names(conn, names_path=names_file(tmp_path, [("19393", "Southwest", "SW")]))
    assert conn.execute("SELECT airline_name, airline_brand, group_name FROM carrier_group").fetchall() == [("Southwest", "SW", "Southwest")]
    for table in ("carrier_group_year", "aircraft_carrier_year", "airport_carrier_dir_year", "family_detail_year"):
        assert {r[0] for r in conn.execute(f"SELECT DISTINCT group_name FROM {table}")} == {"Southwest"}, table
    assert conn.execute("SELECT label FROM search_index WHERE kind = 'airline'").fetchall() == [("Southwest",)]


def test_a_new_group_reaches_every_table_that_keeps_group_ids(db_path, tmp_path):
    conn = built(db_path)
    groups = tmp_path / "groups.csv"
    groups.write_text("airline_id,group_id,group_name,includes,kind,note\n19393,sw,Southwest,,merger,\n")
    rebuild_names(conn, groups_path=groups, names_path=names_file(tmp_path, []))
    for table in ("carrier_group", "carrier_group_year", "aircraft_carrier_year", "airport_carrier_dir_year", "family_detail_year", "carrier_pair_year"):
        assert {r[0] for r in conn.execute(f"SELECT DISTINCT group_id FROM {table}")} == {"sw"}, table


def test_it_refuses_a_database_whose_other_derived_tables_are_out_of_date(db_path, tmp_path):
    conn = built(db_path)
    conn.execute("DROP TABLE pair_distance")
    conn.execute("CREATE TABLE pair_distance (origin, dest)")  # no gc_distance: create_schema would drop it
    with pytest.raises(SystemExit, match="pair_distance"):
        rebuild_names(conn, names_path=names_file(tmp_path, []))
    assert conn.execute("SELECT COUNT(*) FROM carrier_group").fetchone()[0] == 1


def test_the_update_file_holds_the_name_tables_with_their_indexes(db_path, tmp_path):
    conn = built(db_path)
    conn.execute("CREATE INDEX test_cgy_year ON carrier_group_year (year)")
    write_update(conn, tmp_path / "update.db")
    u = sqlite3.connect(tmp_path / "update.db")
    tables = [r[0] for r in u.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    assert tables == sorted(NAME_TABLES)
    assert ("test_cgy_year",) in u.execute("SELECT name FROM sqlite_master WHERE type = 'index'").fetchall()
    for t in NAME_TABLES:
        assert u.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone() == conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone(), t


def test_the_update_file_must_be_new(db_path, tmp_path):
    conn = built(db_path)
    (tmp_path / "update.db").write_text("")
    with pytest.raises(SystemExit, match="exists"):
        write_update(conn, tmp_path / "update.db")
