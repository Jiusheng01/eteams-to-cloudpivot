const SINK='http://127.0.0.1:8767';
async function save(name,text){const r=await fetch(SINK+'/save?name='+encodeURIComponent(name),{method:'POST',headers:{'Content-Type':'text/plain'},body:text}); if(!r.ok) throw new Error('save '+name);}
async function call(path, body) {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: {'Content-Type':'application/json;charset=UTF-8'}, body: JSON.stringify(body) });
  const t = await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){}
  return {status:r.status, text:t, json:j};
}
const cat = JSON.parse(await (await fetch(SINK+'/get?path=catalog/form_page_all_empty_entity.json')).text());
const items = cat.data.pageDatas.result;
const res = {};
let saved=0;
for (const it of items) {
  const init = {wfSymbol:'workflow',type:'edit',module:'workflow',layoutMultiId:'',entrance:'',workflowId:'',listType:'',formId:it.id,fixedStartNode:'',otherParams:{needStartNodeLayoutId:true}};
  const r = await call('/api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner', init);
  await save('probe/baseinfo/'+it.id+'.json', r.text); saved++;
  const d = r.json && r.json.data;
  res[it.id] = {name:it.name, code:r.json&&r.json.code, newDesigner:d&&d.newDesigner, defaultLayout:d&&d.defaultLayout, defaultLayoutId:d&&d.defaultLayoutId, dynamic:d&&d.dynamicDefaultLayout, keys:d&&Object.keys(d), msg:r.json&&r.json.msg};
}
await save('probe/baseinfo_summary.json', JSON.stringify(res,null,2));
const counts={};
Object.values(res).forEach(x=>{const k=String(x.newDesigner); counts[k]=(counts[k]||0)+1;});
return {saved, counts, sample:Object.entries(res).slice(0,5), nonTrue:Object.entries(res).filter(([k,v])=>v.newDesigner!==true).slice(0,10)};
