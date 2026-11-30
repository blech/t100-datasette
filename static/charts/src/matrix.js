import { yearDomain } from './span.js';
import { millionsAxis } from '../../common/numbers.js';
import { countWord, abroadCountWord } from '../../common/direction.js';
import { splitSmall, othersLabel } from '../../common/small.js';

export const MATRIX_MEASURES = { passengers: 'Passengers', freight: 'Freight', deps: 'Departures', seats: 'Seats' };
// the same, with the flight count named for the direction an airport page counts
export const matrixMeasures = (dir, abroad = false) => ({ ...MATRIX_MEASURES, deps: (abroad ? abroadCountWord : countWord)(dir) });

// Freight is charted in short tons: say so on an axis or legend, and after each figure in a hover
export const axisLabel = (measure, label) => (measure === 'freight' ? 'Freight, short tons' : label);
export const measureFormat = (measure, format) => (measure === 'freight' ? (v) => `${format(v)} tons` : format);

const LB_PER_SHORT_TON = 2000;
const valueOf = (row, measure) => {
  const v = Number(row[measure]) || 0;
  return measure === 'freight' ? v / LB_PER_SHORT_TON : v;
};

// Which destinations a matrix lists, by the years they flew (with the service chosen): every one ('ever'), those first
// flown after the data's first year ('after'), or those dropped by its last ('dropped'). The top n are taken from these.
export const FLOWN = ['ever', 'after', 'dropped'];
const flownTest = ({ flown = 'ever', firstYear, lastYear }) => (years) =>
  flown === 'after' ? !years.has(firstYear) : flown === 'dropped' ? !years.has(lastYear) : true;

// The years an airport's destinations can be ranked by: those its rows have, up to the latest full year, newest first.
export const fullYears = (rows, latest) => [...new Set(rows.map((r) => Number(r.year)))].filter((y) => y <= latest).sort((a, b) => b - a);

// Whether a year along a matrix's top gets a plain label: every `every`th year, but not the `ranked` year, which has its
// own bold one, nor (when labels are spaced out) a year beside it, whose label would run into the bold one.
export const yearTick = (d, every, ranked) =>
  d !== ranked && Number(d) % every === 0 && !(every > 1 && ranked !== null && Math.abs(Number(d) - Number(ranked)) === 1);

// The year that ranks an airport's destinations, from its address: year= when the airport flew then, the old
// rank=latest as its `latest` full year, else null for all years.
export function rankYearFrom(search, { years, latest }) {
  const params = new URLSearchParams(search);
  const year = Number(params.get('year'));
  if (params.has('year')) return years.includes(year) ? year : null;
  return params.get('rank') === 'latest' ? latest ?? null : null;
}

// Give each cell `rowPeak`: its value against its own row's best year (1 in that year), whatever the other rows did. The year-based
// colour scales (share of the year, compared to the year's biggest) judge a column, so a small row beside a giant stays pale
// in every year; this one judges a row against itself, which shows when a small row grew, peaked or faded.
export function addRowPeaks(cells, rowOf) {
  const best = new Map();
  for (const c of cells) best.set(rowOf(c), Math.max(best.get(rowOf(c)) || 0, c.value));
  for (const c of cells) c.rowPeak = c.value / best.get(rowOf(c));
  return cells;
}

