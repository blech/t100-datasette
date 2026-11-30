# Curated Airline Names Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Airline names come from a committed, editable CSV loaded at rebuild time; an ExpressJet group exists; no Python or JavaScript regex turns BTS names into display text.

**Architecture:** `data/carrier_names.csv` is loaded by `rebuild_carrier_groups`, which already fills `carrier_group.airline_name` (read by ~11 canned queries and the plugin). New `carrier_group` columns carry the short chart label (`airline_brand`) and what a merged group includes (`group_includes`, shown as "(incl. Northwest)" on group pages). Queries and JS stop transforming names. The regex code and its tests are deleted last.

**Tech Stack:** Python/sqlite3 (`build_database.py`), Datasette canned queries (`datasette.yml`), plain ES modules, pytest, `node --test`.

**Spec:** `docs/superpowers/specs/2026-11-20-carrier-names-design.md`

## Global Constraints

- Branch `airline-lifetimes`; stage explicit paths only (never `git add static` or `-A`: `static/icons/`, `.claude/`, `data/airlines.dat`, `data/related.md` and the B612 font are the user's untracked files and stay untracked).
- No logos/icons work: nothing under `static/icons/` is tracked, no submodules.
- Do not edit `templates/changelog.html`.
- Port 8808 is the user's server: never stop it; use 8818 for your own, and never run a rebuild against `t100.db` (work on a copy in the scratchpad).
- New tables/columns must exist on the Fly volume before a code deploy: `carrier_group.airline_brand` and `group_includes` are added through `_ADDED_COLUMNS` (see Task 3) and the final report says so.
- Numbers go through `static/common/numbers.js`; no `#rrggbb` literals outside the allowed colour files.
- Keep README.md in step.
- Commit trailers on every commit: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01B6VfZVXHEiMDPptrszqb5G`.

## Review Focus

- An airline with no row in `carrier_names.csv` (or a blank `name`) falls back to its BTS name; a blank `brand` falls back to `name`.
- Names with commas, quotes or non-ASCII ("AeroMéxico", `Hyannis, Inc.`) survive the CSV round trip.
- A database made before this change (no `airline_brand` column) still opens and rebuilds.
- Two airlines with the same display name stay distinguishable on a chart.
- The ExpressJet group appears on `/airlines/mergers`, on `/airlines/expressjet`, and its two members keep their own pages.
- The front page chart keeps its labels ("Delta", "American", "United", "Southwest").
- `/airlines/21351` (Volaris) still reads "Volaris" in the breadcrumb and footnote with the regexes gone, and its page still says "Listed by BTS as Concesionaria Vuela … (Volaris)" under the heading.
- A group page reads "Delta (incl. Northwest)" in its heading and title; chart and matrix labels read "Delta".

---

### Task 1: Merge the names branch and make its inputs reproducible

**Files:**
- Merge: branch `airline-names-logos` (adds `scripts/build_carrier_logos.py`, `data/airlines_overrides.csv`, `plugins/t100_render_links.py` change, `.gitignore` exception).
- Modify: `.gitignore` (track `source_downloads/airlines-codes-airlines.dat` and `source_downloads/list-of-airline-codes-wikipedia.tsv` only); `scripts/build_carrier_logos.py`.
- Create (tracked): the two files above, copied byte-for-byte from the untracked `source_downloads/` (they already are there).

**Interfaces:**
- Produces: a clean merge; the script's `DAT`/`WIKI` paths unchanged.

- [ ] **Step 1:** `git merge airline-names-logos --no-ff` (message "Merge airline-names-logos: the carrier_logo matcher"); resolve conflicts in `.gitignore` by keeping both sides. Run `uv run pytest -q`; Expected: all pass.
- [ ] **Step 2:** In `.gitignore`, under the `source_downloads/` rule add `!source_downloads/airlines-codes-airlines.dat` and `!source_downloads/list-of-airline-codes-wikipedia.tsv` (use the `source_downloads/*` form so the exceptions take effect). Run `git status --short source_downloads`; Expected: exactly those two files shown as untracked-and-addable, the zips and `.asc` files not shown.
- [ ] **Step 3:** In `scripts/build_carrier_logos.py`, make `shutil.rmtree(SS_DIR)` run only when soaring-symbols was found (`if ss and SS_DIR.exists()`), so a run without the checkout leaves existing icons alone. Add `tests/test_build_carrier_logos.py::test_a_missing_soaring_symbols_checkout_leaves_icons_alone` (import the script's `main` via `importlib`, point `SOARING_SYMBOLS` at an empty dir and the DB at a tiny fixture DB with one `carriers` row, create a sentinel file under a temp `SS_DIR`, assert it survives). Run it first and see it fail, then pass.
- [ ] **Step 4:** Commit: `git add .gitignore source_downloads/airlines-codes-airlines.dat source_downloads/list-of-airline-codes-wikipedia.tsv scripts/build_carrier_logos.py tests/test_build_carrier_logos.py`.

### Task 2: The ExpressJet group

**Files:**
- Modify: `data/carrier_groups.csv`
- Test: `tests/test_rollups.py`

**Interfaces:**
- Produces: group id `expressjet`, name "ExpressJet", airline ids `20374` and `20366`.

- [ ] **Step 1: Write the failing test** `test_the_shipped_groups_file_joins_the_two_expressjet_airlines`: read `data/carrier_groups.csv` with `csv.DictReader`; assert rows for `20374` and `20366` both have `group_id == "expressjet"`; assert no group id in the file is numeric.
- [ ] **Step 2:** Run it; Expected: FAIL (no such rows).
- [ ] **Step 3:** Append two rows: `20374,expressjet,ExpressJet,Britt Airways then Continental Express then ExpressJet; BTS id to 2011` and `20366,expressjet,ExpressJet,Atlantic Southeast Airlines; took the ExpressJet name and Britt's flying in 2012; flew to 2022 (aha! from 2021)`.
- [ ] **Step 4:** Run the test and `uv run pytest tests/test_rollups.py -q`; Expected: PASS.
- [ ] **Step 5:** Commit `data/carrier_groups.csv tests/test_rollups.py`.

### Task 3: Names in the database

**Files:**
- Modify: `build_database.py` (`carrier_group` schema line ~98, `_ADDED_COLUMNS` line ~219, `rebuild_carrier_groups`), `schema.sql` (regenerate, do not hand edit; follow how the file is generated), `data/carrier_groups.csv` (`group_name` becomes the plain name and a new `includes` column holds the rest: `Northwest`, `Continental`, `TWA, US Airways, America West`, `AirTran`, `Virgin America`; ExpressJet's is blank).
- Create: `data/carrier_names.csv` (header only for now: `airline_id,name,brand,source,note`).
- Test: `tests/test_rollups.py`, `tests/test_schema_check.py` if it pins columns.

**Interfaces:**
- Produces: `rebuild_carrier_groups(conn, groups_path=None, names_path=None) -> int`. `carrier_group` rows become `(airline_id, group_id, group_name, airline_name, airline_brand, group_includes)`; `group_includes` is the groups file's `includes` text (empty for an unlisted airline). For an airline in `names_path`: `airline_name = name or BTS name`, `airline_brand = brand or airline_name`. For an unlisted airline (not in `carrier_groups.csv`): `group_name = airline_name`. For a listed one: `group_name` from `carrier_groups.csv`, unchanged.

- [ ] **Step 1: Write failing tests** in `tests/test_rollups.py`, using `add_carriers` and temp CSVs via `tmp_path`:
  - `test_an_airlines_name_comes_from_the_names_file`: carrier `("1","e1","Hyannis Air Service, Inc. dba Cape Air")`, names file row `1,Cape Air,,curated,` → `airline_name == "Cape Air"`, `airline_brand == "Cape Air"`, `group_name == "Cape Air"`.
  - `test_a_brand_in_the_names_file_is_kept`: row `2,"Delta Air Lines",Delta,curated,` → brand "Delta", name "Delta Air Lines".
  - `test_an_airline_missing_from_the_names_file_keeps_its_bts_name`: no row → name and brand equal the BTS name.
  - `test_names_with_commas_quotes_and_accents_survive`: `3,"Aero, ""Méx"" Inc",,curated,`.
  - `test_a_listed_group_keeps_the_group_name_from_the_groups_file`: groups file row for airline 4 (`includes` "Northwest") → `group_name` is the groups file's plain name, `group_includes == "Northwest"`, `airline_name` is the names file's.
  - `test_a_database_made_before_the_brand_column_still_rebuilds`: create `carrier_group` with the old four columns in a fresh DB, call `create_schema`, assert `airline_brand` and `group_includes` now exist (this exercises `_ADDED_COLUMNS`).
- [ ] **Step 2:** Run them; Expected: FAIL (no `names_path` argument, no column).
- [ ] **Step 3:** Implement in `build_database.py`: add `[airline_brand] TEXT, [group_includes] TEXT` to the `carrier_group` CREATE and both to `_ADDED_COLUMNS`; load `names_path or DATA_DIR / "carrier_names.csv"` with `csv.DictReader` (missing file means no names, not an error); build rows as in Interfaces; change the INSERT to six placeholders. Regenerate `schema.sql` the way the repo does (see `schema.sql` header / `tests/test_schema_check.py`).
- [ ] **Step 4:** In `data/carrier_groups.csv` set each `group_name` to the plain name (`Delta`, `United`, `American`, `Southwest`, `Alaska`) and add the `includes` column (header `airline_id,group_id,group_name,includes,note`; the loader reads by header name). Run `uv run pytest -q`; fix any test that asserted the old "(incl. …)" text by updating its expectation to the plain name (list them in the commit message).
- [ ] **Step 5:** Run `uv run pytest -q`; Expected: PASS. Commit `build_database.py schema.sql data/carrier_names.csv data/carrier_groups.csv tests/` (explicit paths).

### Task 4: Seed `carrier_names.csv` and the review gate

**Files:**
- Create: `data/carrier_names.csv` (filled); a throwaway script in the scratchpad directory, NOT committed.
- Test: `tests/test_carrier_names_file.py`

**Interfaces:**
- Consumes: the user's `t100.db` read-only (`carrier_logo`, `carrier_group_year`, `carriers`), the old regex code from `git show e36f6e8:plugins/t100_globe.py` (`short_airline_name`, `short_name`) and `git show e36f6e8:static/home/src/airlines.js` (`brand`).
- Produces: one row per `airline_id` that has rows in `carrier_group_year`, sorted by passengers descending.

- [ ] **Step 1: Write the failing test** `tests/test_carrier_names_file.py`:
  - `test_every_row_has_an_id_and_a_name`; ids are unique; `source` is `curated` or `generated`.
  - `test_the_ids_are_the_ones_carrier_groups_know` (every `airline_id` in `carrier_groups.csv` has a names row).
  - `test_no_two_airlines_share_a_name_unless_in_one_group` (names unique across rows, except rows whose ids share a `group_id` in `carrier_groups.csv`).
  - `test_volaris_expressjet_and_cape_air_are_named_as_people_know_them`: 21351 → "Volaris"; 20374 and 20366 present; `Hyannis` id present with a name not containing "Inc" or "dba".
- [ ] **Step 2:** Run; Expected: FAIL (file empty).
- [ ] **Step 3:** Write the scratchpad generator (read-only on `t100.db`, `sqlite3.connect("file:t100.db?mode=ro", uri=True)`): for each airline id: `name` = `carrier_logo.friendly_name` where `confidence IN ('good','override')`, `source=curated`; else the old `short_name` of the BTS name, `source=generated`. `brand` = old `brand(name)` when it differs from `name`, else blank. Where two ids share a `name` and are not in one group, suffix the later (smaller) one ` (<airline_id>)`. For 20374 use name "Britt Airways / ExpressJet", brand "ExpressJet"; for 20366 "Atlantic Southeast / ExpressJet", brand "ExpressJet" (note: `ExpressJet group, see carrier_groups.csv`). Use `csv.writer` with `QUOTE_MINIMAL`, UTF-8, `\n` newlines.
- [ ] **Step 4:** Run the generator, then the new tests and `uv run pytest -q`; Expected: PASS.
- [ ] **Step 5:** Commit `data/carrier_names.csv tests/test_carrier_names_file.py`.
- [ ] **Step 6 (REVIEW GATE, human):** Print the top 100 rows by passengers (id, name, brand, source) and stop for the user to read and edit `data/carrier_names.csv`. Continue only after they say it is ready; re-run `uv run pytest tests/test_carrier_names_file.py -q` after their edits and commit their changes as they left them.

### Task 5: Queries and JS use the stored brand

**Files:**
- Modify: `datasette.yml` (`top_carriers`, `top_carrier_history`, `carrier_member_by_year`), `static/home/src/airlines.js`, `static/charts/src/mergers.js`, `static/home/main.js` if it calls `brand`, `README.md` (the three queries' columns).
- Test: `tests/test_rollup_queries.py`, `tests/test_home_queries.py`, `static/home/test/airlines.test.js`, `static/charts/test/mergers.test.js`.

**Interfaces:**
- Produces: each of the three queries returns an extra `airline_brand` column (`COALESCE(g.airline_brand, g.airline_name, <old fallback>)`). `passengerBands` and `airlineLines` (`static/home/src/airlines.js`) and `mergerBands` (`static/charts/src/mergers.js`) take their series label from `row.airline_brand`, not `brand(row.airline_name)`.

- [ ] **Step 1: Write failing tests:** Python: for each query, a row for an airline whose names file brand is "Delta" returns `airline_brand == "Delta"` and `airline_name == "Delta Air Lines"`. JS: `passengerBands` and `mergerBands` fixtures supply `airline_brand`; assert series labels equal it and ignore `airline_name` (give `airline_name` a different value to prove it).
- [ ] **Step 2:** Run (`uv run pytest tests/test_rollup_queries.py tests/test_home_queries.py -q`, `node --test static/home/test/airlines.test.js static/charts/test/mergers.test.js`); Expected: FAIL.
- [ ] **Step 3:** Add the column to the three queries; change the two JS modules; delete `brand` and `shortAirlineName` from `static/home/src/airlines.js` and update imports.
- [ ] **Step 4:** Run both suites; Expected: PASS (update only the expectations that encoded the old transformation, e.g. the `brand('Northwest Airlines Inc.')` test).
- [ ] **Step 5:** Commit `datasette.yml static/home static/charts/src/mergers.js README.md tests static/*/test` (explicit file paths).

### Task 6: Remove the regexes from the plugin

**Files:**
- Modify: `plugins/t100_globe.py` (delete `LEGAL_ENDING`, `short_airline_name`, `DBA`, `FORMER`, `MAINLINE_BRANDS`, `LEGAL_ENDINGS`, `ROOMY`, `short_name`; stop calling them at the lines near 376, 496, 716, 1091, 1108, 1168; the `re.sub(r"\s*\(incl\..*?\)"…)` at ~716).
- Delete: `tests/test_short_names.py`; remove `short_airline_name` tests from `tests/test_home_stories.py`.
- Modify: `templates/_foreign_airline_note.html`, `templates/airline.html`, `templates/airline_changes.html`, `templates/airline_routes.html`, `templates/airline_aircraft.html`, `templates/airline_globe.html` (whichever show the heading or title), `plugins/t100_globe.py` `resolve_airline`/`airline_crumbs`: the "short name" is simply `name`; `resolve_airline` also returns `includes` (the group's `group_includes`, "" for a single airline) and `bts_name` (for a single airline: `SELECT MIN(unique_carrier_name) FROM carriers WHERE airline_id = ?`; "" for a group), and each member gets `bts_name` the same way.
- Test: `tests/test_views_pages.py` (the Volaris tests from commit e36f6e8 stay and must still pass, with the fixture's `carrier_group.airline_name` set to "Volaris").

**Interfaces:**
- Produces: `resolve_airline` returns `name` (display-ready), `includes`, `bts_name`; the `short_name` key is removed. A group page's `<h1>` and `<title>` read `name` plus ` (incl. {{ includes }})` when `includes` is set (the suffix in `<span class="includes">`); "One of the airlines counted together as" links to the group with the same suffix; breadcrumbs use plain `name`. A single airline's page shows `<p class="related" id="full-name">Listed by BTS as {{ bts_name }}</p>` under the heading when `bts_name` differs from `name`, rendered by the server.

- [ ] **Step 1: Change tests first:** add `test_a_group_page_says_what_it_includes` (put two airlines in group `delta` with `group_includes` "Northwest"; `/airlines/delta` has `Delta` and `(incl. Northwest)` in the `<h1>` and `<title>`; the breadcrumb has `Delta` without the suffix) and `test_a_single_airlines_page_names_it_as_bts_does` (`/airlines/21351` contains `Listed by BTS as Concesionaria Vuela Compania De Aviacion SA de CV (Volaris)` rendered in the HTML, not by script; a group page has no such line). Update the Volaris fixture (`put_volaris`) so `carrier_group.airline_name` is `"Volaris"` and the `carrier_group_year.group_name` is `"Volaris"`; the breadcrumb and footnote assertions stay. Add `test_the_plugin_has_no_name_regexes` that reads `plugins/t100_globe.py` and asserts it contains none of `LEGAL_ENDING`, `short_name`, `short_airline_name`, `dba`.
- [ ] **Step 2:** Run `uv run pytest tests/test_views_pages.py tests/test_home_stories.py -q`; Expected: FAIL on the new assertion only.
- [ ] **Step 3:** Delete the code and update the call sites; `carrier_shares` uses `r["airline_name"]` directly; the group-name site at ~716 uses `r["group_name"]`.
- [ ] **Step 4:** `uv run pytest -q`; Expected: PASS.
- [ ] **Step 5:** Commit the touched files by explicit path.

### Task 7: Remove the regexes from the JavaScript

**Files:**
- Delete: `static/charts/src/names.js`, `static/charts/test/names.test.js`.
- Modify: `static/charts/airline.js`, `airlineglobe.js`, `airport.js`, `family.js`, `rollup.js`, `routepage.js`, `static/charts/src/airline.js` (stop importing `shortName`/`shortNames`/`shortenField`; use the names the queries return; delete `nameHeading`'s shortening in `airline.js`: the server now renders the heading and the "Listed by BTS as" line (Task 6); member links keep `title` set from the server-rendered `bts_name`).
- Test: update `static/charts/test/*.test.js` that imported or asserted the shortening; add `static/charts/test/no-name-regexes.test.js`.

**Interfaces:**
- Consumes: Tasks 3 to 6: every `airline_name`, `group_name` and `carrier` string reaching the browser is display-ready.
- Collision handling: none in the browser; the seeded CSV keeps names distinct (Task 4).

- [ ] **Step 1: Write the failing test** `no-name-regexes.test.js`: read the source of every file under `static/charts/*.js`, `static/charts/src/*.js`, `static/home/**/*.js` (excluding `vendor`, `dist`, `test`) and assert none contains `shortName`, `shortNames`, `shortenField`, `shortAirlineName`, `LEGAL_ENDINGS` or the string `names.js`.
- [ ] **Step 2:** `node --test static/charts/test/no-name-regexes.test.js`; Expected: FAIL listing the files.
- [ ] **Step 3:** Remove imports and calls one file at a time; where a label was shortened (`airport.js` series, `rollup.js` `shorts`, `routepage.js` `fullNames` hover text), use the incoming string; delete now-dead hover logic. Delete `names.js` and its test.
- [ ] **Step 4:** `npm test`; Expected: PASS. `uv run pytest -q`; Expected: PASS.
- [ ] **Step 5:** Commit by explicit path.

### Task 8: Verify end to end, document

**Files:**
- Modify: `README.md` (tables: `carrier_group.airline_brand`; data files: `carrier_names.csv`, `airlines_overrides.csv`, the matcher script and its two source files; the Mergers and airline pages' names), `docs/site-coherence.md` only if it describes names.

- [ ] **Step 1:** Copy the database: `cp t100.db <scratchpad>/t100-names.db` (large; check free space first with `df -h`), run `uv run python -c "import sqlite3, build_database as b; c=sqlite3.connect('<scratchpad>/t100-names.db'); print(b.rebuild_carrier_groups(c)); print(b.rebuild_carrier_group_year(c))"`. Expected: counts match the live database's `carrier_group` (1775) and `carrier_group_year` row counts. (Correction, 2026-11-26: those two are not enough, since `aircraft_carrier_year`, `airport_carrier_dir_year`, `family_detail_year` and `carrier_pair_year` copy group ids or names and `search_index` reads them. `scripts/rebuild_names.py` rebuilds all seven.)
- [ ] **Step 2:** Start your own server on 8818 against the copy (`uv run datasette --port 8818 .` with the copy's path arranged as the repo expects; do not touch 8808), then in the browser check: front page chart labels unchanged; `/airlines/over-time` (group labels "Delta", "ExpressJet"); `/airlines/mergers` (ExpressJet appears, nothing broken); `/airlines/expressjet`, `/airlines/20374`, `/airlines/20366`, `/airlines/21351` (breadcrumb "Volaris"). Stop 8818.
- [ ] **Step 3:** `uv run pytest -q` and `npm test`; Expected: all pass. Run `npm run bundle` once to confirm the bundle builds without `names.js`, then delete `static/dist/`.
- [ ] **Step 4:** Update README; commit by explicit path.
- [ ] **Step 5:** Report to the user: new column `carrier_group.airline_brand` and `data/carrier_names.csv` must be rebuilt on the Fly volume (all seven name tables: `scripts/rebuild_names.py --update-file`, then `scripts/apply_derived_tables.py` on the volume, then restart) before the deploy, or the post-deploy smoke check will fail; the visible loss of "(incl. …)" in group names; a changelog entry is theirs to write.
