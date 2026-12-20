// usage: node cdp_nav.mjs <targetId|urlSubstr> <url>
const [target, url] = process.argv.slice(2);
const list = await (await fetch('http://127.0.0.1:9222/json/list')).json();
let page = list.find(p => p.id === target) || list.find(p => p.type === 'page' && p.url.includes(target));
if (!page) { console.error('no target', target); process.exit(2); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 1;
ws.onmessage = (ev) => { const m = JSON.parse(ev.data); if (m.id === 1) { console.log('navigated', JSON.stringify(m.result || m.error)); ws.close(); } };
ws.send(JSON.stringify({ id: 1, method: 'Page.navigate', params: { url } }));
await new Promise(r => setTimeout(r, 1500));
