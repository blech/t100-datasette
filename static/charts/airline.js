import * as Plot from '/static/charts/vendor/plot.js';
import { setDataLink } from '/static/common/datalink.js';
import { MATRIX_MEASURES, axisLabel, measureFormat } from '/static/charts/src/matrix.js';
import { FLIGHTS, defaultFlights, settle, offeredBy } from '/static/charts/src/flights.js';
import { setMenus, offerOnly } from '/static/common/menus.js';
import { classifyRoutes, summariseRoutes, formatYearMonth, sizePoints } from '/static/charts/src/airline.js';
import { groupMembers } from '/static/charts/src/mergers.js';
import { carriedSearch } from '/static/charts/src/aircraft.js';
import { linkLegend } from '/static/common/legendlinks.js';
import { pairsGone, flownText, mostText } from '/static/charts/src/gone.js';
import { parseSpan, yearDomain, siteYears, chartWidth, DEFAULT_SPAN } from '/static/charts/src/span.js';
import { queryUrl, fetchRows } from '/static/globe/src/api.js';
import { periodRows, attachPopover } from '/static/common/popover.js';
import { attachHighlight } from '/static/common/highlight.js';
import { palette, isDark } from '/static/common/palette.js';
import { formatCount, exactCount, millionsAxis } from '/static/common/numbers.js';
import { pairLabel, setDir } from '/static/common/direction.js';

// the tallest stack, which sets the y axis's scale
const stackMax = (points, key, value = (p) => p.value) => {
  const sums = new Map();
  for (const p of points) sums.set(p[key], (sums.get(p[key]) || 0) + value(p));
  return Math.max(0, ...sums.values());
};

const group = document.body.dataset.group;
const airline = document.body.dataset.airline; // '' for a whole group, else one member of a merged group
const isGroup = Number(document.body.dataset.members) > 0; // a merged group: show who flew each route
const firstYear = Number(document.body.dataset.firstYear);
const lastYear = Number(document.body.dataset.lastYear);
const $ = (id) => document.getElementById(id);
// airport pairs with both directions together, or with dir=each each direction its own row (the changes page's choice)
const each = new URLSearchParams(location.search).get('dir') === 'each';
const minDefault = () => [...$('al-min').options].find((o) => o.defaultSelected)?.value || '1';
const word = each ? 'departures' : 'flights';
// the size chart's splits: a merged group's (or one airline's under several ids) can also split by its airlines
const SPLITS = isGroup ? ['service', 'kind', 'airline'] : ['service', 'kind'];
const SPLIT_DEFAULT = isGroup ? 'airline' : 'service'; // a group opens on its airlines

let detail = []; // carrier_group_detail's rows, or a group's carrier_member_by_year rows, which carry each airline too
let members = null; // a group's airlines in the mergers chart's order, names and colours (groupMembers)
let places = new Map();
let routes = [];
let gone = []; // pairs dropped at any point (carrier_routes_gone): dropped, or added and dropped again in between

const unit = (m) => MATRIX_MEASURES[m].toLowerCase();
const plot = (box, options, popover) => {
  const chart = Plot.plot({
    width: chartWidth(box), height: 320, marginLeft: 64,
    style: { background: 'transparent', fontSize: '12px' }, ...options,
  });
  attachHighlight(chart); // does nothing for a chart without a colour legend (airport pairs)
  box.replaceChildren(...(popover ? attachPopover(chart, popover) : [chart]));
  return chart;
};
const yearPopover = { content: (d) => ({ title: d.period, rows: d.rows }), at: (d) => [d.period, d.top] };

function yearAxis(years) {
  const shown = yearDomain(years, { span: $('year-span').value, ...siteYears(document.body.dataset) });
  const every = shown.length <= 15 ? 1 : 5;
  return { type: 'band', domain: shown.map(String), label: null, tickSize: 0, tickFormat: (d) => (Number(d) % every === 0 ? d : '') };
}

