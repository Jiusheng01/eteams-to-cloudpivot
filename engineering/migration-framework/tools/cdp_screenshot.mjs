#!/usr/bin/env node
// Read-only CDP screenshot helper for a specific existing tab.
// Usage: node cdp_screenshot.mjs <json-file>
// JSON: { targetId, path, mode: "viewport"|"full", scrollY?: number, waitMs?: 800 }
import fs from 'node:fs';
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const pages = await (await fetch(CDP + '/json/list')).json();
const chosen = pages.find(p => p.id === cfg.targetId && p.type === 'page');
if (!chosen) { console.error('target page not found'); process.exit(65); }
const ws = new WebSocket(chosen.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws error')); });
let nextId = 1; const pending = new Map();
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const { resolve, reject } = pending.get(m.id); pending.delete(m.id); m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result); } };
function call(method, params = {}, ms = 30000) { return new Promise((resolve, reject) => { const id = nextId++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })); setTimeout(() => { if (pending.has(id)) { pending.delete(id); reject(new Error('timeout ' + method)); } }, ms).unref(); }); }
try {
  await call('Page.enable');
  await call('Runtime.enable');
  await call('Page.bringToFront');
  await new Promise(r => setTimeout(r, cfg.waitMs || 800));
  if (typeof cfg.scrollY === 'number') {
    await call('Runtime.evaluate', { expression: `window.scrollTo(0, ${Number(cfg.scrollY)}); 'ok'`, returnByValue: true });
    await new Promise(r => setTimeout(r, 400));
  }
  const params = { format: 'png', fromSurface: true };
  if (cfg.mode === 'full') {
    const metrics = await call('Page.getLayoutMetrics');
    const cs = metrics.cssContentSize || metrics.contentSize;
    params.captureBeyondViewport = true;
    params.clip = { x: 0, y: 0, width: Math.max(1, Math.ceil(cs.width)), height: Math.min(16000, Math.max(1, Math.ceil(cs.height))), scale: 1 };
    console.log('CLIP ' + JSON.stringify(params.clip));
  }
  const r = await call('Page.captureScreenshot', params, cfg.timeoutMs || 30000);
  fs.mkdirSync((await import('node:path')).dirname(cfg.path), { recursive: true });
  fs.writeFileSync(cfg.path, Buffer.from(r.data, 'base64'));
  console.log('SHOT ' + cfg.path + ' bytes=' + fs.statSync(cfg.path).size);
} catch (e) {
  console.error('ERROR ' + (e && e.stack ? e.stack : String(e)));
  process.exitCode = 1;
} finally {
  try { ws.close(); } catch {}
  setTimeout(() => process.exit(process.exitCode || 0), 500);
}
