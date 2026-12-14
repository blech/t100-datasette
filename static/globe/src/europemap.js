// An equal-area projection of Europe, Iceland to Cyprus and the North Cape to Crete, with the Canary Islands in an inset
// at the lower left. It has usamap.js's interface (fitSize, insetFrames), so the front page draws both maps alike.
// Takes the d3 namespace (the vendored UMD build sets window.d3) as an argument. Places outside the frame project to null.
import { multiplex } from './usamap.js';

const EPSILON = 1e-6;

// boxes in units of the scale, relative to the translate (which is 52N 10E, the projection's centre)
export const FRAME = [[-0.50, -0.335], [0.50, 0.325]];
export const CANARIES = [[-0.50, 0.215], [-0.36, 0.325]];
export const WIDTH = FRAME[1][0] - FRAME[0][0];
export const HEIGHT = FRAME[1][1] - FRAME[0][1];

const inBox = ([x, y], [[x0, y0], [x1, y1]]) => x >= x0 && x <= x1 && y >= y0 && y <= y1;

export function geoEurope(d3) {
  const main = d3.geoAzimuthalEqualArea().rotate([-10, -52]).precision(0.2);
  const canaries = d3.geoAzimuthalEqualArea().rotate([15.75, -28.5]).precision(0.2);
  const parts = [main, canaries];
  const box = ([[x0, y0], [x1, y1]]) => {
    const k = main.scale();
    const [x, y] = main.translate();
    return [[x + x0 * k + EPSILON, y + y0 * k + EPSILON], [x + x1 * k - EPSILON, y + y1 * k - EPSILON]];
  };

  // the inset wins: its corner is not the main map's
  function projection(lonLat) {
    const inset = canaries(lonLat);
    if (inset && inBox(inset, box(CANARIES))) return inset;
    const p = main(lonLat);
    return p && inBox(p, box(FRAME)) && !inBox(p, box(CANARIES)) ? p : null;
  }

  // nothing but sea is under the inset, so both parts can be drawn at once
  projection.stream = (stream) => multiplex(parts.map((p) => p.stream(stream)));

  projection.fitSize = ([w, h], margin = 1) => {
    const k = Math.max(1, Math.min((w - 2 * margin) / WIDTH, (h - 2 * margin) / HEIGHT));
    const mid = (i) => ((FRAME[0][i] + FRAME[1][i]) / 2) * k;
    main.scale(k).translate([w / 2 - mid(0), h / 2 - mid(1)]).clipExtent(box(FRAME));
    const [[x0, y0], [x1, y1]] = box(CANARIES);
    canaries.scale(k * 1.4).translate([(x0 + x1) / 2, (y0 + y1) / 2]).clipExtent([[x0, y0], [x1, y1]]);
    return projection;
  };
  projection.scale = () => main.scale();
  projection.translate = () => main.translate();
  projection.insetFrames = () => [box(CANARIES)];

  return projection.fitSize([WIDTH * 800, HEIGHT * 800]);
}
