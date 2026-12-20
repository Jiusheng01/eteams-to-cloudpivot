#!/usr/bin/env node
import fs from 'node:fs';
const CDP=process.env.CDP_URL||'http://127.0.0.1:9222';
const arg=process.argv[2]||''; let expression=arg; if(!expression){expression='(async()=>JSON.stringify(window.__eval_placeholder))()'} 
// read expression JSON from stdin if present as {expression}
let payload={}; const input=fs.readFileSync(0,'utf8'); if(input.trim()){try{payload=JSON.parse(input); if(payload.expression) expression=payload.expression;}catch(e){}}
const pages=await (await fetch(CDP+'/json/list')).json(); const p=pages.find(x=>x.type==='page'&&x.url.includes(process.env.PAGE_URL_SUBSTR||'cloudpivot.example.invalid')); if(!p) throw new Error('no target page');
const ws=new WebSocket(p.webSocketDebuggerUrl); await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=()=>rej(new Error('ws error'))});
let id=1; const pending=new Map(); ws.onmessage=ev=>{const m=JSON.parse(ev.data); if(m.id&&pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id); m.error?p.reject(new Error(JSON.stringify(m.error))):p.resolve(m.result)}};
function call(method,params={}){return new Promise((resolve,reject)=>{const i=id++;pending.set(i,{resolve,reject});ws.send(JSON.stringify({id:i,method,params}));setTimeout(()=>{if(pending.has(i)){pending.delete(i);reject(new Error('timeout '+method))}},120000).unref()})}
await call('Runtime.enable');
if(payload.trustedClickSelector){ const rr=await call('Runtime.evaluate',{expression:`(()=>{const e=document.querySelector(${JSON.stringify(payload.trustedClickSelector)}); if(!e)return null; e.scrollIntoView(); const b=e.getBoundingClientRect(); return {x:b.x+b.width/2,y:b.y+b.height/2};})()`,returnByValue:true}); const v=rr.result?.value; if(!v) throw new Error('trusted click target not found'); await call('Input.dispatchMouseEvent',{type:'mouseMoved',x:v.x,y:v.y}); await call('Input.dispatchMouseEvent',{type:'mousePressed',x:v.x,y:v.y,button:'left',clickCount:1,buttons:1}); await call('Input.dispatchMouseEvent',{type:'mouseReleased',x:v.x,y:v.y,button:'left',clickCount:1,buttons:0}); await new Promise(r=>setTimeout(r,5000)); }
const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true,includeCommandLineAPI:true});
ws.close(); if(r.exceptionDetails){console.error('EXC',JSON.stringify(r.exceptionDetails).slice(0,1000));process.exit(2)} console.log(JSON.stringify(r.result?.value));