import * as Plot from '/static/charts/vendor/plot.js';
import { useLabelTips, attachLabelTips } from '/static/charts/labeltips.js';
import { setDataLink } from '/static/common/datalink.js';
import { buildMatrix, buildCityMatrix, shareKey, amountKey, disclosureArrows, ARROW_SLOT, matrixMeasures, FLOWN, labelMargin, textWidth, pointerReach, CODE_LABELS, placeKey, fullYears, rankYearFrom, yearTick, axisLabel, measureFormat } from '/static/charts/src/matrix.js';
import { airportTip, groupTip } from '/static/charts/src/labels.js';
import { queryUrl, fetchRows } from '/static/globe/src/api.js';
import { attachPopover } from '/static/common/popover.js';
import { formatCount } from '/static/common/numbers.js';
import { replaceSearch } from '/static/nav/src/state.js';
import { parseSpan, yearDomain, siteYears, chartWidth, DEFAULT_SPAN } from '/static/charts/src/span.js';
import { parseDir, setDir } from '/static/common/direction.js';
import { airportsBase } from '/static/common/source.js';

const origin = document.body.dataset.origin;
// a city page (/airports/cities/<market>) draws the same matrix for all of a BTS city market's airports together, named by its town
const market = document.body.dataset.market || null;
const here = market ? document.body.dataset.name : origin;
const query = market ? ['market_routes_by_year', { market }] : ['routes_by_year', { origin }];
const defaultGroup = market ? 'city' : 'airport';
const foreign = document.body.dataset.foreign === '1'; // all of a foreign airport's flights are international, so there is nothing to choose
const dir = parseDir(location.search);
const MATRIX_MEASURES = matrixMeasures(dir);
const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const pick = (key, allowed, fallback) => (allowed.includes(params.get(key)) ? params.get(key) : fallback);
const state = {
  measure: pick('measure', Object.keys(MATRIX_MEASURES), 'passengers'),
  service: foreign ? 'all' : pick('service', ['all', 'domestic', 'international'], 'all'),
  n: Number(pick('n', ['10', '25', '50'], '25')),
  group: pick('group', ['airport', 'city'], defaultGroup),
  year: null, // the year ranking the destinations, or null for all years; read from the address once the rows are in
  flown: pick('flown', FLOWN, 'ever'),
  scale: pick('scale', ['absolute', 'year', 'busiest', 'row'], 'absolute'),
  open: (params.get('open') || '').split(',').filter(Boolean),
  span: parseSpan(params.get('span')), // all years (the site's), or only those with data
};
let rows = [];
let cities = new Map();
let airportInfo = new Map();
let marketOf = new Map(); // a city page's destinations: airport code -> its market, for the city pair it opens
const far = { from: here, distances: new Map() }; // each other airport's distance from this one, for its hover text

const ROW_PX = 20;
// the years along the top: every year of the site's unless zoomed to those with data, as strings for the band scale
const shownYears = (years) => yearDomain(years, { span: state.span, ...siteYears(document.body.dataset) }).map(String);
const latestFullYear = Number(document.body.dataset.latestYear);
const firstDataYear = Number(document.body.dataset.minYear);
// which destinations are listed, judged by the data's first and last years, not the airport's own
const flownSpan = () => ({ flown: state.flown, firstYear: firstDataYear, lastYear: latestFullYear });

// the year that ranks the destinations, or null for all years; a destination dropped by the latest year has nothing to rank in it
const rankYear = () => (state.flown === 'dropped' && state.year === latestFullYear ? null : state.year);

function pushState() {
  const q = new URLSearchParams();
  if (state.measure !== 'passengers') q.set('measure', state.measure);
  if (state.service !== 'all') q.set('service', state.service);
  if (state.n !== 25) q.set('n', state.n);
  if (state.group !== defaultGroup) q.set('group', state.group);
  if (state.year !== null) q.set('year', state.year);
  if (state.flown !== 'ever') q.set('flown', state.flown);
  if (state.scale !== 'absolute') q.set('scale', state.scale);
  if (state.group === 'city' && state.open.length) q.set('open', state.open.join(','));
  if (state.span !== DEFAULT_SPAN) q.set('span', state.span);
  const s = q.toString();
  history.replaceState(null, '', `${location.pathname}${replaceSearch(location.search, ['measure', 'service', 'n', 'group', 'rank', 'year', 'flown', 'scale', 'open', 'span'], s ? `?${s}` : '')}`);
}

