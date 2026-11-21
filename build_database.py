"""Build helpers for the T-100 database: schema, indexes, view, coordinate overrides."""
import collections
import csv
import math
import re
import sqlite3
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"

# (name, SQLite type). Same positions as the BTS pipe-delimited files; the raw
# files have one extra, empty trailing field (see FIELDS_PER_ROW).
SEGMENT_COLUMNS = [
    ("year", "INTEGER"),
    ("month", "INTEGER"),
    ("origin", "TEXT"),
    ("origin_city_market_id", "TEXT"),
    ("origin_wac", "INTEGER"),
    ("origin_city_name", "TEXT"),
    ("dest", "TEXT"),
    ("dest_city_market_id", "TEXT"),
    ("dest_wac", "INTEGER"),
    ("dest_city_name", "TEXT"),
    ("carrier", "TEXT REFERENCES [carriers]([carrier])"),
    ("carrier_entity", "TEXT REFERENCES [carriers]([unique_carrier_entity])"),
    ("carrier_group", "TEXT"),
    ("distance", "INTEGER"),
    ("class", "TEXT"),
    ("aircraft_group", "TEXT"),
    ("aircraft_type", "TEXT REFERENCES [aircraft_types]([ac_typeid])"),
    ("aircraft_config", "TEXT"),
    ("departures_performed", "INTEGER"),
    ("departures_scheduled", "INTEGER"),
    ("payload", "INTEGER"),
    ("seats", "INTEGER"),
    ("passengers", "INTEGER"),
    ("freight", "INTEGER"),
    ("mail", "INTEGER"),
    ("ramp_to_ramp", "INTEGER"),
    ("air_time", "INTEGER"),
    ("wac", "INTEGER"),
]
FIELDS_PER_ROW = len(SEGMENT_COLUMNS) + 1  # trailing '|' adds one empty field
SEGMENT_TABLES = ("t100_international", "t100_domestic")

_INDEXES = [
    ("pk_nonunique", "year, month, origin, dest, carrier_entity, aircraft_type, class"),
    ("origin_date_dest", "origin, year, month, dest"),
    ("origin_dest_year", "origin, dest, year"),
]
_LOOKUP_INDEXES = [
    ("idx_carriers_carrier_entity", "carriers", "carrier_entity"),
    ("idx_aircraft_types_ac_typeid", "aircraft_types", "ac_typeid"),
    ("idx_openflights_airports_iata", "openflights_airports", "iata_code"),
    # an airport's routes either way, and a city market's airports: the destinations matrices and city pages read these live
    ("idx_route_year_totals_origin", "route_year_totals", "origin, dest"),
    ("idx_route_year_totals_dest", "route_year_totals", "dest, origin"),
    ("idx_airport_market_market", "airport_market", "market_id"),
]

# the routes matrix's tables, also built in t_avia.db by build_t_avia.py (from its pair_year), so kept apart
# the header search's table, here and in t_avia.db (build_t_avia.write_search), which /-/search.json reads both of
SEARCH_INDEX_SCHEMA = """-- One row per airport, airline, aircraft family and aircraft the header search can open: its page (href), what to show (label, hint), the lowercase words it is found by (terms), its exact code if it has one and its size (rank), by rebuild_search_index()
CREATE TABLE IF NOT EXISTS "search_index" (
   [kind] TEXT, [href] TEXT, [label] TEXT, [hint] TEXT, [terms] TEXT, [code] TEXT, [rank] INTEGER,
   PRIMARY KEY ([kind], [href])
) WITHOUT ROWID;
"""

TOP_ROUTE_SCHEMA = """
-- The airport pairs (a before b, both directions) the routes matrix can list, by year, by rebuild_top_route_year(): any pair in
-- the top TOP_ROUTES for its service and distance band by some measure, in some year or over all years, with its best rank by
-- any measure that year (year_rank) and over all years (overall_rank)
CREATE TABLE IF NOT EXISTS "top_route_year" (
   [a] TEXT, [b] TEXT, [year] INTEGER, [service] TEXT, [distance] INTEGER, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER, [year_rank] INTEGER, [overall_rank] INTEGER,
   PRIMARY KEY ([a], [b], [year])
) WITHOUT ROWID;
-- Every airport pair's totals by year, service and distance band, for the routes matrix's shares of a year, by rebuild_top_route_year()
CREATE TABLE IF NOT EXISTS "route_band_year" (
   [year] INTEGER, [service] TEXT, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [service], [band])
) WITHOUT ROWID;
"""

