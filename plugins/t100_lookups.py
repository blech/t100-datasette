"""The per-airport facts that the airport and route pages need to draw themselves, held in memory (about 2 MB).

Those pages are shells: their charts fetch their own data. Without this each still makes half a dozen small queries, which
wait for one of Datasette's three SQL threads behind whatever slow query a scraper has running, so a 15 ms page takes seconds.

Built only when t100.db is served immutable (serve_public.sh), because the facts must not change underneath it, and in a
thread of its own with its own connection, so it neither delays start-up nor takes an SQL thread. Until it is ready, and on a
local server, ready() is None and the callers in t100_globe.py ask SQLite as they always have."""
import logging
import sqlite3
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote

from datasette import hookimpl

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Lookups:
    years: dict      # code -> (first, last) year with flights, (None, None) for none; its keys are the airports in the data
    info: dict       # code -> (name, ICAO code, city), as t100_globe.airport_info returns them
    wac: dict        # code -> origin_wac, None where the airport is never an origin
    market: dict     # code -> market_id
    countries: tuple  # the names after the comma in foreign airports' city names
    europe: dict     # code -> ICAO code, for airports with European pages; None without t_avia


def _connect(path):
    return sqlite3.connect(f"file:{quote(str(path))}?mode=ro&immutable=1", uri=True)


def build(t100_path, t_avia_path=None):
    conn = _connect(t100_path)
    try:
        years = {code: (first, last) for code, first, last in conn.execute(
            "SELECT airport, MIN(CASE WHEN deps + arrs > 0 THEN year END), MAX(CASE WHEN deps + arrs > 0 THEN year END)"
            " FROM airport_dir_year WHERE airport IS NOT NULL GROUP BY airport")}
        info = {code: (name, icao, place) for code, name, icao, place in conn.execute(
            """SELECT c.airport, a.name, a.icao, COALESCE(n.name, a.city || ', ' || a.country)
               FROM (SELECT DISTINCT airport FROM airport_dir_year WHERE airport IS NOT NULL) AS c LEFT JOIN (
                 SELECT code, name, NULL AS icao, city, country FROM airport_overrides
                 UNION ALL
                 SELECT iata_code, name, CASE WHEN icao_code IN ('', '\\N') THEN NULL ELSE icao_code END, city, country
                 FROM openflights_airports WHERE iata_code NOT IN (SELECT code FROM airport_overrides)
               ) AS a ON a.code = c.airport LEFT JOIN airport_names AS n ON n.code = c.airport""")}
        wac = {}
        for code in years:
            row = conn.execute("SELECT origin_wac FROM t100 WHERE origin = ? LIMIT 1", [code]).fetchone()
            wac[code] = row[0] if row else None
        market = {}
        for code, market_id in conn.execute("SELECT code, market_id FROM airport_market JOIN market_name USING (market_id)"):
            market.setdefault(code, market_id)
        countries = tuple(r[0] for r in conn.execute(
            "SELECT DISTINCT SUBSTR(city_name, INSTR(city_name, ', ') + 2) FROM airport_dir_year WHERE wac NOT BETWEEN 1 AND 93 AND city_name LIKE '%, %'"))
    finally:
        conn.close()
    europe = None
    if t_avia_path:
        conn = _connect(t_avia_path)
        try:
            europe = dict(conn.execute("SELECT code, icao FROM airport_info WHERE reporting = 1 AND placeholder = 0"))
        except sqlite3.Error:
            log.exception("no European lookups from %s; those links will query SQLite", t_avia_path)
        finally:
            conn.close()
    return Lookups(years, info, wac, market, countries, europe)


def ready(datasette):
    """This server's Lookups, or None while they are being built or when it doesn't use them."""
    return getattr(datasette, "_t100_lookups", None)


def load(datasette):
    t100 = datasette.databases.get("t100")
    if t100 is None or t100.is_mutable or not t100.path:
        return
    t_avia = datasette.databases.get("t_avia")
    started = time.monotonic()
    try:
        datasette._t100_lookups = build(t100.path, t_avia.path if t_avia else None)
    except Exception:
        log.exception("airport lookups could not be built; pages will query SQLite instead")
    else:
        print(f"airport lookups ready in {time.monotonic() - started:.1f}s", flush=True)


@hookimpl
def startup(datasette):
    threading.Thread(target=load, args=(datasette,), name="t100-lookups", daemon=True).start()
