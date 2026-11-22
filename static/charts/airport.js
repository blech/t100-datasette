import * as Plot from '/static/charts/vendor/plot.js';
import { setDataLink } from '/static/common/datalink.js';
import { matrixMeasures, axisLabel, measureFormat } from '/static/charts/src/matrix.js';
import { FLIGHTS, defaultFlights, settle, offeredBy } from '/static/charts/src/flights.js';
import { setMenus, offerOnly } from '/static/common/menus.js';
import { sizeSeries, placeCounts, classifyChanges, summariseChanges, airlineList, changeSort, sortChanges } from '/static/charts/src/airport.js';
import { formatYearMonth } from '/static/charts/src/airline.js';
import { airportGone, flownText, mostText } from '/static/charts/src/gone.js';
import { shortName } from '/static/charts/src/names.js';
import { airportTip } from '/static/charts/src/labels.js';
import { queryUrl, fetchRows } from '/static/globe/src/api.js';
import { periodRows, attachPopover } from '/static/common/popover.js';
import { attachHighlight } from '/static/common/highlight.js';
import { palette, seriesColours, isDark } from '/static/common/palette.js';
import { formatCount, exactCount, millionsAxis } from '/static/common/numbers.js';
import { replaceSearch } from '/static/nav/src/state.js';
import { parseSpan, yearDomain, siteYears, chartWidth, DEFAULT_SPAN } from '/static/charts/src/span.js';
import { parseDir, countWord, cutoff, setDir } from '/static/common/direction.js';
import { countBy, isEurope, airportsBase } from '/static/common/source.js';

// the airport's two new views share this script: over time (how big, how many places) and what changed
const origin = document.body.dataset.origin;
const firstYear = Number(document.body.dataset.firstYear) || null;
const lastYear = Number(document.body.dataset.lastYear) || null;
const dir = parseDir(location.search);
const MATRIX_MEASURES = matrixMeasures(dir);
const flown = { '': 'to and from', out: 'to', in: 'from' }[dir];
// a European airport's page counts a destination by its passengers (10,000 a year both ways by default), not its flights
const EUROPE = isEurope();
const BY = countBy();
const MIN_CHOICES = EUROPE ? ['5000', '25000', '50000', '250000'] : ['1', '12', '52', '365'];
const MIN_DEFAULT = EUROPE ? '5000' : '12';
// the "at least" choices are counted one way; both ways doubles them, once stays once
const atLeast = (v) => (Number(v) === 1 ? 1 : cutoff(dir, Number(v)));
const timesWord = (v) => (EUROPE ? `${exactCount(atLeast(v))} passengers` : Number(v) === 1 ? 'once' : `${atLeast(v)} times`);
const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const pick = (key, allowed, fallback) => (allowed.includes(params.get(key)) ? params.get(key) : fallback);

const unit = (m) => MATRIX_MEASURES[m].toLowerCase();
const yearPopover = { content: (d) => ({ title: d.period, rows: d.rows }), at: (d) => [d.period, d.top] };
const plot = (box, options, popover) => {
  const chart = Plot.plot({
    width: chartWidth(box), height: 320, marginLeft: 64,
    style: { background: 'transparent', fontSize: '12px' }, ...options,
  });
  attachHighlight(chart);
  box.replaceChildren(...(popover ? attachPopover(chart, popover) : [chart]));
  return chart;
};
// the tallest stack, which sets the y axis's scale
const stackMax = (points) => {
  const sums = new Map();
  for (const p of points) sums.set(p.year, (sums.get(p.year) || 0) + p.value);
  return Math.max(0, ...sums.values());
};
// whole-number ticks for a count axis, up to `max`, no more than about eight of them (half a destination is not a thing)
const wholeTicks = (max) => {
  const step = [1, 2, 5, 10, 20, 50, 100, 200, 500].find((s) => max / s <= 8) || 1000;
  return Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => i * step);
};
// both charts run over the site's years, or zoomed to the airport's whole span (every year in it), so they line up even
// when a setting leaves years empty
function yearAxis(years) {
  const shown = yearDomain([firstYear, lastYear, ...years], { span: $('year-span').value, ...siteYears(document.body.dataset) }).map(String);
  const every = shown.length <= 15 ? 1 : 5;
  return { type: 'band', domain: shown, label: null, tickSize: 0, tickFormat: (d) => (Number(d) % every === 0 ? d : '') };
}

