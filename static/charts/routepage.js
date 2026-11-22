import * as Plot from '/static/charts/vendor/plot.js';
import { shortenField } from '/static/charts/src/names.js';
import { slugify } from '/static/charts/src/rollup.js';
import { buildSeries, aggregateTable, labelFor, splitsByCarrier, MEASURES, SPLITS } from '/static/charts/src/series.js';
import { formatCount, formatTons, exactCount, millionsAxis } from '/static/common/numbers.js';
import { queryUrl, fetchRows } from '/static/globe/src/api.js';
import { parseSpan, yearDomain, siteYears, chartWidth, DEFAULT_SPAN } from '/static/charts/src/span.js';
import { hasFreight } from '/static/charts/src/flights.js';
import { periodRows, attachPopover } from '/static/common/popover.js';
import { attachHighlight, parseHighlight, highlightedSeries, highlightMessage } from '/static/common/highlight.js';
import { seriesColours, isDark } from '/static/common/palette.js';
import { setDataLink } from '/static/common/datalink.js';
import { parseFocus, focusSearch } from '/static/charts/src/focus.js';
import { yearTick, axisLabel, measureFormat } from '/static/charts/src/matrix.js';
import { parseDir, routeCountWord, noFlights, setDir } from '/static/common/direction.js';
import { isEurope, airportsBase } from '/static/common/source.js';

// the tallest stack, which sets the y axis's scale
const stackMax = (points, key, value = (p) => p.value) => {
  const sums = new Map();
  for (const p of points) sums.set(p[key], (sums.get(p[key]) || 0) + value(p));
  return Math.max(0, ...sums.values());
};

const { origin, dest, year: yearText, dir } = document.body.dataset;
const year = yearText ? Number(yearText) : null;
const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
// a European route (the t_avia database) has no airlines or aircraft to split by, and its CAA years no months
const EUROPE = isEurope();
// a route's months: T-100's route_year, which t_avia names apart from its route_year table (a table shadows a query)
const MONTHS_QUERY = EUROPE ? 'route_by_month' : 'route_year';
// the server wrote the headings for this direction; changing it reloads the page
const measures = { ...MEASURES, deps: routeCountWord(dir) };
const state = {
  measure: Object.hasOwn(measures, params.get('measure')) ? params.get('measure') : 'passengers',
  split: EUROPE ? 'none' : Object.hasOwn(SPLITS, params.get('split')) ? params.get('split') : 'carrier',
  span: parseSpan(params.get('span')),
};
const bounds = { min: Number(document.body.dataset.minYear), max: Number(document.body.dataset.maxYear) }; // the route's own years (a European route's) or the site's: which year can be in focus
const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const routePath = (y) => `${airportsBase()}/${origin}/${dest}${y ? `/${y}` : ''}`;
// the route's two views share this script: over time (the chart) and the table
const onTable = !document.getElementById('route-chart');
const viewPath = (y) => `${routePath(y)}${onTable ? '/table' : ''}`;

// the year in focus: this page's own, or the one asked to be marked on the chart over time, if it's one of the data's
const asked = Number(params.get('year'));
const focus = year !== null ? String(year) : asked >= bounds.min && asked <= bounds.max ? String(asked) : null;

// links to the route's other views, years and reverse direction keep the current settings (measure, split, span),
// and a link to a chart over time the year in focus
function carryQuery() {
  for (const a of document.querySelectorAll('nav.views a, #years a, #reverse-link')) a.search = focusSearch(a.pathname, location.search, focus);
}

let allRows = [];   // the route, every year
let yearly = new Set(); // years with no months to open (a European route's CAA years)
let viewRows = [];  // the rows behind the chart and table: all years, or one year by month
const fullNames = new Map(); // short carrier name -> BTS's full name

function pushState() {
  const q = new URLSearchParams(location.search);
  q.set('measure', state.measure);
  if (!EUROPE) q.set('split', state.split);
  if (state.span === DEFAULT_SPAN) q.delete('span'); else q.set('span', state.span);
  history.replaceState(null, '', `${location.pathname}?${q}`);
  carryQuery();
}

// with one direction chosen and nothing in it (the controls stay hidden), point the way back to both, keeping the other settings
function offerBothWays() {
  if (!dir) return;
  const q = new URLSearchParams(location.search);
  q.delete('dir');
  const both = Object.assign(document.createElement('a'), { href: `${location.pathname}${q.size ? `?${q}` : ''}`, textContent: 'both directions' });
  $('status').append(' See ', both, '.');
}

