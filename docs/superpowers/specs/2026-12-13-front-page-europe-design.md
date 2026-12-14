# Front page: the European airports

Agreed in conversation, November and December 2026.

## Why

The site has had European airports' pages (`/airports/europe`) since November, but the front page neither links to them nor
says they exist, and its title claims everything is US traffic. The new section is there to show them, and so that the project
is plainly wider than T-100. Renaming the site and its domain is a separate question.

## What

- Title and `<h1>`: "Air traffic databases, 1990–2025". The browser title drops "US Flight Segment Data" on this page.
- Headings: US airports, US airlines, US aircraft, European airports. The intro is the user's to write.
- Layout, from 960px: US airports across the page; airlines and aircraft side by side; European airports across the page. Not a
  2x2 grid, which would suggest airlines and aircraft cover Europe too.
- The European section: a sentence (the three busiest airports and how many countries report), a map of the 50 busiest, and the
  European pages' views line. It is left out when `t_avia.db` isn't served.
- The map: the US map's dots, labels and popover, each dot opening the airport's European page. Airports only, no cities.
  Country borders are drawn (they matter here, as reporting differs by country), and countries with no figures in the year are
  fainter. The Canaries are in an inset. Réunion, the French Caribbean, Svalbard and the like are off the map.
- Year: `DEFAULT_YEAR` in `plugins/t_avia.py` (2024), as the European pages open on. 2025 has only the CAA's UK figures.

## Approaches considered

1. A heading, a sentence and links. Cheapest, but easily passed over at the foot of the page.
2. **A map like the US one** (chosen). Says most clearly that there is a second dataset.
3. A small chart of the ten busiest airports over time. Reads as another story, not a way in.

## Parts

- `static/globe/vendor/countries-50m.json`: Natural Earth's countries, from `world-atlas`, as the land files are.
- `static/globe/src/europemap.js`: the projection with its inset, with `usamap.js`'s interface.
- `static/home/src/dotmap.js`: the map's drawing, pointing and clicking, taken out of `main.js` and shared by both maps.
- `data/eurostat_countries.csv` gains each country's ISO number, which is how the borders file names it.
