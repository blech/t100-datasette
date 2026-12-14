import { queryUrl, fetchRows } from '/static/globe/src/api.js';
import { indexAirports, placePoints } from '/static/globe/src/adapter.js';
import { THEMES, resolveTheme } from '/static/globe/src/themes.js';
import { geoAlbersUsaTerritories } from '/static/globe/src/usamap.js';
import { geoEurope } from '/static/globe/src/europemap.js';
import * as Plot from '/static/charts/vendor/plot.js';
import { buildEngineShares, ENGINE_SERIES } from '/static/charts/src/rollup.js';
import { palette, isDark } from '/static/common/palette.js';
import { topDots, europeDots, europeDotScale, dotColour } from './src/map.js';
import { dotMap } from './src/dotmap.js';
import { airlineLines, passengerBands, OTHER_AIRLINES, airlineColours } from './src/airlines.js';
import { periodRows, attachPopover } from '/static/common/popover.js';
import { attachHighlight } from '/static/common/highlight.js';
import { drawPassengerBands, chartHeight } from '/static/common/bandchart.js';
import { chartWidth } from '/static/charts/src/span.js';

const $ = (id) => document.getElementById(id);
const minYear = Number(document.body.dataset.minYear);
const maxYear = Number(document.body.dataset.maxYear);

function storedTheme() {
  try { return localStorage.getItem('t100-theme'); } catch (e) { return null; }
}
let theme = THEMES[resolveTheme(location.search, storedTheme(), matchMedia('(prefers-color-scheme: dark)').matches)];
// kept up to date for the European map, which may start after the theme has been changed
document.addEventListener('t100:theme', (e) => { theme = THEMES[e.detail.id] || theme; });

function failed(box, what, err) {
  console.error(err);
  box.replaceChildren(Object.assign(document.createElement('p'), { className: 'graphic-status', textContent: `Couldn't load this ${what}.` }));
}

async function loadTopology(file) {
  const res = await fetch(`/static/globe/vendor/${file}`);
  if (!res.ok) throw new Error(`Request failed (${res.status}): ${file}`);
  return res.json();
}

async function loadStates() {
  const topo = await loadTopology('states-10m.json');
  return {
    nation: window.topojson.feature(topo, topo.objects.nation),
    borders: window.topojson.mesh(topo, topo.objects.states, (a, b) => a !== b),
  };
}

// Europe's countries: those with figures (`reporting`, ISO numbers) and the rest, only as many as the map shows any of, since every
// redraw projects them all
async function loadCountries(proj, reporting) {
  const topo = await loadTopology('countries-50m.json');
  const path = window.d3.geoPath(proj);
  const seen = topo.objects.countries.geometries.filter((g) => Number.isFinite(path.bounds(window.topojson.feature(topo, g))[0][0]));
  const collect = (geometries) => ({ type: 'GeometryCollection', geometries });
  const land = (keep) => window.topojson.feature(topo, collect(seen.filter(keep)));
  return {
    nation: land((g) => reporting.has(g.id)),
    faint: land((g) => !reporting.has(g.id)),
    borders: window.topojson.mesh(topo, collect(seen), (a, b) => a !== b),
  };
}

async function showMap() {
  const [outline, airportRes, busyRes] = await Promise.all([
    loadStates(), fetchRows(queryUrl('airports')), fetchRows(queryUrl('busiest_airports', { year: maxYear })),
  ]);
  const candidates = placePoints(busyRes.rows, indexAirports(airportRes.rows));
  const canvas = $('usa-map');
  const keys = [...document.querySelectorAll('.map-controls button')];
  let group = new URLSearchParams(location.search).get('group') === 'city' ? 'city' : 'airport';

  const describe = (count) => {
    const what = group === 'city' ? 'cities' : 'airports';
    for (const k of keys) k.setAttribute('aria-checked', String(k.dataset.group === group));
    canvas.setAttribute('aria-label', `Map of the ${count} busiest US ${what} in ${maxYear}`);
    $('map-note-what').textContent = group === 'city' ? 'cities (BTS city markets, so New York is JFK, LaGuardia and Newark together)' : 'airports';
  };
  const colourKeys = (t) => {
    for (const k of keys) k.firstElementChild.style.setProperty('--dot', dotColour(k.dataset.group, t.dark));
  };
  const map = dotMap({ box: $('map-box'), canvas, tip: $('map-tip'), status: $('map-status') }, {
    proj: geoAlbersUsaTerritories(window.d3), outline, theme, themeFor: (id) => THEMES[id], onTheme: colourKeys,
    dots: () => {
      const points = topDots(candidates, group);
      describe(points.length);
      return { points, group };
    },
  });
  colourKeys(theme);
  for (const k of keys) {
    k.addEventListener('click', () => {
      group = k.dataset.group;
      const q = new URLSearchParams(location.search);
      if (group === 'city') q.set('group', 'city'); else q.delete('group');
      history.replaceState(null, '', `${location.pathname}${q.size ? `?${q}` : ''}${location.hash}`);
      map.redot();
    });
  }
}

