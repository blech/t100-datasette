# Connecting passengers on the busiest-airports table

## Intent

Show how much of a US airport's traffic is people changing planes rather than starting or ending a trip there, which is the question
behind comparing hubs like ATL and DEN with their size. The figure comes from BTS's ticket samples (DB1B quarterly, 10%, 2010 to
2025 Q2; DB1C monthly, 40%, from July 2025), built locally in `explore/cubes.duckdb`. It is the first step in bringing the
extra US data sets (DB1B/DB1C, and later the T-100 market tables 28DM/28IM) into the site's existing pages.

## Goals

- `/airports` gains a **Connecting** column, the share of domestic boardings that are connections, for one year from 2010 on.
- With domestic flights chosen, a sortable **Direct (est.)** column: the airport's domestic passengers less that share.
- The stored table holds the share as computed from the sample, not pre-scaled passenger counts (the user's preference), plus the
  raw sample size so its weight can be judged.

## Non-goals and anti-goals

- No international connecting figure: the samples hold no itinerary touching a foreign airport, so no estimate is made for
  international passengers. Direct (est.) is therefore only offered for domestic flights.
- No smoothing over gaps: before 2010, and for "all years", the column shows "–" and the note says why.
- Not abroad, not on the countries table.
- The site must still work without the table (as on Fly until it's loaded there): the query fails, the columns stay hidden.

## Approaches

1. **Store a percentage per airport-year (chosen).** `airport_connecting_year(origin, year, connecting_pct, sample_boardings)`.
   The sample rates only matter inside the build (2025 mixes 10% and 40% samples and is weighted by them there). A city's
   share is its airports' shares weighted by their T-100 passengers in the page.
2. Store scaled boardings and connecting counts (the earlier prototype). Simple to sum, but presents sample counts multiplied
   up as if they were passenger counts; rejected by the user.
3. Compute in the page from raw sample counts per source. Leaks the sample rates into the front end for no gain.

## Decided

- Built by `scripts/airport_connecting.sql` with DuckDB from `explore/cubes.duckdb` into `t100.db`; only years with all twelve
  months sampled are kept (2010–2025 now). Not in `build_database.py`/`schema.sql` while the DB1 pipeline lives in `explore/`.
- A connection is a boarding that is not the start of a trip by the directional trip break (`conn_dir`).
- Canned query `airport_connecting` (year required; empty for all years returns nothing).

## Left to the builder (calls made)

- Column placement after Load factor; a city's share is passenger-weighted; Direct (est.) for a city adds its airports' own.
- The airport page's connecting-share chart over time is a following step, not this one.
