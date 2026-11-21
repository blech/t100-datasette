-- Generated from build_database.py (create_schema + create_indexes). Regenerate rather than edit by hand.

CREATE TABLE "aircraft_carrier_year" (
   [aircraft] TEXT, [year] INTEGER, [group_id] TEXT, [airline_id] TEXT, [group_name] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([aircraft], [year], [group_id], [airline_id], [domestic], [service_class])
) WITHOUT ROWID;

CREATE TABLE "aircraft_family" (
   [aircraft_type] TEXT PRIMARY KEY, [name] TEXT, [family] TEXT, [subfamily] TEXT, [aircraft_class] TEXT, [fallback] INTEGER
) WITHOUT ROWID;

CREATE TABLE "aircraft_group_band_year" (
   [year] INTEGER, [aircraft_group] TEXT, [distance_band] INTEGER, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [aircraft_group], [distance_band], [domestic], [service_class])
) WITHOUT ROWID;

CREATE TABLE "aircraft_types" (
   [ac_typeid] TEXT, [ac_group] TEXT, [ssd_name] TEXT, [manufacturer] TEXT,
   [name] TEXT, [short_name] TEXT, [begin_date] TEXT,
   [maker] TEXT, [kind] TEXT
);

CREATE TABLE "airport_carrier_dir_year" (
   [year] INTEGER, [airport] TEXT, [wac] INTEGER, [group_id] TEXT, [group_name] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [arrs] INTEGER, [seats_out] INTEGER, [seats_in] INTEGER, [passengers_out] INTEGER, [passengers_in] INTEGER,
   [freight_out] INTEGER, [freight_in] INTEGER,
   PRIMARY KEY ([year], [airport], [group_id], [domestic], [service_class])
) WITHOUT ROWID;

CREATE TABLE "airport_dir_year" (
   [year] INTEGER, [airport] TEXT, [city_name] TEXT, [wac] INTEGER,
   [deps] INTEGER, [arrs] INTEGER, [seats_out] INTEGER, [seats_in] INTEGER, [passengers_out] INTEGER, [passengers_in] INTEGER,
   [freight_out] INTEGER, [freight_in] INTEGER,
   PRIMARY KEY ([year], [airport])
) WITHOUT ROWID;

CREATE TABLE "airport_market" (
   [code] TEXT PRIMARY KEY, [market_id] TEXT
) WITHOUT ROWID;

CREATE TABLE "airport_names" (
   [code] TEXT PRIMARY KEY, [name] TEXT
) WITHOUT ROWID;

CREATE TABLE "airport_overrides" (
   [code] TEXT PRIMARY KEY, [name] TEXT, [city] TEXT, [country] TEXT,
   [latitude] REAL, [longitude] REAL
);

CREATE TABLE "carrier_group" (
   [airline_id] TEXT PRIMARY KEY, [group_id] TEXT, [group_name] TEXT, [airline_name] TEXT, [airline_brand] TEXT, [group_includes] TEXT, [group_kind] TEXT
) WITHOUT ROWID;

CREATE TABLE "carrier_group_year" (
   [year] INTEGER, [group_id] TEXT, [group_name] TEXT, [airline_id] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [group_id], [airline_id], [domestic], [service_class])
) WITHOUT ROWID;

CREATE TABLE "carrier_pair_year" (
   [group_id] TEXT, [airline_id] TEXT, [year] INTEGER, [origin] TEXT, [dest] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER, [first_month] INTEGER, [last_month] INTEGER,
   [domestic_deps] INTEGER,
   PRIMARY KEY ([group_id], [airline_id], [year], [origin], [dest])
) WITHOUT ROWID;

CREATE TABLE "carriers" (
   [airline_id] TEXT, [carrier] TEXT, [carrier_entity] TEXT, [name] TEXT,
   [unique_carrier] TEXT, [unique_carrier_entity] TEXT, [unique_carrier_name] TEXT,
   [wac] TEXT, [carrier_group] TEXT, [carrier_group_new] TEXT, [region] TEXT,
   [start_date_source] TEXT, [thru_date_source] TEXT
);

CREATE TABLE "family_detail_year" (
   [family] TEXT, [year] INTEGER, [subfamily] TEXT, [group_id] TEXT, [group_name] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([family], [year], [subfamily], [group_id], [domestic], [service_class])
) WITHOUT ROWID;

CREATE TABLE "family_year" (
   [year] INTEGER, [family] TEXT, [aircraft_class] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [family], [domestic], [service_class])
) WITHOUT ROWID;

CREATE TABLE "market_band_year" (
   [year] INTEGER, [service] TEXT, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [service], [band])
) WITHOUT ROWID;

CREATE TABLE "market_name" (
   [market_id] TEXT PRIMARY KEY, [name] TEXT
) WITHOUT ROWID;

CREATE TABLE "openflights_airports" (
   "id" INTEGER, "name" TEXT, "city" TEXT, "country" TEXT, "iata_code" TEXT,
   "icao_code" TEXT, "latitude" REAL, "longitude" REAL, "altitude" REAL,
   "timezone" TEXT, "dst" TEXT, "tz" TEXT, "type" TEXT, "source" TEXT
);

CREATE TABLE "pair_distance" (
   [a] TEXT, [b] TEXT, [distance] INTEGER, [gc_distance] INTEGER,
   PRIMARY KEY ([a], [b])
) WITHOUT ROWID;

CREATE TABLE "route_band_year" (
   [year] INTEGER, [service] TEXT, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [service], [band])
) WITHOUT ROWID;

CREATE TABLE "route_year_totals" (
   [year] INTEGER, [origin] TEXT, [dest] TEXT, [deps] INTEGER, [domestic_deps] INTEGER,
   [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [origin], [dest])
) WITHOUT ROWID;

