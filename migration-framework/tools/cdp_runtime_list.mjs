#!/usr/bin/env node
// Read runtime query/list response body via CDP fetch (same-origin) for a schema.
// Usage: node cdp_runtime_list.mjs <targetId> <schemaCode> <outFile>
import fs from 'node:fs';
const CDP=process.env.CDP_URL||'http://127.0.0.1:9222';
const targetId=process.argv[2];
const schema=process.argv[3];
const outFile=process.argv[4]||'runtime_list.json';
if(!targetId||!schema){console.error('usage: cdp_runtime_list <targetId> <schemaCode>');process.exit(64);}
const pages=await (await fetch(CDP+'/json/list')).json();
const p=pages.find(x=>x.type==='page'&&x.id===targetId);
if(!p){console.error('target not found');process.exit(65);}
const ws=new WebSocket(p.webSocketDebuggerUrl);
await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=()=>rej(new Error('ws error'));});
let id=1;const pend=new Map();
ws.onmessage=ev=>{const m=JSON.parse(ev.data);if(m.id&&pend.has(m.id)){const q=pend.get(m.id);pend.delete(m.id);m.error?q.reject(new Error(JSON.stringify(m.error))):q.resolve(m.result);}};
function call(method,params={}){return new Promise((resolve,reject)=>{const i=id++;pend.set(i,{resolve,reject});ws.send(JSON.stringify({id:i,method,params}));setTimeout(()=>{if(pend.has(i)){pend.delete(i);reject(new Error('timeout '+method));}},30000).unref();});}
await call('Runtime.enable');
const expr=`(async()=>{const sc=${JSON.stringify(schema)}; const now=new Date(); const from=new Date(now.getTime()-30*24*3600*1000); const f=(d)=>{function p(n){return (n<10?'0':'')+n;} return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())+' '+p(d.getHours())+':'+p(d.getMinutes())+':'+p(d.getSeconds());}; const body={filters:[],mobile:false,page:0,queryCode:sc,schemaCode:sc,size:50,viewModeType:1,queryVersion:1,queryCondition:[[[{"queryFilterType":"Between","propertyCode":"createdTime","propertyType":3,"propertyValue":f(from)+';'+f(now)}]]],showTotal:true}; const t=localStorage.getItem('token')||''; const cid=localStorage.getItem('corpId')||''; const tid=localStorage.getItem('tenantId')||''; const hdrs={'Content-Type':'application/json','Authorization':'Bearer '+t}; if(cid) hdrs['X-LowCode-Corpid']=cid; if(tid) hdrs['X-LowCode-Enginecode']=tid; const r=await fetch('/api/api/runtime/query/list',{method:'POST',credentials:'include',headers:hdrs,body:JSON.stringify(body)}); const j=await r.json(); const head=JSON.stringify({status:r.status,ok:j.errcode===0,errcode:j.errcode,errmsg:j.errmsg}); const dat=JSON.stringify(j.data&&j.data.data!==undefined?j.data.data:j.data); return head.slice(0,240)+' || DATA ' + dat.slice(0,14000);})()`;
const r=await call('Runtime.evaluate',{expression:expr,awaitPromise:true,returnByValue:true});
const v=r.result?.value;
fs.writeFileSync(outFile, typeof v==='string'?v:JSON.stringify(v,null,2));
console.log('SAVED '+outFile+' ('+(typeof v==='string'?v.length:0)+')');
console.log(v);
ws.close();process.exit(0);
