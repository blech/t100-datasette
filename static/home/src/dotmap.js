import { placeOnMap, hitTest, drawMap, dotTip } from './map.js';

// A front page map (the US's and Europe's): land, and dots to point at and click, redrawn as its box resizes and the theme changes.
// els: {box, canvas, tip, status}; proj: a projection with fitSize and insetFrames; outline: drawMap's {nation, faint, borders};
// dots(): {points, group} to show now, busiest first; theme: the one to start with, themeFor(id) the one chosen later.
// Returns {redot}, to call when dots() has changed. `onTheme` runs before a redraw in a new theme; dotScale(width) shrinks the dots.
export function dotMap({ box, canvas, tip, status }, { proj, outline, dots, theme, themeFor, onTheme = () => {}, dotScale = () => 1 }) {
  const ctx = canvas.getContext('2d');
  const path = window.d3.geoPath(proj, ctx);
  let placed = [];
  let labels = new Map();
  let group = 'airport';
  let highlight = -1;
  let w = 1;
  let h = 1;

  // pointing at a dot shows its label at once and the full popover after a pause, as the browser's own hover text for an
  // airport's code does (a delay the browser sets, so this one is ours: TIP_DELAY)
  const TIP_DELAY = 1000;
  let tipTimer = 0;
  const hideTip = () => { clearTimeout(tipTimer); tip.hidden = true; };
  const showTip = (i) => {
    const p = placed[i];
    // placed is busiest first, so a dot's place in it is its rank
    tip.textContent = dotTip(p, i + 1, group);
    tip.hidden = false; // shown before it's placed: it has no size until then
    // beside the dot and its label, which has the airport's code
    const [lx, , lw] = labels.get(i) ?? [p.x, 0, 0];
    const beside = Math.max(p.x + p.r, lx + lw) + 6;
    const left = beside + tip.offsetWidth > w ? Math.min(p.x - p.r, lx) - 6 - tip.offsetWidth : beside;
    tip.style.left = `${Math.max(0, Math.min(left, w - tip.offsetWidth))}px`;
    tip.style.top = `${Math.max(0, Math.min(p.y - 30, h - tip.offsetHeight))}px`;
  };
  const draw = () => { labels = drawMap(ctx, { w, h, path, frames: proj.insetFrames(), ...outline, placed, theme, highlight, group }); };
  function redot() {
    const now = dots();
    group = now.group;
    ({ placed } = placeOnMap(now.points, proj, dotScale(w)));
    highlight = -1;
    hideTip();
    draw();
  }
  function layout() {
    const r = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = Math.max(1, r.width);
    h = Math.max(1, r.height);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    proj.fitSize([w, h]);
    redot();
  }
  function pointAt(e) {
    const r = canvas.getBoundingClientRect();
    return hitTest(placed, e.clientX - r.left, e.clientY - r.top);
  }
  canvas.addEventListener('pointermove', (e) => {
    const i = pointAt(e);
    if (i === highlight) return;
    highlight = i;
    canvas.classList.toggle('pointing', i >= 0);
    hideTip();
    if (i >= 0) tipTimer = setTimeout(() => showTip(i), TIP_DELAY);
    draw();
  });
  canvas.addEventListener('pointerleave', () => { highlight = -1; hideTip(); canvas.classList.remove('pointing'); draw(); });
  canvas.addEventListener('click', (e) => {
    const i = pointAt(e);
    if (i >= 0) location.href = placed[i].href;
  });
  document.addEventListener('t100:theme', (e) => { theme = themeFor(e.detail.id) || theme; onTheme(theme); draw(); });
  new ResizeObserver(layout).observe(box);
  status.remove();
  return { redot };
}
