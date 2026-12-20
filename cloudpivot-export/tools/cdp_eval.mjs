// Minimal CDP evaluator: node cdp_eval.mjs <urlSubstr> <jsFile> [outFile]
// Runs the JS file content as an async function body inside the matching page.
import fs from 'node:fs';

const [urlSubstr, jsFile, outFile] = process.argv.slice(2);
if (!urlSubstr || !jsFile) {
  console.error('usage: node cdp_eval.mjs <urlSubstr> <jsFile> [outFile]');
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
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { res, rej } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? rej(new Error(JSON.stringify(msg.error))) : res(msg.result);
  }
};
const send = (method, params) => new Promise((res, rej) => {
  const i = ++id;
  pending.set(i, { res, rej });
  ws.send(JSON.stringify({ id: i, method, params }));
});
const code = fs.readFileSync(jsFile, 'utf8');
const expression = `(async () => {\n${code}\n})()`;
const r = await send('Runtime.evaluate', {
  expression,
  awaitPromise: true,
  returnByValue: true,
  userGesture: false,
});
if (r.exceptionDetails) {
  console.error('EXCEPTION', JSON.stringify(r.exceptionDetails).slice(0, 3000));
  ws.close();
  process.exit(1);
}
const val = r.result.value;
const text = typeof val === 'string' ? val : JSON.stringify(val, null, 2);
if (outFile) {
  fs.writeFileSync(outFile, text, 'utf8');
  console.log('saved', outFile, text.length, 'chars');
} else {
  console.log(text);
}
ws.close();