function drawAirports() {
  const box = $('matrix');
  box.replaceChildren();
  placeKey($('matrix-key'), null);
  const res = buildMatrix(rows, { ...state, ...flownSpan(), rankYear: rankYear() });
  if (!res.cells.length) {
    box.textContent = 'No routes to chart for this selection.';
    return;
  }
  const years = shownYears(res.years);
  const labelEvery = years.length <= 15 ? 1 : 5;
  const data = res.cells.map((c) => ({
    ...c,
    year: String(c.year),
    head: `${c.dest}${cities.get(c.dest) ? ` · ${cities.get(c.dest)}` : ''}`,
    rows: cellRows(c),
    href: routeHref(c.dest, c.year),
  }));
  const width = chartWidth(box);
  const marginLeft = 48;
  const chart = Plot.plot({
    width,
    height: res.dests.length * ROW_PX + 90,
    marginLeft,
    marginTop: 30,
    padding: 0.08,
    style: { background: 'transparent', fontSize: '12px' },
    x: { type: 'band', domain: years, label: null, axis: null },
    y: { type: 'band', domain: res.dests, axis: null },
    color: colourScale(res.cells),
    marks: [
      ...yearAxes(labelEvery),
      Plot.cell(data, { x: 'year', y: 'dest', fill: fillField(), href: 'href' }),
      Plot.cell(data, Plot.pointer({ x: 'year', y: 'dest', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, maxRadius: pointerReach({ width, marginLeft, years: years.length, rowPx: ROW_PX }) })),
      Plot.text(res.dests.map((d) => ({ dest: d, tip: airportTip(d, airportInfo, far), href: routeHref(d, rankYear()) })), {
        y: 'dest', text: 'dest', title: 'tip', href: 'href', frameAnchor: 'left', textAnchor: 'end', dx: -8, className: CODE_LABELS,
      }),
    ],
  });
  placeKey($('matrix-key'), chart);
  box.append(...attachPopover(chart, cellPopover('dest')));
}

// links keep the direction: departing here is the route's out, arriving its in
// a cell opens its route over time with its year marked, and a row's label the route with the ranking year marked, if
// any; the route's heading leads on to the other airport, and its bars down to months
// on a city page a city opens the city pair (which counts both ways), and an airport the city pair narrowed to it (?b=VNY),
// with the year marked
// on a European page a route is under /airports/europe (common/source.js)
const routeHref = (dest, year = null) => {
  if (market) return cityHref(marketOf.get(dest), year, dest) || `/airports/${encodeURIComponent(dest)}`;
  const q = new URLSearchParams([...(dir ? [['dir', dir]] : []), ...(year === null ? [] : [['year', year]])]);
  return `${airportsBase()}/${encodeURIComponent(origin)}/${encodeURIComponent(dest)}${q.size ? `?${q}` : ''}`;
};
function cityHref(other, year = null, airport = null) {
  if (!market || !other || !/^[0-9]{5}$/.test(other)) return null;
  const q = new URLSearchParams([...(airport ? [['b', airport]] : []), ...(year === null ? [] : [['year', year]])]);
  return `/airports/cities/${market}/${other}${q.size ? `?${q}` : ''}`;
}
const relative = () => state.scale !== 'absolute';
const fillField = () => ({ absolute: 'value', year: 'share', busiest: 'peak', row: 'rowPeak' }[state.scale]);
const fmtPct = (s) => `${(s * 100).toFixed(s < 0.1 ? 1 : 0)}%`;
const SCALE_LEGEND = () => ({ year: `Share of the year's ${unit()}`, busiest: `% of the year's top destination`, row: `% of the row's best year` });
const colourScale = (cells) => (relative()
  ? shareKey(Math.max(0, ...cells.map((c) => c[fillField()])), SCALE_LEGEND()[state.scale])
  : amountKey(Math.max(0, ...cells.map((c) => c.value)), axisLabel(state.measure, MATRIX_MEASURES[state.measure])));
// a matrix cell's popover rows: the amount, and the share the colour shows when it shows one
const cellRows = (c) => [
  { label: MATRIX_MEASURES[state.measure], value: measureFormat(state.measure, formatCount)(c.value) },
  ...(state.scale === 'year' ? [{ label: 'Share of the year', value: fmtPct(c.share) }] : []),
  ...(state.scale === 'busiest' ? [{ label: "Of the year's top", value: fmtPct(c.peak) }] : []),
  ...(state.scale === 'row' ? [{ label: 'Of its best year', value: fmtPct(c.rowPeak) }] : []),
];
const unit = () => MATRIX_MEASURES[state.measure].toLowerCase();

function toggle(key) {
  state.open = state.open.includes(key) ? state.open.filter((k) => k !== key) : [...state.open, key];
  pushState();
  draw();
}