function fillSelect(select, options, value) {
  for (const [k, label] of Object.entries(options)) select.append(new Option(label, k));
  select.value = value;
}

// "Highlighting Delta (incl. Northwest) · clear", or why it isn't shown; hidden when there is nothing to say
// the data behind the page, narrowed to the airline it's highlighting, if any
function dataLink() {
  const group = parseHighlight(location.search)?.id ?? '';
  if (year === null) setDataLink('route', { origin, dest, dir, group });
  else setDataLink(MONTHS_QUERY, { origin, dest, year, dir, group });
}

function highlightLine(highlight, wanted, byAirline) {
  const line = $('highlight-line');
  if (!line) return;
  const name = highlight && allRows.find((r) => r.group_id === highlight.id)?.group_name;
  const msg = highlightMessage({ highlight, name, byAirline, splitLabel: SPLITS[state.split].toLowerCase(), shown: wanted.size > 0, dir });
  line.hidden = !msg;
  if (!msg) return;
  const clear = Object.assign(document.createElement('a'), { href: '#', textContent: 'clear' });
  clear.addEventListener('click', (e) => {
    e.preventDefault();
    const q = new URLSearchParams(location.search);
    q.delete('highlight');
    history.replaceState(null, '', `${location.pathname}${q.size ? `?${q}` : ''}`);
    carryQuery();
    dataLink();
    drawChart();
  });
  // the other way, with the highlight: the reverse-direction link in the sentence below carries the query
  const other = () => Object.assign(document.createElement('a'), { href: $('reverse-link').href, textContent: $('reverse-link').textContent });
  line.replaceChildren(msg.text, ...(msg.reverse ? ['; try the other way, ', other()] : []), ' · ', clear);
}

// a series under half a percent of every bar is a pixel or two at most: it isn't named in the legend
const MIN_SHARE = 0.005;

function drawChart() {
  const monthly = year !== null;
  // an airline carried here by ?highlight= (from its own pages) is picked out, and never folded into Other
  const highlight = parseHighlight(location.search);
  const byAirline = splitsByCarrier(state.split);
  const wanted = byAirline ? highlightedSeries(viewRows, highlight, (r) => labelFor(r, state.split)) : new Set();
  // split by carrier the airline is kept as a series of its own; split by carrier and aircraft or family it may fly a
  // dozen types, so only its pairings already among the largest are picked out, and the chart keeps its shape
  // load factor counts an airline in a year it flew the route at least 12 times, as the site counts flying a route, or
  // in a month at least 4, about weekly
  const res = buildSeries(viewRows, { ...state, periodKey: monthly ? 'month' : 'year', keep: state.split === 'carrier' ? wanted : new Set(), minDeps: monthly ? 4 : 12, minShare: MIN_SHARE });
  const pinned = new Set([...wanted].filter((l) => res.series.includes(l)));
  highlightLine(highlight, pinned, byAirline);
  const box = $('route-chart-plot');
  box.replaceChildren();
  if (!res.points.length) { box.textContent = 'No data to chart for this selection.'; return; }
  const domain = monthly ? MONTHS.map((_, i) => String(i + 1)) : yearDomain(res.periods, { span: state.span, ...siteYears(document.body.dataset) }).map(String);
  const labelEvery = monthly || domain.length <= 15 ? 1 : 5;
  const data = res.points.map((p) => ({ ...p, x: String(p.period), href: monthly || yearly.has(p.period) ? null : routePath(p.period) }));
  // the year in focus, when the chart shows it: its label in bold, never left out, and a faint band behind it
  const marked = monthly ? null : parseFocus(location.search, domain);
  const x = {
    label: null, domain, tickSize: 0,
    tickFormat: (d) => (monthly ? MONTHS[Number(d) - 1] : yearTick(d, labelEvery, marked) ? d : ''),
    ...(marked === null ? {} : { axis: null }),
  };
  const mark = marked === null ? [] : [
    res.stackable ? Plot.cell([marked], { x: (d) => d, fill: 'currentColor', fillOpacity: 0.07 }) : Plot.ruleX([marked], { stroke: 'currentColor', strokeOpacity: 0.07, strokeWidth: 12 }),
    Plot.axisX({ label: null, tickSize: 0, tickFormat: x.tickFormat }),
    Plot.axisX([marked], { label: null, tickSize: 0, fontWeight: 700 }),
  ];
  const fmt = state.measure === 'load_factor' ? (v) => `${v.toFixed(1)}%` : measureFormat(state.measure, formatCount);
  const tips = periodRows(data, { key: (p) => p.x, order: res.stackable ? res.series : null, format: fmt });
  const pointer = Plot.ruleX(tips, Plot.pointerX({ x: 'period', strokeOpacity: 0 }));
  // stacked in the legend's order, biggest at the bottom and "Other" on top
  const bars = Plot.barY(data, { x: 'x', y: 'value', fill: 'series', order: res.series, ...(monthly ? {} : { href: 'href' }) });
  const marks = res.stackable
    ? [...mark, bars, Plot.ruleY([0]), pointer]
    : [...mark, Plot.lineY(data, { x: 'x', y: 'value', stroke: 'series' }), Plot.dot(data, { x: 'x', y: 'value', stroke: 'series' }), Plot.ruleY([0]), pointer];
  const chart = Plot.plot({
    width: chartWidth(box),
    height: 420,
    marginLeft: 64,
    style: { background: 'transparent', fontSize: '12px' },
    x: { ...x, type: res.stackable ? 'band' : 'point' },
    y: state.measure === 'load_factor'
      ? { grid: true, tickSize: 0, label: measures.load_factor, tickFormat: 'd', domain: [0, 100] }
      : { grid: true, tickSize: 0, ...millionsAxis(res.stackable ? stackMax(res.points, 'period') : Math.max(0, ...res.points.map((p) => p.value)), axisLabel(state.measure, measures[state.measure])) },
    color: { legend: true, ...seriesColours(res.series, isDark()) },
    marks,
  });
  if (res.stackable) attachHighlight(chart, { pinned }); // load factor's lines aren't a stack
  box.append(...attachPopover(chart, {
    content: (d) => ({ title: monthly ? `${MONTH_NAMES[Number(d.period) - 1]} ${year}` : d.period, rows: d.rows }),
    at: (d) => [d.period, d.top],
    keyOf: res.stackable ? null : (label) => ({ kind: 'line', colour: chart.scale('color').apply(label) }),
    link: (d) => (monthly || yearly.has(Number(d.period)) ? null : routePath(Number(d.period))),
  }));
  $('chart-note').textContent = monthly ? '' : `Click a bar to see that year month by month${yearly.size ? ' (not the CAA’s years, which are yearly)' : ''}.`;
}