// the page's own settings in the address, defaults left out; the theme and anything carried stay
function remember(keys, values) {
  const q = new URLSearchParams();
  for (const [k, [v, fallback]] of Object.entries(values)) if (v !== fallback) q.set(k, v);
  const s = q.toString();
  history.replaceState(null, '', `${location.pathname}${replaceSearch(location.search, keys, s ? `?${s}` : '')}`);
}

// --- over time ---

let size = [];
let places = [];

function drawSize() {
  const measure = $('ap-measure').value, flights = $('ap-flights').value, split = $('ap-split').value;
  const res = sizeSeries(size, { measure, flights, split });
  const box = $('size-chart');
  if (!res.points.length) { box.textContent = `No ${unit(measure)} for this selection.`; return; }
  const names = split === 'airline' ? res.series.map((n) => (n === 'Other' ? n : shortName(n))) : res.series;
  const nameOf = new Map(res.series.map((n, i) => [n, names[i]]));
  const data = res.points.map((p) => ({ year: String(p.year), series: nameOf.get(p.series), value: p.value }));
  const p = palette(isDark());
  const colour = split === 'airline' ? seriesColours(names, isDark())
    : { domain: names, range: names.map((n) => (split === 'kind' ? p.kind[n] : p.service[n])) };
  const chart = plot(box, {
    x: yearAxis(res.points.map((pt) => pt.year)),
    y: { ...millionsAxis(stackMax(data), axisLabel(measure, MATRIX_MEASURES[measure])), grid: true, tickSize: 0 },
    color: { ...colour, legend: true },
    marks: [
      Plot.barY(data, { x: 'year', y: 'value', fill: 'series', order: names }),
      Plot.ruleY([0]),
      Plot.ruleX(periodRows(data, { key: (d) => d.year, order: names, format: measureFormat(measure, formatCount) }), Plot.pointerX({ x: 'period', strokeOpacity: 0 })),
    ],
  }, yearPopover);
  // each named airline in the legend opens its page, showing the same measure for the same flights
  if (split !== 'airline') return;
  const idOf = new Map([...res.links].map(([name, id]) => [nameOf.get(name), id]));
  const q = new URLSearchParams();
  if (measure !== 'passengers') q.set('measure', measure);
  if (flights !== defaultFlights(measure)) q.set('flights', flights);
  const search = q.size ? `?${q}` : '';
  for (const sw of chart.querySelectorAll('[class*="-swatch"]:not([class*="-swatches"])')) {
    const id = idOf.get(sw.textContent.trim());
    const text = [...sw.childNodes].find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
    if (!id || !text) continue;
    const a = Object.assign(document.createElement('a'), { href: `/airlines/${id}${search}`, textContent: text.textContent });
    text.replaceWith(a);
  }
}

function drawPlaces() {
  const counts = placeCounts(places, { min: atLeast($('ap-min').value), by: BY });
  const box = $('places-chart');
  if (!counts.length) { box.textContent = 'No destinations at that level.'; return; }
  const series = ['domestic', 'international'].filter((s) => counts.some((c) => c.service === s));
  const p = palette(isDark());
  const data = counts.map((c) => ({ year: String(c.year), series: c.service, value: c.count }));
  plot(box, {
    x: yearAxis(counts.map((c) => c.year)), y: { label: 'Destinations', grid: true, tickSize: 0, ticks: wholeTicks(stackMax(data)), tickFormat: (v) => exactCount(v) },
    color: { domain: series, range: series.map((s) => p.service[s]), legend: true },
    marks: [
      Plot.barY(data, { x: 'year', y: 'value', fill: 'series', order: series }),
      Plot.ruleY([0]),
      Plot.ruleX(periodRows(data, { key: (d) => d.year, order: series, format: (v) => exactCount(v) }), Plot.pointerX({ x: 'period', strokeOpacity: 0 })),
    ],
  }, yearPopover);
}

