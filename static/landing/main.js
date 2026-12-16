import { queryUrl, fetchRows } from '/static/globe/src/api.js';
import { setDataLink } from '/static/common/datalink.js';
import { replaceSearch } from '/static/nav/src/state.js';
import { sortLabels, lowerFirst, topBy, parseState, toSearch, TABLE_PATHS, airportHref, loadFactor, matrixSearch, groupCities, yearLabel, countryHref, cityHref, splitAirports, sumOf, withConnecting, connectingOf, effectiveSort } from './src/table.js';
import { exactCount } from '/static/common/numbers.js';
import { splitSmall, othersLabel } from '/static/common/small.js';
import { cell, countCell, tonsCell, percentCell, link } from './src/cells.js';
import { airportTip, groupTip } from '/static/charts/src/labels.js';
import { parseDir, setDir } from '/static/common/direction.js';

const minYear = Number(document.body.dataset.minYear);
const maxYear = Number(document.body.dataset.maxYear);
const state = parseState(location.search, minYear, maxYear, location.pathname); // the grouping is the address's: /airports/cities
const $ = (id) => document.getElementById(id);

let rows = [];
let hasConnecting = false; // the airport_connecting query needs a table built locally from the ticket samples; without it, no columns
let airportInfo = new Map(); // code -> name, ICAO code and city, for the hovers; until it loads they show the code alone
const open = new Set(); // the cities opened to list their airports
let loadSeq = 0;

const dir = parseDir(location.search);
const abroad = state.region === 'abroad';
const labels = sortLabels(dir, abroad);
const word = lowerFirst(labels.deps);
$('dir').addEventListener('change', (e) => setDir(e.target.value));

function render() {
  // Connecting for the US airports and cities when the table is there; Direct (est.) only for domestic flights (see withConnecting)
  const showConnecting = hasConnecting && !abroad;
  const showDirect = showConnecting && state.service === 'domestic';
  $('connecting-col').hidden = !showConnecting;
  $('direct-col').hidden = !showDirect;
  $('connecting-note').hidden = !showConnecting;
  const connectingCells = (r) => [
    ...(showConnecting ? [percentCell(r.connecting_pct ?? null)] : []),
    ...(showDirect ? [r.direct == null ? cell('–', 'num') : countCell(r.direct, 'direct passengers (estimate)')] : []),
  ];
  const sort = effectiveSort(state.sort, rows); // ranking by direct passengers needs their figures: without them, by passengers
  for (const th of document.querySelectorAll('th[data-sort]')) {
    if (th.dataset.sort === sort) th.setAttribute('aria-sort', 'descending');
    else th.removeAttribute('aria-sort');
  }
  $('heading').textContent = `Busiest ${{ city: 'cities', country: 'countries' }[state.group] || 'airports'}${abroad ? ' abroad' : ''} by ${lowerFirst(labels[sort])}, ${yearLabel(state.year, minYear, maxYear)}${state.service === 'all' ? '' : `, ${state.service} flights`}`;
  const body = document.querySelector('#airports tbody');
  body.replaceChildren();
  body.parentElement.classList.remove('no-codes');
  // an airport's row: its code (to its page), name, figures and map; under an opened city it's indented
  // the position in the list, on a top-level row only: the airports opened under a city have none
  const rankCell = (rank) => cell(rank ? String(rank) : '', 'num rank');
  const airportRow = (r, member, rank) => {
    const tr = document.createElement('tr');
    if (member) tr.className = 'member';
    const code = cell('', 'code');
    code.append(link(airportHref(r.airport, state.sort), r.airport, airportTip(r.airport, airportInfo)));
    const more = cell('', 'more');
    more.append(link(`/airports/${encodeURIComponent(r.airport)}/globe${state.year === 'all' ? '' : `?year=${state.year}`}`, 'Map →')); // all years: the map's latest
    tr.append(rankCell(rank), code, cell(r.city || '', 'city'), countCell(r.passengers, 'passengers'), countCell(r.deps, word),
      percentCell(loadFactor(r)), ...connectingCells(r), cell(exactCount(r.dests), 'num'), tonsCell(r.freight), more);
    return tr;
  };
  // the airports under a country beyond the busiest few: one row adding them up, to the country's page
  const othersRow = (c, others, href) => {
    const tr = document.createElement('tr');
    tr.className = 'member others';
    const total = { ...sumOf(others), ...connectingOf(others) };
    const more = cell('', 'more');
    if (href) more.append(link(href, 'All →'));
    tr.append(rankCell(), cell('', 'code'), cell(othersLabel(others.length), 'city'), countCell(total.passengers, 'passengers'), countCell(total.deps, word),
      percentCell(loadFactor(total)), ...connectingCells(total), cell('', 'num'), tonsCell(total.freight), more);
    return tr;
  };
  if (state.group === 'airport') {
    topBy(rows, sort, state.n).forEach((r, i) => body.append(airportRow(r, false, i + 1)));
    return;
  }
  // a city's row: a ▸ that opens it, its name, and its airports' totals (destinations counted once for the city)
  const groups = topBy(groupCities(rows, state.group), sort, state.n);
  // with every group closed the airport column is empty, so it goes; the ▸ lives beside the rank
  body.parentElement.classList.toggle('no-codes', !groups.some((c) => open.has(c.key)));
  for (const [i, c] of groups.entries()) {
    const tip = groupTip({ label: c.name, codes: c.airports.map((a) => a.airport) }, airportInfo);
    const tr = document.createElement('tr');
    tr.className = 'city-row';
    const isOpen = open.has(c.key);
    const toggle = Object.assign(document.createElement('button'), { type: 'button', className: 'twist', textContent: isOpen ? '▾' : '▸' });
    toggle.setAttribute('aria-expanded', String(isOpen));
    toggle.setAttribute('aria-label', `${isOpen ? 'Hide' : 'Show'} ${c.name}'s airports`);
    toggle.title = tip;
    toggle.addEventListener('click', () => { if (open.has(c.key)) open.delete(c.key); else open.add(c.key); render(); body.querySelector(`[data-key="${c.key}"]`)?.focus(); });
    toggle.dataset.key = c.key;
    const rank = rankCell(i + 1);
    rank.prepend(toggle, ' ');
    const name = cell('', 'city');
    if (state.group === 'country') name.append(link(countryHref(c.name, { year: state.year, dir, sort: state.sort }, maxYear), c.name, tip)); // the country's own page lists every airport
    else if (cityHref(c.key)) name.append(link(cityHref(c.key, { year: state.year, dir }), c.name, tip)); // a city's page draws its destinations
    else name.textContent = c.name;
    name.title = tip;
    tr.append(rank, cell('', 'code'), name, countCell(c.passengers, 'passengers'), countCell(c.deps, word), percentCell(loadFactor(c)),
      ...connectingCells(c), cell(exactCount(c.dests), 'num'), tonsCell(c.freight), cell('', 'more'));
    body.append(tr);
    if (!isOpen) continue;
    // a country lists its busiest airports and adds up the rest, its page having them all; a city lists the airports that are
    // not small beside it and adds up the rest
    const country = state.group === 'country';
    const { shown, others } = country ? splitAirports(c.airports) : (({ shown, small }) => ({ shown, others: small }))(splitSmall(c.airports));
    for (const a of shown) body.append(airportRow(a, true, 0));
    if (others.length) body.append(othersRow(c, others, country ? countryHref(c.name, { year: state.year, dir, sort: state.sort }, maxYear) : undefined));
  }
}

