#!/usr/bin/env node
// Call one CloudPivot API from a specific logged-in CDP page (token stays in browser memory only).
// argv[2]: path to request JSON: {targetId, method, api, bodyPath?, body?, out?, quiet?}
// Out file shape: {status, body, text?}. stdout prints a short non-sensitive summary.
import fs from 'node:fs';
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const reqPath = process.argv[2];
const req = reqPath ? JSON.parse(fs.readFileSync(reqPath, 'utf8')) : JSON.parse(fs.readFileSync(0, 'utf8'));
const pages = await (await fetch(CDP + '/json/list')).json();
const page = pages.find(p => p.type === 'page' && p.id === req.targetId);
if (!page) { console.error('target not found ' + req.targetId); process.exit(65); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws error')); });
let nid = 1; const pend = new Map();
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pend.has(m.id)) { const p = pend.get(m.id); pend.delete(m.id); m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result); } };
function call(method, params = {}) { return new Promise((resolve, reject) => { const id = nid++; pend.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })); setTimeout(() => { if (pend.has(id)) { pend.delete(id); reject(new Error('timeout ' + method)); } }, 120000).unref(); }); }
await call('Runtime.enable');
let bodyText = null;
if (req.bodyPath) bodyText = fs.readFileSync(req.bodyPath, 'utf8');
else if (req.body !== undefined) bodyText = typeof req.body === 'string' ? req.body : JSON.stringify(req.body);
const api = String(req.api || '');
if (!api.startsWith('/api/')) throw new Error('api must start /api/');
const method = String(req.method || 'GET').toUpperCase();
const expr = `(async()=>{try{const t=localStorage.getItem('token')||'';const r=await fetch(${JSON.stringify(api)},{method:${JSON.stringify(method)},credentials:'include',headers:{'Content-Type':'application/json','Authorization':'Bearer '+t},body:${bodyText === null ? 'undefined' : JSON.stringify(bodyText)}});const x=await r.text();return {status:r.status,text:x};}catch(e){return {status:0,error:String(e)}}})()`;
const out = await call('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true, userGesture: true });
if (out.exceptionDetails) { console.error('JS exception'); process.exit(66); }
const v = out.result && out.result.value;
if (!v) { console.error('no value'); process.exit(67); }
let parsed = null; try { parsed = JSON.parse(v.text); } catch {}
const result = { status: v.status, body: parsed, text: parsed === null ? v.text : undefined, error: v.error };
if (req.out) fs.writeFileSync(req.out, JSON.stringify(result));
const b = parsed || {};
const summary = parsed === null ? { status: v.status, error: v.error, textHead: String(v.text || '').slice(0, 200) } : { status: v.status, errcode: b.errcode, errmsg: b.errmsg, traceId: b.traceId, dataType: Array.isArray(b.data) ? 'array:' + b.data.length : typeof b.data };
console.log(JSON.stringify(summary));
ws.close();