async function overTime() {
  for (const [k, label] of Object.entries(MATRIX_MEASURES)) $('ap-measure').append(new Option(label.toLowerCase(), k));
  $('ap-measure').value = pick('measure', Object.keys(MATRIX_MEASURES), 'passengers');
  $('ap-flights').value = pick('flights', FLIGHTS, defaultFlights($('ap-measure').value));
  $('ap-split').value = pick('split', ['service', 'kind', 'airline'], 'service');
  $('ap-min').value = pick('min', MIN_CHOICES, MIN_DEFAULT);
  $('year-span').value = parseSpan(params.get('span'));
  const save = () => remember(['measure', 'flights', 'split', 'min', 'span'], {
    measure: [$('ap-measure').value, 'passengers'], flights: [$('ap-flights').value, defaultFlights($('ap-measure').value)],
    split: [$('ap-split').value, 'service'], min: [$('ap-min').value, MIN_DEFAULT], span: [$('year-span').value, DEFAULT_SPAN],
  });
  // measure, flights and split are settled together (src/flights.js), once the rows show what's worth offering
  const menus = { measure: $('ap-measure'), flights: $('ap-flights'), split: $('ap-split') };
  const settings = () => ({ measure: menus.measure.value, flights: menus.flights.value, split: menus.split.value });
  setDataLink('airport_size', { origin, group: '', dir });
  try {
    const [s, p] = await Promise.all([
      fetchRows(queryUrl('airport_size', { origin, dir })),
      fetchRows(queryUrl('routes_by_year', { origin, min_deps: 1, dir })),
    ]);
    size = s.rows;
    places = p.rows;
  } catch (err) {
    $('size-chart').textContent = $('places-chart').textContent = 'Could not load the chart data.';
    return;
  }
  // an airport with no freight isn't offered it, nor freight flights or a split by kind with no freighters
  const asked = settings();
  const offered = offeredBy(size, { measures: Object.keys(MATRIX_MEASURES), splits: EUROPE ? ['service', 'kind'] : ['service', 'kind', 'airline'] });
  offerOnly(menus, offered);
  let current = settle(asked, null, { offered });
  setMenus(menus, current);
  if (Object.keys(asked).some((k) => asked[k] !== current[k])) save();
  drawSize();
  drawPlaces();
  for (const [key, select] of Object.entries(menus)) {
    select.addEventListener('change', () => {
      current = settle(current, settings(), { offered });
      setMenus(menus, current, key);
      save();
      drawSize();
    });
  }
  $('ap-min').addEventListener('change', () => { save(); drawPlaces(); });
  $('year-span').addEventListener('change', () => { save(); drawSize(); drawPlaces(); });
  document.addEventListener('t100:theme', () => { drawSize(); drawPlaces(); });
}

// --- what changed ---

let changes = [];
let airportInfo = new Map(); // code -> the airports query's row, for a destination's hover; until it loads the hover is the code alone
let sortChoice = null; // the column last asked for; each status falls back to its own default where it can't sort by it

const cell = (text, cls) => { const td = document.createElement('td'); td.textContent = text; if (cls) td.className = cls; return td; };
const word = EUROPE ? 'passengers' : countWord(dir).toLowerCase();
const deps = (n) => { const td = cell(formatCount(n), 'num'); td.title = `${exactCount(n)} ${word}`; return td; };
// a header row; a column with a sort key is a button (the busiest-airports table's), marked when the list is sorted by it
const head = (labels, { sortable = [], sorted = null, onSort = () => {} } = {}) => {
  const tr = document.createElement('tr');
  for (const [text, cls, key] of labels) {
    const th = document.createElement('th');
    th.className = cls;
    th.scope = 'col';
    if (key && sortable.includes(key)) {
      const button = Object.assign(document.createElement('button'), { type: 'button', textContent: text });
      button.addEventListener('click', () => onSort(key));
      th.append(button);
      if (key === sorted) th.setAttribute('aria-sort', 'descending');
    } else th.textContent = text;
    tr.append(th);
  }
  return tr;
};

let saveChanges = () => {};

// "dropped at any point" (airport_gone), fetched the first time it's wanted for the years, minimum and view on screen
const gone = new Map();
const goneParams = (show) => ({ origin, a: $('ap-a').value, b: $('ap-b').value, min: atLeast($('ap-min').value), show, dir });
function goneRows(show) {
  const params = goneParams(show);
  const key = JSON.stringify(params);
  if (!gone.has(key)) {
    gone.set(key, fetchRows(queryUrl('airport_gone', params)).then((res) => res.rows, (err) => { gone.delete(key); throw err; }));
  }
  return gone.get(key);
}