// the views line's matrix takes the sort as its measure
const carryToMatrix = () => { const a = document.querySelector('nav.views a[href^="/airports/over-time"]'); if (a) a.href = `/airports/over-time${matrixSearch(state.sort, state.group, state)}`; };

function pushState() {
  history.replaceState(null, '', `${location.pathname}${replaceSearch(location.search, ['year', 'sort', 'group', 'region', 'n', 'service'], toSearch(state, maxYear))}`);
  carryToMatrix();
}

// every flight is the query's default, so an empty service
const queryParams = () => ({ year: state.year, dir, service: state.service === 'all' ? '' : state.service, region: abroad ? 'abroad' : '' });

async function load() {
  setDataLink('top_airports', queryParams());
  const id = ++loadSeq;
  $('status').textContent = 'Loading…';
  try {
    // the connecting figures are a year at a time and only in the US; a failed query means the table isn't in this database
    const [res, conn] = await Promise.all([
      fetchRows(queryUrl('top_airports', queryParams())),
      abroad ? null : fetchRows(queryUrl('airport_connecting', { year: state.year === 'all' ? '' : state.year })).catch(() => null),
    ]);
    if (id !== loadSeq) return;
    hasConnecting = conn !== null;
    rows = hasConnecting ? withConnecting(res.rows, conn.rows, state.service === 'domestic') : res.rows;
    $('status').textContent = rows.length ? '' : `No data for ${yearLabel(state.year, minYear, maxYear)}.`;
  } catch (err) {
    if (id !== loadSeq) return;
    console.error(err);
    rows = [];
    $('status').textContent = 'Could not load the table. Try again in a moment.';
  }
  render();
}

carryToMatrix();
const ranking = $('table-rank');
ranking.value = String(state.year);
ranking.addEventListener('change', () => { state.year = ranking.value === 'all' ? 'all' : Number(ranking.value); pushState(); load(); });
// each grouping is a page of its own (/airports, /airports/cities, /airports/countries), so the menu goes to it, with the settings kept
const grouping = $('table-group');
grouping.value = state.group;
grouping.addEventListener('change', () => {
  const to = { ...state, group: grouping.value };
  location.href = `${TABLE_PATHS[to.group]}${replaceSearch(location.search, ['year', 'sort', 'group', 'region', 'n', 'service'], toSearch(to, maxYear))}`;
});
const rowCount = $('table-n');
rowCount.value = String(state.n);
rowCount.addEventListener('change', () => { state.n = Number(rowCount.value); pushState(); render(); });
if (!abroad) { // abroad, the flights menu is only words
  const service = $('table-service');
  service.value = state.service;
  service.addEventListener('change', () => { state.service = service.value; pushState(); load(); });
}
// US or abroad changes what the directions mean and what the page says, so the page reloads, with the way and flights back to their defaults;
// the countries are only abroad, so in the US they are its airports again
$('table-region').addEventListener('change', (e) => {
  const q = new URLSearchParams(location.search);
  q.delete('dir'); q.delete('service'); q.delete('region');
  const abroadNow = e.target.value === 'abroad';
  const group = state.group === 'country' && !abroadNow ? 'airport' : state.group;
  if (abroadNow && group !== 'country') q.set('region', 'abroad');
  location.href = `${TABLE_PATHS[group]}${q.size ? `?${q}` : ''}`;
});

for (const th of document.querySelectorAll('th[data-sort]')) {
  th.querySelector('button').addEventListener('click', () => { state.sort = th.dataset.sort; pushState(); render(); });
}

load();
// the names for the hovers come once, for every year; the table doesn't wait for them
fetchRows(queryUrl('airports')).then((res) => { airportInfo = new Map(res.rows.map((a) => [a.code, a])); render(); }, (err) => console.error(err));
