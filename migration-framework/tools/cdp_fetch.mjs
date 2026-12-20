#!/usr/bin/env node
// Same-origin CloudPivot API bridge through the existing logged-in Chrome session (CDP).
// Request JSON is read from stdin. No cookie/token is read or printed by this script.
const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const TARGET_ORIGIN = process.env.TARGET_ORIGIN || 'https://cloudpivot.example.invalid';
const TIMEOUT_MS = Number(process.env.CDP_TIMEOUT_MS || 120000);
let buf=''; process.stdin.setEncoding('utf8'); for await (const c of process.stdin) buf += c;
let req; try { req = JSON.parse(buf || '{}'); } catch (e) { console.error('invalid request JSON'); process.exit(64); }
const needTarget = process.env.CDP_TARGET_ID || req.targetId || '';
const pages = await (await fetch(CDP + '/json/list')).json();
let candidates = pages.filter(p => p.type === 'page' && String(p.url||'').startsWith(TARGET_ORIGIN));
if (needTarget) candidates = candidates.filter(p => p.id === needTarget);
if (!candidates.length) { console.error('no target-origin page'); process.exit(65); }
let chosen = candidates.find(p => /cplab_exp_01/.test(p.url)) || candidates[0];
const ws = new WebSocket(chosen.webSocketDebuggerUrl);
await new Promise((resolve,reject)=>{ ws.onopen=resolve; ws.onerror=()=>reject(new Error('websocket error')); });
let next=1; const pending=new Map();
ws.onmessage = ev => { const m=JSON.parse(ev.data); if(m.id&&pending.has(m.id)){const {resolve,reject}=pending.get(m.id);pending.delete(m.id); if(m.error)reject(new Error(JSON.stringify(m.error))); else resolve(m.result);} };
function call(method,params={}){ return new Promise((resolve,reject)=>{ const id=next++; pending.set(id,{resolve,reject}); ws.send(JSON.stringify({id,method,params})); setTimeout(()=>{if(pending.has(id)){pending.delete(id);reject(new Error('CDP timeout '+method));}}, TIMEOUT_MS).unref(); }); }
await call('Runtime.enable',{});
const method=String(req.method||'GET').toUpperCase();
const api=String(req.api||'');
if(!api.startsWith('/api/')) throw new Error('api must start /api/');
let expression;
if(req.binary){
  expression = `(async()=>{try{const token=localStorage.getItem('token')||'';const r=await fetch(${JSON.stringify(api)},{method:${JSON.stringify(method)},credentials:'include',headers:{'Content-Type':'application/json','Authorization':'Bearer '+token},body:${req.body == null ? 'undefined' : JSON.stringify(JSON.stringify(req.body))}});const b=new Uint8Array(await r.arrayBuffer());let s='';const CH=0x8000;for(let i=0;i<b.length;i+=CH){s+=String.fromCharCode(...b.subarray(i,i+CH));}return {ok:true,status:r.status,contentType:r.headers.get('content-type')||'',base64:btoa(s)}}catch(e){return {ok:false,error:String(e)}}})()`;
} else {
  expression = `(async()=>{try{const token=localStorage.getItem('token')||'';const r=await fetch(${JSON.stringify(api)},{method:${JSON.stringify(method)},credentials:'include',headers:{'Content-Type':'application/json','Authorization':'Bearer '+token},body:${req.body == null ? 'undefined' : JSON.stringify(JSON.stringify(req.body))}});const t=await r.text();let j=null;try{j=JSON.parse(t)}catch(e){};return {ok:true,status:r.status,text:t,json:j,contentType:r.headers.get('content-type')||''}}catch(e){return {ok:false,error:String(e)}}})()`;
}
const out=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});
if(out.exceptionDetails){ console.error('JS exception'); process.exit(66); }
const val=out.result && out.result.value;
if(!val){ console.error('no evaluation value'); process.exit(67); }
ws.close();
if(val.ok === false){ console.log(JSON.stringify({status:0,body:null,error:val.error||'fetch failed'})); process.exit(0); }
const resultObj = req.binary ? {status:val.status,contentType:val.contentType,base64:val.base64} : {status:val.status,body:val.json,text:val.json===null?val.text:undefined};
if(req.out){ const fs = await import('node:fs'); fs.writeFileSync(req.out, JSON.stringify(resultObj)); console.log('SAVED '+req.out+' status='+val.status+' bytes='+(val.text?val.text.length:val.base64?val.base64.length:0)); } else console.log(JSON.stringify(resultObj));