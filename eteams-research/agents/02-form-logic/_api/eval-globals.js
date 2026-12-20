// read-only probe: discover library version map / app registry / TEAMS config keys
const out = {};
try {
  const m = window.WEAPP_LIB_VERSION_MAP || {};
  out.versionMapKeys = Object.keys(m);
  out.versionMapSample = {};
  for (const k of Object.keys(m)) { if (/excel|form|ebd|ui/i.test(k)) out.versionMapSample[k] = JSON.stringify(m[k]).slice(0, 300); }
} catch (e) { out.versionMapErr = String(e); }
try {
  out.teamsKeys = Object.keys(window.TEAMS || {});
  const t = window.TEAMS || {};
  out.teamsSimple = {};
  for (const k of Object.keys(t)) { const v = t[k]; if (v === null || ['string', 'number', 'boolean'].includes(typeof v)) out.teamsSimple[k] = typeof v === 'string' ? v.slice(0, 200) : v; }
} catch (e) { out.teamsErr = String(e); }
try {
  out.scripts = Array.from(document.querySelectorAll('script[src]')).map(s => s.src).filter(u => /excel|form|build/i.test(u)).slice(0, 80);
} catch (e) { out.scriptsErr = String(e); }
return JSON.stringify(out, null, 1);
