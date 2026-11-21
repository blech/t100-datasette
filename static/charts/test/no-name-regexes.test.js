import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const STATIC = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const SKIP = new Set(['vendor', 'dist', 'test']);

function sources(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return SKIP.has(name) ? [] : sources(path);
    return name.endsWith('.js') ? [path] : [];
  });
}

// Names reach the browser display-ready (data/carrier_names.csv); no module works them out from BTS's legal names
test('no page script turns BTS names into display names', () => {
  const found = [];
  for (const file of [...sources(join(STATIC, 'charts')), ...sources(join(STATIC, 'home'))]) {
    const text = readFileSync(file, 'utf8');
    for (const word of ['shortName', 'shortNames', 'shortenField', 'shortAirlineName', 'LEGAL_ENDINGS', 'names.js']) {
      if (text.includes(word)) found.push(`${file.slice(STATIC.length)}: ${word}`);
    }
  }
  assert.deepEqual(found, []);
});
