// Manage isolated Chrome browser contexts (separate cookie/localStorage jars) via CDP.
// Usage: node cdp_context.mjs create <role> [url]
//        node cdp_context.mjs list
//        node cdp_context.mjs dispose <role>
import fs from 'node:fs';
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const STATE = process.env.SESSION_STATE || 'artifacts/permission-research/sessions_state.json';
const ver = await (await fetch(CDP + '/json/version')).json();
const ws = new WebSocket(ver.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws error')); });
let nid = 1; const pend = new Map();
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pend.has(m.id)) { const p = pend.get(m.id); pend.delete(m.id); m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result); } };
function call(method, params = {}) { return new Promise((resolve, reject) => { const id = nid++; pend.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })); setTimeout(() => { if (pend.has(id)) { pend.delete(id); reject(new Error('timeout ' + method)); } }, 30000).unref(); }); }
let st = {}; try { st = JSON.parse(fs.readFileSync(STATE, 'utf8')); } catch {}
const [cmd, role, url] = process.argv.slice(2);
if (cmd === 'create') {
  if (!st[role]) {
    const c = await call('Target.createBrowserContext', { disposeOnDetach: false });
    const t = await call('Target.createTarget', { url: url || 'about:blank', browserContextId: c.browserContextId });
    st[role] = { browserContextId: c.browserContextId, targetId: t.targetId };
    fs.mkdirSync(STATE.replace(/[\\/][^\\/]+$/, ''), { recursive: true });
    fs.writeFileSync(STATE, JSON.stringify(st, null, 2));
    console.log('created', role, c.browserContextId, t.targetId);
  } else { console.log('exists', role, st[role].browserContextId); }
} else if (cmd === 'dispose') {
  if (st[role]) { await call('Target.disposeBrowserContext', { browserContextId: st[role].browserContextId }); delete st[role]; fs.writeFileSync(STATE, JSON.stringify(st, null, 2)); console.log('disposed', role); }
} else if (cmd === 'list') {
  console.log(JSON.stringify(st, null, 2));
}
ws.close();
