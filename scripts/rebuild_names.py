"""Rebuild the tables an airline name or group edit changes, and optionally copy them into an update file.

    uv run python scripts/rebuild_names.py DB [--update-file UPDATE.db]

Run it after editing data/carrier_names.csv or data/carrier_groups.csv, in place of the full
build_database.rebuild_derived_tables. It rebuilds carrier_group, then every table that copies a
group's id or name from it (carrier_group_year, aircraft_carrier_year, airport_carrier_dir_year,
family_detail_year, carrier_pair_year), then search_index, which reads carrier_group_year.

With --update-file, those tables and their indexes are written to a new SQLite file, for
scripts/apply_derived_tables.py to put in place in another copy of the database (the Fly volume).

It refuses a database whose other derived tables are out of date (create_schema would drop them
and leave them empty): run rebuild_derived_tables on that one.
"""
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_database as b

NAME_TABLES = ["carrier_group", "carrier_group_year", "aircraft_carrier_year", "airport_carrier_dir_year", "family_detail_year", "carrier_pair_year", "search_index"]


def _outdated(conn):
    """The derived tables create_schema would drop for a missing column, as drop_outdated_derived_tables decides."""
    found = set()
    for table, column in b._ADDED_COLUMNS:
        columns = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        if columns and column not in columns:
            found.add(table)
    return found


def rebuild_names(conn, groups_path=None, names_path=None):
    others = sorted(_outdated(conn) - set(NAME_TABLES))
    if others:
        raise SystemExit(f"out of date and not rebuilt here: {', '.join(others)}; run build_database.rebuild_derived_tables instead")
    steps = [
        ("carrier_group", lambda: b.rebuild_carrier_groups(conn, groups_path=groups_path, names_path=names_path)),
        ("carrier_group_year", lambda: b.rebuild_carrier_group_year(conn)),
        ("aircraft_carrier_year", lambda: b.rebuild_aircraft_carrier_year(conn)),
        ("airport_carrier_dir_year", lambda: b.rebuild_airport_carrier_dir_year(conn)),
        ("family_detail_year", lambda: b.rebuild_family_detail_year(conn)),
        ("carrier_pair_year", lambda: b.rebuild_carrier_pair_year(conn)),
        ("search_index", lambda: b.rebuild_search_index(conn)),
    ]
    counts = {}
    for table, step in steps:
        start = time.monotonic()
        counts[table] = step()
        print(f"{table}: {counts[table]} rows ({time.monotonic() - start:.0f}s)", flush=True)
    return counts


def write_update(conn, out_path):
    out_path = Path(out_path)
    if out_path.exists():
        raise SystemExit(f"{out_path} exists: give a new file")
    source = conn.execute("PRAGMA database_list").fetchone()[2]
    out = sqlite3.connect(out_path, isolation_level=None)
    out.execute("ATTACH ? AS s", (source,))
    out.execute("BEGIN")
    for t in NAME_TABLES:
        table_sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone()[0]
        index_sqls = [r[0] for r in conn.execute("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql IS NOT NULL", (t,))]
        out.execute(table_sql)
        out.execute(f'INSERT INTO main."{t}" SELECT * FROM s."{t}"')
        for index_sql in index_sqls:
            out.execute(index_sql)
    out.execute("COMMIT")
    out.execute("DETACH s")
    out.execute("VACUUM")
    out.close()
    print(f"wrote {out_path}")


if __name__ == "__main__":
    args = sys.argv[1:]
    update = None
    if "--update-file" in args:
        i = args.index("--update-file")
        update = args[i + 1] if i + 1 < len(args) else sys.exit(__doc__)
        del args[i:i + 2]
    if len(args) != 1 or not Path(args[0]).exists():
        sys.exit(__doc__)
    conn = sqlite3.connect(args[0])
    rebuild_names(conn)
    if update:
        write_update(conn, update)