// the name cell: an airline group (linked unless unknown), or a destination with its city
function nameCell(show, id, name) {
  const td = cell('', 'left');
  if (show === 'airlines') {
    if (id === 'unknown') td.textContent = shortName(name);
    else td.append(Object.assign(document.createElement('a'), { href: `/airlines/${id}`, textContent: shortName(name), title: name }));
  } else {
    // the code at a fixed width, so the places beside it line up as a column of their own
    // a destination opens the route
    const code = Object.assign(document.createElement('a'), { href: `${airportsBase()}/${origin}/${id}`, textContent: id, className: 'code', title: airportTip(id, airportInfo) });
    td.append(code, Object.assign(document.createElement('small'), { textContent: name || '' }));
  }
  return td;
}

let drawing = 0;
async function drawTable() {
  const id = ++drawing;
  const show = $('ap-show').value, status = $('ap-status').value, min = atLeast($('ap-min').value);
  const a = $('ap-a').value, b = $('ap-b').value;
  const table = $('change-table');
  const sorted = changeSort(status, sortChoice);
  const third = show === 'airlines' ? 'Destinations' : 'Airlines';
  let items, columns, row;
  if (status === 'gone') {
    setDataLink('airport_gone', goneParams(show));
    try {
      items = airportGone(await goneRows(show), { min });
    } catch (err) {
      console.error(err);
      if (id === drawing) table.tBodies[0].innerHTML = '<tr><td class="left" colspan="5">Could not load the data.</td></tr>';
      return;
    }
    if (id !== drawing) return;
    columns = [[show === 'airlines' ? 'Airline' : 'Destination', 'left'], [`${a} ${word}`, 'num'], ['Most in a year', 'num', 'peak'],
      [third, show === 'airlines' ? 'num' : 'left'], [show === 'airlines' ? 'Flown here' : 'Flown', 'left', 'when']];
    row = (x) => {
      const most = cell(mostText(x), 'num');
      most.title = `${exactCount(x.peakDeps)} ${word} in ${x.peakYear}`;
      return [nameCell(show, x.code, x.name), deps(x.deps_a), most,
        show === 'airlines' ? cell(exactCount(x.places), 'num') : cell(airlineList(x.members.map(shortName)), 'left'), cell(flownText(x), 'left')];
    };
  } else {
    setDataLink('airport_changes', { origin, a, b, group: '', dir });
    items = classifyChanges(changes, { min, show }).filter((x) => x.status === status);
    const when = status === 'added' ? 'First flown' : 'Last flown';
    columns = [[show === 'airlines' ? 'Airline' : 'Destination', 'left'], [`${a} ${word}`, 'num', 'a'], [`${b} ${word}`, 'num', 'b'],
      [third, show === 'airlines' ? 'num' : 'left'], [show === 'airlines' ? `${when} here` : when, 'left', 'when']];
    row = (x) => (show === 'airlines'
      ? [nameCell(show, x.id, x.name), deps(x.deps_a), deps(x.deps_b), cell(exactCount(x.places), 'num'), cell(String(x.year), 'left')]
      : [nameCell(show, x.code, x.city), deps(x.deps_a), deps(x.deps_b), cell(airlineList(x.airlines.map(shortName)), 'left'), cell(formatYearMonth(x.ym), 'left')]);
  }
  if (EUROPE) {
    // the European data doesn't name airlines, so there's no airlines column (its fourth)
    columns.splice(3, 1);
    const withAirlines = row;
    row = (x) => { const cells = withAirlines(x); cells.splice(3, 1); return cells; };
  }
  const shown = sortChanges(items, status, sorted);
  const sortable = ['a', 'b', 'peak', 'when'].filter((k) => changeSort(status, k) === k);
  table.tHead.replaceChildren(head(columns, { sortable, sorted, onSort: (key) => { sortChoice = key; saveChanges(); drawTable(); } }));
  table.tBodies[0].replaceChildren(...shown.map((x) => {
    const tr = document.createElement('tr');
    tr.append(...row(x));
    return tr;
  }));
  if (!shown.length) table.tBodies[0].innerHTML = '<tr><td class="left" colspan="5">None.</td></tr>';
}