function drawCities() {
  const box = $('matrix');
  box.replaceChildren();
  placeKey($('matrix-key'), null);
  const res = buildCityMatrix(rows, { ...state, ...flownSpan(), rankYear: rankYear() });
  if (!res.cells.length) {
    box.textContent = 'No routes to chart for this selection.';
    return;
  }
  const byKey = new Map(res.rows.map((r) => [r.key, r]));
  const years = shownYears(res.years);
  const labelEvery = years.length <= 15 ? 1 : 5;
  const data = res.cells.map((c) => {
    const row = byKey.get(c.row);
    const parts = c.parts ? c.parts.slice(0, 5).map((p) => ({ label: p.dest, value: measureFormat(state.measure, formatCount)(p.value) })) : [];
    const more = c.parts && c.parts.length > 5 ? [{ label: `+${c.parts.length - 5} more`, value: '' }] : [];
    const head = row.kind === 'airport' ? `${row.code}${row.name ? ` · ${row.name}` : ''}` : row.label;
    // a city's cell opens the route, that year marked, when the city has one airport; a city with several opens into them
    const href = row.kind === 'airport' ? routeHref(row.code, c.year) : cityHref(row.key, c.year) || (row.codes.length === 1 ? routeHref(row.codes[0], c.year) : `#toggle:${row.key}`);
    return { ...c, year: String(c.year), href, head, rows: [...cellRows(c), ...parts, ...more] };
  });
  // a city is its name, opening into its airports (the links); an airport under it is its code, named on hover
  const labels = res.rows.map((r) => ({
    ...r,
    text: r.kind === 'airport' ? r.code : r.label,
    href: r.kind === 'airport' ? routeHref(r.code, rankYear()) : cityHref(r.key, rankYear()) || `#toggle:${r.key}`, // ▸ still opens it
    tip: r.kind === 'airport' ? airportTip(r.code, airportInfo, far) : groupTip(r, airportInfo, far),
  }));
  const width = chartWidth(box);
  const marginLeft = labelMargin(labels.map((l) => l.text), textWidth(box)) + ARROW_SLOT;
  const chart = Plot.plot({
    width,
    height: res.rows.length * ROW_PX + 90,
    marginLeft,
    marginTop: 30,
    padding: 0.08,
    style: { background: 'transparent', fontSize: '12px' },
    x: { type: 'band', domain: years, label: null, axis: null },
    y: { type: 'band', domain: res.rows.map((r) => r.key), axis: null },
    color: colourScale(res.cells),
    marks: [
      ...yearAxes(labelEvery),
      Plot.cell(data, { x: 'year', y: 'row', fill: fillField(), href: 'href' }),
      Plot.cell(data, Plot.pointer({ x: 'year', y: 'row', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, maxRadius: pointerReach({ width, marginLeft, years: years.length, rowPx: ROW_PX }) })),
      Plot.text(labels, {
        y: 'key', text: 'text', title: 'tip', href: 'href', frameAnchor: 'left', textAnchor: 'end', dx: -8 - ARROW_SLOT,
        fontWeight: (d) => (d.kind === 'group' ? 600 : 400), fill: 'currentColor', fillOpacity: (d) => (d.kind === 'group' ? 1 : 0.65),
      }),
      disclosureArrows(Plot, labels, (d) => `${d.open ? 'Hide' : 'List'} ${d.label}'s airports`),
    ],
  });
  placeKey($('matrix-key'), chart);
  box.append(...attachPopover(chart, cellPopover('row')));
}

// the years along the top, every one or every fifth, with the year ranking the rows always shown, in bold
function yearAxes(labelEvery) {
  const ranked = rankYear() === null ? null : String(rankYear());
  const axes = [Plot.axisX({ anchor: 'top', label: null, tickSize: 0, tickFormat: (d) => (yearTick(d, labelEvery, ranked) ? d : '') })];
  if (ranked !== null) axes.push(Plot.axisX([ranked], { anchor: 'top', label: null, tickSize: 0, fontWeight: 700 }));
  return axes;
}

// a cell's popover: its row and year, its rows, and its link (a city group's toggle isn't a link to follow)
const cellPopover = (y) => ({
  content: (d) => ({ title: `${d.head} · ${d.year}`, rows: d.rows }),
  at: (d) => [d.year, d[y]],
  keyOf: () => ({ kind: 'none' }),
  link: (d) => (d.href && !d.href.startsWith('#') ? d.href : null),
});

