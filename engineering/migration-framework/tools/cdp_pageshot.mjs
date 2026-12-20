#!/usr/bin/env node
// Navigate an existing tab (read-only view) and wait until expected text renders, then screenshot.
// Usage: node cdp_pageshot.mjs <json-file>
// { targetId, url, path, expectText?, timeoutMs?, scrollY?, full? }
import fs from 'node:fs';
import path from 'node:path';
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
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function ev(expr) { const r = await call('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); return r.result ? r.result.value : undefined; }
const TEXT_EXPR = `(()=>{let t=document.body?document.body.innerText:'';for(const f of document.querySelectorAll('iframe')){try{const d=f.contentDocument;if(d&&d.body)t+='\\n'+d.body.innerText;}catch(e){}}return t;})()`;
try {
  await call('Page.enable'); await call('Runtime.enable'); await call('Page.bringToFront');
  await call('Page.navigate', { url: cfg.url });
  const deadline = Date.now() + (cfg.timeoutMs || 30000);
  let txt = '', ready = false;
  while (Date.now() < deadline) {
    await sleep(500);
    try { txt = await ev(TEXT_EXPR); } catch {}
    if (typeof txt === 'string' && (!cfg.expectText || txt.includes(cfg.expectText))) {
      // let async widgets settle
      await sleep(1200); ready = true; break;
    }
  }
  const meta = await ev(`(()=>{let t=${TEXT_EXPR};return {title:document.title,url:location.href,ready:document.readyState,bodyLen:t.length,iframes:document.querySelectorAll('iframe').length,hasExpected:${JSON.stringify(cfg.expectText || '')}?t.includes(${JSON.stringify(cfg.expectText || '')}):true};})()`);
  console.log('META ' + JSON.stringify(meta) + ' ready=' + ready);
  if (cfg.scrollY || cfg.scrollScript) {
    if (cfg.scrollScript) await ev(cfg.scrollScript);
    else await ev(`window.scrollTo(0, ${Number(cfg.scrollY || 0)}); 'ok'`);
    await sleep(700);
  }
  const params = { format: 'png', fromSurface: true };
  if (cfg.full) {
    const metrics = await call('Page.getLayoutMetrics');
    const cs = metrics.cssContentSize || metrics.contentSize;
    params.captureBeyondViewport = true;
    params.clip = { x: 0, y: 0, width: Math.max(1, Math.ceil(cs.width)), height: Math.min(16000, Math.max(1, Math.ceil(cs.height))), scale: 1 };
  }
  const r = await call('Page.captureScreenshot', params, cfg.shotTimeoutMs || 30000);
  fs.mkdirSync(path.dirname(cfg.path), { recursive: true });
  fs.writeFileSync(cfg.path, Buffer.from(r.data, 'base64'));
  console.log('SHOT ' + cfg.path + ' bytes=' + fs.statSync(cfg.path).size);
} catch (e) {
  console.error('ERROR ' + (e && e.stack ? e.stack : String(e))); process.exitCode = 1;
} finally {
  try { ws.close(); } catch {}
  setTimeout(() => process.exit(process.exitCode || 0), 500);
}