_LOOKUP_TABLES = """
CREATE TABLE IF NOT EXISTS "carriers" (
   [airline_id] TEXT, [carrier] TEXT, [carrier_entity] TEXT, [name] TEXT,
   [unique_carrier] TEXT, [unique_carrier_entity] TEXT, [unique_carrier_name] TEXT,
   [wac] TEXT, [carrier_group] TEXT, [carrier_group_new] TEXT, [region] TEXT,
   [start_date_source] TEXT, [thru_date_source] TEXT
);
CREATE TABLE IF NOT EXISTS "aircraft_types" (
   [ac_typeid] TEXT, [ac_group] TEXT, [ssd_name] TEXT, [manufacturer] TEXT,
   [name] TEXT, [short_name] TEXT, [begin_date] TEXT,
   [maker] TEXT, [kind] TEXT
);
CREATE TABLE IF NOT EXISTS "openflights_airports" (
   "id" INTEGER, "name" TEXT, "city" TEXT, "country" TEXT, "iata_code" TEXT,
   "icao_code" TEXT, "latitude" REAL, "longitude" REAL, "altitude" REAL,
   "timezone" TEXT, "dst" TEXT, "tz" TEXT, "type" TEXT, "source" TEXT
);
CREATE TABLE IF NOT EXISTS "airport_overrides" (
   [code] TEXT PRIMARY KEY, [name] TEXT, [city] TEXT, [country] TEXT,
   [latitude] REAL, [longitude] REAL
);
-- Aircraft type -> family/subfamily/class, from data/aircraft_families.csv rules by rebuild_aircraft_family()
CREATE TABLE IF NOT EXISTS "aircraft_family" (
   [aircraft_type] TEXT PRIMARY KEY, [name] TEXT, [family] TEXT, [subfamily] TEXT, [aircraft_class] TEXT, [fallback] INTEGER
) WITHOUT ROWID;
-- Yearly totals per aircraft family (service_class is the BTS class: F/L passenger, G/P cargo), by rebuild_family_year()
CREATE TABLE IF NOT EXISTS "family_year" (
   [year] INTEGER, [family] TEXT, [aircraft_class] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [family], [domestic], [service_class])
) WITHOUT ROWID;
-- Yearly totals per aircraft type (service_class is the BTS class: F/L passenger, G/P cargo), by rebuild_type_year()
CREATE TABLE IF NOT EXISTS "type_year" (
   [year] INTEGER, [aircraft_type] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [aircraft_type], [domestic], [service_class])
) WITHOUT ROWID;
-- Merger-aware carrier groups (data/carrier_groups.csv; unlisted airlines are their own group) with the names people know airlines by (data/carrier_names.csv), by rebuild_carrier_groups()
CREATE TABLE IF NOT EXISTS "carrier_group" (
   [airline_id] TEXT PRIMARY KEY, [group_id] TEXT, [group_name] TEXT, [airline_name] TEXT, [airline_brand] TEXT, [group_includes] TEXT, [group_kind] TEXT
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS "carrier_group_year" (
   [year] INTEGER, [group_id] TEXT, [group_name] TEXT, [airline_id] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [group_id], [airline_id], [domestic], [service_class])
) WITHOUT ROWID;
-- Yearly totals per airport, departing (deps, *_out: segments with the airport as origin) and arriving (arrs, *_in: as dest), so a page can count either direction or both; every airport on either end has a row, by rebuild_airport_dir_year()
CREATE TABLE IF NOT EXISTS "airport_dir_year" (
   [year] INTEGER, [airport] TEXT, [city_name] TEXT, [wac] INTEGER,
   [deps] INTEGER, [arrs] INTEGER, [seats_out] INTEGER, [seats_in] INTEGER, [passengers_out] INTEGER, [passengers_in] INTEGER,
   [freight_out] INTEGER, [freight_in] INTEGER,
   PRIMARY KEY ([year], [airport])
) WITHOUT ROWID;
-- airport_dir_year split by airline group, BTS file (domestic) and service class, by rebuild_airport_carrier_dir_year()
CREATE TABLE IF NOT EXISTS "airport_carrier_dir_year" (
   [year] INTEGER, [airport] TEXT, [wac] INTEGER, [group_id] TEXT, [group_name] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [arrs] INTEGER, [seats_out] INTEGER, [seats_in] INTEGER, [passengers_out] INTEGER, [passengers_in] INTEGER,
   [freight_out] INTEGER, [freight_in] INTEGER,
   PRIMARY KEY ([year], [airport], [group_id], [domestic], [service_class])
) WITHOUT ROWID;
-- Yearly totals per airline group, member airline and airport pair in the direction flown (origin -> dest, never reordered), by rebuild_carrier_pair_year()
CREATE TABLE IF NOT EXISTS "carrier_pair_year" (
   [group_id] TEXT, [airline_id] TEXT, [year] INTEGER, [origin] TEXT, [dest] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER, [first_month] INTEGER, [last_month] INTEGER,
   [domestic_deps] INTEGER,
   PRIMARY KEY ([group_id], [airline_id], [year], [origin], [dest])
) WITHOUT ROWID;
-- Yearly totals per aircraft family by subfamily and airline group (for a family's own page), by rebuild_family_detail_year()
CREATE TABLE IF NOT EXISTS "family_detail_year" (
   [family] TEXT, [year] INTEGER, [subfamily] TEXT, [group_id] TEXT, [group_name] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([family], [year], [subfamily], [group_id], [domestic], [service_class])
) WITHOUT ROWID;
-- Yearly totals per aircraft (aircraft_types.ac_typeid), airline group and member airline (for an aircraft's own page and an airline's aircraft), by rebuild_aircraft_carrier_year()
CREATE TABLE IF NOT EXISTS "aircraft_carrier_year" (
   [aircraft] TEXT, [year] INTEGER, [group_id] TEXT, [airline_id] TEXT, [group_name] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([aircraft], [year], [group_id], [airline_id], [domestic], [service_class])
) WITHOUT ROWID;
-- Totals by BTS aircraft_group (6 twin jet, 7 tri-jet, 8 quad-jet...) and distance band (lower bound, miles), by rebuild_aircraft_group_band_year()
CREATE TABLE IF NOT EXISTS "aircraft_group_band_year" (
   [year] INTEGER, [aircraft_group] TEXT, [distance_band] INTEGER, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [aircraft_group], [distance_band], [domestic], [service_class])
) WITHOUT ROWID;
-- Yearly totals per airport pair in one direction, with the departures in the domestic table, by rebuild_route_year_totals()
CREATE TABLE IF NOT EXISTS "route_year_totals" (
   [year] INTEGER, [origin] TEXT, [dest] TEXT, [deps] INTEGER, [domestic_deps] INTEGER,
   [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [origin], [dest])
) WITHOUT ROWID;
-- Each airport pair's distance in miles (a before b, both directions), as BTS gives it in the last year flown, and the
-- great-circle distance between the airports' coordinates (gc_distance, empty when either has none), by rebuild_pair_distance()
CREATE TABLE IF NOT EXISTS "pair_distance" (
   [a] TEXT, [b] TEXT, [distance] INTEGER, [gc_distance] INTEGER,
   PRIMARY KEY ([a], [b])
) WITHOUT ROWID;
""" + TOP_ROUTE_SCHEMA + """-- Each BTS city market's name ("San Francisco, CA" for SFO, OAK and SJC's): its busiest airport's city in its latest year; an
-- airport with no market is a market of its own, "solo:" and its code. By rebuild_top_market_year()
CREATE TABLE IF NOT EXISTS "market_name" (
   [market_id] TEXT PRIMARY KEY, [name] TEXT
) WITHOUT ROWID;
-- The city market pairs (ma before mb, both directions) the routes matrix can list grouped by city, by year, as top_route_year
-- keeps airport pairs, by rebuild_top_market_year(); a pair's distance is its airport pairs' distances weighted by passengers
CREATE TABLE IF NOT EXISTS "top_market_year" (
   [ma] TEXT, [mb] TEXT, [year] INTEGER, [service] TEXT, [distance] INTEGER, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER, [year_rank] INTEGER, [overall_rank] INTEGER,
   PRIMARY KEY ([ma], [mb], [year])
) WITHOUT ROWID;
-- Every market pair's totals by year, service and its distance band, for the shares of a year, by rebuild_top_market_year()
CREATE TABLE IF NOT EXISTS "market_band_year" (
   [year] INTEGER, [service] TEXT, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [service], [band])
) WITHOUT ROWID;
-- BTS's own name for each airport code ("Raleigh/Durham, NC"), derived by rebuild_airport_names()
CREATE TABLE IF NOT EXISTS "airport_names" (
   [code] TEXT PRIMARY KEY, [name] TEXT
) WITHOUT ROWID;
-- BTS's city market for each airport code (JFK, LGA and EWR are all 31703, New York), derived by rebuild_airport_market()
CREATE TABLE IF NOT EXISTS "airport_market" (
   [code] TEXT PRIMARY KEY, [market_id] TEXT
) WITHOUT ROWID;
""" + SEARCH_INDEX_SCHEMA


def _segment_ddl(table):
    cols = ",\n".join(f"   [{n}] {t}" for n, t in SEGMENT_COLUMNS)
    return f'CREATE TABLE IF NOT EXISTS "{table}" (\n{cols}\n)'


def _view_sql():
    cols = ", ".join(n for n, _ in SEGMENT_COLUMNS)
    return (
        f"CREATE VIEW IF NOT EXISTS t100 AS "
        f"SELECT 0 AS domestic, {cols} FROM t100_international "
        f"UNION ALL SELECT 1, {cols} FROM t100_domestic"
    )


# derived tables that gained a column: an older copy is dropped (it is only ever rebuilt data) so the rebuild recreates it
_ADDED_COLUMNS = [("carrier_group", "airline_name"), ("carrier_group", "airline_brand"), ("carrier_group", "group_includes"), ("carrier_group", "group_kind"), ("carrier_group_year", "airline_id"), ("aircraft_carrier_year", "airline_id"),
                  ("top_route_year", "year_rank"), ("pair_distance", "gc_distance")]


def drop_outdated_derived_tables(conn: sqlite3.Connection) -> list:
    dropped = []
    for table, column in _ADDED_COLUMNS:
        columns = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        if columns and column not in columns:
            conn.execute(f'DROP TABLE "{table}"')
            dropped.append(table)
    conn.commit()
    return dropped