function drawSize() {
  const measure = $('al-measure').value, kind = $('al-kind').value, split = $('al-split').value;
  // the October 2002 note, for an airline whose data show it: while the chart counts all-cargo flights, whatever it measures
  if ($('reporting-note')) $('reporting-note').hidden = kind === 'passenger';
  const byAirline = split === 'airline' && members;
  const seriesOf = byAirline ? (r) => members.seriesOf.get(r.airline_id) : split === 'kind' ? (r) => r.kind : (r) => r.service;
  const data = sizePoints(detail, { measure, kind, seriesOf });
  const years = [...new Set(data.map((d) => Number(d.year)))];
  const box = $('size-chart');
  if (!data.length) { box.textContent = `No ${unit(measure)} for this selection.`; return; }
  const p = palette(isDark());
  // by airline: the survivor at the bottom and the airlines it absorbed above, in the mergers chart's colours
  const series = byAirline ? members.series : split === 'kind' ? ['passenger', 'freight'] : ['domestic', 'international'];
  const range = byAirline ? members.series.map((s) => members.colours.get(s))
    : split === 'kind' ? [p.kind.passenger, p.kind.freight] : [p.service.domestic, p.service.international];
  const chart = plot(box, {
    x: yearAxis(years), y: { ...millionsAxis(stackMax(data, 'year'), axisLabel(measure, MATRIX_MEASURES[measure])), grid: true, tickSize: 0 },
    color: { domain: series, range, legend: true },
    marks: [
      Plot.barY(data, { x: 'year', y: 'value', fill: 'series', order: series }),
      Plot.ruleY([0]),
      Plot.ruleX(periodRows(data, { key: (d) => d.year, order: series, format: measureFormat(measure, formatCount) }), Plot.pointerX({ x: 'period', strokeOpacity: 0 })),
    ],
  }, yearPopover);
  // each airline in the legend opens its page, showing the same measure for the same flights, as the airport page's legend does
  if (!byAirline) return;
  const idOf = new Map([...members.seriesOf].map(([id, name]) => [name, id]));
  const search = carriedSearch({ measure, flights: kind, service: 'all' });
  linkLegend(chart, (name) => idOf.has(name) && `/airlines/${idOf.get(name)}${search}`);
}

async function drawPairs() {
  const min = $('al-min').value;
  const { rows } = await fetchRows(queryUrl('carrier_route_counts', { group, airline, min }));
  const box = $('pairs-chart');
  if (!rows.length) { box.textContent = 'No airport pairs at that level.'; return; }
  const data = rows.map((r) => ({ year: String(r.year), pairs: r.pairs }));
  plot(box, {
    x: yearAxis(rows.map((r) => r.year)), y: { label: 'Airport pairs', grid: true, tickSize: 0 },
    marks: [
      Plot.barY(data, { x: 'year', y: 'pairs', fill: palette(isDark()).single }),
      Plot.ruleY([0]),
      Plot.ruleX(periodRows(data.map((d) => ({ ...d, series: 'Airport pairs', value: d.pairs })), { key: (d) => d.year, format: (v) => exactCount(v) }),
        Plot.pointerX({ x: 'period', strokeOpacity: 0 })),
    ],
  }, { ...yearPopover, keyOf: () => ({ kind: 'square', colour: palette(isDark()).single }) });
}

const place = (code) => places.get(code) || '';
function routeCell(r) {
  const a = document.createElement('a');
  // the route opens with this airline picked out, both ways or the way this row was flown
  a.href = `/airports/${r.origin}/${r.dest}?split=carrier&highlight=airline:${group}${each ? '&dir=out' : ''}`;
  a.textContent = pairLabel(r.origin, r.dest, each);
  a.title = `${place(r.origin)} – ${place(r.dest)}`;
  const td = document.createElement('td');
  td.className = 'left';
  const small = document.createElement('small');
  small.textContent = ` ${place(r.origin)} – ${place(r.dest)}`;
  td.append(a, small);
  return td;
}

