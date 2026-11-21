import { stackShares, OTHER_AIRLINES, brand, airlineColours } from '../../home/src/airlines.js';

// a colour mixed toward white by t (0 is the colour, 1 is white), as "#rrggbb"
export function shade(hex, t) {
  const channel = (i) => Math.round(parseInt(hex.slice(1 + 2 * i, 3 + 2 * i), 16) * (1 - t) + 255 * t);
  return `#${[0, 1, 2].map((i) => channel(i).toString(16).padStart(2, '0')).join('')}`;
}

// how much of the way to white the jth absorbed airline of `count` is: 0.3 for the first, then 0.2 further for each, kept short of 0.8
// by spreading them if there are more than three
const absorbedShade = (j, count) => 0.3 + Math.min(0.2, 0.5 / Math.max(1, count - 1)) * (j - 1);

// Rows from carrier_member_by_year -> the mergers chart: the airline groups that absorbed another, each survivor's band with its
// absorbed airlines stacked on it in lighter shades of its colour, then everyone else. Survivors are ordered by their size in the
// latest year, absorbed airlines by their size over all years.
//   series  the bands, bottom to top, the last being OTHER_AIRLINES
//   bands   one { year, series, passengers, y1, y2 } per band and year (as passengerBands gives the front page)
//   groups  [{ id, name, survivor, members, bands, peak }]: series names survivor first, the group's own stacked bands, and its
//           busiest year { year, passengers }
//   colours series -> colour;   years  [first, last]
export function mergerBands(rows) {
  const flown = new Map(); // airline_id -> { id, group, groupName, name, total, byYear: Map(year -> passengers) }
  const totals = new Map(); // year -> every airline's passengers
  for (const r of rows) {
    const passengers = Number(r.passengers) || 0;
    totals.set(r.year, (totals.get(r.year) || 0) + passengers);
    const a = flown.get(r.airline_id) || { id: r.airline_id, group: r.group_id, groupName: r.group_name, name: r.airline_name, total: 0, byYear: new Map() };
    flown.set(r.airline_id, a);
    a.total += passengers;
    a.byYear.set(r.year, (a.byYear.get(r.year) || 0) + passengers);
  }
  const years = [...totals.keys()].sort((a, b) => a - b);
  const latest = years.at(-1);
  const inLatest = (a) => a.byYear.get(latest) || 0;

  const sameAirline = new Set(rows.filter((r) => r.group_kind === 'same-airline').map((r) => r.group_id)); // one airline under several ids, not a merger
  const byGroup = new Map();
  for (const a of flown.values()) if (a.total > 0) byGroup.set(a.group, [...(byGroup.get(a.group) || []), a]);
  const groups = [...byGroup.entries()]
    .filter(([id, members]) => members.length > 1 && !sameAirline.has(id))
    .map(([id, members]) => {
      const ordered = [...members].sort((a, b) => inLatest(b) - inLatest(a) || b.total - a.total || a.id.localeCompare(b.id));
      return { id, name: members[0].groupName, airlines: [ordered[0], ...ordered.slice(1).sort((a, b) => b.total - a.total || a.id.localeCompare(b.id))] };
    })
    .sort((a, b) => inLatest(b.airlines[0]) - inLatest(a.airlines[0]) || a.id.localeCompare(b.id));

  // a series is named for its airline; two with the same short name are told apart by their id
  const everyone = groups.flatMap((g) => g.airlines);
  const uses = new Map();
  for (const a of everyone) uses.set(brand(a.name), (uses.get(brand(a.name)) || 0) + 1);
  const seriesOf = new Map(everyone.map((a) => [a.id, uses.get(brand(a.name)) > 1 ? `${brand(a.name)} (${a.id})` : brand(a.name)]));

  const survivorColours = airlineColours(groups.map((g) => brand(g.airlines[0].name)));
  const colours = new Map();
  groups.forEach((g, i) => g.airlines.forEach((a, j) => colours.set(seriesOf.get(a.id), j === 0 ? survivorColours[i] : shade(survivorColours[i], absorbedShade(j, g.airlines.length - 1)))));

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