def create_schema(conn: sqlite3.Connection) -> None:
    drop_outdated_derived_tables(conn)
    conn.executescript(_LOOKUP_TABLES)
    for table in SEGMENT_TABLES:
        conn.execute(_segment_ddl(table))
    conn.execute(_view_sql())
    conn.commit()


def create_indexes(conn: sqlite3.Connection) -> None:
    for table in SEGMENT_TABLES:
        for suffix, cols in _INDEXES:
            conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_{suffix} ON {table} ({cols})")
    for name, table, col in _LOOKUP_INDEXES:
        conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({col})")
    conn.commit()


def rebuild_airport_market(conn: sqlite3.Connection) -> int:
    """Recompute airport_market: the newest BTS city market for each airport code, as airport_names chooses a name
    (the latest year, then the market most rows give it), from both ends of every segment."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM airport_market")
        conn.execute(
            """
            INSERT INTO airport_market (code, market_id)
            SELECT code, market_id FROM (
              SELECT code, market_id, ROW_NUMBER() OVER (PARTITION BY code ORDER BY year DESC, uses DESC, market_id) AS rank
              FROM (
                SELECT code, market_id, year, SUM(uses) AS uses FROM (
                  SELECT origin AS code, origin_city_market_id AS market_id, year, COUNT(*) AS uses FROM t100 GROUP BY 1, 2, 3
                  UNION ALL
                  SELECT dest, dest_city_market_id, year, COUNT(*) FROM t100 GROUP BY 1, 2, 3
                )
                WHERE code IS NOT NULL AND market_id IS NOT NULL AND market_id NOT IN ('', 'NULL')
                GROUP BY code, market_id, year
              )
            )
            WHERE rank = 1
            """
        )
    return conn.execute("SELECT COUNT(*) FROM airport_market").fetchone()[0]


def rebuild_airport_names(conn: sqlite3.Connection) -> int:
    """Recompute airport_names: the newest BTS city name for each airport code, trimmed.

    The literal text 'NULL' (which BTS uses for some rows) is not a name. Within a year the commonest name wins.
    """
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM airport_names")
        conn.execute(
            """
            INSERT INTO airport_names (code, name)
            SELECT code, name FROM (
              SELECT code, name,
                     ROW_NUMBER() OVER (PARTITION BY code ORDER BY year DESC, uses DESC, name) AS rank
              FROM (
                SELECT code, name, year, SUM(uses) AS uses FROM (
                  SELECT origin AS code, TRIM(origin_city_name) AS name, year, COUNT(*) AS uses FROM t100 GROUP BY 1, 2, 3
                  UNION ALL
                  SELECT dest, TRIM(dest_city_name), year, COUNT(*) FROM t100 GROUP BY 1, 2, 3
                )
                WHERE code IS NOT NULL AND name IS NOT NULL AND name NOT IN ('', 'NULL')
                GROUP BY code, name, year
              )
            ) WHERE rank = 1
            """
        )
    return conn.execute("SELECT COUNT(*) FROM airport_names").fetchone()[0]


# Distance bands for aircraft_group_band_year: each band starts at the number shown
DISTANCE_BAND_STARTS = (0, 500, 1500, 3000, 5000)
_BAND_SQL = "CASE WHEN COALESCE(distance, 0) < 500 THEN 0 WHEN distance < 1500 THEN 500 WHEN distance < 3000 THEN 1500 WHEN distance < 5000 THEN 3000 ELSE 5000 END"
# aircraft_types.ac_group -> class, for types no rule in data/aircraft_families.csv matches
_GROUP_CLASS = {"0": "Piston", "1": "Piston", "2": "Piston", "3": "Helicopter", "4": "Turboprop", "5": "Turboprop", "6": "Other jet", "7": "Other jet", "8": "Other jet"}


def rebuild_aircraft_family(conn: sqlite3.Connection, rules_path=None) -> int:
    """Map every aircraft type to a family. The first rule (lowest priority) whose regex matches the type's name wins.

    A type no rule matches joins "<maker> (other models)" when two or more unmatched types share its maker, else
    "Other <kind>" (the kind of its BTS group). Those rows are flagged `fallback`."""
    create_schema(conn)
    with open(rules_path or DATA_DIR / "aircraft_families.csv", newline="") as f:
        rules = sorted(csv.DictReader(f), key=lambda r: int(r["priority"]))
    compiled = [(re.compile(r["name_regex"], re.IGNORECASE), r["family"], r["subfamily"], r["class"]) for r in rules]
    rows, unmatched = [], []
    for code, group, name, maker in conn.execute("SELECT ac_typeid, ac_group, name, maker FROM aircraft_types WHERE ac_typeid IS NOT NULL"):
        for pattern, family, subfamily, cls in compiled:
            if pattern.search(name or ""):
                rows.append((code, name, family, subfamily, cls, 0))
                break
        else:
            unmatched.append((code, name, group, maker or None))
    per_maker = collections.Counter(maker for *_, maker in unmatched if maker)
    named = []
    for code, name, group, maker in unmatched:
        if maker and per_maker[maker] > 1:
            family = f"{maker} (other models)"
        else:
            family = "Other " + _KIND_BY_GROUP.get(group, "Jet, twin-engine").lower()
        named.append((code, name, family, _GROUP_CLASS.get(group, "Other jet")))
    # family_year keys a family on one class, so a family of mixed kinds takes its most common (then alphabetically first)
    classes = collections.defaultdict(collections.Counter)
    for _, _, family, cls in named:
        classes[family][cls] += 1
    family_class = {fam: min(c, key=lambda k: (-c[k], k)) for fam, c in classes.items()}
    rows += [(code, name, family, "", family_class[family], 1) for code, name, family, _ in named]
    with conn:
        conn.execute("DELETE FROM aircraft_family")
        conn.executemany("INSERT OR REPLACE INTO aircraft_family VALUES (?, ?, ?, ?, ?, ?)", rows)
    return conn.execute("SELECT COUNT(*) FROM aircraft_family").fetchone()[0]


# BTS's own aircraft group, as checked against the type names (explore/check_groups.sql); the first digit of ac_typeid is only a hint
_KIND_BY_GROUP = {
    "0": "Piston, single-engine", "1": "Piston, twin-engine", "2": "Piston, four-engine", "3": "Helicopter",
    "4": "Turboprop, one or two engines", "5": "Turboprop, four-engine", "6": "Jet, twin-engine", "7": "Jet, three-engine", "8": "Jet, four-engine",
}


def rebuild_aircraft_type_labels(conn: sqlite3.Connection, rules_path=None) -> int:
    """Fill aircraft_types.maker (from the type's name, by the first matching rule in data/aircraft_makers.csv) and .kind (from ac_group)."""
    create_schema(conn)
    columns = [r[1] for r in conn.execute("PRAGMA table_info(aircraft_types)")]
    for column in ("maker", "kind"):
        if column not in columns:
            conn.execute(f"ALTER TABLE aircraft_types ADD COLUMN [{column}] TEXT")
    with open(rules_path or DATA_DIR / "aircraft_makers.csv", newline="") as f:
        rules = sorted(csv.DictReader(f), key=lambda r: int(r["priority"]))
    compiled = [(re.compile(r["name_regex"], re.IGNORECASE), r["maker"] or None) for r in rules]
    rows = []
    for code, group, name in conn.execute("SELECT ac_typeid, ac_group, name FROM aircraft_types WHERE ac_typeid IS NOT NULL").fetchall():
        maker = next((m for pattern, m in compiled if pattern.search(name or "")), None)
        rows.append((maker, _KIND_BY_GROUP.get(group), code))
    with conn:
        conn.executemany("UPDATE aircraft_types SET maker = ?, kind = ? WHERE ac_typeid = ?", rows)
    return len(rows)


def rebuild_family_year(conn: sqlite3.Connection) -> int:
    """Recompute family_year from the segment tables and aircraft_family. Segments with an unknown type are kept as 'Unknown'."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM family_year")
        conn.execute(
            """
            INSERT INTO family_year
            SELECT t.year, COALESCE(f.family, 'Unknown'), COALESCE(f.aircraft_class, 'Unknown'), t.domestic, COALESCE(t.class, ''),
                   SUM(t.departures_performed), SUM(t.seats), SUM(t.passengers), SUM(t.freight)
            FROM t100 t LEFT JOIN aircraft_family f ON f.aircraft_type = t.aircraft_type
            WHERE t.year IS NOT NULL
            GROUP BY t.year, COALESCE(f.family, 'Unknown'), COALESCE(f.aircraft_class, 'Unknown'), t.domestic, COALESCE(t.class, '')
            """
        )
    return conn.execute("SELECT COUNT(*) FROM family_year").fetchone()[0]


def rebuild_type_year(conn: sqlite3.Connection) -> int:
    """Recompute type_year from the segment tables. Segments with no aircraft type are kept under 'unknown'."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM type_year")
        conn.execute(
            """
            INSERT INTO type_year
            SELECT year, COALESCE(NULLIF(aircraft_type, ''), 'unknown'), domestic, COALESCE(class, ''),
                   SUM(departures_performed), SUM(seats), SUM(passengers), SUM(freight)
            FROM t100
            WHERE year IS NOT NULL
            GROUP BY year, COALESCE(NULLIF(aircraft_type, ''), 'unknown'), domestic, COALESCE(class, '')
            """
        )
    return conn.execute("SELECT COUNT(*) FROM type_year").fetchone()[0]