// Rows from routes_by_year (one per destination, year and service) -> a destination-by-year grid.
// Destinations are ranked by the measure summed over all years, or in `rankYear` alone (which drops
// destinations that did not fly then); only the top `n` are kept, and their whole history is shown.
// Rows marked rest are a year's totals over every destination, listed or not (the routes matrix has them, as it is sent only
// the busiest pairs): when there are any, a year's shares are of those totals, and they are never rows of the grid.
export function buildMatrix(rows, { measure = 'passengers', service = 'all', n = 25, rankYear = null, flown = 'ever', firstYear, lastYear } = {}) {
  const kept = service === 'all' ? rows : rows.filter((r) => r.service === service);
  const totalsGiven = kept.some((r) => r.rest);
  const cellMap = new Map(); // `${dest}\u0000${year}` -> value
  const totals = new Map(); // what ranks a destination
  const yearSet = new Set();
  const yearTotals = {}; // year -> the measure over every destination, for the share of each year
  const flewIn = new Map(); // dest -> the years it flew
  for (const r of kept) {
    yearSet.add(r.year);
    if (r.rest) { yearTotals[r.year] = (yearTotals[r.year] || 0) + valueOf(r, measure); continue; }
    flewIn.set(r.dest, (flewIn.get(r.dest) || new Set()).add(Number(r.year)));
    const v = valueOf(r, measure);
    if (!totalsGiven) yearTotals[r.year] = (yearTotals[r.year] || 0) + v;
    const key = `${r.dest}\u0000${r.year}`;
    cellMap.set(key, (cellMap.get(key) || 0) + v);
    if (rankYear === null || Number(r.year) === rankYear) totals.set(r.dest, (totals.get(r.dest) || 0) + v);
  }
  const listed = flownTest({ flown, firstYear, lastYear });
  const dests = [...totals.entries()]
    .filter(([d, t]) => t > 0 && listed(flewIn.get(d)))
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, n)
    .map(([d]) => d);
  const top = new Set(dests);
  const yearMax = {}; // year -> the busiest destination's value, kept or not
  for (const [key, value] of cellMap) {
    const year = key.split('\u0000')[1];
    yearMax[year] = Math.max(yearMax[year] || 0, value);
  }
  const cells = [];
  for (const [key, value] of cellMap) {
    const [dest, year] = key.split('\u0000');
    if (top.has(dest) && value > 0) cells.push({ dest, year: Number(year), value, share: value / yearTotals[year], peak: value / yearMax[year] });
  }
  addRowPeaks(cells, (c) => c.dest);
  cells.sort((a, b) => a.year - b.year || dests.indexOf(a.dest) - dests.indexOf(b.dest));
  return { dests, years: yearDomain([...yearSet]), cells, yearTotals, yearMax };
}

// the row labels' column: wide enough for the longest label, from three-letter codes to the 280px the city labels had
// when they listed their airports. `width` measures a label; a page passes the browser's measure of its 12px type
export const labelMargin = (texts, width = (t) => t.length * 7) => Math.min(280, Math.max(48, Math.ceil(Math.max(0, ...texts.map((t) => width(String(t)))) + 16)));

// a grouped matrix's ▸/▾ column, between the row names and the cells: the names end ARROW_SLOT px short of the cells to leave
// room for it, and a group's arrow (a #toggle: link) opens and closes the group. `title` gives each arrow's hover text
export const ARROW_SLOT = 16;
export const disclosureArrows = (Plot, labels, title) => Plot.text(labels.filter((l) => l.kind === 'group' && l.expandable !== false), {
  y: 'key', text: (d) => (d.open ? '▾' : '▸'), title, href: (d) => `#toggle:${d.key}`,
  frameAnchor: 'left', textAnchor: 'end', dx: -5, fill: 'currentColor', fontSize: 14,
});

// how far the cell pointer reaches (Plot.pointer's maxRadius): from a cell's centre to its corners, so any point in a cell
// picks it, but short of the row labels, which end 8px left of the first year's cells (its default 40px reached into them,
// so hovering a label lit up that row's first cell)
export function pointerReach({ width, marginLeft, years, rowPx }) {
  const cell = (width - marginLeft) / Math.max(1, years);
  return Math.min(Math.hypot(cell / 2, rowPx / 2) + 0.5, cell / 2 + 7.5);
}

// the colour key, drawn beside the Colour choice that sets it rather than inside the chart, between the settings and the cells;
// `chart` is null when there is nothing to chart, which empties the key
// the colour key's percent format for shares up to `max`: whole percents, or under 5% two significant figures, so the ticks
// differ however small (a city pair narrowed to one small airport has shares of 0.003%, which whole percents label "0% 0%")
export const percentTicks = (max) => (max >= 0.05 ? '.0%' : '.2~p');

// the colour key's ticks for amounts up to `max` on its square-root scale, which squeezes the top end: the finest round step
// (1, 2 or 5 times a power of ten) whose labels, as `fmt` writes them, have room between them on a key `width` px wide
// (Plot's 240), at about `charPx` a character, as its 10px digits measure (THF's destinations in 2006 had 200,000 and 250,000 printed over each other)
export function keyTicks(max, fmt, { width = 240, charPx = 6.5, pad = 6 } = {}) {
  if (!(max > 0)) return [];
  const at = (v) => Math.sqrt(v / max) * width;
  const fits = (ticks) => ticks.every((t, i) => i === 0 || at(t) - at(ticks[i - 1]) >= ((fmt(t).length + fmt(ticks[i - 1]).length) / 2) * charPx + pad);
  let ticks = [];
  for (let power = Math.floor(Math.log10(max / 10)); ; power++) {
    for (const m of [1, 2, 5]) {
      const step = m * 10 ** power;
      if (step > max) return ticks.length ? ticks : [max];
      ticks = Array.from({ length: Math.floor(max / step + 1e-9) }, (_, i) => Number(((i + 1) * step).toPrecision(12)));
      if (ticks.length <= 12 && fits(ticks)) return ticks;
    }
  }
}

