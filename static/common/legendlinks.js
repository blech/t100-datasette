// Turn a Plot chart's legend entries into links: each entry whose name `hrefOf` gives an address for has its name made a link
// to it. The swatch stays as it was, so pointing at the entry still highlights its series (static/common/highlight.js).
export function linkLegend(chart, hrefOf) {
  for (const sw of chart.querySelectorAll('[class*="-swatch"]:not([class*="-swatches"])')) {
    const href = hrefOf(sw.textContent.trim());
    const text = [...sw.childNodes].find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
    if (!href || !text) continue;
    text.replaceWith(Object.assign(document.createElement('a'), { href, textContent: text.textContent }));
  }
}
