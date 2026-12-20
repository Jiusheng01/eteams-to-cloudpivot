#!/usr/bin/env node
// Read-only, same-origin CloudPivot API batch through an already logged-in CDP page.
// Request file: {targetId, outDir, calls:[{name, api}]}
// The browser token stays in page memory and is never returned or written.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const cfgPath = process.argv[2];
if (!cfgPath) { console.error('usage: node live_read_batch.mjs <request.json>'); process.exit(64); }
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const pages = await (await fetch(CDP + '/json/list')).json();
const page = pages.find(p => p.type === 'page' && p.id === cfg.targetId);
if (!page) { console.error('target not found: ' + cfg.targetId); process.exit(65); }
const outDir = path.resolve(cfg.outDir);
fs.mkdirSync(outDir, { recursive: true });
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = () => reject(new Error('websocket error')); });
let next = 1;
const pending = new Map();
ws.onmessage = ev => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) {
    const { resolve, reject } = pending.get(m.id);
    pending.delete(m.id);
    m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result);
  }
};
function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = next++;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
    setTimeout(() => { if (pending.has(id)) { pending.delete(id); reject(new Error('CDP timeout ' + method)); } }, 120000).unref();
  });
}
await call('Runtime.enable');
const manifest = {
  schemaVersion: '1.0.0',
  startedAt: new Date().toISOString(),
  method: 'GET',
  cdpTargetId: page.id,
  cdpPageUrl: page.url,
  calls: [],
};
for (const c of cfg.calls || []) {
  const api = String(c.api || '');
  if (!api.startsWith('/api/')) throw new Error('not an API path: ' + api);
  const expression = `(async()=>{try{const t=localStorage.getItem('token')||'';const r=await fetch(${JSON.stringify(api)},{method:'GET',credentials:'include',headers:{'Content-Type':'application/json','Authorization':'Bearer '+t}});const x=await r.text();return {status:r.status,text:x};}catch(e){return {status:0,error:String(e)}}})()`;
  const out = await call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: true });
  if (out.exceptionDetails) throw new Error('JS exception in read-only fetch: ' + c.name);
  const v = out.result && out.result.value;
  if (!v) throw new Error('no value for ' + c.name);
  let parsed = null;
  try { parsed = JSON.parse(v.text); } catch {}
  const result = { status: v.status, body: parsed, text: parsed === null ? v.text : undefined, error: v.error };
  const file = path.join(outDir, c.name + '.json');
  fs.writeFileSync(file, JSON.stringify(result));
  const raw = v.text || '';
  manifest.calls.push({
    name: c.name, api, status: v.status,
    errcode: parsed && typeof parsed === 'object' ? parsed.errcode : undefined,
    errmsg: parsed && typeof parsed === 'object' ? parsed.errmsg : undefined,
    bytes: Buffer.byteLength(raw), responseSha256: crypto.createHash('sha256').update(raw).digest('hex'), out: path.relative(process.cwd(), file),
  });
  console.log(c.name + ' ' + v.status + ' errcode=' + manifest.calls.at(-1).errcode + ' bytes=' + manifest.calls.at(-1).bytes);
}
manifest.finishedAt = new Date().toISOString();
fs.writeFileSync(path.join(outDir, 'READ_MANIFEST.json'), JSON.stringify(manifest, null, 2));
ws.close();
process.exit(0);