function drawTable() {
  const status = $('al-status').value;
  const a = $('al-a').value, b = $('al-b').value, min = $('al-min').value;
  const isGone = status === 'gone';
  const shown = isGone ? gone : routes.filter((r) => r.status === status);
  if (status === 'added') shown.sort((x, y) => y.deps_b - x.deps_b);
  const pairs = { group, airline, a, b, each: each ? 'each' : '' };
  setDataLink(isGone ? 'carrier_routes_gone' : 'carrier_route_changes', isGone ? { ...pairs, min } : pairs);
  $('th-a').textContent = `${a} ${word}`;
  $('th-b').textContent = isGone ? 'Most in a year' : `${b} ${word}`;
  $('th-last').textContent = isGone ? 'Flown' : status === 'added' ? 'First flown' : 'Last flown';
  const tbody = $('change-table').tBodies[0];
  tbody.replaceChildren(...shown.map((r) => {
    const tr = document.createElement('tr');
    const cell = (text, cls) => { const td = document.createElement('td'); td.textContent = text; if (cls) td.className = cls; return td; };
    const deps = (n) => { const td = cell(formatCount(n), 'num'); td.title = `${exactCount(n)} ${word}`; return td; };
    const most = () => { const td = cell(mostText(r), 'num'); td.title = `${exactCount(r.peakDeps)} ${word} in ${r.peakYear}`; return td; };
    tr.append(routeCell(r), ...(isGroup ? [cell(r.airlines.join(', '), 'left')] : []), deps(r.deps_a),
      ...(isGone ? [most(), cell(flownText(r), 'left')] : [deps(r.deps_b), cell(formatYearMonth(status === 'added' ? r.first_ym : r.last_ym), 'left')]));
    return tr;
  }));
  if (!shown.length) tbody.innerHTML = `<tr><td class="left" colspan="${isGroup ? 5 : 4}">None.</td></tr>`;
}

async function loadChanges() {
  const a = $('al-a').value, b = $('al-b').value, min = $('al-min').value;
  // the views line's map link follows the years compared; a page without one (an old template) still gets its table
  const mapLink = $('map-link');
  if (mapLink) mapLink.href = `/airlines/${airline || group}/globe?year=${b}&compare=${a}${min === '24' ? '' : `&min=${min}`}`; // the map shows pairs, at 24 by default
  const pairs = { group, airline, a, b, each: each ? 'each' : '' };
  const [changes, goneRes] = await Promise.all([
    fetchRows(queryUrl('carrier_route_changes', pairs)),
    fetchRows(queryUrl('carrier_routes_gone', { ...pairs, min })),
  ]);
  routes = classifyRoutes(changes.rows, { min: Number(min) });
  gone = pairsGone(goneRes.rows, { a });
  const c = summariseRoutes(routes);
  const total = c.kept + c.dropped;
  const between = gone.filter((r) => r.status === 'between').length;
  $('change-summary').textContent = (total
    ? `In ${a} this airline flew ${exactCount(total)} ${each ? 'one-way routes' : 'airport pairs'} at least ${min} time${min === '1' ? '' : 's'}. By ${b}, ${exactCount(c.kept)} of them were still flown, ${exactCount(c.dropped)} were dropped, and ${exactCount(c.added)} new ones had been added.`
    : `No ${each ? 'one-way routes' : 'airport pairs'} reached ${min} flight${min === '1' ? '' : 's'} in ${a}.`)
    + (between ? ` ${exactCount(between)} more ${between === 1 ? 'was' : 'were'} added and dropped again in between.` : '');
  drawTable();
}

// links to the airline's other views keep the settings in the query (min, from and to, span)
function carryQuery() {
  for (const a of document.querySelectorAll('nav.views a')) a.search = location.search;
}

// set or clear one setting in the query, without a reload
function remember(key, value, fallback) {
  const q = new URLSearchParams(location.search);
  if (value === fallback) q.delete(key); else q.set(key, value);
  history.replaceState(null, '', `${location.pathname}${q.size ? `?${q}` : ''}`);
  carryQuery();
}

