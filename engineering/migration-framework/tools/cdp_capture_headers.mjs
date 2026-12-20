#!/usr/bin/env node
// Capture headers of the next query/list request triggered by page reload.
import fs from 'node:fs';
const CDP=process.env.CDP_URL||'http://127.0.0.1:9222';
const targetId=process.argv[2];
const outFile=process.argv[3]||'headers.json';
const pages=await (await fetch(CDP+'/json/list')).json();
const p=pages.find(x=>x.type==='page'&&x.id===targetId);
if(!p){console.error('target not found');process.exit(65);}
const ws=new WebSocket(p.webSocketDebuggerUrl);
await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=()=>rej(new Error('ws error'));});
let id=1;const pend=new Map();const evs=[];
ws.onmessage=ev=>{const m=JSON.parse(ev.data);if(m.id&&pend.has(m.id)){const q=pend.get(m.id);pend.delete(m.id);m.error?q.reject(new Error(JSON.stringify(m.error))):q.resolve(m.result);return;}if(m.method&&m.method.startsWith('Network.'))evs.push(m);};
function call(method,params={}){return new Promise((resolve,reject)=>{const i=id++;pend.set(i,{resolve,reject});ws.send(JSON.stringify({id:i,method,params}));setTimeout(()=>{if(pend.has(i)){pend.delete(i);reject(new Error('timeout '+method));}},60000).unref();});}
await call('Network.enable');await call('Page.enable');await call('Runtime.enable');
await call('Page.reload');
await new Promise(r=>setTimeout(r,9000));
const out=[];
for(const e of evs){
 if(e.method==='Network.requestWillBeSent'){
  const q=e.params.request||{};
  if(/query\/list|form\/submit|checkrule|getReplayToken/.test(q.url||'')) out.push({url:q.url,method:q.method,headers:q.headers||{},postData:q.postData?String(q.postData).slice(0,1500):undefined});
 }
}
fs.writeFileSync(outFile,JSON.stringify(out,null,2));
console.log('captured '+out.length+' matching requests');
for(const o of out){console.log(o.method+' '+o.url);console.log('  headerKeys: '+Object.keys(o.headers).join(','));const h=o.headers; for(const k of Object.keys(h)){ if(/corp|tenant|org|token|auth/i.test(k)) console.log('  '+k+': <len '+String(h[k]).length+'>'); }}
ws.close();process.exit(0);