function cell(text, className, title) {
  const td = document.createElement('td');
  td.textContent = text;
  if (className) td.className = className;
  if (title !== undefined) td.title = title;
  return td;
}

// a measured count, rounded, with the exact figure on hover
const countCell = (n, noun) => cell(formatCount(n), 'num', `${exactCount(n)} ${noun}`);
const tonsCell = (pounds) => cell(formatTons(pounds), 'num', `${exactCount(pounds)} lb`);

// a name that opens the airline's or aircraft family's own page, when the data says which it is
function linkCell(text, href, title) {
  const td = cell('', 'left');
  if (!href) { td.textContent = text; return td; }
  const a = document.createElement('a');
  a.href = href;
  a.textContent = text;
  a.title = title;
  td.append(a);
  return td;
}

// the table follows the chart's split: its name columns, and its heading
const TABLE_NAMES = { carrier: ['Carrier'], family: ['Family'], aircraft: ['Aircraft'], carrier_family: ['Carrier', 'Family'], both: ['Carrier', 'Aircraft'], none: [''] };
const TABLE_HEADINGS = { carrier: 'Carriers', family: 'Families', aircraft: 'Aircraft', carrier_family: 'Carriers and families', both: 'Carriers and aircraft', none: 'Totals' };
const NUMBER_COLUMNS = [routeCountWord(dir), 'Seats', 'Passengers', 'Load factor', 'Freight'];

function th(text, className) {
  const el = Object.assign(document.createElement('th'), { scope: 'col', className, textContent: text });
  return el;
}