// the airline's two views share this script: over time (size and airport pairs) and what changed
async function main() {
  const hasSize = Boolean($('size-chart'));
  const hasChanges = Boolean($('change-table'));
  // old links to the changes section land on its own page now
  if (location.hash === '#changes' && !hasChanges) {
    location.replace(`/airlines/${airline || group}/changes${location.search}`);
    return;
  }
  const qs = new URLSearchParams(location.search);
  if ([...$('al-min').options].some((o) => o.value === qs.get('min'))) $('al-min').value = qs.get('min');
  if (hasSize) {
    for (const [k, label] of Object.entries(MATRIX_MEASURES)) $('al-measure').append(new Option(label.toLowerCase(), k));
    // the same names as the airport page's chart, whose airline links carry them
    const pick = (key, allowed, fallback) => (allowed.includes(qs.get(key)) ? qs.get(key) : fallback);
    $('al-measure').value = pick('measure', Object.keys(MATRIX_MEASURES), 'passengers');
    $('al-kind').value = pick('flights', FLIGHTS, defaultFlights($('al-measure').value));
    $('al-split').value = pick('split', SPLITS, SPLIT_DEFAULT);
    $('year-span').value = parseSpan(qs.get('span'));
  }
  if (hasChanges) {
    for (const sel of [$('al-a'), $('al-b')]) {
      for (let y = firstYear; y <= lastYear; y++) sel.append(new Option(String(y), String(y)));
    }
    const within = (v, d) => (Number(v) >= firstYear && Number(v) <= lastYear ? String(Number(v)) : d);
    $('al-b').value = within(qs.get('to'), String(lastYear));
    $('al-a').value = within(qs.get('from'), String(Math.max(firstYear, lastYear - 6)));
  }
  // a group's chart reads its airlines' rows, so it can split by them; they add up to what carrier_group_detail gives
  const [sizeQuery, sizeParams] = isGroup ? ['carrier_member_by_year', { group }] : ['carrier_group_detail', { group, airline }];
  if (hasSize) setDataLink(sizeQuery, sizeParams);
  try {
    const [d, airports] = await Promise.all([
      hasSize ? fetchRows(queryUrl(sizeQuery, sizeParams)) : null,
      hasChanges ? fetchRows(queryUrl('airport_labels')) : null,
    ]);
    if (d) detail = d.rows;
    // the mergers chart picks a group's survivor by the site's latest year, so the colours match it
    if (d && isGroup) members = groupMembers(detail, siteYears(document.body.dataset).max);
    if (airports) places = new Map(airports.rows.map((r) => [r.code, r.place]));
  } catch (err) {
    console.error(err);
    $(hasSize ? 'size-chart' : 'change-summary').textContent = 'Could not load the data.';
    return;
  }
  $('each')?.addEventListener('change', (e) => setDir(e.target.value));
  $('al-min').addEventListener('change', () => {
    remember('min', $('al-min').value, minDefault());
    if (hasSize) drawPairs();
    if (hasChanges) loadChanges();
  });
  if (hasSize) {
    // measure, flights and split are settled together (src/flights.js): an airline with no freight isn't offered it,
    // nor freight flights or a split by kind with no freighters
    const menus = { measure: $('al-measure'), flights: $('al-kind'), split: $('al-split') };
    const settings = () => ({ measure: menus.measure.value, flights: menus.flights.value, split: menus.split.value });
    const keep = () => {
      remember('measure', menus.measure.value, 'passengers');
      remember('flights', menus.flights.value, defaultFlights(menus.measure.value));
      remember('split', menus.split.value, SPLIT_DEFAULT);
    };
    const asked = settings();
    const offered = offeredBy(detail, { measures: Object.keys(MATRIX_MEASURES), splits: SPLITS });
    offerOnly(menus, offered);
    let current = settle(asked, null, { offered, splitDefault: SPLIT_DEFAULT });
    setMenus(menus, current);
    if (Object.keys(asked).some((k) => asked[k] !== current[k])) keep();
    for (const [key, select] of Object.entries(menus)) {
      select.addEventListener('change', () => {
        current = settle(current, settings(), { offered, splitDefault: SPLIT_DEFAULT });
        setMenus(menus, current, key);
        keep();
        drawSize();
      });
    }
    $('year-span').addEventListener('change', () => { remember('span', $('year-span').value, DEFAULT_SPAN); drawSize(); drawPairs(); });
    drawSize();
    document.addEventListener('t100:theme', () => { drawSize(); drawPairs(); });
  }
  if (hasChanges) {
    $('al-a').addEventListener('change', () => { remember('from', $('al-a').value, null); loadChanges(); });
    $('al-b').addEventListener('change', () => { remember('to', $('al-b').value, null); loadChanges(); });
    $('al-status').addEventListener('change', drawTable);
  }
  carryQuery();
  await Promise.all([hasSize ? drawPairs() : null, hasChanges ? loadChanges() : null]);
}

main();