// the comparison in a sentence, and how many destinations came and went in between (from airport_gone)
async function summarise() {
  const a = $('ap-a').value, b = $('ap-b').value, min = $('ap-min').value;
  const c = summariseChanges(classifyChanges(changes, { min: atLeast(min), show: 'destinations' }));
  const total = c.kept + c.dropped;
  const times = timesWord(min);
  const had = EUROPE ? `had ${exactCount(total)} destination${total === 1 ? '' : 's'} with ${times} or more` : `had flights ${flown} ${exactCount(total)} airport${total === 1 ? '' : 's'} at least ${times}`;
  const text = total
    ? `In ${a} ${origin} ${had}. By ${b}, ${exactCount(c.kept)} were still served, ${exactCount(c.dropped)} were dropped and ${exactCount(c.added)} new ones had been added.`
    : EUROPE ? `No destinations had ${times} in ${a}.` : `No airports were flown ${dir ? flown : "to or from"} ${times} in ${a}.`;
  $('change-summary').textContent = text;
  const key = JSON.stringify(goneParams('destinations'));
  let between = 0;
  try {
    between = airportGone(await goneRows('destinations'), { min: atLeast(min) }).filter((x) => x.status === 'between').length;
  } catch (err) {
    console.error(err);
  }
  if (between && key === JSON.stringify(goneParams('destinations'))) {
    $('change-summary').textContent = `${text} ${exactCount(between)} more ${between === 1 ? 'was' : 'were'} added and dropped again in between.`;
  }
}

async function loadChanges() {
  const a = $('ap-a').value, b = $('ap-b').value;
  try {
    changes = (await fetchRows(queryUrl('airport_changes', { origin, a, b, dir }))).rows;
  } catch (err) {
    $('change-summary').textContent = 'Could not load the data.';
    return;
  }
  summarise();
  drawTable();
}

async function whatChanged() {
  for (const sel of [$('ap-a'), $('ap-b')]) {
    for (let y = firstYear; y <= lastYear; y++) sel.append(new Option(String(y), String(y)));
  }
  const within = (v, d) => (Number(v) >= firstYear && Number(v) <= lastYear ? String(Number(v)) : d);
  const defaultFrom = String(Math.max(firstYear, lastYear - 6));
  $('ap-b').value = within(params.get('to'), String(lastYear));
  $('ap-a').value = within(params.get('from'), defaultFrom);
  $('ap-min').value = pick('min', MIN_CHOICES, MIN_DEFAULT);
  $('ap-show').value = pick('show', ['destinations', 'airlines'], 'destinations');
  $('ap-status').value = pick('status', ['dropped', 'gone', 'added', 'kept'], 'dropped');
  sortChoice = pick('sort', ['a', 'b', 'peak', 'when'], null);
  // the sort is kept in the address only where it isn't the status's own default
  const save = () => remember(['min', 'from', 'to', 'show', 'status', 'sort'], {
    min: [$('ap-min').value, MIN_DEFAULT], from: [$('ap-a').value, defaultFrom], to: [$('ap-b').value, String(lastYear)],
    show: [$('ap-show').value, 'destinations'], status: [$('ap-status').value, 'dropped'],
    sort: [changeSort($('ap-status').value, sortChoice), changeSort($('ap-status').value, null)],
  });
  saveChanges = save;
  for (const id of ['ap-a', 'ap-b']) $(id).addEventListener('change', () => { save(); loadChanges(); });
  $('ap-min').addEventListener('change', () => { save(); summarise(); drawTable(); });
  for (const id of ['ap-show', 'ap-status']) $(id).addEventListener('change', () => { save(); drawTable(); });
  fetchRows(queryUrl('airports')).then((res) => {
    airportInfo = new Map(res.rows.map((a) => [a.code, a]));
    for (const a of $('change-table').querySelectorAll('a.code')) a.title = airportTip(a.textContent, airportInfo);
  }, (err) => console.error(err));
  await loadChanges();
}

$('dir').addEventListener('change', (e) => setDir(e.target.value));

if (!firstYear) {
  const box = $('size-chart') ? $('size-chart') : $('change-summary');
  box.textContent = `No flights ${dir ? flown : "to or from"} ${origin} in the data.`;
  if ($('places-chart')) $('places-chart').textContent = '';
} else if ($('size-chart')) {
  overTime();
} else {
  whatChanged();
}
