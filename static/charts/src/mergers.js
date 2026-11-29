import { stackShares, OTHER_AIRLINES, airlineColours } from '../../home/src/airlines.js';

// a colour mixed toward white by t (0 is the colour, 1 is white), as "#rrggbb"
export function shade(hex, t) {
  const channel = (i) => Math.round(parseInt(hex.slice(1 + 2 * i, 3 + 2 * i), 16) * (1 - t) + 255 * t);
  return `#${[0, 1, 2].map((i) => channel(i).toString(16).padStart(2, '0')).join('')}`;
}

// how much of the way to white the jth absorbed airline of `count` is: 0.3 for the first, then 0.2 further for each, kept short of 0.8
// by spreading them if there are more than three
const absorbedShade = (j, count) => 0.3 + Math.min(0.2, 0.5 / Math.max(1, count - 1)) * (j - 1);

// each airline in the rows: { id, group, groupName, brand, total, byYear: Map(year -> passengers), flew: years it flew at all },
// and every airline's passengers by year
function collect(rows) {
  const flown = new Map();
  const totals = new Map();
  for (const r of rows) {
    const passengers = Number(r.passengers) || 0;
    totals.set(r.year, (totals.get(r.year) || 0) + passengers);
    const a = flown.get(r.airline_id) || { id: r.airline_id, group: r.group_id, groupName: r.group_name, brand: r.airline_brand, total: 0, byYear: new Map(), flew: new Set() };
    flown.set(r.airline_id, a);
    a.total += passengers;
    a.byYear.set(r.year, (a.byYear.get(r.year) || 0) + passengers);
    if (passengers > 0 || Number(r.deps) > 0 || Number(r.freight) > 0) a.flew.add(r.year);
  }
  return { flown, totals };
}

// a group's airlines as its charts stack them: the survivor first (the busiest in `latest`, else over all years), then the airlines
// it absorbed, biggest first
function orderMembers(members, latest) {
  const inLatest = (a) => a.byYear.get(latest) || 0;
  const bySize = (a, b) => b.total - a.total || a.id.localeCompare(b.id);
  const [survivor, ...rest] = [...members].sort((a, b) => inLatest(b) - inLatest(a) || bySize(a, b));
  return [survivor, ...rest.sort(bySize)];
}

// each airline's series name: its short name; two that share one add the years they flew, and two that share those too their ids
function seriesNames(airlines) {
  const count = (labels) => labels.reduce((m, l) => m.set(l, (m.get(l) || 0) + 1), new Map());
  const span = (a) => {
    const years = [...a.flew].sort((x, y) => x - y);
    return years.length ? (years[0] === years.at(-1) ? `${years[0]}` : `${years[0]}–${years.at(-1)}`) : a.id;
  };
  const brands = count(airlines.map((a) => a.brand));
  const dated = airlines.map((a) => (brands.get(a.brand) > 1 ? `${a.brand} (${span(a)})` : a.brand));
  const clash = count(dated);
  return new Map(airlines.map((a, i) => [a.id, clash.get(dated[i]) > 1 ? `${a.brand} (${a.id})` : dated[i]]));
}

// a group's colours, in its stacking order: the survivor's own, then lighter shades of it
const memberColours = (colour, airlines) => airlines.map((a, j) => (j === 0 ? colour : shade(colour, absorbedShade(j, airlines.length - 1))));

// Rows from carrier_member_by_year for one group -> its airline page's split by airline, as the mergers chart draws that group:
//   series   names, survivor first;   seriesOf  airline_id -> series name;   colours  series name -> colour
// `latest` is the site's latest year, which the mergers chart picks its survivors by. An airline that carried no passengers (a
// freighter) is put last.
export function groupMembers(rows, latest) {
  const { flown } = collect(rows);
  const airlines = [...flown.values()];
  const carried = airlines.filter((a) => a.total > 0);
  const others = airlines.filter((a) => a.total <= 0 && a.flew.size).sort((a, b) => a.id.localeCompare(b.id));
  const ordered = [...(carried.length ? orderMembers(carried, latest) : []), ...others];
  if (!ordered.length) return { series: [], seriesOf: new Map(), colours: new Map() };
  const names = seriesNames(ordered);
  const series = ordered.map((a) => names.get(a.id));
  const palette = memberColours(airlineColours([ordered[0].brand])[0], ordered);
  return { series, seriesOf: names, colours: new Map(series.map((s, i) => [s, palette[i]])) };
}

