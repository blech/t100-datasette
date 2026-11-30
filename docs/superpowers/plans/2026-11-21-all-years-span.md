# All-years span on every year-axis chart: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every chart with a year axis, on the US and European sites, can show all years (the site's 1990–2025) and does so by default, with "years flown" as a zoom, so a year is the same width on every page.

**Architecture:** The server puts the site's year range on every page's `<body>` (`data-span-min`, `data-span-max`, from `datasette.yml`). `static/charts/src/span.js` holds the one default, the parsing, a reader for those attributes and the shared width cap. Each page script reads `?span=` and passes it, with the site range, to `yearDomain`. One template partial supplies the dropdown to every page.

**Tech Stack:** Datasette plugins (Python, Jinja), plain ES modules with Observable Plot, `pytest`, `node --test`.

**Spec:** No design doc: the user skipped it. The agreed design is in the "Decisions" section below.

## Decisions (agreed with the user, 2026-11-21)

- Default is **all years** everywhere; "years flown" is the zoom. The address carries `?span=flown`; no `span` means all years; old `?span=all` links still parse.
- The range for "all years" is the site's, `min_year`/`max_year` under `plugins: t100_globe` in `datasette.yml`, on the European pages too (t_avia covers 1990–2025). It replaces the European route page's own first/last years, under which "all years" did nothing.
- The dropdown is placed at the end of each page's control sentence ("…, over [all years]."), as on the family page; the route page keeps its labelled form ("Years [all years]").
- One width cap, **1200px**, for every year-axis chart (today 1000, 1100 and 1200 are mixed).
- A single-year route page (by month) still has no dropdown.

## Global Constraints

