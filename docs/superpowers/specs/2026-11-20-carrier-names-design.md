# Curated airline names, in place of regexes (design)

Approved in conversation 2026-11-18 to 2026-11-20 (short design; the user approved the approach and each call below).

## Intent
BTS names airlines by legal entity ("Concesionaria Vuela Compania De Aviacion SA de CV (Volaris)"). Today two regex rulesets (Python `short_name`, JS `shortName`/`brand`) turn those into presentable text at display time. They disagree with the curated `carrier_logo.friendly_name` on about half of the airlines in the table (228 of 429), they exist twice, and fixing a name means adding another regex pass. The names should be data the user can edit, with no regexes in the code.

## Goals
- Every airline name shown on the site comes from a committed CSV loaded at rebuild time, so a wrong name is fixed by editing one row.
- No code (Python or JavaScript) turns BTS names into display text with a regex. `static/charts/src/names.js` goes; so do `short_airline_name`, `short_name` and `brand()`.
- An ExpressJet group joins airline ids 20374 (Britt / Continental Express / ExpressJet, to 2011) and 20366 (Atlantic Southeast, then ExpressJet, to 2022).
- `airline-names-logos` is merged, and what it needs to rebuild the names (two small source files, the overrides CSV) is tracked.

## Non-goals
- Logos and icons. Nothing on the site uses them yet; no `static/icons`, no submodules (the submodule idea is parked for later; the licence of `Jxck-S/airline-logos` is unsettled).
- Time-varying names (one name per airline id; the ExpressJet group is how that case is handled).
- Re-matching airlines to external code lists (the script stays, as provenance).

## Anti-goals
- The front-page airline chart must not change its labels ("Delta", not "Delta Air Lines").
- A rebuild on a database without the new CSV rows must not lose names: an airline missing from the CSV falls back to its BTS name.

## Approaches considered
1. **Names in a join at query time** (`carrier_logo` joined into every canned query). Rejected: `carrier_logo` is built from untracked inputs and is not in `build_database.py`, the test schema or the Fly volume.
2. **Names in a committed CSV, loaded by `rebuild_carrier_groups`** (chosen). `carrier_group.airline_name` is already what ~11 queries and the plugin read, so most call sites change not at all. Reproducible, testable, editable.
3. **Keep the regexes, add overrides on top.** Rejected by the user: stacking passes is the problem.

## The design
- `data/carrier_names.csv`: `airline_id,name,brand,source,note`. `name` is the display name; `brand` is the short series label for charts (blank means the same as `name`); `source` is `curated` (from `carrier_logo` confidence good/override) or `generated` (the old regex output, run once and reviewed). Seeded once from the existing database by a throwaway script that is not committed.
- `carrier_group` gains `airline_brand`. `airline_name` becomes the display name (CSV, else BTS name). An unlisted airline's `group_name` is its display name.
- `data/carrier_groups.csv` keeps the plain group name in `group_name` and gains an `includes` column ("Northwest"); `carrier_group.group_includes` carries it. Group pages show "Delta (incl. Northwest)" in their heading and title and when other pages say a pair is counted together, because it tells a reader this is a group, not a successor airline; charts and matrices use the plain name. (User's call, 2026-11-20.)
- The BTS name stays on a single airline's page as "Listed by BTS as …", rendered by the server (User's call, 2026-11-20).
- Queries that feed the front-page chart and the Mergers page return `airline_brand`; their JS uses it where it called `brand()`.
- Duplicates: where two airline ids with flights share a name, the seed script suffixes the airline id so labels stay distinct; the user can edit.
- Review gate: the user reads the top ~100 airlines by passengers in the CSV and edits before the final commit.

## Left to the builder
Exact test fixtures, the throwaway seeding script, and which JS call sites use `name` or `brand`.
