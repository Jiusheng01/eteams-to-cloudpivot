// read-only probe: list loaded JS resources & globals on current page
const entries = performance.getEntriesByType('resource').map(e => ({ name: e.name, initiatorType: e.initiatorType, size: e.transferSize }));
const js = entries.filter(e => /\.js(\?|$)|chunk|static/i.test(e.name));
const keys = [];
for (const k of Object.getOwnPropertyNames(window)) {
  if (/excel|formbuilder|weapp|expr|formula/i.test(k)) keys.push(k);
}
let webpackKeys = [];
try { webpackKeys = Object.keys(window).filter(k => /^webpackJsonp/.test(k)); } catch (e) {}
return JSON.stringify({ url: location.href, total: entries.length, jsCount: js.length, js: js.slice(0, 400), keys, webpackKeys }, null, 1);
