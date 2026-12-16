-- airport_connecting_year in t100.db: for each US airport and year, the share of domestic itinerary boardings there that were
-- connections (changing planes mid-trip), estimated from BTS's ticket samples, and how many sampled boardings it rests on.
-- Local only: it is built from explore/cubes.duckdb's db1b_airport_quarter (DB1B, 10%, quarterly, to 2025 Q2) and
-- db1c_airport_month (DB1C, 40%, monthly, from July 2025), which the explore scripts make; nothing in build_database.py or
-- schema.sql knows it, so a database without it is complete and the site leaves the column out. Run from the repo root:
--
--   duckdb -bail explore/cubes.duckdb < scripts/airport_connecting.sql
--
-- connecting_pct is the sample's own share. Only a year that mixes the two samples (2025) needs their rates: each sample's
-- boardings are weighted by the inverse of its rate (x10, x2.5) there, so each passenger counts once. sample_boardings is the
-- raw count of sampled boardings, unweighted, as a measure of how much the share rests on. Only years with all twelve months
-- sampled are kept. A connection is a boarding that is not the start of a trip by the directional trip break (DB1B's trip
-- break, DB1C's TripBk19_7). Itineraries touching a foreign airport are in neither sample, so this is domestic trips only.
-- Replaces only this table.
INSTALL sqlite; LOAD sqlite;
ATTACH 't100.db' AS t (TYPE sqlite);
DROP TABLE IF EXISTS t.airport_connecting_year;
CREATE TABLE t.airport_connecting_year (origin TEXT NOT NULL, year INTEGER NOT NULL, connecting_pct REAL NOT NULL,
                                        sample_boardings INTEGER NOT NULL, PRIMARY KEY (origin, year));
INSERT INTO t.airport_connecting_year
  WITH s AS (
    SELECT year(quarter) AS year, airport, boardings AS sampled, 10 AS weight, coalesce(conn_dir, 0) AS conn
    FROM db1b_airport_quarter
    UNION ALL
    SELECT year(month), airport, boardings, 2.5, coalesce(conn_dir, 0) FROM db1c_airport_month
  )
  SELECT airport, year, round(100.0 * sum(conn * weight) / sum(sampled * weight), 2), sum(sampled)::BIGINT
  FROM s
  -- each quarter or month sampled counts once, whatever its rows
  WHERE year IN (SELECT year FROM (
          SELECT year(quarter) AS year, 3 AS months FROM (SELECT DISTINCT quarter FROM db1b_airport_quarter)
          UNION ALL SELECT year(month), 1 FROM (SELECT DISTINCT month FROM db1c_airport_month))
        GROUP BY year HAVING sum(months) = 12)
  GROUP BY airport, year
  HAVING sum(sampled) > 0;
DETACH t;