function draw() {
  const note = $('scale-note');
  note.hidden = !relative();
  note.textContent = {
    absolute: '',
    year: `Colour shows each destination's share of ${here}'s ${unit()} in that year, counting every destination (not just those listed), not the amount itself. A route can keep its colour while carrying more if the airport grew as fast. Hover over a cell for both.`,
    busiest: `Colour compares each cell with ${here}'s top ${state.group === 'city' ? 'city' : 'destination'} that year, the one with the most ${unit()}: the top one is 100%, one with half as many ${unit()} is 50%. Each year is judged on its own, so colours show how a destination ranked then, not how much it carried. Hover over a cell for both.`,
    row: `Colour compares each cell with its own row's best year: that year is 100%, one with half as many ${unit()} is 50%. Each destination is judged on its own, so a small one is as dark at its peak as a big one, and the colours show when it grew or faded, not how big it is. Hover over a cell for both.`,
  }[state.scale];
  $('matrix-rank').value = state.year === null ? '' : String(state.year);
  $('flown-note').innerHTML = {
    ever: '',
    after: `"First flown after ${firstDataYear}" lists destinations with no flights in ${firstDataYear}, the first year of the data. Small airports and commuter routes join the data in October 2002, so many seem to start then (<a href="/about#breaks">known gaps</a>).`,
    dropped: `"Dropped by ${latestFullYear}" lists destinations with no flights in ${latestFullYear}, including any that started and stopped since ${firstDataYear}.`,
  }[state.flown];
  $('rank-note').textContent = rankYear() === null
    ? `Destinations are ranked by the measure summed over all years${state.year === null ? '' : `, as none dropped by ${latestFullYear} flew in it`}.`
    : `Destinations are ranked by the measure in ${rankYear()} alone, so ones that did not fly then are not shown.`;
  if (state.group === 'city') drawCities();
  else drawAirports();
  useLabelTips($('matrix'));
}

attachLabelTips($('matrix'), $('label-tip'));

$('matrix').addEventListener('click', (e) => {
  const a = e.target.closest && e.target.closest('a');
  const href = a && (a.getAttribute('href') || a.getAttribute('xlink:href'));
  if (href && href.startsWith('#toggle:')) {
    e.preventDefault();
    toggle(href.slice('#toggle:'.length));
  }
});

$('dir').addEventListener('change', (e) => setDir(e.target.value));

async function main() {
  setDataLink(query[0], { ...query[1], min_deps: '', dir });
  fillControls();
  try {
    const [byYear, airports] = await Promise.all([
      fetchRows(queryUrl(query[0], { ...query[1], dir })),
      fetchRows(queryUrl('airport_labels')),
    ]);
    rows = byYear.rows;
    const years = fullYears(rows, latestFullYear);
    $('matrix-rank').append(...years.map((y) => new Option(String(y), String(y))));
    state.year = rankYearFrom(location.search, { years, latest: years[0] ?? null });
    cities = new Map(airports.rows.map((a) => [a.code, a.place]));
    airportInfo = new Map(airports.rows.map((a) => [a.code, a]));
    far.distances = new Map(rows.filter((r) => r.distance).map((r) => [r.dest, r.distance]));
    marketOf = new Map(rows.map((r) => [r.dest, r.market_id]));
    $('truncated').hidden = !byYear.truncated;
  } catch (err) {
    console.error(err);
    $('matrix').textContent = 'Could not load the chart data.';
    return;
  }
  if (!rows.length) { $('matrix').textContent = `No flights ${{ '': 'to or from', out: 'from', in: 'to' }[dir]} ${here} in the data.`; return; }
  draw();
}

function fillControls() {
  const measure = $('matrix-measure');
  for (const [k, label] of Object.entries(MATRIX_MEASURES)) measure.append(new Option(label.toLowerCase(), k)); // reads mid-sentence
  measure.value = state.measure;
  if (!foreign) $('matrix-service').value = state.service;
  $('matrix-n').value = String(state.n);
  $('matrix-group').value = state.group;
  $('matrix-flown').value = state.flown;
  $('year-span').value = state.span;
  $('year-span').addEventListener('change', (e) => { state.span = e.target.value; pushState(); draw(); });
  for (const radio of document.querySelectorAll('input[name="scale"]')) {
    radio.checked = radio.value === state.scale;
    radio.addEventListener('change', () => { state.scale = radio.value; pushState(); draw(); });
  }
  $('matrix-rank').addEventListener('change', (e) => { state.year = e.target.value ? Number(e.target.value) : null; pushState(); draw(); });
  $('matrix-flown').addEventListener('change', (e) => { state.flown = e.target.value; pushState(); draw(); });
  $('matrix-group').addEventListener('change', (e) => { state.group = e.target.value; pushState(); draw(); });
  measure.addEventListener('change', (e) => { state.measure = e.target.value; pushState(); draw(); });
  if (!foreign) $('matrix-service').addEventListener('change', (e) => { state.service = e.target.value; pushState(); draw(); });
  $('matrix-n').addEventListener('change', (e) => { state.n = Number(e.target.value); pushState(); draw(); });
}

main();
