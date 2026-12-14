import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadD3 } from './d3.js';
import { geoEurope } from '../src/europemap.js';

const W = 1000;
const H = 660;
const proj = geoEurope(loadD3()).fitSize([W, H]);
const inInset = ([x, y]) => {
  const [[[x0, y0], [x1, y1]]] = proj.insetFrames();
  return x >= x0 && x <= x1 && y >= y0 && y <= y1;
};

test('the edges of Europe are on the main map, inside the fitted size', () => {
  for (const [code, ll] of Object.entries({ KEF: [-22.6, 64], LIS: [-9.1, 38.8], HER: [25.2, 35.3], LCA: [33.6, 34.9], IST: [28.8, 41.3], TRD: [10.9, 63.5] })) {
    const p = proj(ll);
    assert.ok(p && p[0] >= 0 && p[0] <= W && p[1] >= 0 && p[1] <= H, `${code} at ${p}`);
    assert.ok(!inInset(p), code);
  }
});

test('the Canaries are in the inset, and places far off are on neither', () => {
  for (const ll of [[-16.6, 28], [-15.4, 27.9], [-13.6, 28.9], [-17.9, 28.6]]) assert.ok(inInset(proj(ll)), String(ll));
  for (const ll of [[55.5, -20.9], [-61.5, 16.3], [15.5, 78.2]]) assert.equal(proj(ll), null, String(ll)); // Réunion, Guadeloupe, Svalbard
});

test('the borders file has every country the European data can report, under its number', () => {
  const atlas = JSON.parse(readFileSync(new URL('../vendor/countries-50m.json', import.meta.url)));
  const ids = new Map(atlas.objects.countries.geometries.map((g) => [g.id, g.properties.name]));
  const [head, ...rows] = readFileSync(new URL('../../../data/eurostat_countries.csv', import.meta.url), 'utf8').trim().split(/\r?\n/).map((l) => l.split(','));
  const names = { 'Bosnia and Herzegovina': 'Bosnia and Herz.', 'North Macedonia': 'Macedonia' };
  for (const r of rows) {
    const name = r[head.indexOf('name')];
    assert.equal(ids.get(r[head.indexOf('iso_number')]), names[name] || name);
  }
});
