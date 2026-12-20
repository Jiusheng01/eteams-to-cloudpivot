#!/usr/bin/env node
// Reload a page and collect console/exception/log events for a bounded time.
// Usage: node cdp_console_capture.mjs <targetId> <outFile> [waitMs]
import fs from 'node:fs';
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const targetId = process.argv[2];
const outFile = process.argv[3] || 'console_capture.json';
const waitMs = Number(process.argv[4] || 12000);
const pages = await (await fetch(CDP + '/json/list')).json();
const p = pages.find(x => x.type === 'page' && x.id === targetId);
if (!p) { console.error('target not found'); process.exit(65); }
const ws = new WebSocket(p.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws error')); });
let id = 1; const pend = new Map(); const events = [];
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pend.has(m.id)) { const q = pend.get(m.id); pend.delete(m.id); m.error ? q.reject(new Error(JSON.stringify(m.error))) : q.resolve(m.result); return; } if (m.method && (m.method.startsWith('Runtime.') || m.method.startsWith('Log.'))) events.push(m); };
function call(method, params = {}) { return new Promise((resolve, reject) => { const i = id++; pend.set(i, { resolve, reject }); ws.send(JSON.stringify({ id: i, method, params })); setTimeout(() => { if (pend.has(i)) { pend.delete(i); reject(new Error('timeout ' + method)); } }, 30000).unref(); }); }
await call('Runtime.enable'); await call('Log.enable'); await call('Page.enable');
await call('Page.reload');
await new Promise(r => setTimeout(r, 6000));
if (process.argv[5] === 'clickAdd') {
  try { await call('Runtime.evaluate', { expression: "(()=>{const b=document.querySelector('.list-action-add'); if(b){b.click();return 'clicked'} return 'no-button'})()", returnByValue: true }); } catch (e) { console.error('clickAdd failed ' + e.message); }
}
await new Promise(r => setTimeout(r, waitMs));
const out = { targetId, url: p.url, eventCount: events.length, events: [] };
for (const e of events) {
  if (e.method === 'Runtime.exceptionThrown') {
    const d = e.params.exceptionDetails || {};
    out.events.push({ kind: 'exception', text: (d.exception && d.exception.description || d.text || '').slice(0, 1200), url: d.url || '', line: d.lineNumber });
  } else if (e.method === 'Runtime.consoleAPICalled') {
    const t = e.params.type; if (t === 'error' || t === 'warning') {
      out.events.push({ kind: 'console.' + t, text: (e.params.args || []).map(a => a.value !== undefined ? String(a.value) : (a.description || a.type)).join(' ').slice(0, 800) });
    }
  } else if (e.method === 'Log.entryAdded') {
    const en = e.params.entry || {}; if (en.level === 'error' || en.level === 'warning') out.events.push({ kind: 'log.' + en.level, text: String(en.text || '').slice(0, 800), url: en.url || '' });
  }
}
fs.writeFileSync(outFile, JSON.stringify(out, null, 2));
console.log('eventCount=' + events.length + ' filtered=' + out.events.length);
for (const e of out.events.slice(0, 40)) console.log(JSON.stringify(e).slice(0, 500));
ws.close(); process.exit(0);