- The span dropdown's id is `year-span` on every page; options in this order: `<option value="all">all years</option><option value="flown">years flown</option>`.
- `span` is the query key everywhere (the engines page's other keys are `e`-prefixed; its span key is still `span`).
- Body attributes: `data-span-min="1990" data-span-max="2025"` (values from `year_range(datasette)`), on every page rendered from `t100_base.html`. Existing `data-min-year`/`data-max-year` attributes stay: other code reads them for other things (year menus, "first flown after").
- Width: `Math.min(box.clientWidth || 900, 1200)`, via the shared helper, never a literal.
- Numbers through `static/common/numbers.js`; no new formatting.
- Don't edit `templates/changelog.html`; tell the user if an entry is deserved.
- Port 8808 is the user's server. Check pages on your own port (e.g. 8818) from the worktree, and stop it when done.

## Setup (before Task 1)

- [ ] Create the worktree with superpowers:using-git-worktrees: branch `all-years-span` from `main` at 131c68f (which now includes post-eu-fixes), under `.claude/worktrees/all-years-span`.
- [ ] Symlink the databases into it (they are gitignored and too big to copy): `ln -s "/Users/blech/Documents (Local)/code/t100/t100.db" t100.db` and the same for `t_avia.db`, run inside the worktree. Check: `ls -la *.db` shows two links.
- [ ] Copy this plan into the worktree's `docs/superpowers/plans/` and commit it.
- [ ] Baseline: `uv run pytest -q` and `npm test` both pass before any change.

## Review Focus

1. **Old links with `?span=all`** must open as all years and the address drops `span` (it is the default). Pinned in Task 1 (`parseSpan`) and Task 3 (route page address).
2. **A page without the body attributes** (Datasette's own pages use `base.html`; a test page) must not break: `siteYears` gives NaN bounds and `yearDomain` falls back to the years given. Pinned in Task 1.
3. **Data outside the configured range** (a new year loaded before `max_year` is bumped) is shown, never dropped: already pinned by the existing `"all" still shows a year outside the range` test; keep it passing.
4. **The European route page** must now span 1990–2025 under "all years" while its year links and focus year still use the route's own years. Pinned in Task 3.
5. **An airport with no flights in the data** (`!firstYear` in `airport.js`) still shows its "No flights" message; the dropdown being present must not throw. Pinned by a step in Task 6.

---

### Task 1: The shared span helpers

**Files:**
- Modify: `static/charts/src/span.js`
- Test: `static/charts/test/span.test.js`

**Interfaces:**
- Produces (all exported from `static/charts/src/span.js`):
  - `DEFAULT_SPAN = 'all'`
  - `SPAN_OPTIONS = { all: 'all years', flown: 'years flown' }` (key order: `all`, then `flown`)
  - `parseSpan(value: string|null) -> 'all'|'flown'`: `'flown'` only for `'flown'`, otherwise `'all'`
  - `siteYears(dataset: DOMStringMap|object) -> { min: number, max: number }`: `Number(dataset.spanMin)`, `Number(dataset.spanMax)` (NaN when missing)
  - `chartWidth(box: Element) -> number`: `Math.min(box.clientWidth || 900, 1200)`
  - `yearDomain` unchanged in behaviour; its default `span` parameter becomes `DEFAULT_SPAN`.

- [ ] **Step 1: Update the tests.** Change `parseSpan accepts only the two spans…` to:

```js
test('parseSpan accepts only the two spans and defaults to all years', () => {
  assert.equal(parseSpan('all'), 'all');
  assert.equal(parseSpan('flown'), 'flown');
  assert.equal(parseSpan('junk'), 'all');
  assert.equal(parseSpan(null), 'all');
  assert.equal(DEFAULT_SPAN, 'all');
  assert.deepEqual(Object.keys(SPAN_OPTIONS), ['all', 'flown']);
});

test('siteYears reads the range from the body, NaN where it is missing', () => {
  assert.deepEqual(siteYears({ spanMin: '1990', spanMax: '2025' }), { min: 1990, max: 2025 });
  const none = siteYears({});
  assert.ok(Number.isNaN(none.min) && Number.isNaN(none.max));
  assert.deepEqual(yearDomain([2001, 2003], { span: 'all', ...none }), [2001, 2002, 2003]);
});

test('chartWidth caps every year chart at 1200px', () => {
  assert.equal(chartWidth({ clientWidth: 1600 }), 1200);
  assert.equal(chartWidth({ clientWidth: 700 }), 700);
  assert.equal(chartWidth({ clientWidth: 0 }), 900);
});
```

and import `DEFAULT_SPAN, siteYears, chartWidth` alongside the existing imports.

- [ ] **Step 2: Run and see them fail.** `node --test static/charts/test/span.test.js`. Expected: FAIL (`siteYears` not exported; `parseSpan('junk')` is `'flown'`).
- [ ] **Step 3: Implement** the interfaces above in `span.js`; update its header comment to say all years is the default.
- [ ] **Step 4: Run and see them pass.** Same command. Expected: PASS. Then `npm test`: the other suites still pass.
- [ ] **Step 5: Commit** `span.js` and its test: "Year span: all years by default, the site's range from the page, one width cap".

### Task 2: The site's range on every page, and the dropdown partial

**Files:**
- Modify: `plugins/t100_globe.py` (`extra_template_vars`, ~line 197)
- Modify: `templates/t100_base.html:22`
- Create: `templates/_span_choice.html`
- Test: `tests/test_page_frame.py`

**Interfaces:**
- Produces: template variable `nav_years` = `year_range(datasette)` (a `(min, max)` tuple), on every page rendered with a request. `<body>` gains ` data-span-min="…" data-span-max="…"` before the page's own `body_attrs`, only when `nav_years` is set. `{% include "_span_choice.html" %}` renders exactly `<select id="year-span" aria-label="Years shown"><option value="all">all years</option><option value="flown">years flown</option></select>` (no surrounding text, so each page words it).

- [ ] **Step 1: Write the failing test** `test_every_page_carries_the_site_year_range` in `tests/test_page_frame.py`: for `/`, `/airports/over-time`, `/aircraft/makers`, `/airports/europe/over-time` (use the European fixture the file or `tests/test_europe.py` already uses; skip that path if the fixture isn't available there), assert `'data-span-min="1990" data-span-max="2025"' in html`.
- [ ] **Step 2: Run it.** `uv run pytest tests/test_page_frame.py -k site_year_range -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Add `"nav_years": year_range(datasette)` to the dict `extra_template_vars` returns. In `t100_base.html`: `<body{% if nav_years %} data-span-min="{{ nav_years[0] }}" data-span-max="{{ nav_years[1] }}"{% endif %}{% block body_attrs %}{% endblock %}>`. Create the partial.
- [ ] **Step 4: Run it.** Same command: PASS. Then `uv run pytest -q`: all pass.
- [ ] **Step 5: Commit**: "Every page carries the site's year range for the charts' all-years span".

### Task 3: The pages that already have the dropdown (route, airline, family, aircraft)

**Files:**
- Modify: `static/charts/family.js` (lines ~35, 38, 50–51, 94, 103, 161–162), `static/charts/airline.js` (~45, 54, 213, 266), `static/charts/routepage.js` (~38, 40, 67, 135, 159, 312–314)
- Modify: `templates/family.html:18`, `templates/aircraft.html:19`, `templates/airline.html:31`, `templates/route.html:23` (and `templates/route_table.html` if it has a span control)
- Test: `tests/test_rollup_pages.py::test_chart_pages_offer_a_year_span_and_know_the_full_range`, `tests/test_europe.py`

**Interfaces:**
- Consumes: Task 1's `parseSpan`, `DEFAULT_SPAN`, `siteYears`, `chartWidth`; Task 2's partial and body attributes.

- [ ] **Step 1: Update the test** `test_chart_pages_offer_a_year_span_and_know_the_full_range`: for each of the three paths assert `'id="year-span"' in html`, `'data-span-min="1990"' in html and 'data-span-max="2025"' in html`, and that the `year-span` select's first option is `value="all"` (regex on the select's HTML). Add a European route to `tests/test_europe.py`, `test_a_european_route_spans_the_site_years`: a route with rows only in 2019–2020 renders `data-span-min="1990"` and `data-span-max="2025"` while its `data-min-year`/`data-max-year` are still 2019/2020.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_rollup_pages.py tests/test_europe.py -k "year_span or spans_the_site" -v`. Expected: FAIL (old ids, `flown` first).
- [ ] **Step 3: Templates.** Replace each page's span `<select>` with `{% include "_span_choice.html" %}`, keeping the wording around it ("over …." / route's `<label id="chart-span-label">Years …</label>`).
- [ ] **Step 4: Scripts.** In each of the three scripts: read the select as `$('year-span')`; the span bounds come from `siteYears(document.body.dataset)` (routepage keeps its `bounds` for the focus year, lines ~40–50, and uses `siteYears` only in `yearDomain`); the address keeps `span` only when it isn't `DEFAULT_SPAN` (`family.js` pushState, `routepage.js` pushState, `airline.js` `remember('span', value, DEFAULT_SPAN)`); the chart width is `chartWidth(box)`.
- [ ] **Step 5: Run the tests.** Step 2's command: PASS. `npm test` and `uv run pytest -q`: all pass.
- [ ] **Step 6: Check in a browser** on your own port: `/airports/SFO/LHR` shows 1990–2025 with no `span` in the address; choosing "years flown" adds `?span=flown` and the views-line links carry it; `/airports/SFO/LHR?span=all` drops `span` once drawn; `/airports/SFO/LHR/2019` has no dropdown; a European route spans 1990–2025.
- [ ] **Step 7: Commit**: "Route, airline and family charts: all years by default, over the site's range (the European route's too)".

### Task 4: The matrices drawn by `rollup.js`

**Files:**
- Modify: `static/charts/rollup.js` (state ~53–66, `pushState` ~81–95, `drawCities` ~181/209, `draw` ~276/279, `fillControls` ~308)
- Modify: `templates/rollup.html`, `templates/airline_routes.html`, `templates/airline_aircraft.html`, `templates/city_pair.html`
- Test: `tests/test_rollup_pages.py`

**Interfaces:**
- Consumes: Task 1 (`parseSpan`, `DEFAULT_SPAN`, `siteYears`, `yearDomain`, `chartWidth`), Task 2 (partial).

- [ ] **Step 1: Write the failing test** `test_every_matrix_offers_the_year_span` (parametrised over `/airports/over-time`, `/airports/routes`, `/airlines/over-time`, `/aircraft/over-time`, an airline's `/routes` and `/aircraft`, a city pair, and `/airports/europe/over-time` and `/airports/europe/routes`, with fixtures as the neighbouring tests make them): `'id="year-span"' in html`.
- [ ] **Step 2: Run it**: `uv run pytest tests/test_rollup_pages.py -k year_span -v`. Expected: FAIL.
- [ ] **Step 3: Templates.** Each matrix's first control sentence ends "…, over {% include "_span_choice.html" %}." (before its final full stop; in `rollup.html`, for the airports matrix, after the `airport_ranking(...)` call).
- [ ] **Step 4: Script.** `state.span = parseSpan(params.get('span'))`; `pushState` sets `span` when `!== DEFAULT_SPAN` and adds `'span'` to the `replaceSearch` key list; in both draws, `years = yearDomain(res.years, { span: state.span, ...siteYears(document.body.dataset) }).map(String)`; widths via `chartWidth(box)`; `fillControls` sets and binds `year-span` (change → `pushState(); draw();`). Cells for years without data stay absent: the band leaves the slot empty.
- [ ] **Step 5: Run the tests**: Step 2's command PASS; `npm test`, `uv run pytest -q` pass.
- [ ] **Step 6: Check in a browser**: `/airlines/{an airline that started after 2010}/routes` shows 36 columns with the early ones empty, labels every 5 years; "years flown" narrows it; the hover ring still lands on the hovered cell.
- [ ] **Step 7: Commit**: "Matrices: all years by default, years flown as a zoom".

### Task 5: The destinations matrices drawn by `routes.js`

**Files:**
- Modify: `static/charts/routes.js` (state ~30, `pushState` ~50–62, draws ~73/82 and ~155/173, `fillControls` ~278)
- Modify: `templates/routes.html:14–21`, `templates/city.html:14–21`
- Test: `tests/test_routes_page.py`

**Interfaces:**
- Consumes: as Task 4. `flownSpan()` (which destinations are listed) is unrelated; leave it alone.

- [ ] **Step 1: Write the failing test** `test_destinations_and_city_matrices_offer_the_year_span`: `/airports/SFO/destinations`, a city page `/airports/cities/{market}` and a European `/airports/europe/{code}/destinations` (as the file's fixtures allow) contain `id="year-span"`.
- [ ] **Step 2: Run it**: `uv run pytest tests/test_routes_page.py -k year_span -v`. FAIL.
- [ ] **Step 3: Templates**: the first control sentence ends "…, over {% include "_span_choice.html" %}.".
- [ ] **Step 4: Script**: same pattern as Task 4 Step 4 (state, `pushState` + key list, both draws' `years` and widths, bind `year-span`).
- [ ] **Step 5: Run the tests**: PASS; `npm test`, `uv run pytest -q`.
- [ ] **Step 6: Commit**: "Destinations matrices: all years by default".

### Task 6: An airport's two charts

**Files:**
- Modify: `static/charts/airport.js` (`yearAxis` ~62–67, width ~44, `overTime`'s controls and `remember` keys)
- Modify: `templates/airport.html:16–21`
- Test: `tests/test_airport_pages.py`

**Interfaces:**
- Consumes: Task 1, Task 2. `yearAxis(years)` keeps its signature; one dropdown sets both charts.

- [ ] **Step 1: Write the failing test** `test_an_airport_offers_the_year_span`: `/airports/SFO` and a European `/airports/europe/{code}` contain `id="year-span"`; `/airports/SFO/changes` does not (it has no year axis).
- [ ] **Step 2: Run it**: `uv run pytest tests/test_airport_pages.py -k year_span -v`. FAIL.
- [ ] **Step 3: Template**: the "How big" sentence ends "…, over {% include "_span_choice.html" %}." (after the European direction select where present).
- [ ] **Step 4: Script**: `yearAxis(years)` returns the domain of `yearDomain([firstYear, lastYear, ...years], { span, ...siteYears(document.body.dataset) })`, so "years flown" is still the airport's whole span and the two charts line up; span read with `parseSpan`, saved by `remember` with fallback `DEFAULT_SPAN`; `year-span` change redraws both charts; width via `chartWidth`. Bind the select only where it exists (`$('year-span')?.`), so the changes page and the no-flights branch don't throw.
- [ ] **Step 5: Run the tests**: PASS; `npm test`, `uv run pytest -q`.
- [ ] **Step 6: Check in a browser**: an airport with no flights (an unknown code that still renders) shows its message with no console error; `/airports/SFO` both charts 1990–2025.
- [ ] **Step 7: Commit**: "Airport charts: all years by default".

### Task 7: Makers, long-haul engines, and the front page's width

**Files:**
- Modify: `static/charts/makers.js` (state ~25, `pushState` ~35–42, `draw` ~49–59, `main` controls), `static/charts/engines.js` (state ~16, `pushState` ~24–30, `draw` ~46–50, controls), `static/home/main.js:136`
- Modify: `templates/aircraft_makers.html:11–16`, `templates/engines.html:11–16`
- Test: `tests/test_rollup_pages.py` (or wherever `/aircraft/makers` and `/aircraft/groups` are already tested)

**Interfaces:**
- Consumes: Task 1, Task 2.

- [ ] **Step 1: Write the failing test** `test_makers_and_engines_offer_the_year_span`: `/aircraft/makers` and `/aircraft/groups` contain `id="year-span"`.
- [ ] **Step 2: Run it**. FAIL.
- [ ] **Step 3: Templates**: each sentence ends "…, over {% include "_span_choice.html" %}.".
- [ ] **Step 4: Scripts**: makers as Task 4 (band domain from `yearDomain(res.years, …)`). Engines' x is continuous: for `'all'` set `x.domain` to `[min, max]` from `siteYears`, widened to take in any data year outside it; for `'flown'` leave the domain to the data. Both: `span` in state and address (`!== DEFAULT_SPAN`), `chartWidth(box)`. `home/main.js` `width` uses `chartWidth` (its domain is already the full range).
- [ ] **Step 5: Run the tests**: PASS; `npm test`, `uv run pytest -q`.
- [ ] **Step 6: Commit**: "Makers and long-haul engines: all years by default; one width cap".

### Task 8: Docs and the final check

**Files:**
- Modify: `README.md` (where page parameters or the chart controls are described: `span` now means `?span=flown` to zoom), `docs/site-coherence.md` (record the convention: every year-axis chart offers all years, the default, over the site's range, 1200px cap)

- [ ] **Step 1**: Update both docs; grep `README.md` for `span` and `years flown` to find the places.
- [ ] **Step 2**: `uv run pytest -q` and `npm test`: all pass. `npm run bundle` succeeds (every `script_url` entry still builds); then delete the worktree's `static/dist/`.
- [ ] **Step 3: Browser pass** on your own port over the audit's list: `/`, the four `/…/over-time` and `/airports/routes`, `/airports/SFO`, `/airports/SFO/destinations`, a city, a city pair, `/airports/SFO/LHR`, `/airlines/delta` and its `/routes` and `/aircraft`, `/aircraft/boeing-737` and one aircraft, `/aircraft/makers`, `/aircraft/groups`, and the European over-time, routes, airport, destinations and route. Each opens on 1990–2025 and "years flown" narrows it. Stop the server.
- [ ] **Step 4: Commit**: "Docs: the all-years span". Don't touch `templates/changelog.html`; tell the user an entry may be due.
