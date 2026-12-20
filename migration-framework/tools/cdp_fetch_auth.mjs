#!/usr/bin/env node
// Generic authenticated same-origin GET via CDP using page-local token + LowCode headers (in-memory only).
// Usage: node cdp_fetch_auth.mjs <targetId> <apiPathWithQuery> <outFile>
import fs from 'node:fs';
const CDP=process.env.CDP_URL||'http://127.0.0.1:9222';
const targetId=process.argv[2];
const api=process.argv[3];
const outFile=process.argv[4]||'fetch_auth.json';
if(!targetId||!api){console.error('usage: cdp_fetch_auth <targetId> <api> <outFile>');process.exit(64);}
const pages=await (await fetch(CDP+'/json/list')).json();
const p=pages.find(x=>x.type==='page'&&x.id===targetId);
if(!p){console.error('target not found');process.exit(65);}
const ws=new WebSocket(p.webSocketDebuggerUrl);
await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=()=>rej(new Error('ws error'));});
let id=1;const pend=new Map();
ws.onmessage=ev=>{const m=JSON.parse(ev.data);if(m.id&&pend.has(m.id)){const q=pend.get(m.id);pend.delete(m.id);m.error?q.reject(new Error(JSON.stringify(m.error))):q.resolve(m.result);}};
function call(method,params={}){return new Promise((resolve,reject)=>{const i=id++;pend.set(i,{resolve,reject});ws.send(JSON.stringify({id:i,method,params}));setTimeout(()=>{if(pend.has(i)){pend.delete(i);reject(new Error('timeout '+method));}},30000).unref();});}
await call('Runtime.enable');
const expr=`(async()=>{const t=localStorage.getItem('token')||'';const cid=localStorage.getItem('corpId')||'';const tid=localStorage.getItem('tenantId')||'';const h={'Authorization':'Bearer '+t};if(cid)h['X-LowCode-Corpid']=cid;if(tid)h['X-LowCode-Enginecode']=tid;try{const r=await fetch(${JSON.stringify(api)},{method:'GET',credentials:'include',headers:h});const x=await r.text();return {status:r.status,text:x};}catch(e){return {status:0,error:String(e)};}})()`;
const r=await call('Runtime.evaluate',{expression:expr,awaitPromise:true,returnByValue:true});
const v=r.result?.value;
fs.writeFileSync(outFile, JSON.stringify(v));
console.log('status='+(v&&v.status)+' len='+(v&&v.text?v.text.length:0));
console.log(v&&v.text?v.text.slice(0,6000):JSON.stringify(v));
ws.close();process.exit(0);