CREATE TABLE "search_index" (
   [kind] TEXT, [href] TEXT, [label] TEXT, [hint] TEXT, [terms] TEXT, [code] TEXT, [rank] INTEGER,
   PRIMARY KEY ([kind], [href])
) WITHOUT ROWID;

CREATE TABLE "t100_domestic" (
   [year] INTEGER,
   [month] INTEGER,
   [origin] TEXT,
   [origin_city_market_id] TEXT,
   [origin_wac] INTEGER,
   [origin_city_name] TEXT,
   [dest] TEXT,
   [dest_city_market_id] TEXT,
   [dest_wac] INTEGER,
   [dest_city_name] TEXT,
   [carrier] TEXT REFERENCES [carriers]([carrier]),
   [carrier_entity] TEXT REFERENCES [carriers]([unique_carrier_entity]),
   [carrier_group] TEXT,
   [distance] INTEGER,
   [class] TEXT,
   [aircraft_group] TEXT,
   [aircraft_type] TEXT REFERENCES [aircraft_types]([ac_typeid]),
   [aircraft_config] TEXT,
   [departures_performed] INTEGER,
   [departures_scheduled] INTEGER,
   [payload] INTEGER,
   [seats] INTEGER,
   [passengers] INTEGER,
   [freight] INTEGER,
   [mail] INTEGER,
   [ramp_to_ramp] INTEGER,
   [air_time] INTEGER,
   [wac] INTEGER
);

CREATE TABLE "t100_international" (
   [year] INTEGER,
   [month] INTEGER,
   [origin] TEXT,
   [origin_city_market_id] TEXT,
   [origin_wac] INTEGER,
   [origin_city_name] TEXT,
   [dest] TEXT,
   [dest_city_market_id] TEXT,
   [dest_wac] INTEGER,
   [dest_city_name] TEXT,
   [carrier] TEXT REFERENCES [carriers]([carrier]),
   [carrier_entity] TEXT REFERENCES [carriers]([unique_carrier_entity]),
   [carrier_group] TEXT,
   [distance] INTEGER,
   [class] TEXT,
   [aircraft_group] TEXT,
   [aircraft_type] TEXT REFERENCES [aircraft_types]([ac_typeid]),
   [aircraft_config] TEXT,
   [departures_performed] INTEGER,
   [departures_scheduled] INTEGER,
   [payload] INTEGER,
   [seats] INTEGER,
   [passengers] INTEGER,
   [freight] INTEGER,
   [mail] INTEGER,
   [ramp_to_ramp] INTEGER,
   [air_time] INTEGER,
   [wac] INTEGER
);

CREATE TABLE "top_market_year" (
   [ma] TEXT, [mb] TEXT, [year] INTEGER, [service] TEXT, [distance] INTEGER, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER, [year_rank] INTEGER, [overall_rank] INTEGER,
   PRIMARY KEY ([ma], [mb], [year])
) WITHOUT ROWID;

CREATE TABLE "top_route_year" (
   [a] TEXT, [b] TEXT, [year] INTEGER, [service] TEXT, [distance] INTEGER, [band] INTEGER,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER, [year_rank] INTEGER, [overall_rank] INTEGER,
   PRIMARY KEY ([a], [b], [year])
) WITHOUT ROWID;

CREATE TABLE "type_year" (
   [year] INTEGER, [aircraft_type] TEXT, [domestic] INTEGER, [service_class] TEXT,
   [deps] INTEGER, [seats] INTEGER, [passengers] INTEGER, [freight] INTEGER,
   PRIMARY KEY ([year], [aircraft_type], [domestic], [service_class])
) WITHOUT ROWID;

CREATE INDEX idx_aircraft_types_ac_typeid ON aircraft_types (ac_typeid);

CREATE INDEX idx_airport_market_market ON airport_market (market_id);

CREATE INDEX idx_carriers_carrier_entity ON carriers (carrier_entity);

CREATE INDEX idx_openflights_airports_iata ON openflights_airports (iata_code);

CREATE INDEX idx_route_year_totals_dest ON route_year_totals (dest, origin);

CREATE INDEX idx_route_year_totals_origin ON route_year_totals (origin, dest);

CREATE INDEX idx_t100_domestic_origin_date_dest ON t100_domestic (origin, year, month, dest);

CREATE INDEX idx_t100_domestic_origin_dest_year ON t100_domestic (origin, dest, year);

CREATE INDEX idx_t100_domestic_pk_nonunique ON t100_domestic (year, month, origin, dest, carrier_entity, aircraft_type, class);

CREATE INDEX idx_t100_international_origin_date_dest ON t100_international (origin, year, month, dest);

CREATE INDEX idx_t100_international_origin_dest_year ON t100_international (origin, dest, year);

CREATE INDEX idx_t100_international_pk_nonunique ON t100_international (year, month, origin, dest, carrier_entity, aircraft_type, class);

CREATE VIEW t100 AS SELECT 0 AS domestic, year, month, origin, origin_city_market_id, origin_wac, origin_city_name, dest, dest_city_market_id, dest_wac, dest_city_name, carrier, carrier_entity, carrier_group, distance, class, aircraft_group, aircraft_type, aircraft_config, departures_performed, departures_scheduled, payload, seats, passengers, freight, mail, ramp_to_ramp, air_time, wac FROM t100_international UNION ALL SELECT 1, year, month, origin, origin_city_market_id, origin_wac, origin_city_name, dest, dest_city_market_id, dest_wac, dest_city_name, carrier, carrier_entity, carrier_group, distance, class, aircraft_group, aircraft_type, aircraft_config, departures_performed, departures_scheduled, payload, seats, passengers, freight, mail, ramp_to_ramp, air_time, wac FROM t100_domestic;