// the matrices' colour scales, square-root YlOrRd with ticks that have room: amounts up to `max`, or shares of something up to `max`
export function amountKey(max, label) {
  const axis = millionsAxis(max, label);
  return { type: 'sqrt', scheme: 'YlOrRd', ...axis, ticks: keyTicks(max, axis.tickFormat) };
}
export function shareKey(max, label) {
  const format = percentTicks(max);
  const text = (v) => (format === '.0%' ? `${Math.round(v * 100)}%` : `${Number((v * 100).toPrecision(2))}%`); // as long as the format's
  return { type: 'sqrt', scheme: 'YlOrRd', label, tickFormat: format, ticks: keyTicks(max, text) };
}

export function placeKey(box, chart) {
  if (box) box.replaceChildren(...(chart ? [chart.legend('color')] : []));
}

// a label's width in px as the page's 12px type sets it, for labelMargin (a browser's canvas; null where there isn't one)
export function textWidth(box, family = typeof getComputedStyle !== 'undefined' ? getComputedStyle(box).fontFamily : '') {
  const ctx = typeof document !== 'undefined' && document.createElement('canvas').getContext('2d');
  if (!ctx) return undefined;
  ctx.font = `12px ${family}`;
  return (t) => ctx.measureText(t).width;
}

// a flat matrix whose rows are airport codes, or pairs of them ("JFK ↔ LAX"), sets them in B612 Mono, as the site's other codes
// are: the airports and routes over time, an airport's destinations (`kind` 'destinations'), an airline's routes and a city
// pair's airport pairs. CODE_LABELS is the label mark's class (fonts.css), CODE_FONT the family to measure them in
const CODE_KINDS = new Set(['airports', 'toproutes', 'routes', 'citypair', 'destinations']);
export const codeLabels = (kind) => CODE_KINDS.has(kind);
export const CODE_LABELS = 'code-labels';
export const CODE_FONT = '"B612 Mono", ui-monospace, monospace';

// Same grid, but airports in one BTS city market are one row (or aircraft in one family: rows with a `group_label` name their group). A group can be opened (`open` lists market ids),
// which puts its airports on rows directly beneath.
// A comparator for rows kept by size: by the earliest year each flew (`first`) or the latest, latest first (`last`), ties by
// size, then by name; any other order is by size alone
function lifeOrder(order, yearsOf, sizeOf, nameOf) {
  const bySize = (a, b) => sizeOf(b) - sizeOf(a) || String(nameOf(a)).localeCompare(String(nameOf(b)));
  if (order !== 'first' && order !== 'last') return bySize;
  const edge = (x) => (order === 'first' ? Math.min(...yearsOf(x)) : -Math.max(...yearsOf(x)));
  return (a, b) => edge(a) - edge(b) || bySize(a, b);
}

