// Capture network traffic of a matching page during reload or a JS action.
// usage: node cdp_net_capture.mjs <urlSubstr> <outFile> [reloadSeconds] [jsFile]
import fs from 'node:fs';

const [urlSubstr, outFile, reloadSeconds = '10', jsFile] = process.argv.slice(2);
if (!urlSubstr || !outFile) {
  console.error('usage: node cdp_net_capture.mjs <urlSubstr> <outFile> [reloadSeconds] [jsFile]');
  process.exit(2);
}
const list = await (await fetch('http://127.0.0.1:9222/json/list')).json();
const pages = list.filter((p) => p.type === 'page' && p.url.includes(urlSubstr));
if (!pages.length) {
  console.error('no page matching', urlSubstr, 'available:', list.map((p) => p.url));
  process.exit(3);
}
const page = pages[0];
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
let id = 0;
const pending = new Map();
const reqs = new Map();
const order = [];
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { res, rej } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? rej(new Error(JSON.stringify(msg.error))) : res(msg.result);
    return;
  }
  if (msg.method === 'Network.requestWillBeSent') {
    const p = msg.params;
    const rec = {
      reqId: p.requestId, url: p.request.url, method: p.request.method,
      postData: p.request.postData || null,
      hasPostData: p.request.hasPostData || false,
      type: p.type, ts: p.timestamp, initiator: p.initiator && p.initiator.type,
    };
    reqs.set(p.requestId, rec);
    order.push(p.requestId);
  } else if (msg.method === 'Network.responseReceived') {
    const p = msg.params;
    const rec = reqs.get(p.requestId);
    if (rec) { rec.status = p.response.status; rec.mimeType = p.response.mimeType; rec.respHeaders = p.response.headers; }
  } else if (msg.method === 'Network.loadingFinished') {
    const p = msg.params;
    const rec = reqs.get(p.requestId);
    if (rec) rec.finished = true;
  } else if (msg.method === 'Network.loadingFailed') {
    const p = msg.params;
    const rec = reqs.get(p.requestId);
    if (rec) { rec.failed = p.errorText; }
  }
};
const send = (method, params) => new Promise((res, rej) => {
  const i = ++id;
  pending.set(i, { res, rej });
  ws.send(JSON.stringify({ id: i, method, params }));
});
await send('Network.enable', {});
await send('Page.enable', {});
if (jsFile) {
  const code = fs.readFileSync(jsFile, 'utf8');
  const r = await send('Runtime.evaluate', { expression: `(async () => {\n${code}\n})()`, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) console.error('EXCEPTION', JSON.stringify(r.exceptionDetails).slice(0, 1000));
  await new Promise((r) => setTimeout(r, Number(reloadSeconds) * 1000));
} else {
  await send('Page.reload', { ignoreCache: true });
  await new Promise((r) => setTimeout(r, Number(reloadSeconds) * 1000));
}
// fetch response bodies for api requests
const out = [];
for (const rid of order) {
  const rec = reqs.get(rid);
  if (!rec) continue;
  if (!/\/api\//.test(rec.url) && !/\/papi\//.test(rec.url)) continue;
  let body = null;
  if (rec.hasPostData && !rec.postData) {
    try {
      const pd = await send('Network.getRequestPostData', { requestId: rid });
      rec.postData = pd.postData;
    } catch { }
  }
  if (rec.status && rec.status >= 200 && rec.status < 300 && !rec.failed) {
    try {
      const b = await send('Network.getResponseBody', { requestId: rid });
      body = b.base64Encoded ? Buffer.from(b.body, 'base64').toString('utf8') : b.body;
    } catch (e) { body = null; }
  }
  out.push({
    url: rec.url, method: rec.method, status: rec.status || 0,
    postData: rec.postData, body,
  });
}
fs.writeFileSync(outFile, JSON.stringify({ capturedAt: new Date().toISOString(), page: page.url, requests: out }, null, 2), 'utf8');
console.log('captured', out.length, 'api requests ->', outFile);
for (const r of out) console.log(r.method, r.status, r.url.replace('https://weapp.eteams.cn', '').slice(0, 160), r.postData ? 'BODY=' + String(r.postData).slice(0, 120) : '');
ws.close();