def group_problems(rows) -> list:
    """Rows of carrier_groups.csv -> what's wrong with them: a group whose rows disagree on its name, what it includes or its kind
    (the pages read these from any one row), or a kind that isn't merger or same-airline."""
    seen, problems = {}, []
    for r in rows:
        values = (r["group_name"], r.get("includes") or "", (r.get("kind") or "merger").strip())
        if values[2] not in ("merger", "same-airline"):
            problems.append(f"{r['airline_id']}: kind must be merger or same-airline, not {values[2]}")
        first = seen.setdefault(r["group_id"], (r["airline_id"], values))
        if first[1] != values:
            problems.append(f"group {r['group_id']}: airline {r['airline_id']} differs from {first[0]} in its name, includes or kind")
    return problems


def rebuild_carrier_groups(conn: sqlite3.Connection, groups_path=None, names_path=None) -> int:
    """Map every airline_id to a merger-aware group and a display name.

    data/carrier_groups.csv lists the mainline mergers (group_name, and `includes`, what the group counts together); every other airline is its own group.
    data/carrier_names.csv gives airlines the names people know them by (`name`, and `brand`, the short label for charts); an airline it doesn't list,
    or lists without a name, keeps the name BTS gives it."""
    create_schema(conn)
    with open(groups_path or DATA_DIR / "carrier_groups.csv", newline="", encoding="utf-8") as f:
        group_rows = list(csv.DictReader(f))
    problems = group_problems(group_rows)
    if problems:
        raise ValueError("carrier_groups.csv: " + "; ".join(problems))
    listed = {r["airline_id"]: (r["group_id"], r["group_name"], r.get("includes") or "", (r.get("kind") or "merger").strip()) for r in group_rows}
    numeric = sorted({v[0] for v in listed.values() if v[0].isdigit()})
    if numeric:
        # /airlines/<id> serves both merged groups and single airlines (by their numeric airline id), so a group's id must be a word
        raise ValueError(f"group ids in carrier_groups.csv must not be numbers: {', '.join(numeric)}")
    names_file = Path(names_path or DATA_DIR / "carrier_names.csv")
    named = {}
    if names_file.exists():
        with open(names_file, newline="", encoding="utf-8") as f:
            named = {r["airline_id"]: (r.get("name") or "", r.get("brand") or "") for r in csv.DictReader(f)}
    airlines = conn.execute(
        "SELECT airline_id, MIN(unique_carrier_name) FROM carriers WHERE airline_id IS NOT NULL GROUP BY airline_id"
    ).fetchall()
    rows = []
    for airline_id, bts_name in airlines:
        name, brand = named.get(airline_id, ("", ""))
        name = name or bts_name
        group_id, group_name, includes, kind = listed.get(airline_id, (airline_id, name, "", "merger"))
        rows.append((airline_id, group_id, group_name, name, brand or name, includes, kind))
    with conn:
        conn.execute("DELETE FROM carrier_group")
        conn.executemany("INSERT INTO carrier_group VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def rebuild_carrier_group_year(conn: sqlite3.Connection) -> int:
    """Recompute carrier_group_year. Carrier entities missing from the carriers table are kept as 'unknown'."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM carrier_group_year")
        conn.execute(
            """
            INSERT INTO carrier_group_year
            SELECT t.year, COALESCE(g.group_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'), COALESCE(c.airline_id, 'unknown'), t.domestic, COALESCE(t.class, ''),
                   SUM(t.departures_performed), SUM(t.seats), SUM(t.passengers), SUM(t.freight)
            FROM t100 t
            LEFT JOIN (SELECT unique_carrier_entity AS entity, MIN(airline_id) AS airline_id FROM carriers GROUP BY 1) c ON c.entity = t.carrier_entity
            LEFT JOIN carrier_group g ON g.airline_id = c.airline_id
            WHERE t.year IS NOT NULL
            GROUP BY t.year, COALESCE(g.group_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'), COALESCE(c.airline_id, 'unknown'), t.domestic, COALESCE(t.class, '')
            """
        )
    return conn.execute("SELECT COUNT(*) FROM carrier_group_year").fetchone()[0]


def rebuild_aircraft_carrier_year(conn: sqlite3.Connection) -> int:
    """Recompute aircraft_carrier_year: each aircraft's yearly totals by airline group and member airline. Unknown aircraft and carriers are kept."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM aircraft_carrier_year")
        conn.execute(
            """
            INSERT INTO aircraft_carrier_year
            SELECT COALESCE(t.aircraft_type, 'unknown'), t.year, COALESCE(g.group_id, 'unknown'), COALESCE(c.airline_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'),
                   t.domestic, COALESCE(t.class, ''),
                   SUM(t.departures_performed), SUM(t.seats), SUM(t.passengers), SUM(t.freight)
            FROM t100 t
            LEFT JOIN (SELECT unique_carrier_entity AS entity, MIN(airline_id) AS airline_id FROM carriers GROUP BY 1) c ON c.entity = t.carrier_entity
            LEFT JOIN carrier_group g ON g.airline_id = c.airline_id
            WHERE t.year IS NOT NULL
            GROUP BY COALESCE(t.aircraft_type, 'unknown'), t.year, COALESCE(g.group_id, 'unknown'), COALESCE(c.airline_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'),
                     t.domestic, COALESCE(t.class, '')
            """
        )
    return conn.execute("SELECT COUNT(*) FROM aircraft_carrier_year").fetchone()[0]


# each segment twice, once from each end: the airport it leaves (out) and the airport it reaches (in)
_BOTH_ENDS_SQL = """
    SELECT t.year, t.origin AS airport, t.origin_city_name AS city_name, t.origin_wac AS wac, t.carrier_entity, t.domestic, t.class,
           t.departures_performed AS deps, 0 AS arrs, t.seats AS seats_out, 0 AS seats_in, t.passengers AS passengers_out, 0 AS passengers_in,
           t.freight AS freight_out, 0 AS freight_in
    FROM t100 t WHERE t.year IS NOT NULL AND t.origin IS NOT NULL
    UNION ALL
    SELECT t.year, t.dest, t.dest_city_name, t.dest_wac, t.carrier_entity, t.domestic, t.class,
           0, t.departures_performed, 0, t.seats, 0, t.passengers, 0, t.freight
    FROM t100 t WHERE t.year IS NOT NULL AND t.dest IS NOT NULL
"""
_DIR_SUMS_SQL = "SUM(deps), SUM(arrs), SUM(seats_out), SUM(seats_in), SUM(passengers_out), SUM(passengers_in), SUM(freight_out), SUM(freight_in)"


def rebuild_airport_dir_year(conn: sqlite3.Connection) -> int:
    """Recompute airport_dir_year: each airport's yearly departures and arrivals, from both segment tables."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM airport_dir_year")
        conn.execute(
            f"""
            INSERT INTO airport_dir_year
            SELECT year, airport, MAX(city_name), MAX(wac), {_DIR_SUMS_SQL}
            FROM ({_BOTH_ENDS_SQL})
            GROUP BY year, airport
            """
        )
    return conn.execute("SELECT COUNT(*) FROM airport_dir_year").fetchone()[0]


def rebuild_airport_carrier_dir_year(conn: sqlite3.Connection) -> int:
    """Recompute airport_carrier_dir_year: airport_dir_year by airline group. Carrier entities missing from the carriers table are kept as 'unknown'."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM airport_carrier_dir_year")
        conn.execute(
            f"""
            INSERT INTO airport_carrier_dir_year
            SELECT e.year, e.airport, MAX(e.wac), COALESCE(g.group_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'), e.domestic, COALESCE(e.class, ''),
                   {_DIR_SUMS_SQL}
            FROM ({_BOTH_ENDS_SQL}) e
            LEFT JOIN (SELECT unique_carrier_entity AS entity, MIN(airline_id) AS airline_id FROM carriers GROUP BY 1) c ON c.entity = e.carrier_entity
            LEFT JOIN carrier_group g ON g.airline_id = c.airline_id
            GROUP BY e.year, e.airport, COALESCE(g.group_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'), e.domestic, COALESCE(e.class, '')
            """
        )
    return conn.execute("SELECT COUNT(*) FROM airport_carrier_dir_year").fetchone()[0]


def rebuild_carrier_pair_year(conn: sqlite3.Connection) -> int:
    """Recompute carrier_pair_year: each airline group's yearly flying on each airport pair as flown, by member airline, with the first and last month it flew and how many departures were filed as domestic."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM carrier_pair_year")
        conn.execute(
            """
            INSERT INTO carrier_pair_year
            SELECT COALESCE(g.group_id, 'unknown'), COALESCE(c.airline_id, 'unknown'), t.year, t.origin, t.dest,
                   SUM(t.departures_performed), SUM(t.seats), SUM(t.passengers), SUM(t.freight),
                   MIN(CASE WHEN t.departures_performed > 0 THEN t.month END), MAX(CASE WHEN t.departures_performed > 0 THEN t.month END),
                   SUM(CASE WHEN t.domestic = 1 THEN t.departures_performed ELSE 0 END)
            FROM t100 t
            LEFT JOIN (SELECT unique_carrier_entity AS entity, MIN(airline_id) AS airline_id FROM carriers GROUP BY 1) c ON c.entity = t.carrier_entity
            LEFT JOIN carrier_group g ON g.airline_id = c.airline_id
            WHERE t.year IS NOT NULL
            GROUP BY COALESCE(g.group_id, 'unknown'), COALESCE(c.airline_id, 'unknown'), t.year, t.origin, t.dest
            """
        )
    return conn.execute("SELECT COUNT(*) FROM carrier_pair_year").fetchone()[0]


def rebuild_route_year_totals(conn: sqlite3.Connection) -> int:
    """Recompute route_year_totals: every origin-destination pair's yearly totals from both segment tables, keeping the domestic
    table's share of departures so a query can call a route domestic as routes_by_year does (most departures domestic)."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM route_year_totals")
        conn.execute(
            """
            INSERT INTO route_year_totals
            SELECT year, origin, dest, SUM(departures_performed), SUM(CASE WHEN domestic = 1 THEN departures_performed ELSE 0 END),
                   SUM(seats), SUM(passengers), SUM(freight)
            FROM t100
            WHERE year IS NOT NULL AND origin IS NOT NULL AND dest IS NOT NULL
            GROUP BY year, origin, dest
            """
        )
    return conn.execute("SELECT COUNT(*) FROM route_year_totals").fetchone()[0]


EARTH_RADIUS_MILES = 3958.8


def great_circle_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """The great-circle (haversine) distance between two points, in statute miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def airport_coordinates(conn: sqlite3.Connection) -> dict:
    """Each airport code's (latitude, longitude), as the airports canned query gives them: airport_overrides first, then
    openflights_airports by IATA code (the lowest id where a code is there twice)."""
    coords = {}
    for code, lat, lon in conn.execute(
            "SELECT iata_code, latitude, longitude FROM openflights_airports WHERE iata_code IS NOT NULL AND iata_code NOT IN ('', '\\N') "
            "AND latitude IS NOT NULL AND longitude IS NOT NULL ORDER BY id DESC"):
        coords[code] = (lat, lon)
    for code, lat, lon in conn.execute("SELECT code, latitude, longitude FROM airport_overrides WHERE latitude IS NOT NULL AND longitude IS NOT NULL"):
        coords[code] = (lat, lon)
    return coords


def rebuild_pair_distance(conn: sqlite3.Connection, require_coordinates: bool = False) -> int:
    """Recompute pair_distance: each airport pair's distance, both directions together. BTS gives a distance on every segment;
    a pair's can change when an airport moves (Denver in 1995 kept its code), so the last year flown gives it. gc_distance is the
    great-circle distance between the airports' coordinates, to check BTS's by; require_coordinates (a full rebuild) refuses to
    leave it empty everywhere because the coordinate tables aren't loaded."""
    create_schema(conn)
    coords = airport_coordinates(conn)
    with conn:
        conn.execute("DELETE FROM pair_distance")
        conn.execute(
            """
            INSERT INTO pair_distance (a, b, distance)
            SELECT a, b, distance FROM (
              SELECT a, b, distance, ROW_NUMBER() OVER (PARTITION BY a, b ORDER BY year DESC) AS latest
              FROM (SELECT MIN(origin, dest) AS a, MAX(origin, dest) AS b, year, MAX(distance) AS distance
                    FROM t100 WHERE origin != dest AND distance > 0 GROUP BY 1, 2, 3)
            ) WHERE latest = 1
            """
        )
        pairs = conn.execute("SELECT a, b FROM pair_distance").fetchall()
        if require_coordinates and pairs and not coords:
            raise RuntimeError("pair_distance needs openflights_airports / airport_overrides loaded")
        conn.executemany("UPDATE pair_distance SET gc_distance = ? WHERE a = ? AND b = ?",
                         [(round(great_circle_miles(*coords[a], *coords[b])), a, b) for a, b in pairs if a in coords and b in coords])
    return conn.execute("SELECT COUNT(*) FROM pair_distance").fetchone()[0]


# the routes matrix's longest list (its "top 50"): top_route_year keeps every pair that could be on it
TOP_ROUTES = 50
_MEASURES = ("deps", "seats", "passengers", "freight")


def rebuild_top_route_year(conn: sqlite3.Connection, pairs_sql: str | None = None) -> int:
    """Recompute top_route_year and route_band_year from route_year_totals and pair_distance (rebuild those first).
    pairs_sql, for another database's pairs (t_avia's pair_year), gives one row per pair and year (a before b) as
    a, b, year, service, deps, seats, passengers, freight; then this database's schema isn't created here.

    The routes matrix ranks its rows in the browser, by any measure, for one service and distance band, over all years or in
    one. Ranking every pair there would mean sending all 100,000 or so; instead a pair is kept when it is in the top TOP_ROUTES
    of its service and band by some measure, in some year or over all years, with its best rank in each year (year_rank) and
    over all years (overall_rank), so top_routes_by_year can send only the pairs that could be on the list for the year asked.
    route_band_year has every pair's totals, so a share of the year counts all of them, not just those kept."""
    if pairs_sql is None:
        create_schema(conn)
        pairs_sql = """
                  SELECT MIN(origin, dest) AS a, MAX(origin, dest) AS b, year,
                    CASE WHEN SUM(domestic_deps) * 2 > SUM(deps) THEN 'domestic' ELSE 'international' END AS service,
                    SUM(deps) AS deps, SUM(seats) AS seats, SUM(passengers) AS passengers, SUM(freight) AS freight
                  FROM route_year_totals WHERE origin != dest GROUP BY 1, 2, 3"""
    band = _BAND_SQL.replace("distance", "d.distance")
    ranks = lambda partition: ", ".join(
        f"ROW_NUMBER() OVER (PARTITION BY {partition} ORDER BY {m} DESC) AS by_{m}" for m in _MEASURES)
    # a pair's best rank by any measure it has some of (a pair with no freight isn't anyone's busiest for freight)
    best = f"MIN({', '.join(f'CASE WHEN {m} > 0 THEN by_{m} ELSE 1e9 END' for m in _MEASURES)})"
    with conn:
        conn.execute("DELETE FROM top_route_year")
        conn.execute("DELETE FROM route_band_year")
        for t in ("pair_year", "overall"):
            conn.execute(f"DROP TABLE IF EXISTS temp.{t}")
        conn.execute(
            f"""
            CREATE TEMP TABLE pair_year AS
            SELECT a, b, year, service, distance, band, deps, seats, passengers, freight, {best} AS year_rank FROM (
              SELECT *, {ranks("year, service, band")} FROM (
                SELECT y.*, d.distance, {band} AS band FROM ({pairs_sql}
                ) AS y LEFT JOIN pair_distance AS d ON d.a = y.a AND d.b = y.b))
            """
        )
        # over all years a pair is ranked in each service and band it was ever in; its best rank of those counts
        conn.execute(
            f"""
            CREATE TEMP TABLE overall AS
            SELECT a, b, MIN({best}) AS overall_rank FROM (
              SELECT *, {ranks("service, band")} FROM (
                SELECT a, b, service, band, {", ".join(f"SUM({m}) AS {m}" for m in _MEASURES)} FROM pair_year GROUP BY 1, 2, 3, 4))
            GROUP BY a, b
            """
        )
        conn.execute(
            f"""
            INSERT INTO top_route_year
            SELECT p.a, p.b, p.year, p.service, p.distance, p.band, p.deps, p.seats, p.passengers, p.freight, CAST(p.year_rank AS integer), o.overall_rank
            FROM pair_year AS p JOIN overall AS o ON o.a = p.a AND o.b = p.b
            WHERE o.overall_rank <= {TOP_ROUTES} OR (p.a, p.b) IN (SELECT a, b FROM pair_year WHERE year_rank <= {TOP_ROUTES})
            """
        )
        conn.execute(
            f"""
            INSERT INTO route_band_year
            SELECT year, service, band, {", ".join(f"SUM({m})" for m in _MEASURES)} FROM pair_year GROUP BY 1, 2, 3
            """
        )
        for t in ("pair_year", "overall"):
            conn.execute(f"DROP TABLE temp.{t}")
    return conn.execute("SELECT COUNT(*) FROM top_route_year").fetchone()[0]


def rebuild_top_market_year(conn: sqlite3.Connection) -> int:
    """Recompute market_name, top_market_year and market_band_year from route_year_totals, pair_distance,
    airport_market and airport_dir_year (rebuild those first).

    The routes matrix grouped by city ranks BTS city market pairs as rebuild_top_route_year ranks airport pairs: a market pair
    is kept when it is in the top TOP_ROUTES of its service and band by some measure, in some year or over all years. Flights
    within one market (JFK to LaGuardia) are left out. A market pair is in one band, by its passenger-weighted distance, so
    Los Angeles to the Bay Area isn't split between BUR-SJC's 296 miles and LAX-SFO's 337. A market pair's airport pairs are
    read live from route_year_totals (market_pairs_by_year), for any pair, so they aren't kept here."""
    create_schema(conn)
    band = _BAND_SQL.replace("distance", "md.distance")
    ranks = lambda partition: ", ".join(
        f"ROW_NUMBER() OVER (PARTITION BY {partition} ORDER BY {m} DESC) AS by_{m}" for m in _MEASURES)
    best = f"MIN({', '.join(f'CASE WHEN {m} > 0 THEN by_{m} ELSE 1e9 END' for m in _MEASURES)})"
    sums = ", ".join(f"SUM({m}) AS {m}" for m in _MEASURES)
    temps = ("mkt", "mp", "md", "my", "mo")
    with conn:
        for t in ("market_name", "top_market_year", "market_band_year"):
            conn.execute(f"DELETE FROM {t}")
        for t in temps:
            conn.execute(f"DROP TABLE IF EXISTS temp.{t}")
        conn.execute(
            """
            CREATE TEMP TABLE mkt AS
            SELECT code, COALESCE(m.market_id, 'solo:' || code) AS m FROM (
              SELECT origin AS code FROM route_year_totals UNION SELECT dest FROM route_year_totals
            ) LEFT JOIN airport_market AS m USING (code)
            """
        )
        # each market's name: the city its airports carry the most passengers under between them, each airport by its city in
        # its latest year (JFK and LaGuardia's "New York, NY" over Newark's "Newark, NJ"), or the most flights
        conn.execute(
            """
            INSERT INTO market_name
            SELECT m, city_name FROM (
              SELECT k.m, n.city_name,
                ROW_NUMBER() OVER (PARTITION BY k.m ORDER BY SUM(t.passengers) DESC, SUM(t.flights) DESC, n.city_name) AS rank
              FROM mkt AS k
              JOIN (SELECT airport, SUM(passengers_out + passengers_in) AS passengers, SUM(deps + arrs) AS flights, MAX(year) AS latest
                    FROM airport_dir_year GROUP BY 1) AS t ON t.airport = k.code
              JOIN airport_dir_year AS n ON n.airport = k.code AND n.year = t.latest
              GROUP BY k.m, n.city_name
            ) WHERE rank = 1
            """
        )
        # every airport pair and year between two markets, turned so its first airport is in the first market
        conn.execute(
            f"""
            CREATE TEMP TABLE mp AS
            SELECT CASE WHEN x.m <= y.m THEN x.m ELSE y.m END AS ma, CASE WHEN x.m <= y.m THEN y.m ELSE x.m END AS mb,
              CASE WHEN x.m <= y.m THEN p.a ELSE p.b END AS a, CASE WHEN x.m <= y.m THEN p.b ELSE p.a END AS b,
              p.year, p.service, d.distance, p.deps, p.seats, p.passengers, p.freight
            FROM (
              SELECT MIN(origin, dest) AS a, MAX(origin, dest) AS b, year,
                CASE WHEN SUM(domestic_deps) * 2 > SUM(deps) THEN 'domestic' ELSE 'international' END AS service, {sums}
              FROM route_year_totals WHERE origin != dest GROUP BY 1, 2, 3
            ) AS p
            LEFT JOIN pair_distance AS d ON d.a = p.a AND d.b = p.b
            JOIN mkt AS x ON x.code = p.a JOIN mkt AS y ON y.code = p.b
            WHERE x.m != y.m
            """
        )
        # a market pair's distance: its airport pairs' distances weighted by passengers over all years, or by flights for freight
        conn.execute(
            """
            CREATE TEMP TABLE md AS
            SELECT ma, mb, CAST(ROUND(COALESCE(
              SUM(CASE WHEN distance > 0 THEN distance * passengers END) * 1.0 / NULLIF(SUM(CASE WHEN distance > 0 THEN passengers END), 0),
              SUM(CASE WHEN distance > 0 THEN distance * deps END) * 1.0 / NULLIF(SUM(CASE WHEN distance > 0 THEN deps END), 0))) AS integer) AS distance
            FROM mp GROUP BY 1, 2
            """
        )
        conn.execute(
            f"""
            CREATE TEMP TABLE my AS
            SELECT ma, mb, year, service, distance, band, deps, seats, passengers, freight, {best} AS year_rank FROM (
              SELECT *, {ranks("year, service, band")} FROM (
                SELECT y.*, md.distance, {band} AS band FROM (
                  SELECT ma, mb, year,
                    CASE WHEN SUM(CASE WHEN service = 'domestic' THEN deps ELSE 0 END) * 2 > SUM(deps) THEN 'domestic' ELSE 'international' END AS service,
                    {sums}
                  FROM mp GROUP BY 1, 2, 3
                ) AS y JOIN md USING (ma, mb)))
            """
        )
        conn.execute(
            f"""
            CREATE TEMP TABLE mo AS
            SELECT ma, mb, MIN({best}) AS overall_rank FROM (
              SELECT *, {ranks("service, band")} FROM (SELECT ma, mb, service, band, {sums} FROM my GROUP BY 1, 2, 3, 4))
            GROUP BY ma, mb
            """
        )
        conn.execute(
            f"""
            INSERT INTO top_market_year
            SELECT y.ma, y.mb, y.year, y.service, y.distance, y.band, y.deps, y.seats, y.passengers, y.freight, CAST(y.year_rank AS integer), o.overall_rank
            FROM my AS y JOIN mo AS o ON o.ma = y.ma AND o.mb = y.mb
            WHERE o.overall_rank <= {TOP_ROUTES} OR (y.ma, y.mb) IN (SELECT ma, mb FROM my WHERE year_rank <= {TOP_ROUTES})
            """
        )
        conn.execute(f"INSERT INTO market_band_year SELECT year, service, band, {', '.join(f'SUM({m})' for m in _MEASURES)} FROM my GROUP BY 1, 2, 3")
        for t in temps:
            conn.execute(f"DROP TABLE temp.{t}")
    return conn.execute("SELECT COUNT(*) FROM top_market_year").fetchone()[0]


def rebuild_family_detail_year(conn: sqlite3.Connection) -> int:
    """Recompute family_detail_year: each aircraft family's yearly totals by subfamily and airline group."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM family_detail_year")
        conn.execute(
            """
            INSERT INTO family_detail_year
            SELECT COALESCE(f.family, 'Unknown'), t.year, COALESCE(f.subfamily, ''),
                   COALESCE(g.group_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'), t.domestic, COALESCE(t.class, ''),
                   SUM(t.departures_performed), SUM(t.seats), SUM(t.passengers), SUM(t.freight)
            FROM t100 t
            LEFT JOIN aircraft_family f ON f.aircraft_type = t.aircraft_type
            LEFT JOIN (SELECT unique_carrier_entity AS entity, MIN(airline_id) AS airline_id FROM carriers GROUP BY 1) c ON c.entity = t.carrier_entity
            LEFT JOIN carrier_group g ON g.airline_id = c.airline_id
            WHERE t.year IS NOT NULL
            GROUP BY COALESCE(f.family, 'Unknown'), t.year, COALESCE(f.subfamily, ''),
                     COALESCE(g.group_id, 'unknown'), COALESCE(g.group_name, 'Unknown carrier'), t.domestic, COALESCE(t.class, '')
            """
        )
    return conn.execute("SELECT COUNT(*) FROM family_detail_year").fetchone()[0]


def rebuild_aircraft_group_band_year(conn: sqlite3.Connection) -> int:
    """Recompute aircraft_group_band_year: totals by BTS aircraft_group and distance band, e.g. for long-haul twin vs quad-jet shares."""
    create_schema(conn)
    with conn:
        conn.execute("DELETE FROM aircraft_group_band_year")
        conn.execute(
            f"""
            INSERT INTO aircraft_group_band_year
            SELECT year, COALESCE(aircraft_group, ''), {_BAND_SQL}, domestic, COALESCE(class, ''),
                   SUM(departures_performed), SUM(seats), SUM(passengers), SUM(freight)
            FROM t100 WHERE year IS NOT NULL
            GROUP BY year, COALESCE(aircraft_group, ''), {_BAND_SQL}, domestic, COALESCE(class, '')
            """
        )
    return conn.execute("SELECT COUNT(*) FROM aircraft_group_band_year").fetchone()[0]


def _slugify(name) -> str:
    """The short form a name takes in a URL (boeing-737-800); the same as slugify in static/charts/src/rollup.js."""
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")


def _words(*texts) -> str:
    """The lowercase words of some texts, each once, for search_index.terms: split on spaces, commas, slashes and brackets, so A340-600 stays whole."""
    seen = {}
    for text in texts:
        for word in re.findall(r"[^\s,/()]+", str(text or "").lower()):
            seen[word] = None
    return " ".join(seen)


def _years(first, last) -> str:
    return f"{first}\u2013{last}"


def rebuild_search_index(conn: sqlite3.Connection) -> int:
    """Recompute search_index: every airport, city market with two or more airports, airline (each merged group and each of its members), aircraft family and aircraft that has a page.

    The rows are those the *_list canned queries give; the rank is all-years departures (airports: with arrivals).
    """
    create_schema(conn)
    rows = []
    for code, place, name, icao, city, country, first, last, size in conn.execute(
        """
        SELECT y.airport, COALESCE(n.name, MAX(y.city_name)), o.name, o.icao, o.city, o.country, MIN(y.year), MAX(y.year), SUM(y.deps + y.arrs)
        FROM airport_dir_year y
        LEFT JOIN airport_names n ON n.code = y.airport
        LEFT JOIN (SELECT iata_code, MIN(name) AS name, MIN(icao_code) AS icao, MIN(city) AS city, MIN(country) AS country
                   FROM openflights_airports GROUP BY iata_code) o ON o.iata_code = y.airport
        GROUP BY y.airport
        """
    ).fetchall():
        about = " \u2013 ".join(filter(None, [place, name]))
        hint = f"{about} \u00b7 {_years(first, last)}" if about else _years(first, last)
        rows.append(("airport", f"/airports/{code}", code, hint, _words(code, icao, place, name, city, country), code, size))

    # a BTS city market with two or more airports that fly (SEA, BFI, LKE and KEH for Seattle) is also found as a city, which opens the
    # city's page; a one-airport market is just its airport, which the row above already finds. Needs market_name, so this runs after
    # rebuild_top_market_year; the rank is the market's flights both ways in all years, as an airport's is
    markets = {}
    for market, code, first, last, size in conn.execute(
        """
        SELECT m.market_id, m.code, MIN(y.year), MAX(y.year), SUM(y.deps + y.arrs)
        FROM airport_market m JOIN airport_dir_year y ON y.airport = m.code
        GROUP BY m.market_id, m.code
        """
    ):
        markets.setdefault(market, []).append((size or 0, code, first, last))
    market_names = dict(conn.execute("SELECT market_id, name FROM market_name"))
    for market, parts in markets.items():
        if len(parts) < 2 or not market_names.get(market):
            continue
        parts.sort(reverse=True)  # busiest airport first
        shown = [code for _, code, _, _ in parts]
        more = ", …" if len(shown) > 6 else ""
        hint = f"{', '.join(shown[:6])}{more} · {_years(min(p[2] for p in parts), max(p[3] for p in parts))}"
        rows.append(("city", f"/airports/cities/{market}", market_names[market], hint, _words(market_names[market], *shown), "", sum(p[0] for p in parts)))

    codes = {}
    for airline_id, code in conn.execute("SELECT airline_id, MIN(unique_carrier) FROM carriers WHERE unique_carrier <> '' GROUP BY airline_id"):
        codes[airline_id] = code
    # BTS names ("... dba Mokulele Airlines"): the display names don't carry them, but the box still finds airlines by them
    bts_names = dict(conn.execute("SELECT airline_id, MIN(unique_carrier_name) FROM carriers WHERE airline_id IS NOT NULL GROUP BY airline_id"))
    members = {}
    for group_id, airline_id, deps in conn.execute("SELECT group_id, airline_id, SUM(deps) FROM carrier_group_year GROUP BY group_id, airline_id"):
        members.setdefault(group_id, []).append((deps or 0, airline_id))
    for group_id, name, first, last, size in conn.execute(
        "SELECT group_id, group_name, MIN(year), MAX(year), SUM(deps) FROM carrier_group_year GROUP BY group_id, group_name HAVING SUM(deps) > 0"
    ).fetchall():
        # every member's code finds the group, but its own code is its busiest member's (United is UA, not Continental's CO)
        member_codes = [codes[a] for _, a in sorted(members.get(group_id, []), reverse=True) if codes.get(a)]
        rows.append(("airline", f"/airlines/{group_id}", name, _years(first, last), _words(name, *[bts_names.get(a) for _, a in members.get(group_id, [])], *member_codes), member_codes[0] if member_codes else "", size))
    for airline_id, name, parent, first, last, size in conn.execute(
        """
        SELECT d.airline_id, COALESCE(g.airline_name, d.group_name), d.group_name, MIN(d.year), MAX(d.year), SUM(d.deps)
        FROM carrier_group_year d LEFT JOIN carrier_group g ON g.airline_id = d.airline_id
        WHERE d.group_id IN (SELECT group_id FROM carrier_group_year GROUP BY group_id HAVING COUNT(DISTINCT airline_id) > 1)
        GROUP BY d.airline_id, COALESCE(g.airline_name, d.group_name), d.group_name
        HAVING SUM(d.deps) > 0
        """
    ).fetchall():
        code = codes.get(airline_id, "")
        rows.append(("airline", f"/airlines/{airline_id}", name, f"{_years(first, last)} \u00b7 part of {parent}", _words(name, parent, bts_names.get(airline_id), code), code, size))

    families = {}
    types = []
    for family, name, short, maker, first, last, size in conn.execute(
        """
        SELECT COALESCE(f.family, 'Unknown'),
               COALESCE(t.name, CASE y.aircraft_type WHEN 'unknown' THEN 'Type not reported' ELSE 'Type ' || y.aircraft_type END),
               t.short_name, t.maker, MIN(y.year), MAX(y.year), SUM(y.deps)
        FROM type_year y
        LEFT JOIN aircraft_types t ON t.ac_typeid = y.aircraft_type
        LEFT JOIN aircraft_family f ON f.aircraft_type = y.aircraft_type
        WHERE y.deps > 0
        GROUP BY y.aircraft_type
        """
    ).fetchall():
        f = families.setdefault(family, [first, last, 0])
        families[family] = [min(f[0], first), max(f[1], last), f[2] + size]
        types.append((family, name, short, maker, first, last, size))
    named = set()
    for family, (first, last, size) in families.items():
        named.add(family.lower())
        rows.append(("aircraft", f"/aircraft/{_slugify(family)}", family, f"Family \u00b7 {_years(first, last)}", _words(family), "", size))
    for family, name, short, maker, first, last, size in types:
        if name.lower() in named:
            continue
        named.add(name.lower())
        rows.append(("aircraft", f"/aircraft/{_slugify(family)}/{_slugify(name)}", name, f"{family} \u00b7 {_years(first, last)}",
                     _words(name, short, family, maker), short or "", size))

    with conn:
        conn.execute("DELETE FROM search_index")
        conn.executemany("INSERT OR IGNORE INTO search_index (kind, href, label, hint, terms, code, rank) VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    return conn.execute("SELECT COUNT(*) FROM search_index").fetchone()[0]


def rebuild_derived_tables(conn: sqlite3.Connection) -> dict:
    """Rebuild everything derived from the segment tables. Run after loading or changing segment data."""
    return {
        "airport_names": rebuild_airport_names(conn),
        "airport_market": rebuild_airport_market(conn),
        "aircraft_type_labels": rebuild_aircraft_type_labels(conn),
        "aircraft_family": rebuild_aircraft_family(conn),
        "family_year": rebuild_family_year(conn),
        "type_year": rebuild_type_year(conn),
        "carrier_group": rebuild_carrier_groups(conn),
        "carrier_group_year": rebuild_carrier_group_year(conn),
        "aircraft_group_band_year": rebuild_aircraft_group_band_year(conn),
        "family_detail_year": rebuild_family_detail_year(conn),
        "aircraft_carrier_year": rebuild_aircraft_carrier_year(conn),
        "route_year_totals": rebuild_route_year_totals(conn),
        "pair_distance": rebuild_pair_distance(conn, require_coordinates=True),
        "top_route_year": rebuild_top_route_year(conn),
        "airport_dir_year": rebuild_airport_dir_year(conn),
        "airport_carrier_dir_year": rebuild_airport_carrier_dir_year(conn),
        "top_market_year": rebuild_top_market_year(conn),  # names its markets from airport_dir_year
        "carrier_pair_year": rebuild_carrier_pair_year(conn),
        "search_index": rebuild_search_index(conn),
    }


def load_airport_overrides(conn: sqlite3.Connection, csv_path) -> int:
    with open(csv_path, newline="") as f:
        rows = list(csv.DictReader(f))
    conn.executemany(
        "INSERT OR REPLACE INTO airport_overrides (code, name, city, country, latitude, longitude) "
        "VALUES (:code, :name, :city, :country, :latitude, :longitude)",
        rows,
    )
    conn.commit()
    return len(rows)