export function buildCityMatrix(rows, { measure = 'passengers', service = 'all', n = 25, open = [], rankYear = null, flown = 'ever', firstYear, lastYear, hideSmall = false, order = 'size', expandSingle = true } = {}) {
  const kept = service === 'all' ? rows : rows.filter((r) => r.service === service);
  const openSet = new Set(open.map(String));
  const groups = new Map(); // key -> { rank, airports: Map(dest -> {rank, name, nameYear, byYear}), byYear: Map(year -> {value, parts: Map}) }
  const yearSet = new Set();
  const yearTotals = {};
  for (const r of kept) {
    yearSet.add(r.year);
    const key = r.market_id !== null && r.market_id !== undefined && r.market_id !== '' ? String(r.market_id) : `solo:${r.dest}`;
    const v = valueOf(r, measure);
    yearTotals[r.year] = (yearTotals[r.year] || 0) + v;
    const g = groups.get(key) || { key, rank: 0, name: r.group_label || null, airports: new Map(), byYear: new Map(), years: new Set() };
    groups.set(key, g);
    g.years.add(Number(r.year));
    const ranked = rankYear === null || Number(r.year) === rankYear;
    if (ranked) g.rank += v;
    const a = g.airports.get(r.dest) || { dest: r.dest, rank: 0, name: null, nameYear: -Infinity, byYear: new Map() };
    g.airports.set(r.dest, a);
    if (ranked) {
      a.rank += v;
      for (const m of ['deps', 'passengers', 'freight']) a[m] = (a[m] || 0) + (Number(r[m]) || 0);   // what the airport is judged small by
    }
    if (r.city && r.year >= a.nameYear) { a.name = r.city; a.nameYear = r.year; }
    a.byYear.set(r.year, (a.byYear.get(r.year) || 0) + v);
    const cell = g.byYear.get(r.year) || { value: 0, parts: new Map() };
    g.byYear.set(r.year, cell);
    cell.value += v;
    cell.parts.set(r.dest, (cell.parts.get(r.dest) || 0) + v);
  }

  const yearMax = {}; // year -> the busiest market's value, listed or not
  for (const g of groups.values()) for (const [year, cell] of g.byYear) yearMax[year] = Math.max(yearMax[year] || 0, cell.value);
  const byVolume = (a, b) => b.rank - a.rank || a.dest.localeCompare(b.dest);
  // a market is judged as a whole: dropped only when none of its airports still flies
  const listed = flownTest({ flown, firstYear, lastYear });
  const ranked = [...groups.values()]
    .filter((g) => g.rank > 0 && listed(g.years))
    .map((g) => ({ ...g, list: [...g.airports.values()].filter((a) => a.rank > 0).sort(byVolume) }))
    .sort((a, b) => b.rank - a.rank || a.list[0].dest.localeCompare(b.list[0].dest))
    .slice(0, n)
    .sort(lifeOrder(order, (g) => [...g.byYear].filter(([, cell]) => cell.value > 0).map(([year]) => Number(year)), (g) => g.rank, (g) => g.key));

  const outRows = [];
  const cells = [];
  for (const g of ranked) {
    // the city alone, named by the city name its airports carry most between them (DCA and IAD's "Washington, DC" over
    // BWI's "Baltimore, MD"); its airports are on hover and in the rows it opens into, which every city has
    const carried = new Map();
    for (const a of g.list) carried.set(a.name || a.dest, (carried.get(a.name || a.dest) || 0) + a.rank);
    const label = g.name || [...carried].sort((x, y) => y[1] - x[1])[0][0]; // rows can name their own group (a family)
    const isOpen = openSet.has(g.key);
    outRows.push({ key: g.key, kind: 'group', label, expandable: expandSingle || g.list.length > 1, open: isOpen, codes: g.list.map((a) => a.dest) });
    for (const [year, cell] of g.byYear) {
      if (cell.value <= 0) continue;
      const parts = [...cell.parts].map(([dest, value]) => ({ dest, value })).filter((p) => p.value > 0)
        .sort((a, b) => b.value - a.value || a.dest.localeCompare(b.dest));
      cells.push({ row: g.key, year, value: cell.value, share: cell.value / yearTotals[year], peak: cell.value / yearMax[year], parts });
    }
    if (isOpen) {
      // with hideSmall, the airports under 2% of the city are one row of their own (see common/small.js)
      const { shown, small } = hideSmall ? splitSmall(g.list) : { shown: g.list, small: [] };
      const flownYears = (a) => [...a.byYear].filter(([, v]) => v > 0).map(([year]) => Number(year));
      for (const a of [...shown].sort(lifeOrder(order, flownYears, (a) => a.rank, (a) => a.dest))) {
        const key = `${g.key}/${a.dest}`;
        outRows.push({ key, kind: 'airport', code: a.dest, groupKey: g.key, label: a.dest, name: a.name });
        for (const [year, value] of a.byYear) if (value > 0) cells.push({ row: key, year, value, share: value / yearTotals[year], peak: value / yearMax[year] });
      }
      if (small.length) {
        const key = `${g.key}/others`;
        outRows.push({ key, kind: 'others', groupKey: g.key, label: othersLabel(small.length), codes: small.map((a) => a.dest) });
        const sums = new Map();
        for (const a of small) for (const [year, value] of a.byYear) sums.set(year, (sums.get(year) || 0) + value);
        for (const [year, value] of sums) if (value > 0) cells.push({ row: key, year, value, share: value / yearTotals[year], peak: value / yearMax[year] });
      }
    }
  }
  addRowPeaks(cells, (c) => c.row);
  const rowIndex = new Map(outRows.map((r, i) => [r.key, i]));
  cells.sort((x, y) => x.year - y.year || rowIndex.get(x.row) - rowIndex.get(y.row));
  return { rows: outRows, years: yearDomain([...yearSet]), cells, yearTotals, yearMax };
}
