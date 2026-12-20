#!/usr/bin/env node
// Run a JSON request file (same shape as cdp_session.mjs input) against the CDP endpoint.
// Extra commands: iclick (click inside iframe by CSS selector), file (set file input inside iframe).
// Usage: node cdp_run_req.mjs <request.json> [resultOutFile]
import fs from 'node:fs';
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const reqFile = process.argv[2];
const outFile = process.argv[3];
if (!reqFile) { console.error('reqFile required'); process.exit(64); }
const input = JSON.parse(fs.readFileSync(reqFile, 'utf8'));
const lines = [];
const emit = (s) => { lines.push(s); console.log(s); };
const pages = await (await fetch(CDP + '/json/list')).json();
let candidates = pages.filter(p => p.type === 'page');
const pageMatch = input.page || process.env.PAGE_MATCH || 'cloudpivot.example.invalid';
if (pageMatch.startsWith('id:')) candidates = candidates.filter(p => p.id === pageMatch.slice(3));
else candidates = candidates.filter(p => String(p.url || '').includes(pageMatch));
if (!candidates.length) { console.error('no page for match ' + pageMatch); process.exit(65); }
const chosen = candidates[0];
const ws = new WebSocket(chosen.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('ws error')); });
let nextId = 1; const pending = new Map();
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const { resolve, reject } = pending.get(m.id); pending.delete(m.id); m.error ? reject(new Error(JSON.stringify(m.error))) : resolve(m.result); } };
function call(method, params = {}) { return new Promise((resolve, reject) => { const id = nextId++; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })); setTimeout(() => { if (pending.has(id)) { pending.delete(id); reject(new Error('timeout ' + method)); } }, 120000).unref(); }); }
await call('Runtime.enable');
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function evalExpr(expr) {
  const r = await call('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true, userGesture: true });
  if (r.exceptionDetails) throw new Error('EXC ' + JSON.stringify(r.exceptionDetails).slice(0, 800));
  return r.result ? r.result.value : undefined;
}
async function frameRect(frame, selector, nth = 0) {
  const expr = `(()=>{const fr=document.querySelectorAll('iframe')[${frame||0}]; const d=fr.contentDocument; const e=d.querySelectorAll(${JSON.stringify(selector)})[${nth}]; if(!e)return null; e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect(); const f=fr.getBoundingClientRect(); return {x:f.x+b.x+b.width/2, y:f.y+b.y+b.height/2, w:b.width, h:b.height};})()`;
  const rr = await evalExpr(expr);
  if (!rr) throw new Error('iframe selector not found: ' + selector + ' nth=' + nth);
  return rr;
}
async function mouseClick(x, y) {
  await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
  await sleep(100);
  await call('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1, buttons: 1 });
  await call('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1, buttons: 0 });
}
try {
  for (const c of (input.commands || [])) {
    if (c.type === 'eval') {
      const v = await evalExpr(c.expr);
      emit('RESULT ' + JSON.stringify(v));
    } else if (c.type === 'wait') { await sleep(c.ms || 500); }
    else if (c.type === 'click' || c.type === 'dblclick') {
      const r = await frameRect(c.frame || 0, c.selector, c.nth || 0);
      await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x: r.x, y: r.y });
      await sleep(120);
      const n = c.type === 'dblclick' ? 2 : 1;
      for (let i = 0; i < n; i++) {
        await call('Input.dispatchMouseEvent', { type: 'mousePressed', x: r.x, y: r.y, button: 'left', clickCount: i + 1, buttons: 1 });
        await call('Input.dispatchMouseEvent', { type: 'mouseReleased', x: r.x, y: r.y, button: 'left', clickCount: i + 1, buttons: 0 });
        await sleep(80);
      }
      await sleep(c.waitMs || 400);
    }
    else if (c.type === 'iclick') {
      const r = await frameRect(c.frame === undefined ? 1 : c.frame, c.selector, c.nth || 0);
      await mouseClick(r.x, r.y);
      await sleep(c.waitMs || 500);
      emit('ICLICK ' + JSON.stringify({ selector: c.selector, nth: c.nth || 0, x: Math.round(r.x), y: Math.round(r.y) }));
    }
    else if (c.type === 'file') {
      const frame = c.frame === undefined ? 1 : c.frame;
      const expr = `(()=>{const fr=document.querySelectorAll('iframe')[${frame}]; const d=fr.contentDocument; const e=d.querySelectorAll(${JSON.stringify(c.selector)})[${c.nth || 0}]; if(!e)return null; e.setAttribute('data-dsh-file-target','1'); return true;})()`;
      const ok = await evalExpr(expr);
      if (!ok) throw new Error('file input not found: ' + c.selector);
      const rr = await call('Runtime.evaluate', { expression: `document.querySelectorAll('iframe')[${frame}].contentDocument.querySelector('[data-dsh-file-target="1"]')`, returnByValue: false });
      if (!rr.result || !rr.result.objectId) throw new Error('no objectId for file input');
      await call('DOM.setFileInputFiles', { files: c.files, objectId: rr.result.objectId });
      await evalExpr(`(()=>{const fr=document.querySelectorAll('iframe')[${frame}]; const d=fr.contentDocument; const e=d.querySelector('[data-dsh-file-target="1"]'); if(e){e.dispatchEvent(new Event('change',{bubbles:true}));} return true;})()`);
      await sleep(c.waitMs || 500);
      emit('FILE_SET ' + JSON.stringify({ files: c.files, selector: c.selector }));
    }
    else if (c.type === 'type') { await call('Input.insertText', { text: c.text }); await sleep(c.waitMs || 200); }
    else if (c.type === 'key') { await call('Input.dispatchKeyEvent', { type: 'keyDown', key: c.key, code: c.code || c.key, modifiers: c.modifiers || 0 }); await call('Input.dispatchKeyEvent', { type: 'keyUp', key: c.key, code: c.code || c.key, modifiers: c.modifiers || 0 }); await sleep(c.waitMs || 200); }
    else if (c.type === 'screenshot') { const r = await call('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(c.path, Buffer.from(r.data, 'base64')); emit('SHOT ' + c.path); }
    else if (c.type === 'navigate') { await call('Page.navigate', { url: c.url }); await sleep(c.waitMs || 1500); }
    else throw new Error('unknown command ' + c.type);
  }
} catch (e) {
  emit('ERROR ' + (e && e.stack ? e.stack : String(e)));
  if (outFile) fs.writeFileSync(outFile, lines.join('\n') + '\n');
  ws.close(); process.exit(1);
}
if (outFile) fs.writeFileSync(outFile, lines.join('\n') + '\n');
ws.close();
