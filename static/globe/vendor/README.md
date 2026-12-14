# Vendored third-party files

Loaded as classic scripts (UMD) so the page works with no network access. Copied from the flightglobe project.

| File | Source | Licence |
|---|---|---|
| d3-array.min.js | https://cdn.jsdelivr.net/npm/d3-array@3 (v3.2.4) | ISC |
| d3-geo.min.js | https://cdn.jsdelivr.net/npm/d3-geo@3 (v3.1.1) | ISC |
| topojson-client.min.js | https://cdn.jsdelivr.net/npm/topojson-client@3 (v3.1.0) | ISC |
| land-110m.json | https://cdn.jsdelivr.net/npm/world-atlas@2 (Natural Earth 110m land) | Public domain |
| land-50m.json | https://cdn.jsdelivr.net/npm/world-atlas@2 (Natural Earth 50m land), fetched when the maps are zoomed in past 2x | Public domain |
| countries-50m.json | https://cdn.jsdelivr.net/npm/world-atlas@2 (Natural Earth 50m countries), for the front page's European map | Public domain |
| states-10m.json | https://cdn.jsdelivr.net/npm/us-atlas@3.0.1/states-10m.json (US Census cartographic boundaries, states and territories) | ISC |

`d3-array` must be loaded before `d3-geo`.
