// Which years a chart's year axis shows: every year from the site's first to its last ("all", the default), so a year is the
// same width on every page and charts for different airports, routes or airlines line up when you flip between them; or
// from the data's first year to its last ("flown"), to zoom in.
export const DEFAULT_SPAN = 'all';
export const SPAN_OPTIONS = { all: 'all years', flown: 'years flown' };

export const parseSpan = (value) => (value === 'flown' ? 'flown' : 'all');

// The site's range, from the attributes t100_base.html puts on <body> (datasette.yml's min_year and max_year); NaN where a
// page has none, which yearDomain treats as no range.
export const siteYears = (dataset) => ({ min: Number(dataset.spanMin), max: Number(dataset.spanMax) });

// Every year chart's width: its box's, up to one cap, so a year is the same width from page to page.
export const chartWidth = (box) => Math.min(box.clientWidth || 900, 1200);

// `years`: the years that have data. Returns a sorted list of numbers with no gaps, so a quiet year shows as an empty slot
// rather than vanishing. A year outside min..max is kept, never dropped.
export function yearDomain(years, { span = DEFAULT_SPAN, min, max } = {}) {
  const have = years.map(Number).filter(Number.isFinite);
  if (span === 'all' && Number.isFinite(min) && Number.isFinite(max)) have.push(min, max);
  if (!have.length) return [];
  const out = [];
  for (let y = Math.min(...have); y <= Math.max(...have); y++) out.push(y);
  return out;
}