// Rows from carrier_member_by_year -> the mergers chart: the airline groups that absorbed another, each survivor's band with its
// absorbed airlines stacked on it in lighter shades of its colour, then everyone else. Survivors are ordered by their size in the
// latest year, absorbed airlines by their size over all years.
//   series  the bands, bottom to top, the last being OTHER_AIRLINES
//   bands   one { year, series, passengers, y1, y2 } per band and year (as passengerBands gives the front page)
//   groups  [{ id, name, survivor, members, bands, peak }]: series names survivor first, the group's own stacked bands, and its
//           busiest year { year, passengers }
//   colours series -> colour;   years  [first, last]
export function mergerBands(rows) {
  const { flown, totals } = collect(rows);
  const years = [...totals.keys()].sort((a, b) => a - b);
  const latest = years.at(-1);
  const inLatest = (a) => a.byYear.get(latest) || 0;

  const sameAirline = new Set(rows.filter((r) => r.group_kind === 'same-airline').map((r) => r.group_id)); // one airline under several ids, not a merger
  const byGroup = new Map();
  for (const a of flown.values()) if (a.total > 0) byGroup.set(a.group, [...(byGroup.get(a.group) || []), a]);
  const groups = [...byGroup.entries()]
    .filter(([id, members]) => members.length > 1 && !sameAirline.has(id))
    .map(([id, members]) => ({ id, name: members[0].groupName, airlines: orderMembers(members, latest) }))
    .sort((a, b) => inLatest(b.airlines[0]) - inLatest(a.airlines[0]) || a.id.localeCompare(b.id));

  // a series is named for its airline (seriesNames tells apart two with the same short name)
  const everyone = groups.flatMap((g) => g.airlines);
  const seriesOf = seriesNames(everyone);

  const survivorColours = airlineColours(groups.map((g) => g.airlines[0].brand));
  const colours = new Map();
  groups.forEach((g, i) => memberColours(survivorColours[i], g.airlines).forEach((c, j) => colours.set(seriesOf.get(g.airlines[j].id), c)));

  const series = [...everyone.map((a) => seriesOf.get(a.id)), OTHER_AIRLINES];
  const pointsOf = new Map(); // airline_id -> its band's points
  for (const a of everyone) {
    const own = [...a.byYear].map(([year, passengers]) => ({ year, series: seriesOf.get(a.id), passengers }));
    // a band ends (and begins) at nothing, a year beyond its flying, so the bands beside it slope with it rather than leaving a gap
    const flew = [...a.byYear].filter(([, passengers]) => passengers > 0).map(([year]) => year);
    for (const year of [Math.min(...flew) - 1, Math.max(...flew) + 1]) if (years.includes(year) && !a.byYear.has(year)) own.push({ year, series: seriesOf.get(a.id), passengers: 0 });
    pointsOf.set(a.id, own);
  }
  const points = [...pointsOf.values()].flat();
  for (const year of years) {
    const listed = everyone.reduce((sum, a) => sum + (a.byYear.get(year) || 0), 0);
    points.push({ year, series: OTHER_AIRLINES, passengers: totals.get(year) - listed });
  }
  const bands = stackShares(points, (d) => series.indexOf(d.series), (d) => d.passengers);

  // each group on its own: its airlines stacked, and the year its airlines together carried most
  const groupOut = groups.map((g) => {
    const members = g.airlines.map((a) => seriesOf.get(a.id));
    let peak = { year: null, passengers: 0 };
    for (const year of years) {
      const passengers = g.airlines.reduce((sum, a) => sum + (a.byYear.get(year) || 0), 0);
      if (passengers > peak.passengers) peak = { year, passengers };
    }
    return {
      id: g.id, name: g.name, survivor: members[0], members, peak,
      bands: stackShares(g.airlines.flatMap((a) => pointsOf.get(a.id)), (d) => members.indexOf(d.series), (d) => d.passengers),
    };
  });

  return {
    series,
    bands,
    groups: groupOut,
    colours,
    years: [years[0], latest],
  };
}