async function showEurope(box) {
  const proj = geoEurope(window.d3);
  const { year, reporting } = box.dataset;
  const [outline, airportRes, busyRes] = await Promise.all([
    loadCountries(proj, new Set(reporting.split(' '))), fetchRows(queryUrl('airports', {}, 't_avia')),
    fetchRows(queryUrl('europe_airports', { year, sort: '', country: '' }, 't_avia')),
  ]);
  const points = europeDots(busyRes.rows, indexAirports(airportRes.rows), proj);
  dotMap({ box, canvas: $('europe-map'), tip: $('europe-map-tip'), status: $('europe-map-status') }, {
    proj, outline, theme, themeFor: (id) => THEMES[id], dots: () => ({ points, group: 'airport' }), dotScale: europeDotScale,
  });
}

const pct = (v) => `${(v * 100).toFixed(1)}%`;
const width = chartWidth;

// the long-haul cut the /aircraft/groups page opens with
const ENGINE_STATE = { measure: 'deps', kind: 'passenger', from: '3000', to: 'any' };

async function showEngines() {
  const box = $('engine-chart');
  const rows = (await fetchRows(queryUrl('engines_by_year'))).rows;
  const res = buildEngineShares(rows, ENGINE_STATE);
  if (!res.points.length) { box.replaceChildren(); return; }
  const tips = periodRows(res.points, { key: (p) => p.year, order: ENGINE_SERIES, value: (p) => p.share, format: pct, top: () => 1 });
  const chart = Plot.plot({
    width: width(box),
    height: chartHeight(),
    marginLeft: 48,
    style: { background: 'transparent', fontSize: '12px' },
    x: { label: null, tickFormat: 'd', domain: [minYear, maxYear] },
    y: { label: 'Share of flights of 3,000 miles or more', tickFormat: '.0%', domain: [0, 1] },
    color: { domain: ENGINE_SERIES, range: palette(isDark()).engines, legend: true },
    marks: [
      Plot.areaY(res.points, { x: 'year', y: 'share', fill: 'series', order: ENGINE_SERIES }),
      Plot.ruleY([0]),
      Plot.ruleX(tips, Plot.pointerX({ x: 'period', strokeOpacity: 0 })),
    ],
  });
  attachHighlight(chart);
  box.replaceChildren(...attachPopover(chart, { content: (d) => ({ title: String(d.period), rows: d.rows }), at: (d) => [d.period, 1] }));
}

async function showAirlines() {
  const box = $('passenger-chart');
  const rows = (await fetchRows(queryUrl('top_carrier_history', { year: maxYear }))).rows;
  const { series } = airlineLines(rows);
  if (!series.length) { box.replaceChildren(); return; }
  const colours = new Map(series.map((name, i) => [name, airlineColours(series)[i]]));
  colours.set(OTHER_AIRLINES, palette(isDark()).other);
  const colourOf = (name) => colours.get(name);
  drawPassengerBands(box, { series, bands: passengerBands(rows, series), colourOf, minYear, maxYear });
}

async function drawCharts() {
  showEngines().catch((err) => failed($('engine-chart'), 'chart', err));
  showAirlines().catch((err) => failed($('passenger-chart'), 'chart', err));
}

showMap().catch((err) => failed($('map-box'), 'map', err));
// only where the European airports' data is served; one that has further to scroll to than most visits go, so it waits to be near
const europeBox = $('europe-map-box');
if (europeBox) {
  const near = new IntersectionObserver((seen) => {
    if (!seen.some((e) => e.isIntersecting)) return;
    near.disconnect();
    showEurope(europeBox).catch((err) => failed(europeBox, 'map', err));
  }, { rootMargin: '600px' });
  near.observe(europeBox);
}
drawCharts();
// the charts' colours follow the theme (the map listens for itself)
document.addEventListener('t100:theme', () => drawCharts());