function drawTable() {
  const head = document.querySelector('#route-table thead');
  const headRow = document.createElement('tr');
  headRow.append(...TABLE_NAMES[state.split].map((n) => th(n, 'left')), ...NUMBER_COLUMNS.map((n) => th(n, 'num')));
  head.replaceChildren(headRow);
  const body = document.querySelector('#route-table tbody');
  body.replaceChildren();
  for (const t of aggregateTable(viewRows, state.split)) {
    const tr = document.createElement('tr');
    const names = state.split === 'none' ? [cell('All', 'left')] : [
      ...(t.carrier !== null ? [linkCell(t.carrier, t.groupId && `/airlines/${t.groupId}`, `${fullNames.get(t.carrier) || t.carrier}: all of this airline's flying`)] : []),
      ...(t.aircraft !== null ? [linkCell(t.aircraft, t.family && `/aircraft/${slugify(t.family)}${t.groupId ? `?split=airline&highlight=airline:${t.groupId}` : ''}`, `${t.family}, all versions`)] : []),
    ];
    tr.append(
      ...names,
      countCell(t.deps, routeCountWord(dir).toLowerCase()),
      countCell(t.seats, 'seats'),
      countCell(t.passengers, 'passengers'),
      cell(t.loadFactor === null ? '–' : `${t.loadFactor.toFixed(1)}%`, 'num'),
      tonsCell(t.freight * 2000),
    );
    body.append(tr);
  }
  $('table-heading').textContent = `${TABLE_HEADINGS[state.split]}${year === null ? ', all years' : ` in ${year}`}`;
}

function drawYears(years) {
  const nav = $('years');
  nav.replaceChildren();
  const add = (href, text, current) => {
    const a = document.createElement('a');
    a.href = href;
    a.textContent = text;
    if (current) a.setAttribute('aria-current', 'page');
    nav.append(a);
  };
  if (year !== null) {
    const i = years.indexOf(year);
    if (i > 0) add(viewPath(years[i - 1]), `‹ ${years[i - 1]}`);
    add(viewPath(null), 'All years');
    if (i >= 0 && i < years.length - 1) add(viewPath(years[i + 1]), `${years[i + 1]} ›`);
  } else if (years.length) {
    add(viewPath(years.at(-1)), `Latest: ${years.at(-1)}`);
  }
  carryQuery();
}

async function main() {
  try {
    const all = await fetchRows(queryUrl('route', { origin, dest, dir }));
    allRows = all.rows;
    viewRows = allRows;
    if (year !== null) {
      const monthly = await fetchRows(queryUrl(MONTHS_QUERY, { origin, dest, year, dir }));
      viewRows = monthly.rows;
    }
    // long legal names ("Hyannis Air Service, Inc. dba Cape Air") crowd the chart and table: show short ones, keep the full as hover text
    for (const [short, full] of shortenField([allRows, viewRows], 'carrier')) fullNames.set(short, full);
  } catch (err) {
    console.error(err);
    $('status').textContent = 'Could not load the data. Try again in a moment.';
    $('route-chart-plot').textContent = '';
    return;
  }
  if (!allRows.length) {
    $('status').textContent = `${noFlights(origin, dest, dir)} in the data.`;
    carryQuery();
    offerBothWays();
    return;
  }
  const years = [...new Set(allRows.map((r) => Number(r.year)))].sort((a, b) => a - b);
  yearly = new Set(allRows.filter((r) => r.source === 'caa').map((r) => Number(r.year)));
  drawYears(years.filter((y) => !yearly.has(y))); // the year links go to months, which the CAA's years haven't
  if (year !== null && !viewRows.length) {
    $('status').textContent = yearly.has(year) ? `There are no months for ${year}: the CAA's tables are yearly.` : `${noFlights(origin, dest, dir)} in ${year}.`;
    offerBothWays();
    return;
  }
  const mapLink = $('map-link');
  if (mapLink) mapLink.href = `${airportsBase()}/${origin}/globe${year !== null ? `?year=${year}` : ''}`;
  dataLink();
  $('chart-dir').addEventListener('change', (e) => setDir(e.target.value));
  if (!EUROPE) fillSelect($('chart-split'), SPLITS, state.split);
  if (!EUROPE) $('chart-split').addEventListener('change', (e) => { state.split = e.target.value; pushState(); if (onTable) drawTable(); else drawChart(); });
  if (onTable) {
    $('route-table').hidden = false;
    drawTable();
    return;
  }
  // a route with next to no freight isn't offered it
  if (!hasFreight(allRows, 'total_freight')) {
    delete measures.freight;
    if (state.measure === 'freight') state.measure = 'passengers';
  }
  if (params.get('measure') === 'freight' && state.measure !== 'freight') pushState(); // freight there's none of
  fillSelect($('chart-measure'), measures, state.measure);
  $('chart-measure').addEventListener('change', (e) => { state.measure = e.target.value; pushState(); drawChart(); });
  document.addEventListener('t100:theme', () => drawChart());
  $('year-span').value = state.span;
  $('year-span').addEventListener('change', (e) => { state.span = e.target.value; pushState(); drawChart(); });
  $('chart-span-label').hidden = year !== null;  // a single year is shown by month; there is no span to choose
  $('route-chart').hidden = false;
  drawChart();
}

main();
