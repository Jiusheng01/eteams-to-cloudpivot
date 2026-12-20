#!/usr/bin/env node
// Generic CDP command runner for an existing logged-in session.
// Usage: echo '{"page":"admin|portal|any url substring","commands":[...]}' | node cdp_session.mjs
// Commands (executed in order):
//  eval   {expr, awaitPromise?}   -> returns value
//  click  {selector, waitMs?, nth?}    trusted Input click at element center
//  dblclick {selector}
//  hover  {selector}
//  key    {key, modifiers?, text?}
//  type   {text}  (Input.insertText)
//  wait   {ms}
// Output: JSON lines prefixed with "RESULT " for eval results.
import fs from 'node:fs';
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const input = JSON.parse(fs.readFileSync(0, 'utf8') || '{}');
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
if (input.initScript) { await call('Page.enable'); await call('Page.addScriptToEvaluateOnNewDocument', { source: input.initScript }); }
async function evalExpr(expr) {
  const r = await call('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true, userGesture: true });
  if (r.exceptionDetails) throw new Error('EXC ' + JSON.stringify(r.exceptionDetails).slice(0, 800));
  return r.result ? r.result.value : undefined;
}
async function rect(selector, nth = 0) {
  const rr = await evalExpr(`(()=>{const els=[...document.querySelectorAll(${JSON.stringify(selector)})]; const e=els[${nth}]; if(!e)return null; e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect(); const x=b.x+b.width/2,y=b.y+b.height/2; const top=document.elementFromPoint(x,y); return {x,y,w:b.width,h:b.height, top:top?top.tagName+'.'+String(top.className||'').slice(0,80):null, hit:top?e.contains(top)||top.contains(e):false};})()`);
  if (!rr) throw new Error('selector not found: ' + selector);
  return rr;
}
for (const c of (input.commands || [])) {
  if (c.type === 'eval') {
    const v = await evalExpr(c.expr);
    if (c.out) { fs.writeFileSync(c.out, typeof v === 'string' ? v : JSON.stringify(v, null, 2)); console.log('SAVED ' + c.out + ' (' + (typeof v === 'string' ? v.length : JSON.stringify(v).length) + ')'); }
    else console.log('RESULT ' + JSON.stringify(v));
  } else if (c.type === 'wait') { await sleep(c.ms || 500); }
  else if (c.type === 'hover') { const r = await rect(c.selector, c.nth || 0); await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x: r.x, y: r.y }); await sleep(c.waitMs || 400); }
  else if (c.type === 'click' || c.type === 'dblclick') { const r = await rect(c.selector, c.nth || 0); await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x: r.x, y: r.y }); await sleep(120); for (let i = 0; i < (c.type === 'dblclick' ? 2 : 1); i++) { await call('Input.dispatchMouseEvent', { type: 'mousePressed', x: r.x, y: r.y, button: 'left', clickCount: i + 1, buttons: 1 }); await call('Input.dispatchMouseEvent', { type: 'mouseReleased', x: r.x, y: r.y, button: 'left', clickCount: i + 1, buttons: 0 }); await sleep(80); } await sleep(c.waitMs || 400); }
  else if (c.type === 'key') { await call('Input.dispatchKeyEvent', { type: 'keyDown', key: c.key, code: c.code || c.key, modifiers: c.modifiers || 0 }); await call('Input.dispatchKeyEvent', { type: 'keyUp', key: c.key, code: c.code || c.key, modifiers: c.modifiers || 0 }); await sleep(c.waitMs || 200); }
  else if (c.type === 'type') { await call('Input.insertText', { text: c.text }); await sleep(c.waitMs || 200); }
  else if (c.type === 'screenshot') { const r = await call('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(c.path, Buffer.from(r.data, 'base64')); console.log('SHOT ' + c.path); }
  else if (c.type === 'navigate') { await call('Page.navigate', { url: c.url }); await sleep(c.waitMs || 1500); }
  else throw new Error('unknown command ' + c.type);
}
ws.close();
