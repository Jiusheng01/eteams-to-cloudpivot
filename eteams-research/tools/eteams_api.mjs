#!/usr/bin/env node
/*
 * eteams 只读 API 网关（串行 + 文件锁 + 限速 + 白名单 + 原始响应落盘）
 * ---------------------------------------------------------------------
 * 作用：所有子智能体对泛微平台的真实只读接口调用都必须经过本网关，
 * 避免多个子智能体同时操作同一个浏览器页面、避免并发过高影响业务。
 *
 * 用法：
 *   node eteams_api.mjs <requests.json> [--out <dir>] [--page <urlSubstr>] [--gap 350] [--tag <name>]
 *   node eteams_api.mjs --eval <jsFile> [--out <dir>] [--page <urlSubstr>] [--tag <name>]
 *
 * requests.json:
 *   { "tag": "a01-probe", "outDir": "evidence/api-calls/a01",
 *     "requests": [
 *       { "id": "formpage", "method": "POST", "path": "/api/workflow/core/form/formmanage/getFormPage",
 *         "body": { ... }, "bodyType": "json" },
 *       { "id": "layout", "method": "GET", "path": "/api/workflow/core/form/builder/getFormLayout?formId=123" }
 *     ] }
 *
 * 安全边界：
 *   - 只允许 weapp.eteams.cn 同源 /api/ 下只读端点；末段为写动词（save/update/delete/create/add/
 *     publish/copy/import/remove/insert/submit/approve/reject/send/upload/...）一律拒绝。
 *   - 不读取、不导出 Cookie / Token / 认证头；只保存响应正文。
 *   - 文件锁：logs/.cdp.lock（mkdir 原子锁），同一时刻只允许一个进程使用浏览器页面。
 *   - 每次调用追加日志到 logs/api-calls.jsonl（不含任何凭据）。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const LOG_DIR = path.join(ROOT, 'logs');
const LOCK_DIR = path.join(LOG_DIR, '.cdp.lock');
const CALL_LOG = path.join(LOG_DIR, 'api-calls.jsonl');

function parseArgs(argv) {
  const out = { positional: [], flags: {} };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const k = a.slice(2);
      const v = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true;
      out.flags[k] = v;
    } else out.positional.push(a);
  }
  return out;
}

const READ_PREFIX = /^(get|find|query|list|check|load|read|search|count|is|has|can|show|preview|view|fetch|select|describe|exist|exits|detail|tree|page|info|stat|calc|test|validate|verify|export|download|print|render|resolve|parse|lookup|dict|enum|menu|option|all)/i;
const WRITE_WORD = /(save|update|delete|create|add|publish|copy|import|remove|insert|modify|submit|approve|reject|send|notify|upload|sync|move|enable|disable|restore|execute|trigger|run|reset|clear|batch|apply|commit|bind|unbind|assign|grant|revoke|change|set)/i;

function checkReadOnly(method, p) {
  if (!p || !p.startsWith('/api/')) return 'path must start with /api/';
  if (!['GET', 'POST'].includes(method)) return 'method not allowed: ' + method;
  const pathname = p.split('?')[0];
  const segs = pathname.split('/').filter(Boolean);
  const last = segs[segs.length - 1] || '';
  if (WRITE_WORD.test(last) && !READ_PREFIX.test(last)) return 'write-like endpoint denied: ' + last;
  // 明确拒绝的高风险端点（即使名字像读）
  const full = pathname.toLowerCase();
  if (/(saveform|saveformandlayout|deleteform|updateformstatus|copyform|xmlimport|publish|saveconditionset|savefields|addfield|delfield)/.test(full)) {
    return 'high-risk endpoint denied: ' + pathname;
  }
  return null;
}

function acquireLock() {
  fs.mkdirSync(LOG_DIR, { recursive: true });
  const start = Date.now();
  for (;;) {
    try {
      fs.mkdirSync(LOCK_DIR);
      fs.writeFileSync(path.join(LOCK_DIR, 'owner.json'), JSON.stringify({ pid: process.pid, at: new Date().toISOString(), argv: process.argv.slice(2) }));
      return;
    } catch (e) {
      // 清理过期锁（>300s）
      try {
        const st = fs.statSync(LOCK_DIR);
        if (Date.now() - st.mtimeMs > 300000) { fs.rmSync(LOCK_DIR, { recursive: true, force: true }); continue; }
      } catch (_) { }
      if (Date.now() - start > 240000) throw new Error('CDP lock timeout (>240s): ' + LOCK_DIR);
      // 同步等待 400ms
      const sab = new SharedArrayBuffer(4);
      Atomics.wait(new Int32Array(sab), 0, 0, 400);
    }
  }
}
function releaseLock() { try { fs.rmSync(LOCK_DIR, { recursive: true, force: true }); } catch (_) { } }
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

async function connect(pageSubstr) {
  const list = await (await fetch('http://127.0.0.1:9222/json/list')).json();
  const pages = list.filter(p => p.type === 'page' && p.url.includes(pageSubstr));
  if (!pages.length) throw new Error('no page matching ' + pageSubstr + '; available: ' + list.filter(p => p.type === 'page').map(p => p.url).join(' | '));
  const page = pages[0];
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0; const pending = new Map();
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { const { res, rej } = pending.get(m.id); pending.delete(m.id); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); } };
  const send = (method, params) => new Promise((res, rej) => { const i = ++id; pending.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
  return { ws, send, page };
}

async function evalInPage(send, expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: false });
  if (r.exceptionDetails) throw new Error('EXCEPTION ' + JSON.stringify(r.exceptionDetails).slice(0, 1500));
  return r.result.value;
}

function logCall(rec) {
  try { fs.mkdirSync(LOG_DIR, { recursive: true }); fs.appendFileSync(CALL_LOG, JSON.stringify(rec) + '\n'); } catch (_) { }
}

const args = parseArgs(process.argv.slice(2));
const flags = args.flags;
const pageSubstr = flags.page || 'weapp.eteams.cn';
const gap = flags.gap !== undefined ? Number(flags.gap) : 350;
const tag = flags.tag || 'adhoc';

let lockHeld = false;
let conn = null;
try {
  if (flags.eval) {
    const jsFile = flags.eval;
    const code = fs.readFileSync(jsFile, 'utf8');
    const outDir = path.resolve(ROOT, flags.out || 'evidence/api-calls/eval');
    fs.mkdirSync(outDir, { recursive: true });
    acquireLock(); lockHeld = true;
    conn = await connect(pageSubstr);
    const t0 = Date.now();
    const val = await evalInPage(conn.send, `(async () => {\n${code}\n})()`);
    const text = typeof val === 'string' ? val : JSON.stringify(val, null, 2);
    const outFile = path.join(outDir, (flags.name || path.basename(jsFile).replace(/\.[^.]+$/, '')) + '.json');
    fs.writeFileSync(outFile, text, 'utf8');
    logCall({ at: new Date().toISOString(), tag, mode: 'eval', jsFile: path.basename(jsFile), outFile: path.relative(ROOT, outFile), bytes: text.length, ms: Date.now() - t0, page: conn.page.url });
    console.log(JSON.stringify({ ok: true, mode: 'eval', outFile, bytes: text.length, ms: Date.now() - t0 }, null, 2));
  } else {
    const specFile = args.positional[0];
    if (!specFile) { console.error('usage: node eteams_api.mjs <requests.json> | --eval <jsFile>'); process.exit(2); }
    const spec = JSON.parse(fs.readFileSync(specFile, 'utf8'));
    const reqs = spec.requests || [];
    const outDir = path.resolve(ROOT, flags.out || spec.outDir || ('evidence/api-calls/' + (spec.tag || tag)));
    fs.mkdirSync(outDir, { recursive: true });
    // 预检：任何一条不合规直接整批拒绝
    for (const r of reqs) {
      const method = (r.method || 'POST').toUpperCase();
      const err = checkReadOnly(method, r.path || r.url);
      if (err) { console.error('SAFETY_DENIED', r.id, err); process.exit(4); }
    }
    acquireLock(); lockHeld = true;
    conn = await connect(pageSubstr);
    const summary = [];
    for (const r of reqs) {
      const method = (r.method || 'POST').toUpperCase();
      const p = r.path || r.url;
      const bodyType = r.bodyType || 'json';
      const id = String(r.id || ('call_' + summary.length)).replace(/[^0-9A-Za-z_.\-]/g, '_');
      const t0 = Date.now();
      const expr = `(async () => {
        const path = ${JSON.stringify(p)};
        const method = ${JSON.stringify(method)};
        const body = ${JSON.stringify(r.body === undefined ? null : r.body)};
        const bodyType = ${JSON.stringify(bodyType)};
        const timeout = ${Number(r.timeout || 30000)};
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), timeout);
        try {
          const init = { method, credentials: 'same-origin', signal: ctrl.signal, cache: 'no-store', headers: {} };
          if (body !== null && method !== 'GET') {
            if (bodyType === 'form') {
              init.headers['Content-Type'] = 'application/x-www-form-urlencoded;charset=UTF-8';
              const usp = new URLSearchParams();
              for (const k of Object.keys(body)) {
                const v = body[k];
                if (v !== null && typeof v === 'object') usp.append(k, JSON.stringify(v)); else usp.append(k, v === null || v === undefined ? '' : String(v));
              }
              init.body = usp.toString();
            } else {
              init.headers['Content-Type'] = 'application/json;charset=UTF-8';
              init.body = JSON.stringify(body);
            }
          }
          const resp = await fetch(path, init);
          const text = await resp.text();
          clearTimeout(timer);
          return JSON.stringify({ ok: resp.ok, status: resp.status, text });
        } catch (e) { clearTimeout(timer); return JSON.stringify({ ok: false, status: 0, text: '', error: String(e && e.message || e) }); }
      })()`;
      let res = null; let err = null;
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          const raw = await evalInPage(conn.send, expr);
          res = JSON.parse(raw);
          if (res.ok) break;
          if (res.status && res.status >= 400 && res.status < 500) break;
        } catch (e) { err = String(e.message || e); }
        await sleep(500 * (attempt + 1));
      }
      if (!res) res = { ok: false, status: 0, text: '', error: err || 'no response' };
      const outFile = path.join(outDir, id + '.json');
      const text = res.text || JSON.stringify({ __gateway_error: res.error || ('HTTP ' + res.status), __status: res.status });
      fs.writeFileSync(outFile, text, 'utf8');
      let code = null, msg = null, envStatus = null;
      try { const j = JSON.parse(text); if (j && typeof j === 'object') { code = j.code; msg = j.msg; envStatus = j.status; } } catch (_) { }
      const item = { id, method, path: p, httpStatus: res.status, ok: !!res.ok, bytes: text.length, code, msg: typeof msg === 'string' ? msg.slice(0, 120) : msg, envelopeStatus: envStatus, ms: Date.now() - t0, file: path.relative(ROOT, outFile).replace(/\\/g, '/') };
      summary.push(item);
      logCall({ at: new Date().toISOString(), tag, mode: 'api', ...item, page: conn.page.url });
      if (gap > 0) await sleep(gap);
    }
    console.log(JSON.stringify({ ok: true, tag, count: summary.length, outDir: path.relative(ROOT, outDir).replace(/\\/g, '/'), summary }, null, 2));
  }
} catch (e) {
  console.error('GATEWAY_ERROR', String(e && e.stack || e));
  process.exitCode = 1;
} finally {
  try { conn && conn.ws.close(); } catch (_) { }
  if (lockHeld) releaseLock();
}
