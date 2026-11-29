import * as Plot from '/static/charts/vendor/plot.js';
import { formatCount, millionsAxis } from '/static/common/numbers.js';
import { periodRows, attachPopover } from '/static/common/popover.js';
import { attachHighlight } from '/static/common/highlight.js';
import { OTHER_AIRLINES } from '/static/home/src/airlines.js';
import { ALL_AIRLINES, bandKey, stackTotals } from '/static/common/bands.js';
import { chartWidth } from '/static/charts/src/span.js';

// charts leave room on screen for the next section to show
export const chartHeight = () => Math.round(Math.min(380, window.innerHeight * 0.66));
const width = chartWidth;

const plotFrame = (box, height, { minYear, maxYear }) => ({
  width: width(box),
  height,
  marginTop: 32,
  marginBottom: 30,
  marginLeft: 48,
  marginRight: 20,
  style: { background: 'transparent', fontSize: '12px' },
  x: { label: null, tickFormat: 'd', domain: [minYear, maxYear] },
});

// each airline's band (filled through the colour scale, so the legend and highlight know it) and its top edge
const airlineBands = (bands, colourOf) => [
  Plot.areaY(bands, { x: 'year', y1: 'y1', y2: 'y2', fill: 'series', fillOpacity: 0.35, className: 'airline-band' }),
  Plot.lineY(bands, { x: 'year', y: 'y2', z: 'series', stroke: (d) => colourOf(d.series), strokeWidth: 1.5, className: 'band-edge' }),
];

// the highlight fades bands; fade the other bands' top edges with them (everyone else's dashed edge too)
function fadeEdges(plot, colourOf) {
  const svg = [...plot.querySelectorAll('svg')].at(-1);
  const hex = (c) => String(c).toLowerCase();
  plot.addEventListener('highlight', (e) => {
    const on = e.detail.length > 0;
    const keep = new Set(e.detail.map((s) => hex(colourOf(s))));
    for (const path of svg.querySelectorAll('.band-edge path')) path.classList.toggle('faded', on && !keep.has(hex(path.getAttribute('stroke'))));
    for (const path of svg.querySelectorAll('.others-edge path')) path.classList.toggle('faded', on && !e.detail.includes(OTHER_AIRLINES));
  });
}

// passengers carried: the airlines in `series` order, then (unless `rest` is false) everyone else, stacked to the whole market
function passengerChart(box, { series, bands, colourOf, minYear, maxYear, rest = true, height = chartHeight() }) {
  const yMax = Math.max(...bands.map((d) => d.y2));
  const totalByYear = rest ? stackTotals(bands) : new Map();
  const everything = rest ? [...bands, ...[...totalByYear].map(([year, y2]) => ({ year, series: ALL_AIRLINES, passengers: y2, y2 }))] : bands;
  const tips = periodRows(everything, {
    key: (d) => d.year, order: rest ? [...series, OTHER_AIRLINES, ALL_AIRLINES] : series, value: (d) => d.passengers,
    format: (n) => formatCount(n), top: (ds) => Math.max(...ds.map((d) => d.y2)),
  });
  const others = bands.filter((d) => d.series === OTHER_AIRLINES);
  const named = rest ? [...series, OTHER_AIRLINES] : series;
  return Plot.plot({
    ...plotFrame(box, height, { minYear, maxYear }),
    y: { ...millionsAxis(yMax, 'Passengers'), domain: [0, yMax], grid: true, tickSize: 0, nice: true, ticks: rest ? 6 : 4 },
    color: { domain: named, range: named.map(colourOf), legend: true },
    marks: [
      ...airlineBands(bands.filter((d) => d.series !== OTHER_AIRLINES), colourOf),
      // everyone else: a faint grey, its top edge (the whole market) dashed in the text colour
      ...(rest ? [
        Plot.areaY(others, { x: 'year', y1: 'y1', y2: 'y2', fill: 'series', fillOpacity: 0.2 }),
        Plot.lineY(others, { x: 'year', y: 'y2', stroke: 'currentColor', strokeOpacity: 0.6, strokeWidth: 1.5, strokeDasharray: '4 3', className: 'others-edge' }),
      ] : []),
      Plot.ruleY([0]),
      Plot.ruleX(tips, Plot.pointerX({ x: 'period', strokeOpacity: 0 })),
    ],
  });
}

// draw the stacked passenger chart into `box`, with its highlight and its popover listing every airline in the year; with
// `rest: false` only the airlines in `series`, on a scale of their own, a shorter chart
export function drawPassengerBands(box, { series, bands, colourOf, minYear, maxYear, rest = true }) {
  const chart = passengerChart(box, { series, bands, colourOf, minYear, maxYear, rest, height: rest ? chartHeight() : Math.round(chartHeight() * 0.7) });
  attachHighlight(chart);
  fadeEdges(chart, colourOf);
  box.replaceChildren(...attachPopover(chart, {
    content: (d) => ({ title: String(d.period), rows: d.rows }), at: (d) => [d.period, d.top], keyOf: (label) => bandKey(label, colourOf),
  }));
}
