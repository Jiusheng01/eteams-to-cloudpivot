const out = { href: location.href, title: document.title, entries: [] };
try {
  const res = performance.getEntriesByType('resource').map(e => ({ n: e.name.split('?')[0], t: e.initiatorType }));
  const seen = {};
  for (const r of res) { if (/(\/api\/|\/papi\/|\.js$|\.css$|cdn-static)/.test(r.n)) { const k = r.n; if (!seen[k]) { seen[k] = 1; out.entries.push(r); } } }
} catch (e) { out.err = String(e); }
return JSON.stringify(out);
